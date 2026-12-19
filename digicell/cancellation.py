"""Separate order restrictions and withdrawals from cancelling a running service."""

from __future__ import annotations

import re

from .knowledge import normalize

# An order can appear verbatim inside its own retraction ("3 GB al dediyimi unut").
# Stop before extracting a new order, even if the first phrase was affirmative.
_RETRACT = re.compile(
    r"\b(?:unut(?:un)? (?:dediyimi|sifarisi|teklifi)|"
    r"(?:dediyim\w*|yazdigim\w*|sozumu|isteyimi|xahisimi|sifaris\w*|teklif\w*|emri\w*|mesaj\w*) "
    r"(?:de |da )?(?:unut(?:un)?|yox say\w*|nezere alma\w*|geri (?:gotur|cek|al)\w*|"
    r"fikir verme\w*|icra etme\w*|sil\w*)|"
    r"(?:almamaq|qosmamaq|aktivlesdirmemek|aktiv etmemek|sifaris (?:vermemek|etmemek))|"
    r"(?:almaq|qosmaq|aktivlesdirmek|aktiv etmek|sifaris (?:vermek|etmek)) (?:hec )?(?:istemir\w*|istemedi\w*|yox|deyil)|"
    r"(?:alis|sifaris|teklif|razilig|tesdiq|icaze)\w* (?:geri (?:gotur|cek|al)\w*|"
    r"legv (?:et|ele|ed)\w*|dayandir\w*|olmasin)|"
    r"(?:alisdan|sifarisden|teklifden) (?:imtina|vaz kec\w*))\b"
)
# Reported speech mentions a command but is not itself a fresh instruction.
# Limit the cue to the words immediately after a purchase verb so that
# "səhv dedim, 2 GB al" can still propose a corrected order.
_REPORTED = re.compile(
    r" (?:de(?:di|mis|me|mir|yen|yir|yib)\w*|yaz(?:di|mis|dig|anda|iram)\w*|"
    r"emri\w*|sozunu|ifadesi\w*|deyil)\b"
)
_ABORT = re.compile(
    r"\b(?:pesman\w*|zarafat\w*|seh[vf](?:en)?|yanlisliqla|lazim deyil|"
    r"icra etme\w*|nezere alma\w*|fikir verme\w*|geri (?:cek|gotur)\w*|"
    r"vaz kec\w*|fikrimden dasin\w*|(?:fikrimi|qerarimi) deyis(?:dim|irem)|"
    r"indi yox|hele yox|dayan+(?:in)?|gozle+(?:yin)?|telesme(?:yin)?|"
    r"stop|bir (?:deqiqe|saniye)|(?:bir az|helelik) saxla(?:yin)?|baslama(?:yin)?|"
    r"fikirlesim|dusunum|(?:yo{2,}x+|yox{2,})(?: e)?$|"
    r"(?:alis|sifaris|emeliyyat|emeliyyati|bunu|hec ne|icra) (?:eleme(?:yin)?|etme(?:yin)?|olmasin))\b"
)
# A stale turn may place a hold on the old quote even if it would only
# request a replacement quote when processed as a live turn.
_SIMPLE = re.compile(
    r"\b(?:xeyr|xeyir|yo+x+|no|imtina|legv|dayandir(?!ac\w*am)\w*|istemirem|"
    r"etme(?:yin)?|eleme(?:yin)?|hec ne|hecne|hele alma|olmasin|"
    r"stop|saxla(?:yin)?|bekle|gozleyek|helelik|sonra bax\w*|bir (?:az|deqiqe|saniye)|"
    r"razi deyil\w*|tesdiq (?:etmir|elemir|vermir)\w*|alma(?:yin)?|qosma(?:yin)?|"
    r"aktiv(?:lesdirme| etme| eleme)\w*|evezine|yerine|deyis(?:dir)?(?:in|dim|irem)?|"
    r"basqa paket|diger paket|evvelkini sil|fikrimi deyis\w*|deyis(?:ek|dir(?:ek|im))|"
    r"dayan+|gozle+|fikirlesim|dusunum|tecil etme|"
    r"razili[qg] (?:vermir|yox)\w*|tesdiqlemi\w*)\b"
)
_DATA = re.compile(r"\b(?:paket\w*|internet\w*|gb|mb)\b")
_OTHER = re.compile(
    r"\b(?:tehsil|kinon|yandex|loyalliq|oyun\w*|asan imza|esim|optik|ev internet\w*|"
    r"rominq|saatliq|heftesonu|digimax|premium)\b"
)
_END = re.compile(
    r"\b(?:imtina|legv|deaktiv(?:asiya)?|sondur(?:mek|um|un)?|dayandir(?:maq|im|in)?|"
    r"cixmaq|cixim|son ver(?:mek|im|in)?|xitam\w*|(?:paket|abune)\w* bitirmek|"
    r"(?:paket|abune|internet)\w* (?:bagla(?:maq|yin|yim|nmasini)?|sil(?:mek|in|im|inmesini)?)|"
    r"(?:daha |bir de )?pul (?:vermek|odemek) istemirem|"
    r"(?:yenilen|tezelen)mesin|(?:uzan|uzadil|tekrarlan)masin|"
    r"(?:yenilenme|tezeleme|uzanma)\w* (?:bagla\w*|istemirem))\b"
)
_NEW = re.compile(
    r"\b(?:al|alin|almaq|qos|qosun|qosmaq|aktiv (?:et|edin|ele)|aktivlesdir(?:in)?|"
    r"sifaris (?:et|ver|ele|edin|verin)|ode(?:yin)?)\b"
)

