"""Wallet Guard. The dialogue layer owns consent, session locks and replay caching.

Only the organizer account service can debit a balance. Keep the turn secret
in the transport call. A reusable quote contains no message or bearer token.
"""

from __future__ import annotations

from contextlib import nullcontext
from time import monotonic

from . import transport
from .amounts import resolve_amounts
from .state import key

# Organizer's activation catalogue, in qəpik. Other KB products are informational.
PACKS = (
    {"id": "NET-09", "gb": 2, "days": 7, "price": 400},
    {"id": "NET-01", "gb": 3, "days": 28, "price": 900},
    {"id": "NET-02", "gb": 6, "days": 28, "price": 1200},
)
_CATALOGUE = {p["id"]: p for p in PACKS}
_PUBLIC = ("tariff", "line_status", "mobile_q", "wallet_q", "roaming_active", "version")
_PACK_FIELDS = ("pack_id", "used_pct", "auto_renew")
_NOT_FETCHED = object()


def money(q: int) -> str:
    whole, fraction = divmod(q, 100)
    return f"{whole},{fraction:02d} AZN"


def _natural(value):
    return type(value) is int and value >= 0


def _label(value):
    return isinstance(value, str) and bool(value.strip())


def _valid(a):
    return (
        isinstance(a, dict)
        and _label(a.get("account_id"))
        and _label(a.get("tariff"))
        and a.get("line_status") in ("active", "outgoing_blocked")
        and type(a.get("roaming_active")) is bool
        and (a.get("last_receipt") is None or isinstance(a["last_receipt"], dict))
        and all(_natural(a.get(k)) for k in ("mobile_q", "wallet_q", "version"))
        and isinstance(a.get("packs"), list)
        and all(
            isinstance(p, dict)
            and _label(p.get("pack_id"))
            and p["pack_id"] in _CATALOGUE
            and _natural(p.get("used_pct"))
            and p["used_pct"] <= 100
            and type(p.get("auto_renew")) is bool
            for p in a["packs"]
        )
    )


def public_account(a: dict | None) -> dict | None:
    """Allowlist, including the nested pack fields, for browser responses."""
    if not _valid(a):
        return None
    return {**{k: a[k] for k in _PUBLIC}, "packs": [{k: p[k] for k in _PACK_FIELDS} for p in a["packs"]]}


def get_account(turn: dict) -> dict | None:
    return read_account(turn)[1]


def read_account(turn: dict) -> tuple[int, dict | None]:
    """Distinguish unauthenticated turns from an outage when preserving consent."""
    token = turn.get("account_token")
    if not _label(token):
        return 401, None
    # Retry a fast transient fault once. Do not spend a second full timeout
    # when the account service is already slow.
    start = monotonic()
    for _ in range(2):
        try:
            status, account = transport.call("/account", token=token)
        except (OSError, ValueError):
            status, account = 0, None
        if status == 200:
            return (200, account) if _valid(account) else (502, None)
        if status not in (0, 502, 503, 504) or monotonic() - start > 0.45:
            break
    return status, None


def _info(text, *sources, **extra):
    return {"reply": text, "source_ids": list(sources), "kind": "info", **extra}


def _support(text, summary, *sources):
    return _info(
        f"{text} Azercell-in onlayn dəstəyində “Operator” yazıb bu mesajı göndərin. “{summary}”",
        *sources,
        "SUP-01",
        "HP-08",
        kind="support",
        summary=summary,
    )


def _unavailable():
    return _support(
        "Hesabı yoxlaya bilmədim. Alış sorğusu göndərilmədi.",
        "Əlavə internet paketi üçün hesab məlumatlarımı yoxlaya bilmirəm.",
        "HP-04",
    )


def _unknown():
    return _support(
        "Ödənişin nəticəsini təsdiqləyə bilmədim. Alışı təkrar etməyin.",
        "Əlavə internet paketi sifarişimin nəticəsini və balansları yoxlamağınızı xahiş edirəm.",
        "HP-07",
    )


def _not_sent():
    return _info(
        "Alış sorğusu hesab xidmətinə göndərilmədi. Bu cəhd üçün pul tutulmadı. "
        "Almaq istəyirsinizsə, yeni təklif alın və ayrıca təsdiqləyin.",
        "HP-07",
        "HP-06",
        suggestions=["Paketləri müqayisə et", "Balansımı göstər"],
    )


