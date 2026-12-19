"""Read-only comparisons of named services with overlapping prices or codes."""

from __future__ import annotations

import re

# Identifiers and units distinguish the products. Prices, validity, included
# allowances and activation details are always read from the release documents.
_DIGIMAX = {3: "DM-03", 5: "DM-04", 10: "DM-05", 25: "DM-06"}
_ADDON = {2: "NET-09", 3: "NET-01", 6: "NET-02", 12: "NET-03", 30: "NET-04", 56: "NET-05"}
_PLUS = {60: "PP-01", 100: "PP-02"}
_ACTION = re.compile(
    r"\b(al|alin|alim|alaq|qos|qosun|aktiv et|aktiv edin|aktivlesdir\w*|tesdiq\w*|raz[iy]\w*|"
    r"ode|odeyin|sifaris (et|ver)|kecir\w*|sec|secirem|isteyirem|gotur|elave et|pulqabi\w*|wallet|"
    r"legv|dayandir\w*|budce\w*|hesabla\w*)\b"
)


def compare(s: str, a: dict, docs: dict) -> tuple[str, list[str]] | None:
    """Compare public facts only. Leave single items, commands and quotes to dialogue."""
    if not s or _ACTION.search(s):
        return None

    def has(pattern):
        return bool(re.search(pattern, s))

    def facts(*ids, extra=""):
        if any(code not in docs for code in ids):
            return None
        parts = []
        for code in ids:
            row = docs[code]
            text = row["text"]
            if code.startswith(("DM-", "PP-")) and not text.startswith(row["title"]):
                text = f"{row['title']}. {text}"
            parts.append(text)
        if extra:
            parts.append(extra)
        return "\n".join(parts), list(ids)

    # A balance request can mean remaining data or money and tariff benefits.
    if has(r"\b(2112|111 1 7)\b") and has(r"\b2525\b") and has(r"balans|qali[gq]|qalan"):
        return facts("NET-28", "BAL-02")

    # A call centre number is outside the domestic minute allowance, even
    # where calls to landlines are included. Do not infer customer segment.
    if has(r"\b1111\b") and has(r"\b012\b|seher nomre|olkedaxili|tarif.*deqiqe"):
        return facts("TAR-08", "SUP-02", "SUP-03")

    contrast = has(r"ferq|eyni|muqayise|yoxsa|ikisi|her ikisi|heresi|hansi|versus|\bvs\b")
    sizes = list(dict.fromkeys(int(x) for x in re.findall(r"(?<![\d.])(\d{1,3}) gb", s)))
    if has("premium") and has(r"premium\+|pl[y]?us"):
        if has("kohne|evvelki|klassik") and sizes == [100]:
            return facts("OLD-04", _PLUS[sizes[0]])
        if contrast and set(sizes) == set(_PLUS):
            return facts(*(_PLUS[n] for n in sizes))

    # Digits separate from letters during normalization (D3 becomes "d 3").
    # Never resolve the ambiguous short code 2525 without a product selector.
    if has(r"\b7575\b") and has(r"\b2525\b"):
        keyword = re.search(r"\bd (3|7)\b", s)
        if not keyword:
            return None
        weekly = keyword[1] == "7"
        amount = 2 if weekly else 3
        if sizes and sizes != [amount]:
            return None
        suffix = re.sub(r"\bd \d+\b", "", s)
        if not sizes and not re.search(r"\b20\b" if weekly else r"\b3\b", suffix):
            return None
        tariff = "DM-02" if weekly else "DM-03"
        return facts(tariff, _ADDON[amount], "DM-07", "GEN-01")

    if not contrast or not has(r"digimax|tarif"):
        return None
    weekly = has(r"hefteli[kgy]|\b7 gun")
    addon = has(r"elave|ayrica|net paket|internet paket")
    if weekly and has(r"tarifim|cari tarif") and not has("digimax") and a.get("tariff") != "DM-02":
        return None
    if weekly and (addon or 2 in sizes) and set(sizes).issubset({1, 2}):
        return facts(
            "DM-02",
            "NET-09",
            "GEN-01",
            extra="Əlavə paket 1 GB çox internet verir, danışıq dəqiqəsi vermir.",
        )
    if not addon:
        if has("digimax") and len(sizes) == 2 and all(n in _DIGIMAX for n in sizes):
            return facts(*(_DIGIMAX[n] for n in sizes))
        return None
    if len(sizes) == 1 and sizes[0] in _ADDON:
        tariff = a.get("tariff") if has("tarifim|cari tarif") else _DIGIMAX.get(sizes[0])
        if tariff and tariff.startswith(("DM-", "PP-")):
            return facts(tariff, _ADDON[sizes[0]], "GEN-01")
    if len(sizes) == 2:
        pairs = [(x, y) for x, y in (sizes, sizes[::-1]) if x in _DIGIMAX and y in _ADDON]
        if len(pairs) == 1:
            x, y = pairs[0]
            return facts(_DIGIMAX[x], _ADDON[y], "GEN-01")
    return None
