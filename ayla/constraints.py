"""Parse the subscriber's expressed limits separately from account facts and prices."""

from __future__ import annotations

import re
from decimal import Decimal

# Numeric limits are always stored as integer qəpik. Unit-bound parsing avoids
# interpreting e.g. 'maksimum 6 GB' or 'ən çox 7 gün' as an amount in AZN.
_MONEY = re.compile(
    r"(?<![\d.])(\d{1,6}(?:\.\d{1,2})?) (manat|azn|qepi[ky])\w*"
    r"(?: (?:ve )?(\d{1,2}) qepi[ky]\w*)?"
)
_BOUND = re.compile(
    r"\b(?:budce\w*|en coxu?|maksimum|maks|max|cemi|cemisi|limit\w*|yuxari heddim|xercim|xerc limiti)"
    r"(?: (?:indi|artiq|en cox|olsun|yeni|menim|maksimum|cemisi|bu defe|ise|texminen))* $"
)
_WALLET = r"(?:pul ?qabi|wallet)\w*"
_UP_TO = r"(?:(?:a|e|ya|ye) )?(?:qeder|kimi)\b"
_ABOVE = r"(?:(?:dan|den) )?(?:cox|artiq|yuxari|kec|asmasin|butce|budce|limit|chox)"
_WALLET_FROM = r"(?:pul ?qabi[mn]?dan|wallet ?den)"
_ACCOUNT = re.compile(
    r"(?:balans|hesab|nomre|pul ?qabi|wallet)\w* (?:da |de |cemisi |ise |qalan |olan )?$"
)


def _money(match):
    amount, unit, coins = match.groups()
    return int(Decimal(amount) * (1 if unit.startswith("qepi") else 100)) + int(coins or 0)


def payment_amount(s: str) -> int | None:
    """An amount mentioned as a top-up is independent of package budgets."""
    m = _MONEY.search(s)
    return _money(m) if m else None


def limits(s: str) -> tuple[int | None, int | None]:
    """Return (total ceiling, wallet ceiling). None means no new constraint."""
    # Convert only single-word quantities with a currency unit. Avoid interpreting
    # the last word of multiword amounts as a smaller standalone wallet allowance.
    numbers = {
        "bir": "1",
        "iki": "2",
        "uc": "3",
        "dord": "4",
        "bes": "5",
        "alti": "6",
        "yeddi": "7",
        "sekkiz": "8",
        "doqquz": "9",
    }
    s = re.sub(
        r"\b(bir|iki|uc|dord|bes|alti|yeddi|sekkiz|doqquz) (?=(?:manat|azn))",
        lambda m: (
            m[0]
            if re.search(
                r"\b(on|iyirmi|otuz|qirx|elli|altmis|yetmis|seksen|doxsan|yuz|min) $", s[: m.start()]
            )
            else numbers[m[1]] + " "
        ),
        s,
    )
    explicit = general = wallet = None
    for match in _MONEY.finditer(s):
        before, after = s[: match.start()], s[match.end() :]
        bound = _BOUND.search(before)
        # The source may precede the amount or follow its bound. A wallet
        # mentioned later in a different clause must not absorb a total cap.
        prefix = before[: bound.start()] if bound else before
        wallet_scope = re.search(_WALLET + r" (?:den |ise |ancaq |yalniz |tekce |da |de )?$", prefix)
        wallet_after = not (bound and re.search(r"budce|xercim", bound[0])) and re.match(
            rf" (?:{_UP_TO} )?(?:da |de )?{_WALLET_FROM}\b(?= (?:tut|gotur|cix|ode|xerc|istifade)|$)",
            after,
        )
        q = _money(match)
        limit_word = re.match(rf" (?:{_UP_TO}|{_ABOVE})", after)
        spend = re.match(r" (?:tut|gotur|cix|ode|xercle|istifade|ayir)", after)
        if wallet_after or (wallet_scope and (bound or limit_word or spend)):
            wallet = q
        elif bound or limit_word or re.match(r" (?:xercl|xercle|ayirm|ayira|ayird|budce)", after):
            explicit = q
        elif re.match(r"\d+(?:\.\d+)? (?:manatliq|azn li[kq])\b", s[match.start() :]):
            # A package's advertised price does not replace an earlier ceiling.
            continue
        elif _ACCOUNT.search(before) or re.search(
            r"qiymet|tutul|qalar|odesem|yukle|bolgu|qalsin|deyilmi|manat(?:di|dir)|azn (?:di|dir)|manata .{0,28}(?:olur|olar|ala biler)",
            s,
        ):
            continue
        elif not re.search(r"(?:balans|pul ?qabi|wallet)\w* .{0,14}$", before):
            general = q
    bare = re.search(
        r"\b(?:budce\w*|limit\w*|maksimum|maks|max|en coxu?) (?:indi |artiq )?(\d{1,6}(?:\.\d{1,2})?)(?: olsun| oldu| dir| dur)?$",
        s,
    )
    if bare:
        if re.search(_WALLET + r" $", s[: bare.start()]):
            wallet = int(Decimal(bare[1]) * 100)
        else:
            explicit = int(Decimal(bare[1]) * 100)
    return (explicit if explicit is not None else general), wallet


