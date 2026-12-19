"""Traceable FAQ retrieval, independent of the account and purchase workflow."""

from __future__ import annotations

import json
import math
import os
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from .amounts import SPOKEN_NUMBERS
from .local_ai import LocalAI
from .openai_api import OpenAISelector


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().replace("\u0307", "")
    text = text.replace("₼", " manat ").translate(str.maketrans("əıöüçşğ", "eioucsg"))
    text = re.sub(r"(?<![\w.,])[.,](?=\d)", "0.", text)
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    text = re.sub(r"\be[- ]+sim", "esim", text)
    text = re.sub(r"\bdigi[- ]+max", "digimax", text)
    text = re.sub(r"\byeddi (?=gun)", "7 ", text)
    # Unit suffixes and short number words are common in spoken package requests.
    words = {"bir": "1", "iki": "2", "uc": "3", "dord": "4", "bes": "5", "alti": "6"}
    text = re.sub(r"\b(bir|iki|uc|dord|bes|alti) (?=gi[qg]a|gb\b)", lambda m: words[m[1]] + " ", text)
    text = re.sub(
        r"\b(\d+(?:\.\d+)?)\s*(?:gi[qg]a(?:bayt)?|qb|gb)(?:liq|lik|luq|luk|ni[n]?|in|ya|ye|dan|den)?\b",
        r"\1 gb",
        text,
    )
    text = re.sub(r"\b(\d+)\s*mb", r"\1 mb", text)
    return " ".join(re.findall(r"\d+(?:\.\d+)?|[a-z]+\+?", text))


def normalize_order(raw):
    """Use identical wording for confirmation, refusal and receipt guards."""
    return re.sub(r"\bnet(?:i|e|im|imden|den)?\b", "internet", normalize(raw))


_STOP = set(
    """men sen o biz siz onlar menim sizin mene mende de da ve ya bu idi ile
ucun ne kim kimi hansi duz olar var yox amma bir iki haqqinda haqda nerede salam zehmet
olmasa isteyirem bilmek isteyirem nece harda harada deye ede ala etmek lazim basa
bilirem bilerem bilersen necedir neceydi lazimdir ucun hem ise niye mene da et edim
deyir sorusmaq isterdim olarmi olur olarmı yoxsa birde bes her oldugunu daha arasinda qeder""".split()
)

# Light prefix stemming for Azerbaijani agglutination; protect product identifiers.
_ROOTS = """yenile istifade dayandir muveqqeti mehdud sened muraciet xidmet kocur
danisiq korporativ dagil limitsiz internet operator zeng paketi paket balans pulqabi
tarifdaxili tarif prefiks danisiq sebek rominq roaming melumat dublikat qiymet
cihaz qurasdir secim seher ode yoxla daxil sekil kod karta kart nomre nomre
gonder aktivles aktiv deaktiv esas xett baglan bagli birterefli bagli sertifikat
destek deaktivles musteri hesab durum status odenis yukle tutma tutulu deaktiv
yazis gorsen deyis qosul yenilenme elave avtomatik tehsil xidmet imtina qiymet
bitir bitdi qaliq qalig telefon ehtiyac serfiyyat haqq xerc ayliq gunluk heftelik
saatliq mesaj bonus evvel vaxt qalib elektron operator teleb pulsu premium azercell
tesdiq endirim nomre resmi satisa elaqe odenissiz muveqqeti elave xaric mulki
sahib deaktivlesdir muster qadaga aktivlik deqiqe yazili""".split()
_ALIASES = {
    "roaming": "rominq",
    "roming": "rominq",
    "rouminq": "rominq",
    "shebeke": "sebek",
    "nomrem": "nomre",
    "nomremin": "nomre",
    "qiymeti": "qiymet",
    "neceyedi": "qiymet",
    "neciyedi": "qiymet",
    "neceyedir": "qiymet",
    "neciyedir": "qiymet",
    "mebleg": "qiymet",
    "odenissiz": "pulsuz",
    "pulsu": "pulsuz",
    "yenilenme": "yenile",
    "karta": "kart",
    "qalig": "qaliq",
    "paketi": "paket",
    "azn": "manat",
    "email": "poct",
    "mail": "poct",
    "app": "tetbiq",
    "proqram": "tetbiq",
    "baki": "baki",
    "yurtdisi": "xaric",
    "dayan": "dayandir",
    "legv": "dayandir",
    "sondur": "dayandir",
    "net": "internet",
    "gigabayt": "gb",
    "qb": "gb",
    "asanimza": "imza",
    "iphone": "ios",
    "yenileme": "yenile",
}
_ROOTS_BY_INITIAL = defaultdict(list)
for _root in sorted(set(_ROOTS), key=lambda k: (-len(k), k)):
    _ROOTS_BY_INITIAL[_root[0]].append(_root)


