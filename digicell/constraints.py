"""Parse the subscriber's expressed limits separately from account facts and prices."""

from __future__ import annotations

import re
from decimal import Decimal


def offers_code(s: str) -> bool:
    """A customer offering to disclose a code needs local guidance first."""
    return bool(
        re.search(r"\b(?:kod\w*|reqemler\w*|pin\w*|sifre\w*)\b", s)
        and re.search(
            r"\b(?:sene|size|burada|bura|cata|seninle|sizinle)\b.{0,30}"
            r"\b(?:gonder|deyim|yazim|paylas|bildirim|oturum|verim)",
            s,
        )
    )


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
_ABOVE = (
    r"(?:(?:dan|den) )?(?:cox|artiq|yuxari|kec|asmasin|butce|budce|limit|chox|"
    r"(?:baha|bahali) (?:olmasin|olmamali|istemirem|alma|goturme))"
)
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
            + r" .{0,72}(?:istifade (?:etme(?:yin|den)?\b|eleme(?:yin|den)?\b|olunma|edilme|etmek istemirem)|"
            r"toxunma|deyme|el vur(?:ul)?ma|islenme|icazem olmadan|raziligi[mn] olmadan|"
            r"icaze (?:vermir|verme|yoxdur)|raziliq (?:vermir|verme)|razi deyil|toxunulma|"
            r"(?:istifade (?:etmek|elemek)|xerclemek|cixmaq|goturmek|tutmaq) olmaz|"
            r"(?:cix|cixil|tut|tutul|goturul|oden|get|silin|cekil)(?:mamali|memeli|mali deyil|meli deyil)|"
            r"qarisma|qarisdirma|istemi|odenis etme(?:yin)?\b|"
            r"(?:cix|tut|get|sil|cek|gotur|xercle|istifade et|oden|ode|vur|dey|toxun|islet|ayir|odet)(?:ma|me)(?:yin|sin|sun|q istemirem|k istemirem|lisiniz)?\b|"
            r"(?:pul )?(?:cixil|tutul|silin|isledil|cekil|goturul|xercle[n]|oden)(?:me|ma)|"
            r"odeme(?:yin)?\b|odenilmesin|xercleme|qatma|gerek deyil|olmasin|lazim deyil|qadagan)|"
            r"(?:ancaq|yalniz|tek|tekce|sirf|sadece) (?:oz |esas |mobil )?(?:balans|nomre|kontur|mobil hesab)|"
            r"pul ?qabi(?:siz| olmadan)|wallet(?:siz| olmadan)|"
            r"(?:istifade (?:etme|eleme)|icaze vermirem|raziliq vermirem|qadagandir) " + _WALLET,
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
    rf"{_YES}|{_YES} (?:ele )?indi {_ACTIVATE}|(?:(?:{_YES}|{_AGREE}|oldu) )?(?:{_TERMS} )?"
    rf"(?:{_APPROVAL}(?: (?:{_COMMAND}|indi {_ACTIVATE}))?|{_COMMAND}(?: raziyam| tesdiq edirem)?)"
)


def consent(s: str, raw: str) -> bool:
    """Recognize clear assent. The caller must still have a live, unchanged quote."""
    # Do not drop symbols or unsupported letters from the original message and
    # convert an ambiguous/negative sentence to an affirmative in the process.
    if not re.fullmatch(r"[a-zA-ZƏəıİÖöÜüÇçŞşĞğ.,!\s]+", raw) or ".." in raw:
        return False
    return bool(_CONSENT.fullmatch(s))


def asks_for_quote_amount(s: str) -> bool:
    """A request to see the amount before deciding, even if it starts with yes."""
    return re.fullmatch(
        rf"(?:(?:{_YES}|oldu) )?(?:amma )?(?:evvelce |evvel |once |bir de )?"
        r"(?:meblegi|qiymeti|odenis bolgusunu) (?:de|deyin|goster|gosterin)",
        s,
    ) is not None


def _unsafe_number(raw: str) -> bool:
    # A leading fraction must not lose its separator in normalization.
    # Preserve real decimal amounts (e.g. 2,50) and "Bəli, 9 manat".
    return bool(re.search(r"(?<!\d)[.,]\d|(?:^|[\s.,!])[.,]\s*\d", raw))