def _receipt_terms(p, request_id):
    return key(
        "receipt", p["quote_request_id"], request_id, p["id"], p["days"],
        p["price"], p["mobile"], p["wallet"], p["snapshot"],
    )


def _unresolved(p, turn):
    """Retain just enough to run the same strict receipt check on a later turn.

    The record cannot be submitted for activation. Never copy the original
    request, bearer, private account fields or the entire pending state.
    """
    record = {
        "scope": key("payment", p["session_id"], p["account_id"]),
        "quote_request_id": p["quote_request_id"],
        "request_id": turn["request_id"],
        "pack_id": p["id"],
        "snapshot": public_account(dict(p["snapshot"], account_id=p["account_id"])),
        "terms": _receipt_terms(p, turn["request_id"]),
    }
    return dict(_unknown(), _unresolved=record)


def _changed():
    return _info(
        "Təklif artıq qüvvədə deyil. Yeni alış sorğusu göndərmədim. "
        "Cari şərtlərlə paket seçib yenidən təsdiqləyin.",
        "HP-04",
        "HP-06",
        suggestions=["Paketləri müqayisə et", "Balansımı göstər"],
    )


def _pack(pack):
    if isinstance(pack, dict) and _label(pack.get("id")):
        spec = _CATALOGUE.get(pack["id"])
        if spec and all(_natural(pack.get(k)) and pack[k] == spec[k] for k in ("gb", "days", "price")):
            return spec
    return None


def _description(pack):
    return f"{pack['gb']} GB əlavə internet paketi {pack['days']} gün üçün {money(pack['price'])}-dir."


def restriction(
    account: dict, pack: dict, budget: int | None = None, allow_wallet: bool = True
) -> dict | None:
    """Apply the same preconditions to recommendations, quotes and confirmations."""
    spec = _pack(pack)
    if spec is None:
        return _info(
            "Bu paketi aktivləşdirmək mümkün deyil. 2, 3 və 6 GB əlavə "
            "paketlərdən birini seçə bilərsiniz.",
            "HP-02",
        )
    if not _valid(account):
        return _unavailable()
    if account["line_status"] == "outgoing_blocked":
        return _info(
            "Xəttiniz birtərəfli bağlıdır. Balansınız kifayət etsə də, paket ala bilməzsiniz. "
            "Ən azı 1 AZN yükləyin, sonra xəttin statusunu və balansı yenidən yoxlayın.",
            "LINE-03",
            "LINE-04",
            suggestions=["Xəttim aktivdir?", "Operatorla əlaqə"],
        )
    if account["packs"]:
        last = account["packs"][-1]
        current_gb = _CATALOGUE[last["pack_id"]]["gb"]
        if current_gb > spec["gb"] and last["used_pct"] < 95:
            return _info(
                f"Son {current_gb} GB paketinizin {last['used_pct']}%-i istifadə edilib. "
                "Daha kiçik paketə keçmək üçün ən azı 95% istifadə lazımdır. "
                "Hələ keçmək mümkün deyil. Hesabınız dəyişməyib.",
                "NET-24",
                suggestions=["Qalan internetim", "Balansımı göstər"],
            )
    price = spec["price"]
    if budget is not None:
        if not _natural(budget):
            return _info("Büdcənizi manatla dəqiqləşdirə bilərsiniz?", "HP-04")
        if price > budget:
            return _info(
                f"{_description(spec)} Bu, {money(budget)} büdcənizi "
                f"{money(price - budget)} aşır. Ödəniş edilmədi.",
                spec["id"],
                "HP-04",
            )
    need = max(0, price - account["mobile_q"])
    if need and allow_wallet is not True:
        return _info(
            f"{_description(spec)} Pulqabından istifadə etmirəm. "
            f"Mobil balansda {money(need)} çatmır. Ödəniş edilmədi.",
            spec["id"],
            "HP-05",
            suggestions=["Balansımı göstər", "Paketləri müqayisə et"],
        )
    if need > account["wallet_q"]:
        total = account["mobile_q"] + account["wallet_q"]
        return _info(
            f"{_description(spec)} Mobil balansda {money(account['mobile_q'])}, pulqabında {money(account['wallet_q'])}, cəmi {money(total)} var. "
            f"{money(price - total)} çatmır. Ödəniş edilmədi.",
            spec["id"],
            "HP-05",
            suggestions=["Paketləri müqayisə et", "Balansımı göstər"],
        )
    return None


def _offer(a, pack):
    mobile = min(a["mobile_q"], pack["price"])
    return dict(pack, mobile=mobile, wallet=pack["price"] - mobile)