def _stem(t):
    if t in _ALIASES:
        return _ALIASES[t]
    if len(t) >= 4:
        for root in _ROOTS_BY_INITIAL.get(t[0], ()):
            if t.startswith(root):
                return _ALIASES.get(root, root)
    return t


def _tokens(raw):
    return [_stem(x) for x in normalize(raw).split() if (len(x) > 1 or x.isdigit()) and x not in _STOP]


# Only the FAQ reader expands colloquial language. Purchase amounts and
# confirmation logic continue to rely on the original normalized message.
_FAQ_EQUIVALENTS = tuple(
    (re.compile(pattern), term)
    for pattern, term in (
        (r"\b(bir|1) yarim (?=gb|qb|gi[qg]a|gigabayt)", "1.5 "),
        (r"\b(gigabayt|giqa|giga|qb)", "gb"),
        (r"\b(meqabayt|megabayt)", "mb"),
        (r"\bnet(?=(?:i[mn]?|e|den|de|le)?\b)", "internet"),
        (r"\btezele", "yenile"),
        (r"\bgundelik", "gunluk"),
        (r"\bguzest", "endirim"),
        (r"\b(olke|tarif) daxili", r"\1daxili"),
        (r"\bkagizlar", "sened"),
        (r"\b(ecnebi|xarici vetendas)", "xarici vetendas"),
        (r"\b(senin|onun|menim|nomre sahibinin) yeri(ne|me|ve)", "numayende"),
        (r"\b(shebek|sebeke)", "sebek"),
    )
)


def _faq_terms(message):
    for pattern, term in _FAQ_EQUIVALENTS:
        message = pattern.sub(term, message)
    return message


def _question(message):
    # Strip assigned identifiers before lexical matching so that substrings
    # of an account id cannot be mistaken for a product name or service code.
    text = re.sub(
        r"(?i)\b[a-z_]*(?:token|secret|password|api_?key|id)\s*[:=]\s*\S+", " ", message[:1200]
    )
    text = re.sub(r"\b\d{7,}\b", " ", text)
    return _faq_terms(normalize(text))


def _roaming(has, price):
    if has("1005|sms.*status|status.*sms"):
        return ["BAL-03"]
    if has("danisiq kart|odenis kart|kontur|balans.*(artir|yukle|kart)"):
        return ["PAY-05"]
    if has(r"\b2112\b|111 1 7") or (has("balans") and has("yoxla|sorgu|oyren|bax")):
        return ["BAL-04", "BAL-02"]
    if has("sms|mesaj") and has("gelm|daxil olmur|almir|qebul|catm|dusmur"):
        return ["ROAM-04"]
    if has(r"\bfon\b|arxa plan|data roaming|trafik|ozu|girmeden|isletmeden|pul (ged|cix)") or (
        has(r"proqram|tetbiq|yenileme|mobil internet|mobil data")
        and has(r"acmadan|istifade etmeden|avtomatik yenileme|elave xerc|pul\w* (?:get|ged|cix|tut)")
    ):
        return ["ROAM-05"]
    if has("el ile|elle |manual|yene de|sina[dmy]|alinmadi|secdim"):
        return ["ROAM-03"]
    if price or has("tarif|1 mb|bir mb|terefdas|siyahi|hansi operator|operatorlar|razilasma"):
        return ["ROAM-06", "SUP-01"]
    if has("sebek|qosul|tutmur|islemi|tapmir|siqnal|xidmet yoxdur"):
        return ["ROAM-02", "ROAM-03"]
    return ["ROAM-01"]


def _off_topic(s):
    """Avoid reading location names or hardware specs as mobile service requests."""
    return bool(
        re.search(
            r"\b(ram|ssd|hdd|disk|komputer yaddas\w*|telefon yaddas\w*|sesli poct\w*|hava|"
            r"saat necedi\w*|futbol|dunya kubok\w*|teyyare bileti|polisle)\b",
            s,
        )
        and not re.search(r"rominq|roaming|azercell|esim|tarif|internet paket", s)
    )


def without_commitment(s):
    """A declined commitment is different from breaching an existing contract."""
    return bool(
        re.search(
            r"\bohdeliksiz|(?:ohdeli[ky]\w*|12 ayliq muqavile\w*) "
            r"(?:(?:goturmek|baglamaq|imzalamaq|qebul etmek) )?"
            r"(?:olmadan|olmasa|istemir|yoxdur|"
            r"(?:gotur|qebul et)(?:mir|meden|mesem|meyece|medim)|"
            r"(?:bagla|imzala)(?:mir|madan|masam|mayaca|madim))",
            s,
        )
    )