# Activation has no scheduling, recipient or renewal-mode parameter. Decline an
# unsupported order before any offer is stored, even when the planner saw only
# the product name. A follow-up may modify an offer without repeating the verb.
_ORDER_REQUEST = re.compile(
    r"\b(?:al|alin|alaq|alim|qos|qosun|aktiv (?:et|edin|ele|eleyin)|aktivlesdir(?:in)?|"
    r"sifaris (?:et|ver|ele|edin|verin|edirem|verirem)|teklif (?:ver|hazirla)|ode(?:yin)?|"
    r"gotururem|secirem|bu olsun|(?:almaq|qosmaq|aktivlesdirmek|goturmek) isteyirem|"
    r"(?:gb|paket\w*|internet\w*) isteyirem)\b"
)
_INQUIRY = re.compile(
    r"\b(?:nece\w*|ne qeder\w*|hansi\w*|niye|nedir|qiymet\w*|mumkundur\w*|"
    r"bilmek|oyrenmek|olarmi|olar mi|ne et\w*|ne yaz\w*|yenilenecek\w*|tezelenecek\w*|"
    r"tarif\w* yenilemek)\b"
)
_RECIPIENT = re.compile(
    r"\b(?:nomresi(?:ne|nde)|telefonu(?:na|nda)|xetti(?:ne|nde)|hesabi(?:na|nda)|"
    r"(?:basqa|diger|ikinci|o biri|ozge) (?:bir )?(?:nomre|telefon|xett|hesab)\w*|"
    r"(?:dostum|qardasim|bacim|anam|atam|qizim|oglum|usagim|yoldasim|qonsum)"
    r"(?:a|e| ucun)|ona(?! gore\b)|onun ucun|hediyye (?:et|kimi|olaraq|gonder|olsun)|"
    r"(?:994 ?|0)(?:10|50|51|55|60|70|77|99)(?: ?\d){7})\b"
)
_ONE_OFF = re.compile(
    r"\b(?:(?:bir|1) ?defelik|(?:yalniz|ancaq|tekce|sadece) (?:bir|1) defe|"
    # Negative conditions ("yenilənməyəcəksə") constrain the purchase.
    # The particle in "yenilənməsə də" makes it concessive instead.
    r"(?:yenilen|tezelen)(?:mese|mezse|meyecekse)(?! (?:de|da)\b)|"
    r"(?:uzan|uzadil|tekrarlan)(?:masa|mazsa|mayacaqsa)(?! (?:da|de)\b)|"
    r"(?:yenilen|tezelen)me(?:sin|siz|yen|diyi halda)|(?:uzan|uzadil|tekrarlan)masin|"
    r"(?:yenilen\w*|tezelen\w*|uzadilma\w*|tekrar\w* (?:odenis|pul|tutulma)\w*|"
    r"her (?:ay|hefte)|novbeti (?:ay|hefte)) (?:\w+ ){0,6}"
    r"(?:olma(?:sin|sa|yacaq\w*|yan|digi)|bagli ol\w*|istemir\w*|cixmasin|tutulmasin|"
    r"sondur(?:un|ulsun)?|dayandir(?:in|ilsin)?|"
    r"razi deyil\w*|imtina\w*|qosulma\w*))\b"
)
# Bind the denial to renewal or a recurring debit, not to an unrelated
# permission elsewhere in the same message (for example, wallet access).
_DENIES_RENEWAL = re.compile(
    r"\b(?:(?:yenilenme|tezelenme|uzadilma)\w*|"
    r"(?:tekrar(?:lanan)?|dovri|avtomatik) (?:odenis|tutulma|pul(?:un)? (?:tutulma|cixilma))\w*) "
    r"(?:(?:ucun|de|da|hec bir) )?(?:razili[qg](?:im|imiz)?|icaze(?:m|miz)?) "
    r"(?:vermir(?:em|ik)|verme(?:dim|dik|misem|misik)|yox(?:dur)?)\b"
)
_DEFERRED = re.compile(
    r"\b(?:sabah(?:a|dan|ki)?|"
    r"biri ?gun\w*|o biri gun|(?:gelen|novbeti) (?:hefte|ay|il)\w*|"
    r"bazar|cersenbe|cume|senbe|axsam(?:a)?|seher tezden|"
    r"gece(?: yarisi\w*)?|gunorta\w*|saat \d+|(?:ayin|heftenin) (?:evvel|son|ortas)\w*|"
    r"(?:deqiqe|saat|gun|hefte|ay|\w+andan|\w+enden|\w+diqdan|\w+dikden) sonra|"
    r"sonra (?:al|qos|aktiv et|sifaris et)|(?:bit|gel)ende|(?:ol|qurtar|acil|al|cat)anda|"
    r"indi (?:yox|baslama\w*|qosma\w*|aktiv etme\w*)|hele gozle|daha sonra)\b"
)
_OWN_USE = re.compile(
    r" (?:men )?(?:istifade (?:edec\w*|eleyece\w*)|isledec\w*|serf edec\w*|"
    r"(?:de |da )?(?:avtomatik )?(?:yenilen|tezelen)\w* (?:de |da )?raziyam)\b"
)
_RESERVE = re.compile(r" (?:\w+ ){0,7}(?:saxla\w*|qal\w*)\b")