_PHONE_FROM = r"(?:(?:mobil |esas )?balans(?:im|in)?dan|nomre(?:m)?den|kontur(?:um)?dan)"
_PACK_OBJECT = rf"(?:{_REFERENCE} )?(?:elave |yeni )?paketi"
_PACKAGE = rf"(?:(?:{_PACK_OBJECT}|son dediyin(?:iz)?i|sonuncunu) )?"
_ACTIVATE = rf"(?:{_PACKAGE}(?:aktiv (?:et|edin|ele|eleyin)|aktivlesdir(?:in)?|qos(?:un| getsin)?)|{_PACK_OBJECT} ac(?:in)?)"
_FINISH = rf"(?:{_ACTIVATE}|{_PACKAGE}al(?:in)?)"
# One explicit debit can be coupled only with activation of the same package.
_DEBIT = r"(?:tutmaga|cixmaga|goturmeye|odemeye|cixilmasina|tutulmasina|odenilmesine)"
_CHARGE = rf"(?:{_DEBIT} {_AGREE}|tutub|cixib|goturub|odeyib)"
_TRANSFER = r"(?:getsin|cixsin|cixilsin|tutulsun|silinsin|odenilsin)"
_WITHDRAW = r"(?:tut(?:un)?|cix(?:in)?|gotur(?:un)?|sil(?:in)?|ode(?:yin)?)"
_EXECUTE = rf"(?:{_CHARGE} {_FINISH}|(?:{_WITHDRAW}|{_TRANSFER}) (?:ve )?(?:{_ACTIVATE}|{_APPROVAL}))"
_ASSENT = rf"(?:{_YES}|{_AGREE}|oldu|yaxsi|tesdi[qk](?:leyirem| edirem))"
_QUOTE_FIELDS = ("gb", "days", "price", "mobile", "wallet")


def _has_terms(offer: dict | None) -> bool:
    return (
        isinstance(offer, dict)
        and all(type(offer.get(k)) is int and offer[k] >= 0 for k in _QUOTE_FIELDS)
        and min(offer["gb"], offer["days"], offer["price"]) > 0
        and offer["mobile"] + offer["wallet"] == offer["price"]
    )


def qualified_consent(s: str, raw: str, offer: dict) -> bool | None:
    """Only execute a whole affirmation of the quoted terms.

    None denotes an unrelated message. A mismatch is a refusal, never an
    instruction to alter the payment split or pick a different product.
    """
    if not _has_terms(offer) or _unsafe_number(raw):
        return False
    if matches_offer(s, raw, offer):
        # One accurately quoted component is still only partial consent.
        if offer["mobile"] and offer["wallet"]:
            phone = re.search(rf"\b{_PHONE_FROM}\b", s)
            purse = re.search(rf"\b{_WALLET_FROM}\b", s)
            if bool(phone) != bool(purse):
                return False
        return True
    # A failed restatement must not silently become a new order. A stated
    # ceiling or unrelated question still belongs to the dialogue handler.
    if (
        re.search(rf"\b(?:{_PHONE_FROM}|{_WALLET_FROM}|manat\w*|azn|qepik|gb)\b", s)
        and (re.match(rf"(?:{_ASSENT}|ele) ", s) or re.search(rf"\b{_EXECUTE}$", s))
        and re.search(rf"\b(?:{_FINISH}|ode|tesdi[qk](?:leyirem| edirem))$", s)
    ):
        return False
    if not re.fullmatch(r"[a-zA-ZƏəıİÖöÜüÇçŞşĞğ0-9.,!\s]+", raw) or ".." in raw:
        return None
    prefix = rf"(?:(?:{_YES}|oldu) )?"
    accept = rf"(?:{_ACTIVATE}|{_CONFIRM})"
    if re.fullmatch(rf"{prefix}(?:{_TERMS} )?ikinci paketi {accept}", s):
        snapshot = offer.get("snapshot")
        packs = snapshot.get("packs") if isinstance(snapshot, dict) else None
        return isinstance(packs, list) and len(packs) == 1
    period = re.fullmatch(
        rf"{prefix}(?:{_REFERENCE} )?(?:dediyin(?:iz)? )?(hefteliyi|ayligi|heftelik paketi|ayliq paketi) "
        rf"{accept}",
        s,
    )
    if period:
        return offer["days"] == (7 if period[1].startswith("hefte") else 28)
    if re.fullmatch(rf"{prefix}(?:yalniz|tekce|ancaq) (?:mobil |esas )?balansla olan {_APPROVAL}", s):
        return offer["wallet"] == 0
    return None


# Catalogue totals and their whole-manat shares, in normalized Azerbaijani.
_SPOKEN = ("sifir", "bir", "iki", "uc", "dord", "bes", "alti", "yeddi", "sekkiz", "doqquz") + (
    "on",
    "on bir",
    "on iki",
)
_SHARES = ("", "biri", "ikisi", "ucu", "dordu", "besi", "altisi", "yeddisi", "sekkizi", "doqquzu") + (
    "onu",
    "on biri",
    "on ikisi",
)


