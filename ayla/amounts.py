"""Resolve explicit spending conditions in normalized Azerbaijani subscriber text.

Only account balances and an existing ceiling can supply missing amounts.  The
returned values are constraints in qəpik, never approval of a debit or split.
"""

from __future__ import annotations

import re
from decimal import Decimal

from .constraints import no_wallet

_ONES = ["sifir", "bir", "iki", "uc", "dord", "bes", "alti", "yeddi", "sekkiz", "doqquz"]
_TENS = ["on", "iyirmi", "otuz", "qirx", "elli", "altmis", "yetmis", "seksen", "doxsan"]
_VALUE = {**dict(zip(_ONES, range(10))), **dict(zip(_TENS, range(10, 100, 10)))}
SPOKEN_NUMBERS = frozenset((*_VALUE, "yuz", "min", "milyon", "yarim", "tam"))
_ONE = "(?:" + "|".join(_ONES) + ")"
_TEN = "(?:" + "|".join(_TENS) + ")"
_SMALL = rf"(?:{_TEN}(?: {_ONE})?|{_ONE})"
_NUM = rf"(?:\d{{1,6}}(?:\.\d+)?|(?:{_ONE} )?yuz(?: {_SMALL})?|{_SMALL})"
_AMOUNT = re.compile(
    rf"(?<![\d.])\b(?P<value>{_NUM}(?: yarim)?|yarim)"
    rf"(?:(?:ca|ce)? (?P<unit>manat\w*|azn\w*|qepi[ky]\w*)"
    rf"(?: (?:ve )?(?P<coins>{_NUM}) (?P<coin_unit>qepi[ky]\w*)| (?P<half>yarim)\b)?"
    rf"|(?= (?:olsun|oldu|dir|dur)$|$))"
)
_WALLET = r"(?:pul ?qabi|wallet)\w*(?: den)?"
_MOBILE = r"(?:(?:mobil |esas )?(?:balans|hesab)|nomre|kontur|telefon)\w*"
_SOURCE = rf"(?:{_WALLET}|{_MOBILE})"
_QUALIFIER = (
    r"(?:en azi?|azi|minimal|minimum|hec olmasa|hec olmazsa|menim|oz|da|de|ise|"
    r"ancaq|yalniz|tekce|sirf|sadece|duz)"
)
_BOUND = re.compile(
    r"\b(?:budce\w*|limit(?:i|im|ini|imi)?|en coxu?|maksimum|maks|max|cemi|cemisi|umumi|toplam|"
    r"xercim|xerc limiti|(?:(?:son|yuxari|maksimum) )?hedd(?:im|i)?)"
    r"(?: (?:duz|indi|artiq|olsun|menim|ise|en coxu?|maksimum|max))*$"
)
_EXCESS = r"(?:cox\w*|arti[qg]\w*|yuxari|chox\w*)"
_UP_TO = r"(?:(?:a|e|ya|ye) )?(?:qeder|kimi)"
_CEILING = re.compile(
    rf"(?:{_UP_TO}|(?:(?:dan|den) )?{_EXCESS}|(?:kecme|asma|otme)\w*|"
    r"(?P<strict>(?:(?:dan|den) )?az (?:xercle|ode|cix|tut|gotur|istifade et)|"
    r"(?:(?:a|e|ya|ye) )?catmasin)|"
    r"(?:(?:dan|den) )?baha(?:li|sini|sina|lisini)? (?:olmasin|olmamali\w*|istemirem|alma|goturme))\b"
)
_SAVE = (
    r"(?:qalsin|qalmali(?:dir?)?|qalma(?:si|gi) (?:lazim|vacib|sert)(?:[dt]ir?)?|"
    r"qalmasini (?:isteyirem|xahis edirem)|"
    r"saxla(?:yin|maq isteyirem|yiram|yaca(?:gam|m)|yarsan|yarsiniz|mali(?:san|siniz|dir?)?)?|"
    r"qoruyun|qoru|"
    r"(?:(?:dan|den) )?az (?:qalmasin|olmasin))\b"
)
_KEEP = re.compile(
    rf"(?:pul )?(?:(?:da|de|mutleq|oldugu kimi|hec olmasa) )?(?:(?P<source>{_SOURCE}) )?"
    rf"(?:(?:zeng ucun|ehtiyatda|ehtiyat|kenarda|az olmayaraq|az olmasin) )?{_SAVE}"
)
_SPLIT = re.compile(r"\b(?:beli|he|raziyam|tesdi[qk]\w*|raziliq|bolgu\w*)\b")
_ONLY = re.compile(r"\b(?:yalniz|ancaq|tekce|sirf|sadece)$")
_PERMISSION = re.compile(
    r"(?:cix|cixil|gotur|goturul|tut|tutul|ode|odenil|cek|sil|xercle|istifade et)"
    r"(?:ma|me)(?:ga|ye|sina|sine|gina|yine|giniza|yinize) "
    r"(?:raziyam|(?:icaze|raziliq) verirem)\b"
)
_PRICE_CONDITION = re.compile(
    r"(?:(?:a|e|ya|ye) )?(?:basa gel(?:sin|erse|se)|razisan(?:sa)?|razisinizsa|"
    r"(?:odeye|xercleye|vere)ce(?:yem|m)|(?:odeye|xercleye|vere) bilerem)\b"
)
_BELOW = re.compile(
    rf"\b(?P<base>{_NUM}) (?:manat|azn) ?d[ae]n (?P<offset>{_NUM}) "
    r"(?P<unit>qepik|manat|azn) (?:asagi|az|ucuz)(?= (?:budce|limit|ayir|xercle|ode|olsun|tut|cix|gotur))"
)
_WALLET_DEBIT = re.compile(
    r"(?:(?:da|de) )?(?:(?:tut|cix|gotur|cek|ode|sil|xercle|istifade (?:et|ele))"
    r"(?:un|in|yin|[ae] biler(?:sen|siniz)?)?|"
    r"(?:gede|cixila|tutula|odenile|istifade ede) biler(?:sen|siniz)?|vessalam)\b"
)
# If a wallet amount is followed by instructions the parser cannot resolve,
# never treat the amount as merely incidental. Ignore prices and status checks.
_WALLET_INSTRUCTION = re.compile(
    rf"\b{_WALLET} (?:\w+ ){{0,5}}(?:{_NUM}|yarim)(?:ca|ce)? "
    r"(?:manat|azn|qepi[ky])(?!liq|lik|luq|luk)\w* (?:\w+ ){0,5}"
    r"(?:saxla\w*|qoru\w*|qalma(?:si|gi|li)\w*|qalsin|istifade (?:et|ele|ede)|"
    r"(?:cix|tut|gotur|cek|ode|xercle)(?:un|in|yin|ulsun|ilsin|sun|sin|[ae] biler\w*)?)\b"
)
_CAP_VERB = (
    r"(?:cix|tut|gotur|cek|xercle|get|sil|istifade et|ol|cixil|tutul|silin|"
    r"goturul|cekil|xercle[n]|oden)(?:"
    r"(?:ma|me)(?:sin|yin|mali(?:dir?)?|meli(?:dir?)?)?|mali deyil|meli deyil)\b"
)
_HALF = re.compile(
    rf"\b(?P<source>{_SOURCE}) (?:(?:pul\w*|mebleg\w*|qalig\w*) )?"
    rf"(?:(?P<max>en coxu?|maksimum) |(?:en azi?|azi) )?yari(?:si)?(?:ni|ndan|dan|n)? "
    rf"(?:{_EXCESS} {_CAP_VERB}|(?(max)(?:tut|gotur|xercle|cix)\w*|{_SAVE}))"
)
_MISSING_DELTA = re.compile(
    r"\b(?:budce\w*|limit(?:imi|ini)|ustune|ustunden) (?:bir az |azca )?"
    r"(?:artir|azalt|azaldir|endir|yukselt|elave et|qoy)(?:iram|irem|in|un)?\b"
)
_CHANGE = re.compile(
    r"(?:(?:de|da) )?(?:(?P<up>qoy|artir|elave et|elave edir|gel|yukselt|yuxari qaldir)"
    r"|(?P<down>azalt|azald|cix|endir|kes|asagi sal))(?P<ending>\w*)"
)