def no_wallet(s: str) -> bool:
    # “3 manatdan çox çıxma” caps the split. “Heç çıxma” rules it out.
    if limits(s)[1] is not None:
        s = re.sub(
            r"\b(?:cox|artiq|chox|yuxari) (?:cix|tut|gotur|cek|xercle|get)(?:ma|me)(?:sin|yin)?\b", "", s
        )
    return bool(
        re.search(
            _WALLET
            + r" .{0,72}(?:istifade (?:etme(?:yin)?\b|eleme(?:yin)?\b|olunma|etmek istemirem)|toxunma|deyme|el vurma|"
            r"qarisma|qarisdirma|istemi|odenis etme(?:yin)?\b|"
            r"(?:cix|tut|get|sil|cek|gotur|xercle|istifade et|oden|ode|vur|dey|toxun|islet|ayir|odet)(?:ma|me)(?:yin|sin|sun|q istemirem|k istemirem|lisiniz)?\b|"
            r"(?:pul )?(?:cixil|tutul|silin|isledil|cekil|goturul|xercle[n]|oden)(?:me|ma)|"
            r"odeme(?:yin)?\b|odenilmesin|xercleme|qatma|gerek deyil|olmasin|lazim deyil|qadagan)|"
            r"(?:ancaq|yalniz|tek|tekce|sirf|sadece) (?:oz |esas |mobil )?(?:balans|nomre|kontur|mobil hesab)|"
            r"pul ?qabi(?:siz| olmadan)|wallet(?:siz| olmadan)|istifade (?:etme|eleme) " + _WALLET,
            s,
        )
    )


# A reply can name the offer, assent to its terms and request execution.
# Keep acceptance separate from imperatives so two actions cannot be joined.
_YES = r"(?:beli|he|he he)"
_AGREE = r"(?:raziyam|raziliq verirem)"
_REFERENCE = r"(?:bu|hemin|son|sonuncu|gosterilen|teklif edilen)"
_TERMS = (
    rf"(?:(?:{_REFERENCE}|eyni|dediyin(?:iz)?|gosterdiyin(?:iz)?) "
    r"(?:sertler(?:le| ile)|bolgu(?:yle| ile)|qayda(?:yla| ile)|mebleg(?:le| ile))|"
    r"(?:senin |sizin )?dediyin(?:iz)? kimi)"
)
_OBJECT = rf"(?:(?:{_REFERENCE} )?(?:alisi|odenisi|teklifi|teklifinizi|paketi|bolgunu|sifarisi))"
_CONFIRM = r"tesdi[qk](?:leyirem| edirem)"
_APPROVAL = (
    rf"(?:(?:{_OBJECT} )?(?:{_CONFIRM}|qebul edirem)|"
    rf"(?:(?:{_REFERENCE} )?(?:alisa|teklife|teklifinize|teklifle|teklifinizle|sertlere|bolguye) )?{_AGREE})"
)
_ACTIVATE = r"(?:aktiv et|aktiv edin|aktivlesdir(?:in)?|qos(?:un)?)"
_COMMAND = rf"(?:{_OBJECT} )?(?:{_ACTIVATE}|al|alin|ode|odeyin|davam et|icra et|tesdi[qk] et)"
_CONSENT = re.compile(
    rf"{_YES}|(?:(?:{_YES}|{_AGREE}|oldu) )?(?:{_TERMS} )?"
    rf"(?:{_APPROVAL}(?: (?:{_COMMAND}|indi {_ACTIVATE}))?|{_COMMAND}(?: raziyam| tesdiq edirem)?)"
)