def _quoted_amount(q: int) -> str:
    """Only spellings of this exact number of qəpik can match."""
    whole, coins = divmod(q, 100)
    spoken = rf"(?:{whole}|{_SPOKEN[whole]})" if whole < len(_SPOKEN) else str(whole)
    coin = r"qepi(?:k|yi|ye)"
    unit = r"(?:manat(?:a|i|in|liq|ligi)?|azn(?: [aei]| in| li[kq])?)"
    if coins:
        fraction = f"{coins:02d}"
        decimal = rf"{whole}\.{fraction[0]}0?" if not coins % 10 else rf"{whole}\.{fraction}"
        return rf"(?:{decimal} {unit}|{q} {coin}|{spoken} manat(?: ve)? {coins} {coin})"
    return rf"(?:(?:{whole}\.00?|{spoken}) {unit}|{q} {coin})"


def _portion(source: str, amount: int, price: int) -> str:
    money = _quoted_amount(amount)
    if 0 < amount <= price and amount % 100 == 0 and amount // 100 < len(_SHARES):
        n = amount // 100
        # Without units, distinguish a named share from the whole amount
        # ("dördü də", "on ikisini də"). Never accept a bare total.
        suffix = "nu" if _SHARES[n].endswith("u") else "ni"
        share = rf"{_SHARES[n]}(?:{suffix})?"
        if amount < price:
            money = rf"(?:{money}|{n}|{_SPOKEN[n]}|{share})(?: d[ae])?"
        else:
            money = rf"(?:{money}|{share} d[ae])"
    all_of_it = r"(?: hamisini)?" if amount == price else ""
    return rf"(?:{money}{all_of_it} {source}|{source} {money}{all_of_it})"