def _terms(p):
    """Detect substitutions even between two individually valid offers."""
    return key(
        p["session_id"], p["account_id"], p["quote_request_id"], p["version"],
        p["id"], p["gb"], p["days"], p["price"], p["mobile"], p["wallet"],
        p["snapshot"], p.get("budget"), p.get("allow_wallet"),
    )


def remember_funding_limits(text, account, state):
    """Keep the original units of limits converted by the dialogue parser.

    The parser represents a mobile debit ceiling as a reserve and a wallet
    reserve as a ceiling. Those conversions only hold at the original balance.
    Re-evaluate the same rule with one extra maximum pack of headroom to
    distinguish a fixed number from a balance-dependent one, including a
    mobile ceiling which currently leaves zero reserve. Never retain text.
    """
    if "reserve_mobile" not in state and "wallet_limit" not in state:
        return
    limits = resolve_amounts(text, account, state)
    if not {"reserve_mobile", "wallet_limit"}.intersection(limits):
        return
    headroom = max(pack["price"] for pack in PACKS)
    higher = dict(account, mobile_q=account["mobile_q"] + headroom,
                  wallet_q=account["wallet_q"] + headroom)
    other = resolve_amounts(text, higher, state)
    if "reserve_mobile" in limits and limits["reserve_mobile"] == state.get("reserve_mobile"):
        reserve = limits["reserve_mobile"]
        if other.get("reserve_mobile", reserve) > reserve:
            state["mobile_cap"] = (
                account["mobile_q"] - reserve if reserve
                else higher["mobile_q"] - other["reserve_mobile"]
            )
        else:
            state.pop("mobile_cap", None)
    if "wallet_limit" in limits and limits["wallet_limit"] == state.get("wallet_limit"):
        ceiling = limits["wallet_limit"]
        if other.get("wallet_limit", ceiling) > ceiling:
            state["wallet_floor"] = account["wallet_q"] - ceiling
        else:
            state.pop("wallet_floor", None)


def refresh_funding_limits(account, state):
    """Rebase derived limits on the current account without relaxing the user's rule."""
    if "mobile_cap" in state:
        state["reserve_mobile"] = max(0, account["mobile_q"] - state["mobile_cap"])
    if "wallet_floor" in state:
        state["wallet_limit"] = max(0, account["wallet_q"] - state["wallet_floor"])


def funding_allowed(p, state):
    """Check both sources in qəpik, including after a top-up or withdrawal."""
    before = p["snapshot"]
    effective = dict(state)
    refresh_funding_limits(before, effective)
    state = effective
    cap = state.get("mobile_cap", p["price"])
    floor = state.get("wallet_floor", 0)
    ceiling = state.get("wallet_limit", p["price"])
    reserve = state.get("reserve_mobile", 0)
    return (
        all(_natural(v) for v in (cap, floor, ceiling, reserve))
        and p["mobile"] <= cap and p["wallet"] <= ceiling
        and before["mobile_q"] - p["mobile"] >= reserve
        and before["wallet_q"] - p["wallet"] >= floor
    )


def quote(
    turn: dict, account: dict, pack: dict, budget: int | None = None, allow_wallet: bool = True
) -> tuple[dict, dict | None]:
    """Quote only. The caller must store pending separately from the public response."""
    problem = restriction(account, pack, budget, allow_wallet)
    if problem:
        return problem, None
    if not all(_label(turn.get(k)) for k in ("session_id", "request_id")):
        return _changed(), None
    spec = _pack(pack)
    offer = _offer(account, spec)
    snapshot = public_account(account)
    pending = dict(
        offer,
        session_id=turn["session_id"],
        quote_request_id=turn["request_id"],
        account_id=account["account_id"],
        version=account["version"],
        snapshot=snapshot,
        budget=budget,
        allow_wallet=allow_wallet is True,
    )
    pending["terms"] = _terms(pending)
    sources = [spec["id"], "GEN-01", "HP-05", "HP-06"]
    text = f"{_description(spec)} Avtomatik yenilənir. Əsas tarifiniz dəyişmir. "
    if account["packs"]:
        last = account["packs"][-1]
        if _CATALOGUE[last["pack_id"]]["gb"] > spec["gb"]:
            text += f"Cari paketin {last['used_pct']}%-i istifadə edilib, 95% şərti ödənir. "
            sources.append("NET-24")
        elif _CATALOGUE[last["pack_id"]]["gb"] == spec["gb"]:
            text += "Eyni həcm üçün 95% şərti yoxdur. "
            sources.append("NET-24")
        else:
            text += "Daha böyük paketə keçid üçün 95% şərti yoxdur. "
            sources.append("NET-24")
        text += (
            "Əvvəlki qalıq öz müddətinin sonunadək saxlanır. Yalnız son paket avtomatik yenilənəcək. "
        )
        sources.append("NET-25")
    text += f"Mobil balansdan {money(offer['mobile'])}, pulqabından {money(offer['wallet'])} tutulacaq. "
    if offer["wallet"]:
        text += "Pulqabı üçün razılıq yalnız bu alışa aiddir. "
    result = _info(
        text + "Bu bölgü ilə alışı təsdiq edirsiniz?",
        *sources,
        kind="quote",
        offer=offer,
        account=public_account(account),
    )
    return result, pending