def has_spending_condition(s: str) -> bool:
    """Consider stand-alone amounts before a package is selected.

    This only enables the parser. A currency literal or a price question
    alone cannot establish a budget.
    """
    return bool(
        re.search(r"\b(?:manat|azn|qepi[ky])\w*\b", s)
        and re.search(
            r"\b(?:hedd\w*|qalma\w*|kecm\w*|asm\w*|otm\w*|baha\w*|"
            r"odeye\w*|odeme\w*|verece\w*|razisan\w*|basa gel\w*|asagi|az|ucuz)\b",
            s,
        )
    )


def _number(text: str) -> Decimal:
    if text.endswith("yarim"):
        return _number(text.removesuffix("yarim").strip()) + Decimal("0.5")
    if text[:1].isdigit():
        return Decimal(text)
    value = 0
    for token in text.split():
        value = (value or 1) * 100 if token == "yuz" else value + _VALUE[token]
    return Decimal(value)


def _qepik(match) -> int | None:
    if any(len((field or "").partition(".")[2]) > 2 for field in (match["value"], match["coins"])):
        return None
    value = _number(match["value"])
    coins = _number(match["coins"] or "") + (50 if match["half"] else 0)
    coin_unit = (match["unit"] or "").startswith("qepi")
    if (match["coins"] or match["half"]) and (coin_unit or coins >= 100 or value != int(value)):
        return None
    total = value * (1 if coin_unit else 100) + coins
    return int(total) if total == int(total) else None


