"""Read package slots and bind follow-ups to public products. Never grant consent."""

import re

from .payments import PACKS, money, restriction


def pack_sizes(s):
    s = re.sub(r"\bbir yarim gi[qg]a\w*", "1.5 gb", s)
    s = re.sub(
        r"\b(uclu[kgy]|altili[qg]|ikili[ky])\w*",
        lambda m: "3 gb" if m[1].startswith("uc") else "6 gb" if m[1].startswith("alti") else "2 gb",
        s,
    )
    s = re.sub(r"(\d+) gi[qg]a\w*", r"\1 gb", s)
    return [float(n) for n in re.findall(r"\b(\d{1,6}(?:\.\d{1,3})?) gb\b", s)]


# Only the organizer's public base-plan allowances, not actual data remaining.
_BASE = {
    "DM-01": (100, 0.3),
    "DM-02": (400, 1),
    "DM-03": (800, 3),
    "DM-04": (1200, 5),
    "DM-05": (1800, 10),
    "DM-06": (3000, 25),
    "PP-01": (6000, 60),
    "PP-02": (9000, 100),
}
_NUMBERS = "sifir bir iki uc dord bes alti yeddi sekkiz doqquz on".split()


def _target(s):
    target = re.search(r"\b(?:cemi|toplam|umumi|birlikde) (\d{1,3}|[a-z]+) (?:gb|giqa)", s)
    if target:
        word = target[1]
        if word.isdigit():
            return int(word)
        if word in _NUMBERS:
            return _NUMBERS.index(word)


