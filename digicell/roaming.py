"""Write a roaming handoff from verified status and reported troubleshooting."""

import re

_PLACES = {
    "turkiye": "Türkiyədə",
    "gurcustan": "Gürcüstanda",
    "tbilisi": "Tbilisidə",
    "istanbul": "İstanbulda",
    "rusiya": "Rusiyada",
    "dubay": "Dubayda",
    "almaniya": "Almaniyada",
    "fransa": "Fransada",
    "finlandiya": "Finlandiyada",
    "italiya": "İtaliyada",
    "ispaniya": "İspaniyada",
    "iran": "İranda",
    "qazaxistan": "Qazaxıstanda",
}
_PLACE = re.compile(r"\b(" + "|".join(_PLACES) + r")(?:da(?:yam|ki|n)?|de(?:yem|ki|n)?|y?[ae])?\b")
_MANUAL = re.compile(
    r"\b(?:terefdasi|operatoru) (?:ozum )?(?:secdim|secmisem)\b|"
    r"\b(?:el ile|elle|manual|el rejiminde) "
    r"(?:\w+ ){0,3}(?:secdim|secmisem|sinadim|yoxladim|cehd etdim|"
    r"secim(?:i)? (?:de )?(?:komek etmedi|alinmadi|netice vermedi))\b"
)
_PHONE = re.compile(
    r"\b(?:basqa|diger|ikinci) telefonda (?:da )?"
    r"(?:(?:yoxladim|sinadim|yoxlamisam)|(?P<failed>eynidir?|eyni problem|islemir|alinmadi|sebeke yoxdur))\b"
)
_ABROAD = re.compile(r"\b(?:ro(?:a|u)?min[qg]|xaricde|seferde|olkedey|olkeden)")
_NETWORK = re.compile(
    r"\b(?:sebeke\w*|operator\w*|siqnal\w*|xidmet\w*) (?:de |da )?"
    r"(?:yox(?:dur?)?\b|tapmir|girmir|tutmur|yigmir|gelmir|dusmur|qosulmur|qosula bilmir)|"
    r"\b(?:telefon|nomre|xett)\w* (?:hec )?(?:tutmur|cekmir)"
)


def roaming_help(state, s, a):
    """Handle clear network failures and balance checks before general SMS or tariff FAQs."""
    from .dialogue import DOC, assist, evidence, say

    followup = state.get("topic") == "roam"
    abroad = _ABROAD.search(s) or _PLACE.search(s)
    if not (followup or abroad) or re.search(r"\b(?:sifaris|pulqabi|budce|tarifim|paket al)\b", s):
        return None
    # A balance query has its own published charge, independent of destination rates.
    if re.search(r"\b(?:2112|111 1 7)\b", s) and not re.search(
        r"\b(?:zeng|1005|2525|yukle|kart|azerbaycan|olke daxilinde|baki)", s
    ):
        if abroad or re.search(r"\b(?:ora|orda|ordan|orada|oradan|hemin olke|burada|burdan)\b", s):
            return evidence("BAL-04", "BAL-02")
    if re.search(r"\b(?:sms|mesaj|qiymet|sosial|wi fi|wifi|arxa plan|operatorlar)\w*", s):
        return None
    network = _NETWORK.search(s)
    tried = _MANUAL.search(s) or _PHONE.search(s)
    if not network and not (tried and re.search(r"yene|alinmadi|komek etmedi|tutmur|eyni", s)):
        return None
    state["topic"] = "roam"
    summary = roaming_issue(state, s, a)
    context = state["roaming_context"]
    if a["roaming_active"] and (context.get("manual") or context.get("phone")):
        next_step = (
            "Başqa telefonda da problem qaldığı üçün dəstəyə müraciət edin."
            if context.get("phone") == "failed"
            else DOC["ROAM-03"]["text"].split(" Problem")[0]
        )
        return assist(next_step, summary, "ROAM-03")
    status = "Hesabınızda rominq aktivdir."
    if not a["roaming_active"]:
        status = "Hesabınızda rominq aktiv deyil. Rominqi Azercell tətbiqində aktivləşdirə bilərsiniz."
    return say(
        status + " Avtomatik qoşulma alınmırsa, şəbəkəni əl ilə seçin və "
        "Azercell-in tərəfdaşı olan yerli operatora qoşulun.",
        *([] if a["roaming_active"] else ["ROAM-01"]),
        "ROAM-02",
        suggestions=["Əl ilə seçim də kömək etmədi", "Operatorla əlaqə"],
    )


def roaming_issue(state, s, a, *, pricing=False):
    # Never echo or persist free text, phone numbers or credentials in a handoff.
    ctx = state.setdefault("roaming_context", {})
    places = set(_PLACE.findall(s))
    if places and places != {ctx.get("place")}:
        ctx.clear()
        if len(places) == 1:
            ctx["place"] = places.pop()
    where = _PLACES.get(ctx.get("place"), "Xaricdə")
    status = "Nömrəmdə rominq " + ("aktivdir." if a["roaming_active"] else "aktiv deyil.")
    if pricing:
        parts = [
            f"{where} fakturasız xətt üçün rominq qiymətlərini və tərəfdaşları dəqiqləşdirmək istəyirəm."
        ]
    else:
        if _MANUAL.search(s):
            ctx["manual"] = True
        if phone := _PHONE.search(s):
            ctx["phone"] = "failed" if phone["failed"] else "tried"
        if _NETWORK.search(s) or re.search(
            r"qosula bilmir|qosulmur|tapmir|dusmur|islemir|sebeke yox|xidmet yox|komek etmedi", s
        ):
            ctx["connection"] = True
        parts = [status]
        if ctx.get("connection"):
            parts.append(f"{where} şəbəkəyə qoşula bilmirəm.")
        if ctx.get("manual"):
            parts.append("Operatoru əl ilə seçməyə çalışdım.")
        if ctx.get("phone") == "failed":
            parts.append("Başqa telefonda da eyni problem qalır.")
        elif ctx.get("phone"):
            parts.append("Başqa telefonda da yoxladım.")
        parts.append("Rominq xidmətini yoxlamağınızı xahiş edirəm.")
    state["issue"] = " ".join(parts)
    return state["issue"]