def currency_values(s: str) -> list[int]:
    """All unit-bound currency literals, including advertised prices, in order."""
    values = []
    for match in _AMOUNT.finditer(s):
        if match["unit"]:
            amount = _qepik(match)
            if amount is None:
                return []
            values.append(amount)
    return values


def _source(before: str) -> str:
    match = re.search(rf"\b({_SOURCE})(?: {_QUALIFIER})*$", before)
    return match[1] if match else ""


def _reserve_source(prefix: str) -> str:
    # A purpose may intervene between "in my account" and the amount.
    # Only a single, nearby locative account can supply a missing source.
    sources = re.findall(rf"\b({_SOURCE})\b", prefix)
    if len(sources) == 1 and sources[0].endswith(("da", "de")):
        gap = prefix.rsplit(sources[0], 1)[1].split()
        if len(gap) <= 4 and all(word.isalpha() for word in gap):
            return sources[0]
    return ""


def _save(changes, account, source, reserve):
    if re.fullmatch(_WALLET, source):
        _limit(changes, "wallet_limit", account["wallet_q"] - reserve)
    elif source:
        changes["reserve_mobile"] = max(changes.get("reserve_mobile", 0), reserve)
    else:
        changes["ambiguous"] = True


def _limit(changes, key, value):
    # Simultaneous restrictions must all hold, regardless of their order.
    if value is None or value < 0:
        changes["ambiguous"] = True
    else:
        changes[key] = min(changes.get(key, value), value)


def _delta(before, after):
    change = _CHANGE.match(after)
    if not change:
        return 0
    if not re.search(r"\b(?:ustune|uzerine|ustunden|budce\w*|limit\w*)$", before):
        if re.match(r"(?:de|da) (?:qoy|elave et|elave edir)", after):
            return None
        if change["down"] in ("azalt", "azald", "asagi sal"):
            return None
        return 0
    # A conditional or negated verb must not raise a ceiling.
    if change["ending"] not in ("", "in", "un", "iram", "irem", "uram", "em", "dim", "dum"):
        return None
    return 1 if change["up"] else -1


