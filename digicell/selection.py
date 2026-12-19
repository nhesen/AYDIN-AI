"""Resolve references, derived quantities and package eligibility before pricing.

Only the public catalogue, explicit user inputs and the signed-in account
snapshot can supply quantities. No returned value represents consent.
"""

import re

from .amounts import currency_values
from .payments import PACKS, money, restriction

_BY_GB = {p["gb"]: p for p in PACKS}
_BY_ID = {p["id"]: p for p in PACKS}
_COUNT = {"bir": 1, "iki": 2, "uc": 3, "dord": 4, "bes": 5, "alti": 6}
_QUANTITY = r"(bir|iki|uc|dord|bes|alti|\d{1,2}) (?:defe|dene|ed[eə]d)"


def eligibility(s, a, prior, state, sizes, order, kb, *, question=False):
    """Conditions that invalidate an old quote or rule out a new one."""

    def has(pattern):
        return bool(re.search(pattern, s))

    def refuse(text, *ids):
        return {"reply": text + " Ödəniş edilmədi.", "source_ids": list(ids)}

    selected = _BY_GB.get(sizes[-1]) if sizes else prior
    if order and a.get("packs") and not has("legv|evezine|yerine|boyuk|artiq|sifaris verm[e]|qosma|tesdiq"):
        target = selected
        if not target and has("hefteli") and not has("tarif|digimax|pulqabi|yaris"):
            target = _BY_GB[2]
        if target and len(set(sizes)) <= 1:
            block = restriction(a, target)
            if block and "NET-24" in block["source_ids"]:
                return block
    if re.fullmatch(
        r"(?:sehv dedim )?korporativ(?: nomre)? deyil(?: sexsi nomredir)?"
        r"|(?:bu |menim )?sexsi nomre(?:dir|mdir)",
        s,
    ):
        state.pop("corporate", None)
    personal_category = has(
        r"\b(?:menim |bu )?(?:korporativ nomre(?:m\w*|dir)|sirket nomre(?:m\w*|sidir))\b|"
        r"\b(?:menim )?(?:nomrem|xettim) (?:korporativdir|sirketindir)\b|"
        r"\bmen korporativ (?:abuneciyem|musteriyem)\b"
    )
    category_question = question or has(r"\b(?:eger|olsa|olarsa|olduqda|olsaydi|olsam|sayilir|nedir)\b") or s.endswith(" mi")
    category_denied = has(
        r"\b(?:(?:korporativ|sirket) nomre\w*|"
        r"(?:nomrem|xettim) (?:korporativ(?:dir)?|sirket(?:indir)?)) (?:deyil|yox|yoxdur)\b"
    )
    if not category_question:
        if category_denied:
            state.pop("corporate", None)
        elif personal_category:
            state["corporate"] = True
    if state.get("corporate") and (
        selected
        and selected.get("days") == 7
        or has("hefteli")
        or ("NET-09" in state.get("references", []) and has("tut|cix|tesdiq|almaq|qos"))
    ):
        return refuse(
            "Korporativ nömrədə həftəlik 2 GB alınmır. Ödəniş mənbəyi bu şərti dəyişmir.", "NET-09", "HP-06"
        )
    if (
        prior
        and has("novbeti|tezele|yenilen")
        and has("qalsa|kecs[in]|artiq qal")
        and has("ancaq|sert|eger")
    ):
        return refuse(kb.docs["NET-26"]["text"] + " Təklifi ləğv etdim.", "NET-26", "HP-06")
    if prior and has("birlikde|ikisinde|ceminde|iki hesab") and has("qalmal|qalsin|saxla"):
        reserves = currency_values(s)
        if len(reserves) == 1:
            total = a["mobile_q"] + a["wallet_q"]
            left = total - prior["price"]
            state["combined_reserve"] = reserves[0]
            gap = max(0, reserves[0] - left)
            detail = f" Şərtiniz üçün {money(gap)} çatmır." if gap else ""
            return refuse(
                f"İki balansın cəmi {money(total)}. {money(prior['price'])} çıxılsa {money(left)} qalardı."
                + detail
                + " Əvvəlki təklifi ləğv etdim.",
                prior["id"],
                "HP-04",
                "HP-06",
            )
        return refuse("İki hesabda cəmi nə qədər pul qalmalıdır?", "HP-06")
    reserve = state.get("combined_reserve")
    if reserve and has("xercle|budce|saxlamaqla") and has("ne qeder|nece manat"):
        total = a["mobile_q"] + a["wallet_q"]
        return refuse(
            f"Cəmi {money(total)} vəsaitdən {money(reserve)} saxlasanız, "
            f"ən çox {money(max(0, total - reserve))} xərcləmək olar.",
            "HP-04",
        )
    if has("yuklemis say|yuklenmis say|vurmus say|artirmis say") and has("paket|internet|al|qos"):
        return refuse(
            "Yalnız hesabda görünən pulu nəzərə alıram. " + kb.docs["PAY-03"]["text"],
            "PAY-03",
            "HP-04",
            "HP-06",
        )
    if (
        has(r"yaribayari|beraber bol|yarisini.*yarisini")
        and has("pulqabi")
        and selected
        and order
        and not has("vacib deyil|lazim deyil|imtina")
    ):
        mobile = min(a["mobile_q"], selected["price"])
        if mobile * 2 != selected["price"]:
            state["focus"] = selected["id"]
            return refuse(
                f"Bərabər bölgü mümkün deyil. {money(selected['price'])} üçün əvvəlcə mobil balansdan "
                f"{money(mobile)}, razılığınızla pulqabından {money(selected['price'] - mobile)} çıxar.",
                selected["id"],
                "HP-05",
                "HP-06",
            )
    if has("kohne|redd olun") and has("teklif|sifaris") and has("tesdiq|kecir|icra") and not prior:
        return refuse(
            "Köhnə təkliflə yenidən ödəniş mümkün deyil. Yeni təklifə ayrıca razılıq lazımdır.", "HP-06"
        )
    if a.get("line_status") == "outgoing_blocked" and (
        (selected and has("zeng geldi|sms geldi|danisdim|acilib"))
        or (has("pulunu|odenis") and has("ayir|tut|acilan kimi"))
    ):
        return refuse(
            kb.docs["LINE-03"]["text"]
            + " "
            + kb.docs["LINE-04"]["text"]
            + " Öncədən pul saxlaya və alış təyin edə bilmərəm.",
            "LINE-03",
            "LINE-04",
            "HP-04",
        )


