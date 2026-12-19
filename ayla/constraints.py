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
        wallet_scope = bool(
            re.search(
                _WALLET + r" (?:ise |ancaq |yalniz |tekce )?$",
                before[: bound.start()] if bound else before,
            )
        )
        q = _money(match)
        limit_word = bool(
            re.match(r" (?:(?:dan|den) )?(?:cox|artiq|yuxari|kec|asmasin|butce|budce|limit|chox)", after)
        )
        if wallet_scope and (bound or limit_word or re.match(r" (?:tut|gotur|cix|ode)", after)):
            wallet = q
        elif bound or limit_word or re.match(r" (?:xercl|xercle|ayirm|ayira|ayird|budce)", after):
            explicit = q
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
_APPROVAL = (
    rf"(?:(?:{_OBJECT} )?(?:tesdi[qk](?:leyirem| edirem)|qebul edirem)|"
    rf"(?:(?:{_REFERENCE} )?(?:teklife|teklifinize|teklifle|teklifinizle|sertlere|bolguye) )?{_AGREE})"
)
_COMMAND = (
    rf"(?:{_OBJECT} )?(?:aktiv et|aktiv edin|aktivlesdir(?:in)?|qos(?:un)?|al|alin|ode|odeyin|"
    r"davam et|icra et|tesdi[qk] et)"
)
_CONSENT = re.compile(
    rf"{_YES}|(?:(?:{_YES}|{_AGREE}|oldu) )?(?:{_TERMS} )?"
    rf"(?:{_APPROVAL}(?: {_COMMAND})?|{_COMMAND}(?: raziyam| tesdiq edirem)?)"
)


def consent(s: str, raw: str) -> bool:
    """Recognize clear assent. The caller must still have a live, unchanged quote."""
    # Do not drop symbols or unsupported letters from the original message and
    # convert an ambiguous/negative sentence to an affirmative in the process.
    if not re.fullmatch(r"[a-zA-ZƏəıİÖöÜüÇçŞşĞğ.,!\s]+", raw) or ".." in raw:
        return False
    return bool(_CONSENT.fullmatch(s))


def wallet_permission(s: str, raw: str) -> bool:
    """A question or negative suffix cannot undo a previous wallet restriction."""
    return not ("?" in raw or "？" in raw or no_wallet(s)) and bool(
        re.search(
            _WALLET + r" (?:da |de )?(?:istifade (?:et|edin|ele|olunsun)|ode|odeyin|olsun|gotur|goturun|"
            r"goture bilers(?:en|iniz)|tut|tutun|icaze verirem|cix|cixin|elave et|raziyam)\b",
            s,
        )
    )