def shopping(s, a, state, sizes, days, cap, turn, decision, prior):
    """Compose supported package calculations; a quote always needs a later turn."""
    from . import dialogue as d

    def has(pattern):
        return bool(re.search(pattern, s))

    def with_context(reply, lead, *codes):
        reply["reply"] = lead + " " + reply["reply"]
        reply["source_ids"] = list(dict.fromkeys([*reply["source_ids"], *codes]))
        return reply

    refs = state.get("references", [])
    base = a["tariff"]
    balance = a["mobile_q"]
    purse = a["wallet_q"]
    packs = a["packs"]
    allowed = state.get("wallet", True)
    order = has(d._ORDER) or has(r"\bsifaris verek\b")
    previous = state.pop("focus", None)
    intent = (decision or {}).get("intent")
    # The planner can resolve a read-only reference if it agrees with the
    # immediately preceding public comparison. Never use it to choose an order.
    if intent == "estimate" and not sizes and not order and has(r"hesabla|alsam|ne qeder qalar"):
        targets = [d.BY_ID[k] for k in decision["refs"] if k in refs and k in d.BY_ID]
        if len(targets) == 1 and not has("balans artir|tarif|kocur|operator|sms"):
            p = targets[0]
            return d.wallet_problem(state, p, a) or d.forecast(p, a, state.get("budget"), allowed)
    focus = d.BY_ID.get(previous)
    requested = d.BY_GB.get(sizes[-1]) if sizes else None

    if has("endirim") and requested:
        return d.say(
            f"Xüsusi qiyməti təsdiqləyə bilmirəm. Standart {d.describe(requested)}-dir. "
            + d.DOC["NET-31"]["text"]
            + " Ödəniş edilmədi.",
            requested["id"],
            "NET-31",
            "HP-06",
        )
    if has("yenilen|tezele") and has(r"ikisi de|her ikisi|ikisi bir|hamisi") and packs and order:
        return d.say(
            "İki paketin də yenilənməsi şərtini təmin edə bilmirəm. "
            + d.DOC["NET-25"]["text"]
            + " Yeni alış edilmədi.",
            "NET-25",
            "HP-06",
        )
    if has("legv") and has("yerine|evezine") and packs and len(sizes) > 1:
        result = restriction(a, requested) if requested else None
        return d.say(
            "Mövcud paketi sizin yerinizə ləğv edə bilmirəm. "
            + (result["reply"] if result else "Yeni alış edilmədi."),
            "HP-01",
            *(result["source_ids"] if result else ["HP-06"]),
        )
    if has("100 0") and has("100 00") and has("qalan|qalig|itir|itme|saxla"):
        return d.evidence("NET-07", "NET-29")
    if has("deqiqe") and has("evez|cevir|deyis") and requested and not order:
        state["focus"] = requested["id"]
        return d.evidence("TAR-01")
    if base in _BASE and has("tarif"):
        fee, allowance = _BASE[base]
        target = _target(s)
        if target and has("elave|catmayan|ustune|ne qeder") and not order:
            gap = max(0, target - allowance)
            supported = d.BY_GB.get(gap)
            if supported:
                state["focus"] = supported["id"]
            return d.say(
                f"{d.TARIFFS[base]} yenilənəndə {allowance} GB ümumi internet verir. "
                f"Heç istifadə etməmisinizsə, {target} GB üçün {gap:g} GB əlavə lazımdır.",
                base,
                *([supported["id"]] if supported else []),
            )
        if has("saxla|ehtiyat|ayir") and has("tarif") and requested and has("bes ed|catir|catar|kifayet"):
            state["focus"] = requested["id"]
            state["reserve_mobile"] = fee
            problem = d.wallet_problem(state, requested, a) or restriction(a, requested, cap, allowed)
            return with_context(
                problem or d.forecast(requested, a, cap, allowed),
                f"{d.TARIFFS[base]} üçün {money(fee)} saxlasanız, mobil balansda "
                f"{money(max(0, balance - fee))} sərbəst qalar.",
                base,
            )
        if has("tarif") and has("ne qeder|nece manat") and has("vurum|yukleyim|catmir|catis") and not sizes:
            return d.say(
                f"{d.TARIFFS[base]} haqqı {money(fee)}, mobil balans {money(balance)}. "
                f"Çatışmayan məbləğ {money(max(0, fee - balance))}. Pulqabından istifadə edilmədi.",
                base,
                "HP-05",
            )
    if has("2112") and has("sms|mesaj") and requested and has("bir yerde|birlikde|cemi|sigar"):
        cost = requested["price"] + 15
        gap = max(0, cost - balance)
        return d.say(
            f"{d.describe(requested)}, 2112-yə boş SMS 0,15 AZN-dir. Cəmi {money(cost)}. "
            + (f"Mobil balansda {money(gap)} çatmır." if gap else "Mobil balans kifayətdir.")
            + " Ödəniş edilmədi.",
            requested["id"],
            "BAL-02",
            "HP-05",
        )

    if 1.5 in sizes and has("gunluk|gundelik|24 saat"):
        if 2 in sizes and has(r"iki gun|2 gun") and not order:
            return d.say(
                "Gündəlik 1,5 GB iki dəfə 1,99 AZN olmaqla 3,98 AZN edir. Həftəlik 2 GB "
                "4,00 AZN-dir. Günlük variant 2 qəpik ucuzdur, hər hissə 24 saat qüvvədədir. "
                "Hər iki paket avtomatik yenilənir.",
                "NET-13",
                "NET-09",
            )
        if has(r"(?:uc|3) saat") and not order:
            return d.say(
                "Hər ikisi 1,99 AZN-dir. Günlük 1,5 GB hər 24 saatdan bir yenilənir. "
                "Üç saatlıq limitsiz paket avtomatik yenilənmir.",
                "NET-13",
                "NET-17",
            )
    if {"NET-13", "NET-17"} <= set(refs) and not sizes:
        if order and has("yenilenme"):
            return d.say(
                "Üç saatlıq limitsiz interneti burada ala bilməzsiniz. "
                + d.DOC["NET-17"]["text"]
                + " Ödəniş edilmədi.",
                "HP-02",
                "NET-17",
                "NET-13",
            )
        if has("ikisi|her ikisi") and has("hesabla|qepik|qalar"):
            diff = balance + purse - 398
            return d.say(
                f"Hərəsi 1,99 AZN, cəmi 3,98 AZN edir. İki balansın cəmi {money(balance + purse)}. "
                f"{abs(diff)} qəpik " + ("qalardı." if diff >= 0 else "çatmazdı.") + " Alış edilmədi.",
                "NET-13",
                "NET-17",
            )
    options = [p for p in PACKS if p["gb"] in sizes and (not days or p["days"] == days)]
    if len(options) > 1 and has(r"giqasi|giqa daha|(?:bir|1) gb|gb basi") and has("ucuz|hesabla|serfeli"):
        best = min(options, key=lambda p: p["price"] / p["gb"])
        state["focus"] = best["id"]
        costs = ", ".join(f"{p['gb']} GB paketdə {money(round(p['price'] / p['gb']))}" for p in options)
        return d.say(
            f"1 GB üçün qiymət {costs}. Hər GB üçün ən sərfəlisi {best['gb']} GB paketdir.",
            *(p["id"] for p in options),
        )
    if has("gozle|95") and requested and packs and has(r"alsam|gotursem|odeyer|qalar|hesabla"):
        result = d.wallet_problem(state, requested, a) or d.forecast(
            requested, a, state.get("budget"), allowed
        )
        if requested["gb"] >= d.BY_ID[packs[-1]["pack_id"]]["gb"]:
            return with_context(
                result, "Eyni və ya daha böyük həcm üçün 95% gözləmək lazım deyil.", "NET-24"
            )
        return result

    # Do not transform denials, deferred orders or questions into actionable quotes.
    if (
        not order
        or has(
            r"kartim|sabah|sonra al|saat \d+|gozle|vaz kec|tesdiq|legv|imtina|bilmi|"
            r"aktivlesdirme|aktiv etme|\balma\b|qosma|hec ne|evezime|basqa nomre|"
            r"digimax|premium|deyismek|qosulmasin|xeyr|hele yox|endirim"
        )
        or ("?" in turn["message"] and not has(r"sifaris (?:ver|et)\b.*(?:rominq|bitir)"))
    ):
        return None
    if has("istemirem") and not has("suret"):
        return None
    lead = ""
    extra = []
    if not sizes and focus and has(r"hemin|o hecm|giqasi|catmayan|ucuz basa"):
        requested = focus
        if has("pul saxlama|ehtiyat saxlama|ayirma"):
            state.pop("reserve_mobile", None)
    elif not sizes and has("teze|yeniden") and has("sifaris") and "HP-07" in refs:
        requested = d.BY_ID.get(state.get("choice"))
    elif requested and has("catmirsa|catmasa") and has("yaris"):
        if restriction(a, requested, state.get("budget"), allowed) or d.wallet_problem(state, requested, a):
            extra.append(requested["id"])
            lead = f"{d.describe(requested)}-dir, mövcud şərtlərlə alınmır."
            requested = d.BY_GB.get(requested["gb"] / 2)
            if not requested:
                return d.say(lead + " Həmin həcmin yarısı üçün uyğun təklif yoxdur.", *extra, "HP-02")
    elif requested and has("tarifim") and len(sizes) > 1 and has("elave") and has("95|islet"):
        if not re.search(rf"{requested['gb']} gb elave (?:paket\w* |internet\w* )?(?:al|qos)\b", s):
            return None
    elif (
        not requested
        or len(sizes) != 1
        or not (
            has("sifaris")
            and has("sonra pulqabi|qalsin|rominq|bitir")
            or has("mumkundurse|mumkundursa|sertle")
            and has("qalib|faiz|istifade")
        )
    ):
        return None
    if not requested or (days and days != requested["days"] and not has("bitir")):
        return None
    if has("suret") and requested["days"] == 28:
        lead += " Bu 28 günlük paketdə ayrıca sürət limiti yoxdur."
        extra.append("NET-08")
    if has("rominq"):
        lead += " Rominq " + ("aktivdir." if a["roaming_active"] else "aktiv deyil.")
        extra.append("ROAM-01")
    result = d.pack_advice(turn, a, state, s, [requested["gb"]], requested["days"], cap, True, False, False)
    return with_context(result, lead.strip(), *extra) if lead else result