def matches_offer(s: str, raw: str, prior: dict | None) -> bool:
    """Match a whole affirmation that restates details of the pending quote.

    A repeated order alone requests a quote. Every named quantity, payment
    source and package qualifier must agree with the quote before execution.
    """
    if not _has_terms(prior) or _unsafe_number(raw):
        return False
    gb, days, price, mobile, wallet = (prior[k] for k in _QUOTE_FIELDS)

    # Allow grammatical hyphens after units, never signs or unknown symbols
    # that normalize() might otherwise erase (questions, quotes, emoji, etc.).
    surface = re.sub(r"(?<![a-z])(azn|[gq]b|₼)-(?=[a-zəıöüçşğ])", r"\1 ", raw, flags=re.IGNORECASE)
    # Quote rendering always lists mobile first. Require a literal plus,
    # an explicit reference to that split and independent confirmation.
    if "+" in raw:
        if not mobile or not wallet or mobile % 100 or wallet % 100:
            return False
        first, second = mobile // 100, wallet // 100
        pair = rf"(?<!\d){first}\s*\+\s*{second}(?!\d)"
        if not re.search(pair, raw):
            return False
        surface = re.sub(pair, " ", surface, count=1)
        if not re.fullmatch(r"[a-zA-ZƏəıİÖöÜüÇçŞşĞğ.,!\s]+", surface) or ".." in raw:
            return False
        return bool(
            re.fullmatch(
                rf"(?:(?:{_YES}|{_AGREE}) )?{first} {second} bolgusu(?:yle| ile) {_APPROVAL}", s
            )
        )
    if not re.fullmatch(r"[a-zA-ZƏəıİÖöÜüÇçŞşĞğ0-9₼.,!\s]+", surface) or ".." in raw:
        return False
    lead = re.match(
        rf"(?:(?P<yes>{_ASSENT}) )?(?:{_AGREE} )?(?:{_TERMS} )?(?:bu alis ucun |bu defe )?", s
    )
    body = s[lead.end() :]
    total = _quoted_amount(price)
    phone = _portion(_PHONE_FROM, mobile, price)
    purse = _portion(_WALLET_FROM, wallet, price)
    single = mobile == price or wallet == price
    if single:
        source = _PHONE_FROM if mobile else _WALLET_FROM
        full = phone if mobile else purse
        # An explicit debit and activation of this exact quote form a single
        # instruction. A source alone cannot authorize a split.
        if re.fullmatch(
            rf"(?:ele )?(?:indi )?(?:{_REFERENCE} )?(?:{full}|hamisini {source}) {_EXECUTE}", body
        ):
            return True
        location = r"(?:mobil )?balans(?:im)?daki" if mobile else r"pul ?qabi[mn]?daki"
        snapshot = prior.get("snapshot")
        if (
            isinstance(snapshot, dict)
            and snapshot.get("mobile_q" if mobile else "wallet_q") == price
            and re.fullmatch(rf"{location} {total} hamisi(?:ni)? {_EXECUTE}", body)
        ):
            return True
        if (lead["yes"] or body.startswith("ele ")) and re.fullmatch(
            rf"(?:ele )?{source} ode(?: {_ACTIVATE})?", body
        ):
            return True
    terms = rf"(?:{_REFERENCE} )?(?:bolgu|sertler) mene (?:uygundu[r]?|serf edir)"
    if not single and re.fullmatch(
        rf"{terms} (?:her ikisinden|ikisinden de) (?:dediyin|gosterdiyin)(?:iz)? (?:qeder|meblegi) {_EXECUTE}",
        body,
    ):
        return True
    if not lead["yes"] and not re.search(
        rf"\b(?:{_AGREE}|tesdi[qk](?:leyirem| edirem)|qebul edirem)\b", body
    ):
        return False

    approve = rf"(?:{_APPROVAL}(?: {_COMMAND})?|{_COMMAND})"
    manner = rf"(?:{_TERMS}|(?:{_REFERENCE}|dediyin(?:iz)?) (?:qaydada|sertle|sert ile))"
    if re.fullmatch(rf"(?:ele )?(?:bele|bu cur|{manner}) olsun {_APPROVAL}", body):
        return True
    if re.fullmatch(rf"(?:olar )?{manner} (?:{_FINISH} {_APPROVAL}|{_APPROVAL} {_FINISH})", body):
        return True
    if re.fullmatch(rf"{terms} (?:{approve}|pulu {_EXECUTE})", body):
        return True
    if re.fullmatch(rf"(?:ele )?(?:bu cur|bele|bu qaydada) {_FINISH}", body):
        return True
    if re.fullmatch(rf"bu yeni (?:sifarisi|teklifi) {_APPROVAL}(?: {_FINISH})?", body):
        return True
    # Only the quote's own size, term, price and applicable references.
    term = rf"{days} gunluk"
    targets = []
    if days in (7, 28):
        period = "heftelik" if days == 7 else "ayliq"
        term = rf"(?:{term}|{period})"
        targets.append("hefteliyi" if days == 7 else "ayligi")
        possessive = "hefteliyin" if days == 7 else "ayligin"
        if single and re.fullmatch(rf"(?:{_REFERENCE} )?{possessive} pulunu {source} {_EXECUTE}", body):
            return True
    targets.append(
        rf"(?:{term} )?{gb} gb(?: li[qk]| n?i)?(?: (?:elave )?(?:internet )?paketi(?:ni)?| teklifini)?"
    )
    targets.append(rf"{term} (?:paketi(?:ni)?|olani)")
    nickname = {2: "ikiliyi", 3: "ucluyu", 6: "altiligi"}.get(gb)
    if nickname:
        targets.append(nickname)
    snapshot = prior.get("snapshot") or {}
    packs = snapshot.get("packs") if isinstance(snapshot, dict) else None
    if isinstance(packs, list) and len(packs) == 1:
        targets.append("ikinci paketi")
        if (
            nickname
            and prior.get("id")
            and isinstance(packs[0], dict)
            and packs[0].get("pack_id") == prior["id"]
        ):
            targets.append(rf"ikinci (?:{nickname}|{gb} gb(?: (?:paketi|paketini|i))?)")
    reference = rf"(?:(?:{_REFERENCE}|(?:son )?dediyin(?:iz)?) )?"
    target = reference + "(?:" + "|".join(targets) + ")"
    if re.fullmatch(rf"{_CONFIRM} {target} (?:indi )?{_ACTIVATE}", s):
        return True
    one = r"(?:(?:bir dene|birce|bir) )?"
    product = rf"{one}(?:{target}|(?:elave |yeni )?paket(?:i)?)"
    named = rf"(?:{target}|{product}(?: ucun)? {total}|{reference}{total}(?: {product})?)"
    if re.fullmatch(
        rf"{named} (?:{approve}|(?:aliram|gotururem) {_ACTIVATE}|{manner} {_FINISH} {_APPROVAL})", body
    ):
        return True
    if re.fullmatch(rf"(?:{product}(?: ucun)? )?{reference}{total} {_EXECUTE}", body):
        return True

    # A source may authorize only its own share. "All" and "only" must
    # describe a single-source quote, even if the account can afford more.
    only = r"(?:tekce|yalniz|ancaq|sirf)"
    if single:
        source = r"(?:mobil )?balans(?:im)?la" if mobile else r"pul ?qabi(?:m)?la"
        if re.fullmatch(rf"{only} {source}(?: olan)? {approve}", body):
            return True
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
    return bool(re.fullmatch(rf"{split} (?:{_CHARGE} {_COMMAND}|{_EXECUTE}|{_FINISH}|{approve}|tut|cix|gotur)", body))


def wallet_permission(s: str, raw: str) -> bool:
    """A question or negative suffix cannot undo a previous wallet restriction."""
    return not ("?" in raw or "？" in raw or no_wallet(s)) and bool(
        re.search(
            _WALLET + r" (?:da |de )?(?:istifade (?:et|edin|ele|olunsun)|ode|odeyin|olsun|gotur|goturun|"
            r"goture bilers(?:en|iniz)|tut|tutun|icaze verirem|cix|cixin|elave et|raziyam)\b",
            s,
        )
    )
