"""Write a roaming handoff from verified status and reported troubleshooting."""

import re

_PLACES = {
    "turkiye": "Türkiyədə",
    "gurcustan": "Gürcüstanda",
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
        if re.search(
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