def consent(s: str, raw: str) -> bool:
    """Recognize clear assent. The caller must still have a live, unchanged quote."""
    # Do not drop symbols or unsupported letters from the original message and
    # convert an ambiguous/negative sentence to an affirmative in the process.
    if not re.fullmatch(r"[a-zA-ZƏəıİÖöÜüÇçŞşĞğ.,!\s]+", raw) or ".." in raw:
        return False
    return bool(_CONSENT.fullmatch(s))


def _unsafe_number(raw: str) -> bool:
    # A leading fraction must not lose its separator in normalization.
    # Preserve real decimal amounts (e.g. 2,50) and "Bəli, 9 manat".
    return bool(re.search(r"(?<!\d)[.,]\d|(?:^|[\s.,!])[.,]\s*\d", raw))


def qualified_consent(s: str, raw: str, offer: dict) -> bool | None:
    """Match a whole affirmation that restates one verifiable offer property.

    None denotes an unrelated message. A mismatch is a refusal, never an
    instruction to alter the payment split or pick a different product.
    """
    if _unsafe_number(raw):
        return False
    if not re.fullmatch(r"[a-zA-ZƏəıİÖöÜüÇçŞşĞğ0-9.,!\s]+", raw) or ".." in raw:
        return True if matches_offer(s, raw, offer) else None
    prefix = rf"(?:(?:{_YES}|oldu) )?"
    accept = rf"(?:{_ACTIVATE}|{_CONFIRM})"
    if re.fullmatch(rf"{prefix}(?:{_TERMS} )?ikinci paketi {accept}", s):
        return len(offer.get("snapshot", {}).get("packs", [])) == 1
    period = re.fullmatch(
        rf"{prefix}(?:{_REFERENCE} )?(?:dediyin(?:iz)? )?(hefteliyi|ayligi|heftelik paketi|ayliq paketi) "
        rf"{accept}",
        s,
    )
    if period:
        return offer["days"] == (7 if period[1].startswith("hefte") else 28)
    if re.fullmatch(rf"{prefix}(?:yalniz|tekce|ancaq) (?:mobil |esas )?balansla olan {_APPROVAL}", s):
        return offer["wallet"] == 0
    # Full-price, single-source restatements only. A partial amount or a new
    # funding source requires a new quote, including when no split was needed.
    payment = re.fullmatch(
        rf"{prefix}(?:bu alis ucun )?(\d{{1,4}}(?:\.\d{{1,2}})?) (?:manat(?:i|in)?|azn) "
        rf"(?:hamisini )?(pul ?qabi(?:m)?dan|(?:mobil )?balans(?:im)?dan) "
        rf"(?:tutub|tutmaga raziyam) (?:aktiv et|aktiv edin|aktivlesdir(?:in)?|qos(?:un)?)",
        s,
    )
    if payment:
        field = "wallet" if payment[2].startswith("pul") else "mobile"
        return offer[field] == offer["price"] == int(Decimal(payment[1]) * 100)
    return True if matches_offer(s, raw, offer) else None


def _quoted_amount(q: int) -> str:
    """Only spellings of this exact number of qəpik can match."""
    whole, coins = divmod(q, 100)
    if coins:
        fraction = f"{coins:02d}"
        decimal = rf"{whole}\.{fraction[0]}0?" if not coins % 10 else rf"{whole}\.{fraction}"
    else:
        decimal = rf"{whole}(?:\.00?)?"
    return rf"(?:{decimal} (?:manat(?:a|i|in|liq)?|azn(?: [aei]| in| li[kq])?)|{q} qepi(?:k|yi|ye))"


def _portion(source: str, amount: int, price: int) -> str:
    money = _quoted_amount(amount)
    all_of_it = r"(?: hamisini)?" if amount == price else ""
    return rf"(?:{money}{all_of_it} {source}|{source} {money}{all_of_it})"


