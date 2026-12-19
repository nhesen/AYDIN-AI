"""Read-only verification after a lost activation and a failed immediate read."""

from __future__ import annotations

import re

from .constraints import consent, qualified_consent
from .knowledge import normalize, normalize_order
from .payments import (
    _CATALOGUE,
    _info,
    _label,
    _not_sent,
    _offer,
    _pack,
    _receipt_terms,
    _terms,
    _unresolved,
    _success,
    _unknown,
    _valid,
    _verified,
    money,
    public_account,
    receipt_proof,
)
from .state import key


def _status(s: str) -> bool:
    # A request about an unrelated service must not turn into a receipt lookup.
    if re.search(
        r"\b(?:esim|rominq|roming|roaming|bank|otp|basqa nomre|dostum|asan imza)", s
    ):
        return False
    return bool(
        re.search(
            r"\b(?:netice\w*|qebz\w*|bas tut\w*|^(?:bes |indi )?(?:aldim|alindi|alinib|kecdi|qosuldu|oldu)(?:mi|mu)?$|"
            r"(?:pul|mebleg|balansimdan)\w* (?:tutul|tutdu|cixil|cixdi|cixib|silin)\w*|"
            r"(?:odenis|alis|sifaris|emeliyyat)\w* (?:ugurlu|alindi|alinib|kecdi|kecib|oldu|olub|"
            r"status|gercekles|tamamlan|yekunlas|bitdi|ne yerde|ne oldu|tesdiqlen)\w*|"
            r"(?:paket|internet|gb|mb)\w* (?:(?:telefon|nomre|hesab)\w* )?"
            r"(?:geldi|gelib|oturub|oturdu|kocurulub|elave olunub|alindi|alinib|qosuldu|qosulub|qosulmus|"
            r"aktivdi|aktivlesdi|aktivlesib|aktivlesdiril|aktiv olub|aktiv oldu)\w*)\b",
            s,
        )
    )


def _repeat_status(turn, account, state):
    proof = state.get("recovered_payment")
    if not proof:
        return None
    if state.get("pending") or not _status(normalize(turn["message"])):
        # End this follow-up on a topic change. Never report an old success
        # as the outcome of a new order, especially after a failed activation.
        del state["recovered_payment"]
        return None
    if receipt_proof(turn.get("session_id"), account) != proof:
        return _unknown()
    receipt = account["last_receipt"]
    pack = _CATALOGUE[receipt["pack_id"]]
    return _info(
        f"Qəbzə əsasən {pack['gb']} GB paketi {pack['days']} gün üçün aktivləşdirildi. "
        f"Mobil balansdan {money(receipt['paid_mobile_q'])}, "
        f"pulqabından {money(receipt['paid_wallet_q'])} tutulub. Yeni alış sorğusu göndərilmədi.",
        pack["id"],
        "HP-07",
        kind="success",
        account=public_account(account),
    )


def _verified_offer(record, turn, account):
    if not isinstance(record, dict) or not _valid(account):
        return None
    if record.get("scope") != key(
        "payment", turn.get("session_id"), account["account_id"]
    ):
        return None
    if not all(
        _label(record.get(k)) for k in ("request_id", "quote_request_id", "pack_id")
    ):
        return None
    pack = _CATALOGUE.get(record["pack_id"])
    before = record.get("snapshot")
    if (
        not pack
        or not isinstance(before, dict)
        or not _valid(dict(before, account_id=account["account_id"]))
    ):
        return None
    # Reconstruct amounts from the original balance and the fixed catalogue.
    # Never substitute the latest request ID or infer payment from a new pack.
    offer = dict(
        _offer(before, pack),
        quote_request_id=record["quote_request_id"],
        version=before["version"],
        account_id=account["account_id"],
        snapshot=before,
    )
    # Preserve recovery of older sessions, but never reinterpret a recorded
    # payment at a different catalogue price, split or confirmation ID.
    if "terms" in record and record["terms"] != _receipt_terms(offer, record["request_id"]):
        return None
    if _verified(
        account, offer, account.get("last_receipt"), request_id=record["request_id"]
    ):
        return offer
    return None


def track_pending_receipt(account, state):
    """Recover durable evidence when a worker died before saving its reply.

    The pending quote survived on disk. Only its exact, authenticated resulting
    state and receipt can turn it into a read-only recovery record. Do this
    before an unrelated question or Shield clears the pending quote.
    """
    p = state.get("pending")
    if (state.get("unresolved") or not isinstance(p, dict) or not _pack(p)
            or not _valid(account) or not isinstance(p.get("snapshot"), dict)):
        return
    if not all(k in p for k in ("session_id", "account_id", "quote_request_id",
                               "version", "mobile", "wallet")):
        return
    receipt = account.get("last_receipt")
    if p.get("terms") != _terms(p) or not _verified(account, p, receipt):
        return
    state["unresolved"] = _unresolved(p, {"request_id": receipt["request_id"]})["_unresolved"]
    state.pop("pending")


def recover(turn: dict, account: dict, state: dict) -> dict | None:
    """Check the fresh account inside the session lock. Never perform a POST."""
    if state.get("unsent_payment"):
        raw = turn["message"].strip()
        s = normalize_order(raw)
        if (
            "unresolved" not in state
            and not state.get("pending")
            and (_status(s) or consent(s, raw))
        ):
            return _not_sent()
        # A new topic, especially a fresh offer, ends the prior notice.
        del state["unsent_payment"]
    if "unresolved" not in state:
        return _repeat_status(turn, account, state)
    state.pop("recovered_payment", None)
    raw = turn["message"].strip()
    s = normalize_order(raw)
    pending = state.get("pending")
    status = _status(s)
    yes = consent(s, raw) or (pending and qualified_consent(s, raw, pending) is True)
    if not status and not yes:
        # An unrelated question must not discard the reference, even when
        # the receipt is visible now. The caller still needs the result.
        return None

    record = state["unresolved"]
    offer = _verified_offer(record, turn, account)
    if not offer:
        state.pop("pending", None)
        return _unknown()

    del state["unresolved"]
    if (
        not status
        and pending
        and pending.get("quote_request_id") != offer["quote_request_id"]
    ):
        # The caller is confirming a newer offer. Normal consent and account
        # version checks still apply. Never reuse the previous authorization.
        return None
    for field in ("pending", "choice", "gb", "days", "minimum", "issue"):
        state.pop(field, None)
    result = _success(account, offer, recovered=True)
    result["reply"] += " Yeni alış sorğusu göndərilmədi."
    state["recovered_payment"] = receipt_proof(turn.get("session_id"), account)
    state["topic"] = "account"
    state["references"] = result["source_ids"][:]
    return result