def delayed_activation(s: str) -> bool:
    """Dates of the subscriber's own usage do not delay activation."""
    for date in _DEFERRED.finditer(s):
        if _OWN_USE.match(s, date.end()):
            continue
        if s.endswith("istifadeni ", 0, date.start()) and re.match(
            r" (?:edec\w*|eleyece\w*)\b", s[date.end() :]
        ):
            continue
        # A deadline on a wallet reserve must reach the spending-limit logic.
        reserve = _RESERVE.match(s, date.end())
        if (
            reserve
            and (
                re.search(r"\b(?:manat|azn|qepik|pulqabi|balans)\w*\b", reserve.group())
                or re.search(
                    r"\b(?:manat|azn|qepik)\w* $",
                    s[max(0, date.start() - 16) : date.start()],
                )
            )
            and not _ORDER_REQUEST.search(reserve.group())
        ):
            continue
        return True
    return False


def order_condition(s: str, *, pending: bool = False) -> str | None:
    """Return the unsupported condition in a normalized order, if any."""
    if _DENIES_RENEWAL.search(s):
        return "renewal"
    if not _ORDER_REQUEST.search(s) and (not pending or _INQUIRY.search(s)):
        return None
    if _RECIPIENT.search(s):
        return "recipient"
    if _ONE_OFF.search(s):
        return "renewal"
    if delayed_activation(s):
        return "future"
    return None


def retracts_request(s: str) -> bool:
    """A negated purchase or an explicit reversal in normalized speech."""
    if _RETRACT.search(s):
        return True
    # Check both reported and withdrawn instructions. An explicit correction
    # before the *next* order must not trigger cancellation of the new quote.
    for order in _NEW.finditer(s):
        if _REPORTED.match(s, order.end()):
            return True
    first = _NEW.search(s)
    if not first:
        return False
    # Isolated negations after an order revoke it. A negated wallet permission
    # or an upper price bound must continue to the payment constraints instead.
    return bool(
        _ABORT.search(s, first.end())
        or re.match(
            r" (?:amma |yox |indi |hele )*(?:istemirem|etme|eleme|olmasin)\b",
            s[first.end() :],
        )
    )


def ends_service(s: str) -> bool:
    """Read-only cancellation guidance for an existing data package."""
    if not _DATA.search(s) or not _END.search(s) or _OTHER.search(s):
        return False
    # A request to *buy* with auto-renewal disabled is a different operation.
    return not _NEW.search(s) or bool(
        re.search(r"\b(?:imtina|legv|deaktiv|sondur|dayandir|cixmaq)", s)
    )


def withdraws_order(message: str) -> bool:
    """Conservative revocation signal only. Never creates or authorizes an order."""
    s = normalize(message)
    return bool(
        _SIMPLE.search(s)
        or _ABORT.search(s)
        or retracts_request(s)
        or ends_service(s)
        or order_condition(s, pending=True)
    )