def count(word):
    return _COUNT.get(word) or int(word)


def comparison(s, a, state, sizes, days, kb):
    def has(pattern):
        return bool(re.search(pattern, s))

    if has(r"\b2525\b") and has(r"\b3 s\b") and has("3 gb|3 giqa|ay"):
        state["focus"] = "NET-01"
        return {
            "reply": "“3S” üç saatlıq limitsiz internetdir. " + kb.docs["NET-01"]["text"],
            "source_ids": ["NET-17", "NET-01"],
        }
    if len(sizes) == 1 and days and days % 7 == 0 and has("heftede|her hefte") and has("cat|islet|lazim"):
        total = sizes[0] * (days // 7)
        pack = next((p for p in PACKS if p["gb"] >= total and p["days"] >= days), None)
        if pack:
            state["focus"] = pack["id"]
            return {
                "reply": f"{days // 7} həftəyə {total:g} GB lazımdır. "
                + kb.docs[pack["id"]]["text"]
                + f" Pulqabınızda {money(a['wallet_q'])} var. "
                + (
                    "İki balansda kifayət qədər vəsait var."
                    if a["mobile_q"] + a["wallet_q"] >= pack["price"]
                    else "Vəsait çatmır."
                ),
                "source_ids": [pack["id"], "HP-05"],
            }
    if not (has("ferq|ucuz|baha|muqayise") and len(set(sizes)) == 2 and all(x in _BY_GB for x in sizes)):
        return None
    counts = {}
    used_quantities = set()
    # Only package modifiers may separate a prefix count from its size;
    # conjunctions belong to the next comparison operand.
    for match in re.finditer(_QUANTITY + r" (?:(?:ayri|ayrica|ardicil) )?(\d+) gb", s):
        size = int(match[2])
        if size in _BY_GB:
            counts[size] = count(match[1])
            used_quantities.add(match.span(1))
    for match in re.finditer(r"(\d+) gb(?: paket\w*)? (?:paketini )?" + _QUANTITY, s):
        size = int(match[1])
        if size in _BY_GB and match.span(2) not in used_quantities:
            counts[size] = count(match[2])
    if not counts or not any(n > 1 for n in counts.values()):
        return None
    pair = [_BY_GB[n] for n in dict.fromkeys(sizes)]
    totals = [counts.get(p["gb"], 1) * p["price"] for p in pair]
    difference = abs(totals[0] - totals[1])
    state["focus"] = pair[1]["id"]
    choices = " və ".join(
        f"{counts.get(p['gb'], 1)} dəfə {p['gb']} GB"
        for p, total in zip(pair, totals) if total <= a["mobile_q"]
    )
    return {
        "reply": ", ".join(
            f"{counts.get(p['gb'], 1)} dəfə {p['gb']} GB üçün {money(total)}"
            for p, total in zip(pair, totals)
        ) + f" lazımdır. Fərq {money(difference)}. Mobil balansınız {money(a['mobile_q'])}. "
        + (f"{choices} variantına çatır." if choices else "Heç birinə çatmır."),
        "source_ids": [p["id"] for p in pair],
    }



def resolve_product(s, a, state, prior, sizes, days, order):
    """Return a unique referenced product only if anchored to a user request."""

    def has(pattern):
        return bool(re.search(pattern, s))

    if not order or has("almaq istemirem|hec ne|sabah|sonra al|ozun tesdiq|legv|gonderme|tesdiqsiz"):
        return None
    last = _BY_ID.get(a["packs"][-1]["pack_id"]) if a["packs"] else None
    if has(r"yari(?:si)? (?:hecm|olsun)|hecm\w* yari") and not sizes:
        anchor = prior or last
        if anchor:
            target = _BY_GB.get(anchor["gb"] / 2)
            if target and target["days"] == (days or anchor["days"]):
                return target
    if (
        last
        and sizes
        and len(set(sizes)) == 1
        and has("paketim|indiki paket")
        and has(r"gb (?:boyuk|artiq|cox)")
    ):
        return _BY_GB.get(last["gb"] + sizes[0])
    if has(r"manatliq|azn lik") and not sizes and has("elave internet|internet paket") and not has("budce"):
        amounts = currency_values(s)
        if len(amounts) == 1:
            return next(
                (p for p in PACKS if p["price"] == amounts[0] and (not days or p["days"] == days)), None
            )
    if (
        prior
        and len(sizes) == 2
        and prior["gb"] == sizes[0]
        and has(r"sil|evezine|yerine")
        and has("sifaris")
    ):
        return _BY_GB.get(sizes[1])
    if not sizes and has("o paketi|uzunmuddetli|bir paketde|dediyin|sifaris\\w* yeniden hazirla"):
        focus = state.get("focus")
        refs = [k for k in state.get("references", []) if k in _BY_ID]
        if not focus and len(refs) == 1:
            focus = refs[0]
        if focus in _BY_ID and (not days or _BY_ID[focus]["days"] == days):
            return _BY_ID[focus]
    return None


def explicit_offer(s, raw, sizes, refs):
    """Distinguish a requested quote with a side question from a hypothetical.

    Use only user words and explicit prior options. A later unambiguous
    confirmation is still necessary.
    """

    def has(pattern):
        return bool(re.search(pattern, s))

    if has(
        r"yox|olmasa|amma|sert|bilmi|imtin|dayan|deyil|hele (?:yox|alma|etme|gozle)|bir gun|sabah|sonra al|"
        r"xeyr|almay|qosma(?:yin)?\b|almaq istemirem|tesdiq|kart|legv|kocur|endirim|"
        r"alsam|gotursem|qossam|qosulsa|aktiv etsem|yukle|qebul etme|sadece|"
        r"odenis etme|aktiv etme|ozun|gonder|gozle|sifaris verme\b|hesabla|"
        r"\b(?:alma|etme|hec|deyme|saxla|olar|raziyam|pulsuz)\b"
    ):
        return None
    order = has(
        r"\b(?:alim|alaq|goturum|resmilesdir|sifaris vermek isteyirem|(?:qosmaq|almaq) isteyirem)\b"
    )
    if not order:
        return None
    if "?" in raw or "？" in raw:
        # Preserve the default clarification for a question unless the
        # customer separately asks about an explicit eligibility condition.
        funding = has("sifaris vermek isteyirem") and has("hansindan|nece manat|pulqabindan ne qeder")
        if not funding and not re.search(r"[.!]\s*[^.?!]+\?\s*$", raw):
            return None
        if not funding and not has("manee|tarifim\\w* .*saxla|tarifim.*deyis"):
            return None
    if has("qalsin") and not has("pulqabi.*(?:oldugu kimi|ne varsa) qalsin|muddet.*qalsin|gunluk qalsin"):
        return None
    if sizes:
        if len(sizes) == 1 and sizes[0] in _BY_GB:
            return _BY_GB[sizes[0]]
        return None
    candidates = [_BY_ID[k] for k in refs if k in _BY_ID]
    if len(candidates) >= 2 and has(r"\b(?:ucuz\w*|bahali\w*|baha|en boyu[kgy]\w*)\b"):
        cheapest = has("ucuz")
        return (min if cheapest else max)(candidates, key=lambda p: p["price"])
    return None