def fibre_promotion(s):
    """A free modem is conditional on a commitment, not on migrating from ADSL."""
    return not without_commitment(s) and bool(
        re.search(r"ohdeli[ky]|12 ay|bir illik|muqavile.*poz", s)
        or ("pulsuz" in s and not re.search(r"adsl|standart", s))
    )


def _facet(s: str) -> list[str]:
    """Use domain qualifiers to distinguish neighboring KB sections.

    These are metadata filters over entities and attributes, not canned answers.
    A blank list leaves the question to the hybrid search index.
    """

    def has(pattern):
        return bool(re.search(pattern, s))

    def pick(key):
        return [key]

    price = has(r"qiymet|ne[cs][ei]y|ne qeder|nece (manat|qepik)|odenis|haqqi|pulsuz|pullu|bahadi|xerci")
    stop = has(r"dayan|legv|sondur|silmek|silsem|deaktiv|imtina|bagla[mt]|stop|yenilenmesin")
    join = has(r"qos|aktivles|almaq|nece ac|abune ol|kod|sms|emr|acar soz|yazil")
    # An SMS command is more specific than "nömrə" (destination) or
    # "bağlanır" (cancellation), which also occur in line-status questions.
    if has(r"\bstop (?:350|100|gun)\b"):
        return ["NET-15", "NET-14"] if has(r"\bminus\b") else pick("NET-15")
    if has(r"\bminus\b") and has("2525|gunluk|350 mb|1[.]5 gb|yenile|sms"):
        return pick("NET-14")
    if has(r"\b8008\b") and has("oyun|sms|cavab|abune|stop"):
        return pick("VAS-08")
    if has("sertifikat") and has("mobil xidmet") and stop:
        return ["OFF-01", "OFF-02"]
    if has(r"asan ?imza"):
        if has(r"esim"):
            return pick("ESIM-10" if has(r"blok|pin|puk") else "ESIM-09")
        if stop:
            return ["OFF-02", "OFF-01"] if has("sertifikat") else ["OFF-01", "OFF-02"]
        if has("xett|aktivlik") and has("ode|haqq"):
            return pick("PAY-07")
        if has("muddet|uzad|uzat|mehdud|baglan|bitir") and not price:
            return pick("ID-04")
        if has("sened|vesiqe|blank|adima|teqdim|sirket|teskilat|mektub|mohur") and not price:
            return pick("ID-03")
        return pick("ID-02" if price or has("ayliq|manat|sahibkar") else "ID-01")
    if has(r"\besim|\beid\b|qr kod"):
        if has(r"fiziki|plastik|adi (sim|kart)") and has("qayit|don|esimden|esim den"):
            return pick("ESIM-08")
        if has("kod.{0,15}(it|bit)|limit.{0,10}bit|yeni qr|qr.{0,20}it"):
            return pick("ESIM-05")
        if has("telefon.{0,12}(itir|itib|ogur)|profil.{0,12}sil|esim.{0,12}sil"):
            return pick("ESIM-07")
        if price:
            return pick("ESIM-06")
        if has("nece defe|yeni (cihaz|telefon)|telefon.{0,12}deyis|etibarli"):
            return pick("ESIM-04")
        if has("android|ios|iphone|qurasdir|yukle"):
            return pick("ESIM-03")
        if has("qr|skan"):
            return pick("ESIM-04")
        if has("kec|movcud|nomre|tarif|bonus|deyis"):
            return pick("ESIM-02")
        return pick("ESIM-01")
    if has("fakturali.*(fakturasiz|simsim)|xett nov"):
        return pick(
            "MIG-03" if has("etibar|numayende") else "MIG-02" if has("sened|vesiqe|sexs") else "MIG-01"
        )
    if has(r"\bsim\b|dublikat") and has(
        "deyis|dublikat|itir|itib|berpa|numayende|xarici|evez|sinib|xarab|yenisi"
    ):
        if has("tbilisi prospekt|inzibati ofis|bas ofis"):
            return ["SIM-01", "SUP-06"]
        return pick(
            "SIM-02"
            if has("xarici|pasport")
            else "SIM-03"
            if has("etibar|numayende|evezime")
            else "SIM-01"
        )
    if has("yandex|yandeks"):
        if stop:
            return pick("YAN-06")
        if price or has("sinaq|ayliqdir|pulsuz|n[eiy]+ciye"):
            return pick("YAN-02")
        if has(r"\bid\b"):
            return pick("YAN-05")
        if has("cihaz|offline|internetsiz|internet olmadan|telefon|televizor|endir|noutbuk|planset"):
            return pick("YAN-07")
        if join:
            return pick("YAN-04" if has("kod|sms|emr|gunluk|ayliq") else "YAN-03")
        return pick("YAN-01")
    if has("kinon|setanta|viju|premier"):
        if has("setanta"):
            return pick("KIN-06")
        if has("viju|premier"):
            return pick("KIN-05")
        if stop or has("sil"):
            return pick("KIN-04")
        if has(r"5 gb|hediyye|trafik"):
            return pick("KIN-02")
        if has("cihaz|televizor|smart|wifi|internet"):
            return pick("KIN-07")
        return pick("KIN-03" if join and not price else "KIN-01")
    if has("aztele[kc]om|optik internet|ev internet|adsl"):
        if has("sened|vesiqe|qeydiyyat|mulkiyyet"):
            return pick("FIB-03")
        if has(r"\b170\b|elaqe|nece (is )?gun|nece vaxta|muddet"):
            return pick("FIB-04")
        if fibre_promotion(s):
            return pick("FIB-01")
        if without_commitment(s) or has("qosulma haqq|modem|adsl|muqavile"):
            return pick("FIB-02")
        if has("uc xidmet|3 xidmet"):
            return pick("FIB-07")
        if has("tv|televiz"):
            return pick(
                "FIB-07" if has("telefon") and not has("telefonsuz|telefon lazim deyil") else "FIB-06"
            )
        if has("telefon"):
            return pick("FIB-05")
        return ["FIB-01", "FIB-02"] if join else ["FIB-05", "FIB-06", "FIB-07"]

    if has(r"\b(vas|ucuncu teref)|namelum (abune|odenis)"):
        return pick("VAS-01")
    if has("tarifdaxili"):
        return pick("GEN-03")
    if has("olkedaxili|012|ulduzla|qisa nomr|ev telefonuna|seher telefonuna|stasionar nomreye") and has(
        "deqiqe|daxil|interval|ehate"
    ):
        return pick("TAR-08")
    if has(r"\b(050|051|010)\b|prefiks|nomre dasin"):
        return pick("GEN-04")
    if has(r"\bpremium(?!\+| plus)") and has(r"kohne|\b(50|75) gb|30 gun"):
        return pick("OLD-04")
    if has("supersen|genc ol|sade 8|gencsim|azercellim|istesen tarif|bolge tarif"):
        if has("qayit|geri|yeniden|tezeden|yeni (qosul|abune)"):
            return pick("OLD-01")
        if has("supersen"):
            return pick("OLD-03" if has(r"\b(11|22|32) gb|boyuk") else "OLD-02")
        return pick("OLD-06" if has("genc ol") else "OLD-05" if has("sade 8|istesen") else "OLD-07")
    if (
        has("deqiqe")
        and has(r"internet|\b[mg]b")
        and has("cevir|deyis|evez")
        and not has("tarifi deyis")
    ):
        return pick("TAR-01")
    if has("deqiqe") and has("digimax|premium") and has("ehate|operator|seher|zeng") and not has("gb"):
        return pick("TAR-08")
    if has(
        r"rominq|roming|rouminq|roaming|xaricde|xarice|sefer|turkiye|gurcustan|basqa olke|"
        r"\b(?:ingiltere|britaniya|birlesmis kralliq|london|uk ?)(?:da|de)\w*\b"
    ) and not (has(r"premium|\bdigimax") and has(r"\d+ gb")):
        return _roaming(has, price)
    if has(r"\b(poct|e?mail)") and not has("ofis|parol|sifre|berpa|kod|sesli"):
        return pick("SUP-05")
    if has("ev telefon|stasionar|seher telefon") and has("zeng|elaqe|destek|nomre|xidmet|azercell"):
        return pick("SUP-04")
    if has(
        r"\b1111\b|cagri merkezi|telefon merkezi|musteri xidmet|\boperator(la|a)\b|destek|"
        r"(inzibati|bas|merkezi) ofis|elaqe|canli (adam|operator|insan|numayende)|catda"
    ):
        if has("inzibati|tbilisi|ofis.*unvan|(bas|merkezi) ofis"):
            return pick("SUP-06")
        if has("poct|mail|yazili|mektub|yazmaq"):
            return pick("SUP-05")
        if has("seher|ev telefon|stasionar"):
            return pick("SUP-04")
        if has("1111|zeng|telefon|cagri|nomre"):
            return pick("SUP-03" if has("premium") else "SUP-02")
        return pick("SUP-01")
    if has("tehsil|teams"):
        if stop:
            return pick("NET-22")
        if has("gunluk|10 gb|24 saat"):
            return pick("NET-20")
        if has("ayliq|100 gb|30 gun"):
            return pick("NET-21")
        return ["NET-19", "NET-20", "NET-21"] if price else ["NET-19"]
    if has("limitsiz|saatliq internet|heftesonu internet"):
        if has("hefte ?sonu|senbe|bazar gun"):
            return pick("NET-23")
        if has("birge|eyni|birlik|eyni anda|paralel|basqa paket|28 gun|ayliq|aylig"):
            return pick("NET-18")
        if has(r"\b(uc|3) saat"):
            return pick("NET-17")
        if has(r"\b(bir|1) saat"):
            return pick("NET-16")
        return ["NET-16", "NET-17"]
    if has(r"\b1003\b|seriya nomre|kart.*(istifade olun|yuklenib|islenib|islenmi)"):
        return pick("BAL-05")
    if has(r"\b1005\b"):
        return pick("BAL-03")
    if has("endirim|kampaniya|ucuzlasdir") and has("tarif|digimax|premium|internet|paket|sms"):
        return pick("NET-31" if has("internet|paket") and not has("tarif") else "TAR-04")
    if has("xett|nomre") and has("aktivlik|aktivliy|aciq qal") and has("tarif"):
        return pick("LINE-01" if has("odeme|yenilenme[zs]|catm") else "LINE-02")
    if has("balans|mebleg") and has("evvelki|kohne") and has("yukle|odenis|vur"):
        return pick("GEN-05")
    if not has("pulqabi|wallet") and has(
        r"yukle|odem|kart|balans.{0,12}artir|odenis|kosk|terminal|kontur|(manat|azn) (vur|at)"
    ):
        if has("sehv|yanlis|blok|3 defe|uc defe|3 cehd|uc cehd"):
            return pick("PAY-06")
        if has("muddet|nece gun|aktiv qal|aciq qal|acilacaq"):
            amount = re.search(r"(\d+(?:\.\d+)?) ?(?:azn|manat)", s)
            if amount:
                if float(amount[1]) < 1:
                    return pick("PAY-03")
                return pick("PAY-01" if float(amount[1]) < 20 else "PAY-02")
        if has(
            "elektron|kosk|terminal|minimum|onlayn|gecik|oturm|dusm|gorunm|gelm|catm|ne vaxt|yansim"
        ) and not has("paket|tarif|internet"):
            return pick("PAY-03")
        if has(r"odenis kart|danisiq kart|kontur kart|\b1001\b|kartla|13 reqem|kart kod"):
            return pick("PAY-04")
    if has("2112|111 1 7"):
        return pick("BAL-02")
    if has("balans|simsim|sms dili") and not has("sms balans oyunu|balans oyunu"):
        if has(r"\bdil|rusca|ingilisc"):
            return pick("BAL-06")
        if has("yadda|saxla|telefonda qal|mesaj.*qalir") and not has(r"\bgb\b|pulqabi|wallet"):
            return pick("BAL-07")
        if has("pulsuz|odenissiz|tetbiq|pul cixmadan"):
            return pick("BAL-01")
        if has("ussd|kod|sms|sorgu|odenisli"):
            return pick("BAL-02")
        if has("yoxla|oyren|bax"):
            return ["BAL-01", "BAL-02"]
    if has("xett|nomre") and has("aktivlik muddet|nece gun aktiv|nece gun aciq"):
        return ["LINE-01", "LINE-02"]
    if has("birterefli") or (
        has("xett|nomre") and has("bagli|bagla|deaktiv|berpa|90 gun|aktivles|status|nece ac|veziyyet")
    ):
        if has("90 gun|nece gun|deaktiv|muddet|odemesem|ne qeder vaxt|itir"):
            return pick("LINE-05")
        if has("status|hardan|haradan|veziyyet") and not has("berpa"):
            return pick("LINE-06")
        if has("berpa|acmaq|nece ac|minimum"):
            return pick("LINE-04")
        return ["LINE-03", "LINE-04"]
    if has("tarif|digimax|premium"):
        if has("ferq") and has("internet|paket") and not has("digimax|premium"):
            return pick("GEN-01")
        if has("premium") and has("loyal") and not has(r"\d+ gb"):
            return pick("PP-03")
        if stop and has("yenile"):
            return pick("GEN-02")
        if has("yenile|tezeden qos|yeniden qos") and has(
            "erken|evvel|qabaq|el ile|muddet|nece defe|tez|ozum|gunluk|bonus"
        ):
            return pick("TAR-07" if has("gunluk") else "TAR-06")
        if has("aktivlesm|qosulmur|kece bilmi|qosula bilmi|alinmir"):
            return pick("TAR-10")
        if has("pul|vesait|balans") and has("catm|yox|kifayet|azdir|yetm"):
            return pick("TAR-05")
        if has(r"deyismeden|eyni vaxt|birlikde|tarif\w* saxla") and not has(r"\d+ gb"):
            return pick("GEN-01")
        if has("deyis|kecid|kecsem|kecende") and not has("deyismeden"):
            if has("elave|ayrica|aldigim|almisam"):
                return pick("TAR-03")
            if has("kecid|bonus|qiymet|silin|odenis|qalan|deqiqe|it[eim]|yanacaq"):
                return pick("TAR-02")
        if (
            has("tarif")
            and has("oyren|baxim|hara|yoxlay|hansi tarifde|nece gor")
            and not has(r"digimax|premium")
        ):
            return pick("TAR-09")
        if has("digimax|premium"):
            if has("digimax") and has(r"(?<!nece )\bgunluk"):
                return pick("DM-01")
            if has("digimax") and has(r"(?<!nece )\bheftelik"):
                return pick("DM-02")
            size = re.search(r"\b(\d+) gb", s)
            if size:
                ids = (
                    {"60": "PP-01", "100": "PP-02"}
                    if has("premium")
                    else {"3": "DM-03", "5": "DM-04", "10": "DM-05", "25": "DM-06"}
                )
                if size[1] not in ids:
                    return []
                if has(r"loyal|7575|sms (?:le|ile|haqq|qiymet|nece)|hara (?:yaz|gonder)"):
                    return [ids[size[1]], "PP-03" if has("premium") else "DM-07"]
                return pick(ids[size[1]])
            if join:
                return pick("PP-03" if has("premium") else "DM-07")
    if has(r"internet|paket|trafik|\b[mg]b|\bstop (hefte|gun|350|100)"):
        if has("tez bit|tez qurt|cox (ged|serf|isle|yey)|qenaet|serfiyyat|israf|az isle|azald"):
            return pick("NET-30")
        sizes = [float(n) for n in re.findall(r"\b(\d+(?:\.\d+)?) gb", s)]
        if has(r"kicik|\b95\b|asagi hecm|az hecm|kicilt|balaca") or (
            len(sizes) == 2 and sizes[0] > sizes[1] and has("dus|kec|deyis|islet")
        ):
            return pick("NET-24")
        if has(r"eyni vaxt|eyni anda|bir nece|(iki|\b2) (internet )?paket|sonuncu|her ikisi"):
            return pick("NET-25")
        if has("tesdiq|aktivlesme.*sms|sms.*gelm") or (
            has("mesaj|bildiris|sms")
            and has("gelmeden|gelmemis|catmadan|catmamis|gozlemeden|gelene qeder|almamis")
            and has("acildig|qosuldug|aktivles|trafik|istifade|internete gir|internet islet")
        ):
            return pick("NET-27")
        stop = stop or has(r"yenile\w* (?:nece )?saxla|saxla\w* (?:avtomatik )?yenile")
        if (
            not stop
            and has("novbeti|kecir|90 gun|vesait|pul catm|gelen ay")
            and has("qal|yenile|muddet|it|kecir|catm")
        ):
            return pick("NET-26")
        if has("muddetden evvel|vaxtindan tez|vaxtindan qabaq|dolmamis|paketsiz|bitse|qurtarsa"):
            return pick("NET-08")
        if stop:
            preserve = has("qal|itirm|saxla|yenile|qoru")
            if has(r"hefte|\b2 gb|\b7 gun"):
                return ["NET-10", "NET-11"] if preserve else ["NET-11", "NET-10"]
            if has(r"\b1[.]5 gb") and has("ayliq|28 gun"):
                return pick("NET-06")
            if has(r"gunluk|gundelik|350 mb|\b1[.]5 gb|\b1 ?500 mb") and not has("28 gun"):
                if preserve and not has("derhal|indi legv|stop"):
                    return pick("NET-14")
                return ["NET-14", "NET-15"] if preserve else ["NET-15", "NET-14"]
            if has(r"\b28 gun|ayliq|\b(3|6|12|30|56) gb"):
                return ["NET-07", "NET-29"] if preserve else ["NET-29", "NET-07"]
            if has("butun|hamisi|derhal") and not preserve:
                return pick("NET-29")
            return []
        if has("qalig|qaliq|qalan|qalib") and has("yoxla|oyren|kod|sorgu|sms|bax|emr"):
            return pick("NET-28")
        if has(r"\b350 mb"):
            return pick("NET-12")
        if has(r"\b1[.]5 gb|\b1 ?500 mb"):
            if has(r"ayliq|\bayda\b|28 gun"):
                return pick("NET-06")
            if has("gunluk|gundelik|24 saat|1500 mb"):
                return pick("NET-13")
            return ["NET-13", "NET-06"]
        if not has(r"\d+ (gb|mb)|tarif|digimax|premium"):
            if has("gunluk|gundelik") and not has(r"\b\d{2,} gun|\b[2-9] gun"):
                return ["NET-12", "NET-13"]
            if has("heftelik|7 gun"):
                return ["NET-09"]
        size = re.search(r"\b(\d+) gb", s)
        if size and not has("tarif|digimax|premium"):
            requested_days = re.search(r"\b(\d+) gun", s)
            if requested_days and int(requested_days[1]) != (7 if size[1] == "2" else 28):
                return []
            ids = {
                "2": "NET-09",
                "3": "NET-01",
                "6": "NET-02",
                "12": "NET-03",
                "30": "NET-04",
                "56": "NET-05",
            }
            if size[1] in ids:
                return pick(ids[size[1]])
    return []