def _same_purchase(receipt, p, turn):
    return isinstance(receipt, dict) and (
        receipt.get("quote_request_id") == p["quote_request_id"]
        or receipt.get("request_id") == turn["request_id"]
    )


def _verified(a, p, receipt, *, request_id=None):
    """Require a matching receipt and the exact resulting state, not a balance guess."""
    if not _valid(a) or a["account_id"] != p["account_id"]:
        return False
    if not isinstance(receipt, dict) or not _label(receipt.get("receipt_id")):
        return False
    if not _label(receipt.get("request_id")) or receipt["request_id"] == p["quote_request_id"]:
        return False
    if request_id is not None and receipt["request_id"] != request_id:
        return False
    expected = {
        "quote_request_id": p["quote_request_id"],
        "pack_id": p["id"],
        "paid_mobile_q": p["mobile"],
        "paid_wallet_q": p["wallet"],
        "price_q": p["price"],
        "days": p["days"],
        "version": p["version"] + 1,
    }
    if a.get("last_receipt") != receipt or any(
        type(r.get(k)) is not type(v) or r[k] != v
        for r in (receipt, a["last_receipt"])
        for k, v in expected.items()
    ):
        return False
    before = p["snapshot"]
    return (
        a["version"] == receipt["version"]
        and a["tariff"] == before["tariff"]
        and a["line_status"] == before["line_status"]
        and a["roaming_active"] == before["roaming_active"]
        and a["mobile_q"] == before["mobile_q"] - p["mobile"]
        and a["wallet_q"] == before["wallet_q"] - p["wallet"]
        and public_account(a)["packs"]
        == [dict(pack, auto_renew=False) for pack in before["packs"]]
        + [{"pack_id": p["id"], "used_pct": 0, "auto_renew": True}]
    )


def receipt_proof(session_id, account):
    """Pin the exact verified receipt and resulting state without retaining another snapshot."""
    if not _valid(account) or not account.get("last_receipt"):
        return None
    receipt = account["last_receipt"]
    return key(
        "recovered",
        session_id,
        account["account_id"],
        public_account(account),
        sorted(receipt.items()),
    )


def _success(a, p, recovered=False):
    prefix = "Hesabı və qəbzi yenidən yoxladım. " if recovered else ""
    offer = _offer(p["snapshot"], _pack(p))
    result = _info(
        prefix + f"{p['gb']} GB paketi {p['days']} gün üçün aktivləşdirildi. "
        f"Mobil balansınızda {money(a['mobile_q'])}, pulqabınızda {money(a['wallet_q'])} qaldı. "
        "Əsas tarifiniz dəyişmədi." + (" Əvvəlki paketiniz də qalır." if p["snapshot"]["packs"] else ""),
        p["id"],
        "HP-07",
        kind="success",
        account=public_account(a),
        offer=offer,
        suggestions=["Balansımı göstər", "Aktiv paketlərim"],
    )
    # Delayed recovery binds the receipt in recover() itself. For direct
    # answers, pass the same digest to the dialogue without exposing a receipt.
    if p.get("session_id"):
        result["_receipt_proof"] = receipt_proof(p["session_id"], a)
    return result