def matches_offer(s: str, raw: str, prior: dict | None) -> bool:
    """Match a whole affirmation that restates details of the pending quote.

    A repeated order alone requests a quote. Every named quantity, payment
    source and package qualifier must agree with the quote before execution.
    """
    if not isinstance(prior, dict) or _unsafe_number(raw):
        return False
    keys = ("gb", "days", "price", "mobile", "wallet")
    if any(type(prior.get(k)) is not int or prior[k] < 0 for k in keys):
        return False
    gb, days, price, mobile, wallet = (prior[k] for k in keys)
    if not (gb and days and price and mobile + wallet == price):
        return False

    # Allow grammatical hyphens after units, never signs or unknown symbols
    # that normalize() might otherwise erase (questions, quotes, emoji, etc.).
    surface = re.sub(r"(?<![a-z])(azn|[gq]b|₼)-(?=[a-zəıöüçşğ])", r"\1 ", raw, flags=re.IGNORECASE)
    if not re.fullmatch(r"[a-zA-ZƏəıİÖöÜüÇçŞşĞğ0-9₼.,!\s]+", surface) or ".." in raw:
        return False
    lead = re.match(rf"(?:(?P<yes>{_YES}|{_AGREE}) |oldu )?(?:{_TERMS} )?(?:bu alis ucun )?", s)
    body = s[lead.end() :]
    if not lead["yes"] and not re.search(
        rf"\b(?:{_AGREE}|tesdi[qk](?:leyirem| edirem)|qebul edirem)\b", body
    ):
        return False

    # Only the quote's own size, term, price and applicable references.
    term = rf"{days} gunluk" if days != 7 else rf"(?:{days} gunluk|heftelik)"
    targets = [
        rf"(?:{term} )?{gb} gb(?: li[qk]| n?i)?(?: (?:elave )?(?:internet )?paketi(?:ni)?)?",
        rf"{term} paketi(?:ni)?",
    ]
    if days == 7:
        targets.append("hefteliyi")
    snapshot = prior.get("snapshot") or {}
    packs = snapshot.get("packs") if isinstance(snapshot, dict) else None
    if isinstance(packs, list) and len(packs) == 1:
        targets.append("ikinci paketi")
    reference = rf"(?:(?:{_REFERENCE}|(?:son )?dediyin(?:iz)?) )?"
    target = reference + "(?:" + "|".join(targets) + ")"
    total = _quoted_amount(price)
    named = rf"(?:{target}(?: {total})?|{total}(?: {target})?)"
    approve = rf"(?:{_APPROVAL}(?: {_COMMAND})?|{_COMMAND})"
    if re.fullmatch(rf"{named} {approve}|{_CONFIRM} {target} (?:indi )?{_ACTIVATE}", body):
        return True

    # A source may authorize only its own share. "All" and "only" must
    # describe a single-source quote, even if the account can afford more.
    only = r"(?:tekce|yalniz|ancaq|sirf)"
    phone = _portion(r"(?:mobil )?balans(?:im|in)?dan", mobile, price)
    purse = _portion(_WALLET_FROM, wallet, price)
    if mobile and wallet:
        full = rf"(?:{phone}(?: ve)? {purse}|{purse}(?: ve)? {phone})"
        split = rf"(?:{full}|{phone}|{purse})"
    else:
        full = split = rf"(?:{only} )?" + (phone if mobile else purse)
    # Confirming a debit names every source and its exact share. A partial
    # restatement cannot silently authorize taking the rest from the wallet.
    if re.fullmatch(rf"(?:{target} ucun )?{full} (?:tutulmasini|cixilmasini) {_CONFIRM}", body):
        return True
    body = re.sub(rf"^{target} ", "", body, count=1)
    if mobile == price or wallet == price:
        source = r"(?:mobil )?balans(?:im)?la" if mobile else r"pul ?qabi(?:m)?la"
        if re.fullmatch(rf"{only} {source}(?: olan)? {approve}", body):
            return True
    charge = rf"(?:(?:tutmaga|cixmaga|goturmeye|odemeye) {_AGREE}|tutub|cixib|goturub|odeyib)"
    return bool(re.fullmatch(rf"{split} (?:{charge} {_COMMAND}|{approve}|tut|cix|gotur)", body))


def wallet_permission(s: str, raw: str) -> bool:
    """A question or negative suffix cannot undo a previous wallet restriction."""
    return not ("?" in raw or "？" in raw or no_wallet(s)) and bool(
        re.search(
            _WALLET + r" (?:da |de )?(?:istifade (?:et|edin|ele|olunsun)|ode|odeyin|olsun|gotur|goturun|"
            r"goture bilers(?:en|iniz)|tut|tutun|icaze verirem|cix|cixin|elave et|raziyam)\b",
            s,
        )
    )