class Knowledge:
    """In-memory BM25 plus optional cosine similarity over the release documents."""

    def __init__(self, kit=None):
        folder = Path(kit or os.getenv("HP_KIT") or Path(__file__).resolve().parents[1] / "kit")
        self.docs = {}
        provider = os.getenv("AYDIN_PROVIDER", "").strip().lower()
        if not provider:
            provider = "openai" if os.getenv("OPENAI_API_KEY", "").strip() else "qwen"
        if provider not in {"openai", "qwen"}:
            raise ValueError("AYDIN_PROVIDER üçün openai və ya qwen seçin.")
        self.ai = OpenAISelector() if provider == "openai" else LocalAI()
        self._postings = defaultdict(dict)
        self._vocabulary = {}
        self._corpus = []
        self._length = {}
        self._evidence_terms = {}
        services = {}
        for name in ("core", "policy", "optional"):
            file = folder / "kb" / "jsonl" / (name + ".jsonl")
            if name == "optional" and not file.is_file():
                continue
            with file.open(encoding="utf-8-sig") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    sid = row["source_id"]
                    if sid in self.docs:
                        raise ValueError(f"Duplicate KB id {sid}")
                    self.docs[sid] = row
                    text = row["title"] + ". " + row["text"]
                    if name != "policy":
                        self._corpus.append((sid, row.get("topic", "") + ". " + text))
                    if sid.startswith("VAS-") and sid != "VAS-01":
                        # Exact provider/product names are stronger than generic
                        # terms such as "balans", "SMS" and "əlaqə nömrəsi".
                        title = row["title"].split(" üzrə ")[0].split(" viktorina")[0]
                        names = re.split(", | və ", title) + re.findall("“([^”]+)”", row["text"])
                        names.extend(
                            re.findall(r"\b(?:[A-Za-z]+\.(?:online)|[A-Z][a-z]+[A-Z]\w+)\b", row["text"])
                        )
                        names.extend(re.findall(r"\b([A-Z][a-zA-Z0-9]{4,}) xidmətinin\b", row["text"]))
                        for item in names:
                            term = normalize(item)
                            if len(term) >= 5 and not term.startswith("stop"):
                                services.setdefault(term, sid)
                    counts = Counter(_tokens(text))
                    self._evidence_terms[sid] = frozenset(counts)
                    counts.update(_tokens(row["title"]) * 2)
                    counts.update(_tokens(row.get("topic", "")))
                    self._length[sid] = sum(counts.values())
                    for term, count in counts.items():
                        self._postings[term][sid] = count
                    # Only these original public vocabulary terms may reach either model.
                    if name == "policy":
                        continue
                    for w in re.findall(r"[a-zA-ZəƏğĞşŞüÜçÇöÖıİ]{3,}", text):
                        public_word = normalize(w)
                        if public_word in SPOKEN_NUMBERS:
                            continue
                        key = _stem(public_word)
                        if key and len(w) < len(self._vocabulary.get(key, " " * 32)):
                            self._vocabulary[key] = w
        self._avg = sum(self._length.values()) / len(self.docs)
        self.vectors = None
        mode = os.environ.get("AYDIN_VECTOR_MODE", "off").strip().lower()
        if mode not in ("hybrid", "off"):
            raise ValueError("AYDIN_VECTOR_MODE must be hybrid or off")
        if provider == "openai" and mode == "hybrid":
            from .vector_store import VectorStore

            # Do not serve stale evidence. A selected snapshot must validate at boot.
            self.vectors = VectorStore.for_runtime(self._corpus)
        self._services = services
        self._service_pattern = (
            re.compile(
                r"\b(?:" + "|".join(map(re.escape, sorted(services, key=len, reverse=True))) + ")"
            )
            if services
            else None
        )

    def _service(self, s):
        if not self._service_pattern:
            return None
        # Providers and their individual subscriptions have separate STOP commands.
        # Never confuse a balance inquiry (or a calculation) with a game.
        matches = self._service_pattern.findall(s)
        for term in matches:
            if term in {"sms balans", "hesablama"} and not re.search(
                r"oyun|abune|viktorina|intellic|bg mobile|dayandir|legv|8008|3000|cavab (yaz|gonder)", s
            ):
                continue
            if term in {"bg mobile", "intellic"} and len(matches) > 1:
                continue
            return self._services[term]
        return None

    def matched(self, message):
        """High-confidence service topics for routing, with no inference or network I/O."""
        s = _question(message)
        if not s or _off_topic(s):
            return []
        service = self._service(s)
        return [service] if service else [sid for sid in _facet(s) if sid in self.docs]

    def relevant(self, message):
        return not _off_topic(_question(message))

    def _rank(self, message):
        s = _question(message)
        if not s or _off_topic(s):
            return [], [], ""
        selected = self.matched(message)
        terms = dict.fromkeys(_tokens(s))
        scores = Counter()
        for term in terms:
            postings = self._postings.get(term)
            if postings:
                idf = math.log(1 + (len(self.docs) - len(postings) + 0.5) / (len(postings) + 0.5))
                for sid, freq in postings.items():
                    k = 1.4 * (0.25 + 0.75 * self._length[sid] / self._avg)
                    scores[sid] += idf * freq * 2.4 / (k + freq)
        query = " ".join(self._vocabulary[k] for k in terms if k in self._vocabulary)[:280]
        if selected:
            # Attribute-qualified documents outrank generic topic matches.
            best = max(scores.values(), default=0)
            for n, sid in enumerate(selected):
                scores[sid] = best + 10 - n
        elif scores and self.ai.embed_model:
            semantic = self.ai.similarities(query, self._corpus)
            for sid, sim in semantic.items():
                if sim > 0.35:
                    scores[sid] += 7 * (sim - 0.35)
        return scores.most_common(), selected, query

    def search(self, message: str, limit: int = 3) -> list[tuple[str, float]]:
        return self._rank(message)[0][: max(0, limit)]

    def public_lexical(self, projection):
        return [sid for sid, _ in self.search(projection, 16) if not sid.startswith("HP-")][:8]

    def evidence(self, projection):
        """Fuse ranks, not incompatible BM25 and cosine scores. Pin the lexical leader."""
        lexical = self.public_lexical(projection)
        if self.vectors is None:
            return lexical[:3]
        dense = [
            sid for sid, _ in self.vectors.search_public(projection)
            if sid in self.docs and not sid.startswith("HP-")
        ]
        scores = Counter()
        for ranking in (lexical, dense):
            for rank, sid in enumerate(ranking):
                scores[sid] += 1.0 / (10 + rank)
        merged = [sid for sid, _ in scores.most_common()]
        return list(dict.fromkeys(lexical[:1] + merged))[:3]

    def answer(self, message: str) -> dict | None:
        ranked, selected, query = self._rank(message)
        if not selected:
            if not ranked or not query:
                return None
            sid, score = ranked[0]
            # Avoid spurious matches on a number, a common noun, or policy prose.
            if score < 4 or sid.startswith("HP-"):
                return None
            question = _question(message)
            if re.search(r"\b\d+(?:\.\d+)? (gb|mb)\b", question):
                return None
            terms = set(_tokens(question))

            # All reranker options must meet the same lexical grounding floor.
            # Service names are matched above, but one incidental word from a
            # product description is insufficient for a cancellation reply.
            def supported(key):
                if key.startswith("HP-"):
                    return False
                return len(terms & self._evidence_terms[key]) >= 2

            if not supported(sid):
                return None
            if len(ranked) > 1 and score < ranked[1][1] * 1.28:
                candidates = {
                    k: self.docs[k]["title"] + ". " + self.docs[k]["text"]
                    for k, val in ranked[:4]
                    if val >= 3.5 and supported(k)
                }
                chosen = self.ai.choose(query, candidates)
                if chosen not in candidates:
                    return None
                sid = chosen
            selected = [sid]
        return self.render(selected)

    def render(self, selected: list[str]) -> dict:
        """Render already identified release documents without a model call."""
        texts = []
        for sid in selected:
            record = self.docs[sid]
            text = record["text"]
            if sid == "PAY-02":
                text = text.replace(
                    "Bu aralıq üçün dəstəkdən dəqiqləşdirmə tələb olunur.",
                    "Bu məbləğlər üçün müddəti onlayn dəstəkdən dəqiqləşdirin.",
                )
            if sid == "ROAM-06":
                text = (
                    "Ölkələr üzrə dəqiq qiymətlər və operatorların tam siyahısı bu məlumat "
                    "bazasına daxil deyil. Azercell-in rominq səhifəsində “Fakturasız xətt” "
                    "seçərək yoxlaya bilərsiniz."
                )
            if sid.startswith(("DM-", "PP-", "VAS-")) and not text.startswith(record["title"]):
                text = record["title"] + ". " + text
            texts.append(text)
        return {"reply": "\n".join(texts), "source_ids": selected}