def confirm(turn: dict, pending: dict, *, current_account=_NOT_FETCHED) -> dict:
    """Call only after explicit consent. Never repeat POST, even after a timeout.

    Only pass a fresh /account response fetched with this confirmation turn's
    token. Omitting the argument triggers a read, explicit None means read failed.
    """
    p = pending
    if (
        not isinstance(p, dict)
        or not _pack(p)
        or not all(_label(p.get(k)) for k in ("quote_request_id", "session_id", "account_id"))
        or not all(_natural(p.get(k)) for k in ("version", "wallet", "mobile"))
        or not isinstance(p.get("snapshot"), dict)
        or p.get("terms") != _terms(p)
        or turn.get("session_id") != p["session_id"]
        or not _label(turn.get("request_id"))
        or turn["request_id"] == p["quote_request_id"]
    ):
        return _changed()
    before = dict(p["snapshot"], account_id=p["account_id"])
    if not _valid(before) or before["version"] != p["version"]:
        return _changed()
    if any(p[k] != v for k, v in _offer(before, _pack(p)).items()):
        return _changed()
    if not _label(turn.get("account_token")):
        return _unavailable()
    account = get_account(turn) if current_account is _NOT_FETCHED else current_account
    if not _valid(account):
        return _unavailable()
    if account["account_id"] != p["account_id"]:
        return _changed()
    prior = account.get("last_receipt")
    if _same_purchase(prior, p, turn):
        # A prior attempt using one of these identifiers must never be sent
        # again, even if the receipt or remaining balances look inconsistent.
        return _success(account, p, recovered=True) if _verified(account, p, prior) else _unresolved(p, turn)
    if public_account(account) != p["snapshot"]:
        return _changed()
    problem = restriction(account, p, p.get("budget"), p.get("allow_wallet", False))
    if problem:
        return problem

    body = {
        "quote_request_id": p["quote_request_id"],
        "pack_id": p["id"],
        "version": p["version"],
        "mobile_q": p["mobile"],
        "wallet_q": p["wallet"],
    }
    # Only the chat coordinator supplies this in-process callback. Keep the
    # quote lease through dispatch. Store errors must never mimic a lost POST.
    authorize = turn.get("_payment_gate")
    with authorize(p) if authorize else nullcontext(True) as allowed:
        if not allowed:
            return _changed()
        try:
            status, data = transport.call("/activate", body=body, token=turn["account_token"])
        except (OSError, ValueError):
            status, data = 0, {}
    if status == 0 and isinstance(data, transport.ActivationNotSent):
        # No request bytes could have left the process. Do not retry, read
        # back an unrelated receipt, or block a separately authorized order.
        return dict(_not_sent(), _unsent=True)
    if not isinstance(data, dict):
        data = {}
    replayed = status == 200 and data.get("status") == "replayed"
    request_id = None if replayed else turn["request_id"]
    if status == 200 and data.get("status") in ("activated", "replayed"):
        after, receipt = data.get("account"), data.get("receipt")
        if _verified(after, p, receipt, request_id=request_id):
            return _success(after, p)
    if status == 409 and data.get("error") == "activation_rejected":
        return _info(
            "Alış rədd edildi. Pul tutulmadı. Yenidən almaq üçün yeni təklif və ayrıca təsdiq lazımdır.",
            "HP-07",
            "HP-06",
            rejected=True,
            suggestions=["Paketləri müqayisə et", "Balansımı göstər"],
        )
    if status in (400, 401, 403):
        return _support(
            "Xidmət sorğunu qəbul etmədi. Yeni təklif alın.",
            "Paket üçün alış sorğusu qəbul edilmədi.",
            "HP-07",
        )

    # On connection loss the offer may already have been charged. Read only.
    after = get_account(turn)
    if after and _verified(after, p, after.get("last_receipt"), request_id=request_id):
        return _success(after, p, recovered=True)
    if status == 409 and data.get("error") == "conflict":
        # The provider saw an existing order but its details didn't match.
        # A second quote must not bypass reconciliation of that order.
        return _unresolved(p, turn)
    if status in (409, 422) and after and after["account_id"] == p["account_id"]:
        if _same_purchase(after.get("last_receipt"), p, turn):
            return _unresolved(p, turn)
        problem = restriction(after, p, p.get("budget"), p.get("allow_wallet", False)) or _info(
            "Xidmət alışı qəbul etmədi. Cari şərtlərlə yeni təklif alın və ayrıca təsdiqləyin.",
            "HP-06",
            "HP-07",
            suggestions=["Paketləri müqayisə et", "Balansımı göstər"],
        )
        return dict(problem, account=public_account(after))
    # A definite rejection must not become an outstanding payment simply
    # because the service was unavailable for an additional balance read.
    return _unknown() if status in (409, 422) else _unresolved(p, turn)