def _contexts(s):
    """Keep each amount's local context. In 'from A to B', only B is a new limit."""
    amounts = list(_AMOUNT.finditer(s))
    before = ""
    for i, match in enumerate(amounts):
        if not before:
            start = amounts[i - 1].end() if i else 0
            before = s[start : match.start()].strip()
        following = amounts[i + 1] if i + 1 < len(amounts) else None
        end = following.start() if following else len(s)
        after = s[match.end() : end].strip()
        unit = match["coin_unit"] or match["unit"] or ""
        if following and (after == "den" or (not after and unit.endswith(("dan", "den")))):
            target = following["coin_unit"] or following["unit"] or ""
            if target.endswith(("manata", "qepiye")) or s.startswith(" e ", following.end()):
                continue
        yield match, unit, before, after, following is None
        before = ""


def resolve_amounts(s: str, a: dict, state: dict) -> dict:
    """Return this turn's explicit changes. An unresolved change requires clarification."""
    if _MISSING_DELTA.search(s):
        return {"ambiguous": True}
    # Resolve offsets before "X manatdan Y qəpik" can be read as X + Y.
    for relative in reversed(list(_BELOW.finditer(s))):
        unit = 1 if relative["unit"] == "qepik" else 100
        difference = _number(relative["base"]) * 100 - _number(relative["offset"]) * unit
        if not 0 <= difference <= 999_999 or difference != int(difference):
            return {"ambiguous": True}
        s = s[: relative.start()] + f"maksimum {int(difference)} qepik" + s[relative.end() :]
    changes = {}
    for fraction in _HALF.finditer(s):
        source = fraction["source"]
        balance = a["wallet_q" if re.fullmatch(_WALLET, source) else "mobile_q"]
        # Round what can be spent down, including on odd-qəpik balances.
        _save(changes, a, source, (balance + 1) // 2)

    for match, unit, before, after, last in _contexts(s):
        bound = _BOUND.search(before)
        if not unit and not bound:
            continue
        if unit.endswith(("liq", "lik", "luq", "luk")) and not after.startswith("budce"):
            continue
        prefix = before[: bound.start()].strip() if bound else before
        source = _source(prefix)
        if (bound and bound[0] in ("umumi", "toplam")) or re.match(r"(?:umumi|toplam)\b", after):
            source = ""
        q = _qepik(match)
        keep = _KEEP.match(after)
        if unit and (keep or (source and re.match(r"lazim olacaq\b", after))):
            if q is None:
                return {"ambiguous": True}
            if re.search(r"\b(?:iki|her iki) (?:hesab|balans)\w* (?:birlikde |ceminde )?(?:cemi|umumilikde|toplam)?\s*$", before):
                changes["combined_reserve"] = max(changes.get("combined_reserve", 0), q)
            else:
                _save(changes, a, (keep and keep["source"]) or source or _reserve_source(prefix), q)
            continue

        if after.startswith("yuxari yuvarlaq"):
            continue
        ceiling = _CEILING.match(after)
        if ceiling and ceiling["strict"] and q is not None:
            # "3 manatdan az" excludes exactly 300 qəpik.
            q -= 1
            if q < 0:
                return {"ambiguous": True}
        tail = after[ceiling.end() :].strip() if ceiling else after
        # The debit verb can follow the wallet instead of the amount.
        # Keep an explicit total budget separate from the next clause.
        post = re.match(rf"(?:(?:da|de) )?({_WALLET})(?: |$)", tail)
        debit = after
        if post and not (bound and re.search(r"budce|xercim", bound[0])):
            rest = tail[post.end() :]
            if (not rest and last) or (
                (_WALLET_DEBIT.match(rest) or _PERMISSION.match(rest))
                and not (bound and rest.startswith("istifade "))
            ):
                source = post[1]
                debit = rest
        wallet = bool(re.fullmatch(_WALLET, source))
        key = "wallet_limit" if wallet else "budget"
        direction = _delta(before, after)
        if direction is None:
            return {"ambiguous": True}
        if direction and not unit.endswith(("manata", "qepiye")):
            base = changes.get(key, state.get(key))
            if base is None or q is None or base + direction * q < 0:
                return {"ambiguous": True}
            changes[key] = base + direction * q
            continue

        if re.match(r"(?:yukle|vur|kocur|transfer|balansa)", after) or re.match(
            r"(?:qalib|qaldi|qalacaq|qalardi|qalar|tutulub|cixib)\b", tail
        ):
            continue
        if (
            bound
            and bound[0] in ("cemi", "cemisi", "umumi")
            and (unit.endswith(("dir", "di")) or re.match(r"var\b", after))
        ):
            continue
        exclusive = _ONLY.search(before)
        explicit = (
            bound
            or ceiling
            or (exclusive and wallet and (_WALLET_DEBIT.match(debit) or not debit))
            or _PERMISSION.match(debit)
            or _PRICE_CONDITION.match(after)
            or re.match(
                r"(?:budce|limit|ayir|umumi|toplam|en (?:cox|boyuk) (?:internet|paket|hecm))", after
            )
        )
        spend = re.match(r"xercle(?:yirem|yin|ye biler\w*)?\b", after) or (
            wallet and _WALLET_DEBIT.match(debit)
        )
        if not explicit and not (spend and not _SPLIT.search(s) and (wallet or not state.get("pending"))):
            continue
        if source and not wallet and not re.search(r"budce", before):
            if q is None:
                return {"ambiguous": True}
            _save(changes, a, source, max(a["mobile_q"] - q, 0))
        else:
            _limit(changes, key, q)
    if (
        "wallet_limit" not in changes
        and not _SPLIT.search(s)
        and _WALLET_INSTRUCTION.search(s)
        and not wallet_refusal(s)
    ):
        return {"ambiguous": True}
    return {"ambiguous": True} if changes.get("ambiguous") else changes


def wallet_refusal(s: str) -> bool:
    """Keep independent wallet bans, excluding negative verbs inside a ceiling."""
    s = _HALF.sub(r"\g<source>", s)
    s = re.sub(
        rf"\b(?:manat|azn|qepi[ky])\w* (?:(?:dan|den) )?"
        rf"(?:{_EXCESS} (?:(?P<source>{_WALLET}) )?{_CAP_VERB}|az olmasin\b)",
        r"\g<source>",
        s,
    )
    spared = re.search(
        rf"\b{_WALLET} (?:(?:hec|yene|da|de) )?(?:sayma|nezere alma|deymirem|toxunmuram|"
        r"(?:pulu|meblegi|hamisini) (?:\w+ ){0,3}saxla(?:yiram|yin)?)\b",
        s,
    )
    return (
        bool(spared) or bool(re.search(rf"\b{_WALLET} (?:oldugu kimi|ne varsa) qalsin", s)) or no_wallet(s)
    )



def released_limits(s: str):
    """Recognize explicit standalone releases and preserve unrelated limits."""
    remove = r"(?:legv et|sil|gotur|aradan qaldir)"
    rules = (
        (rf"(?:umumi )?budce(?:m|mi|ni)?(?: limitini)? {remove}",
         ("budget",), "Büdcə limiti"),
        (rf"pulqabi(?:min)? (?:limitini|xerc heddini|istifade heddini) {remove}"
         rf"|pulqabimda pul saxlamaq sertini {remove}",
         ("wallet_limit", "wallet_floor"), "Pulqabı limiti"),
        (rf"(?:iki|her iki) hesabda pul saxlamaq sertini {remove}",
         ("combined_reserve",), "İki hesabda ümumi qalıq şərti"),
        (rf"(?:mobil )?balans(?:im)?da pul saxlamaq sertini {remove}"
         r"|(?:mobil )?balans(?:im)?da pul saxlama(?:ga ehtiyac yoxdur)?",
         ("reserve_mobile", "mobile_cap"), "Mobil balansda qalıq şərti"),
        (r"artiq pul saxlamaga ehtiyac yoxdur hamisini xercleye bilersen",
         ("reserve_mobile", "mobile_cap", "combined_reserve"),
         "Pul saxlamaq şərtləri"),
    )
    for pattern, fields, label in rules:
        if re.fullmatch(pattern, s):
            return fields, label
    return None
