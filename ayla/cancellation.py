"""Separate withdrawn orders from requests to end a running data service."""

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
    r"\b(?:xeyr|xeyir|yo+x+|no|imtina|legv|dayandir\w*|istemirem|"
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
    r"(?:daha |bir de )?pul (?:vermek|odemek) istemirem|"
    r"(?:yenilen|tezelen)mesin|(?:uzan|uzadil|tekrarlan)masin|"
    r"(?:yenilenme|tezeleme|uzanma)\w* (?:bagla\w*|istemirem))\b"
)
_NEW = re.compile(
    r"\b(?:al|alin|almaq|qos|qosun|qosmaq|aktiv (?:et|edin|ele)|aktivlesdir(?:in)?|"
    r"sifaris (?:et|ver|ele|edin|verin)|ode(?:yin)?)\b"
)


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
        or re.match(r" (?:amma |yox |indi |hele )*(?:istemirem|etme|eleme|olmasin)\b", s[first.end():])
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
    return bool(_SIMPLE.search(s) or _ABORT.search(s) or retracts_request(s) or ends_service(s))
