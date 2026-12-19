"""Read-only add-on advice, using subscriber-supplied preferences."""
from __future__ import annotations

import re
from decimal import Decimal

from .amounts import currency_values
from .payments import PACKS, money, restriction


def requested(s, intent, previous):
    if re.search(r"\b(?:al|alin|alim|alaq|almaq|sifaris|aktiv et|aktivlesdir\w*|qos\w*|legv|imtina|"
                 r"ode|tesdiq\w*|yenilen\w*|istemirem|alimmi|muqayise|yoxsa)\b|rominq|ev internet|tarif|optik", s):
        return False
    topic = re.search(r"paket|internet|\bgb\b", s)
    personal = re.search(r"mene uygun|mene yaray|mene serfeli|istifademe|ehtiyacima|"
                         r"tovsiy+e|meslehet|teklif et|hansi paket\w* .*uygun", s)
    return bool(topic and (personal or intent == "recommend" and re.search("sec|tap|uygun|teklif|gore", s))
                or previous and re.search(r"gb|gun|ayliq|ayda|hefte|manat|azn|budce|hotspot|video|youtube|"
                                          r"whatsapp|mesaj|yazis|internet paylas|qalsin|qenaet|en ucuz", s))


def advise(s, state, account, decision, previous, days, cap):
    from .dialogue import BY_ID, COMPARE, describe, purchase_prompt, say, wallet_problem
    if not account or not requested(s, (decision or {}).get("intent"), previous):
        return None
    for field in ("choice", "old_choice", "focus", "gb", "days", "minimum"):
        state.pop(field, None)
    state["topic"] = "pack"
    if account["line_status"] != "active":
        return restriction(account, PACKS[0])
    amounts = currency_values(s)
    if len(amounts) == 1 and not re.search(r"qalsin|saxla|pulqabi|balans|toxunma|qalmal|wallet|qepikden", s):
        if re.search(r"(?:manat\w*|azn\w*) (?:var|ayirmisam)|\b(?:manata|manatliq)\b", s) or previous and re.fullmatch(r"\d+(?:\.\d+)? (?:manat|azn)", s):
            cap = min(amounts[0], state.get("budget", amounts[0]))
            state["budget"] = cap
    if cap is None:
        cap = state.get("budget")
    volumes = re.findall(r"(?<![\d.])(\d{1,4}(?:\.\d{1,3})?)\s*gb\b", s)
    if len(volumes) > 1 and not re.search("son .*ay|orta|serf|isletmis|istifade etmis", s):
        return say("Hər dövr üçün təxminən neçə GB lazımdır?", suggestions=[COMPARE])
    need = sum(map(Decimal, volumes)) / len(volumes) if volumes else None
    if days is None and re.search(r"\bayda\b|\bson (?:\w+ )?ay", s):
        days = 28
    high = re.search(r"hotspot|video|youtube|tiktok|internet paylas|cox internet", s)
    light = re.search(r"mesaj|yazis|whatsapp|qenaet|en ucuz", s)
    last = account["packs"][-1] if account["packs"] else None
    context = ""
    if last:
        size = BY_ID[last["pack_id"]]["gb"]
        context = f"Son {size} GB paketinizin {last['used_pct']}%-i istifadə olunub. "
    if not (need or days or high or light or cap is not None):
        state["advice_waiting"] = True
        if last and last["used_pct"] < 95:
            context += "Yeni alışdan əvvəl qalan trafiki və müddəti yoxlayın. "
        return say(context + "Aylıq tarixçəniz görünmür. Neçə günlük internet lazımdır? "
                   "Təxmini GB, istifadə vərdişlərinizi və ya büdcənizi yazın.",
                   suggestions=["7 gün, əsasən mesajlaşma", "28 gün, çox video izləyirəm", "Ayda 3 GB işlədirəm"])
    candidates = [p for p in PACKS if (days is None or days == p["days"]) and (not need or p["gb"] >= need)]
    if not candidates:
        return say("Bildirdiyiniz həcm və müddəti tək əlavə paketlə qarşılamaq olmur. "
                   "7 günlük 2 GB, 28 günlük 3 və 6 GB var. Şərtləri dəyişmək istəyirsiniz?", "HP-02", suggestions=[COMPARE])
    available, errors = [], []
    for p in candidates:
        problem = restriction(account, p, cap, state.get("wallet", True)) or wallet_problem(state, p, account)
        if problem:
            errors.append(problem)
        else:
            available.append(p)
    if not available:
        result = errors[0]
        result["reply"] = "Bütün şərtlərə uyğun paket tapmadım. " + result["reply"]
        return result
    if need:
        p = available[0]
        op = "dediyiniz orta" if len(volumes) > 1 else "dediyiniz"
        why = f"{op} {float(need):.2f}".rstrip("0").rstrip(".").replace(".", ",") + " GB üçün ən ucuz uyğun seçimdir"
    elif high and not light:
        p = available[-1]
        why = "video və ya internet paylaşımı üçün şərtlərinizə uyğun ən böyük həcmdir"
    else:
        p = available[0]
        why = ("mesajlaşma üçün " if light and re.search("mesaj|yazis|whatsapp", s) else "") + "şərtlərinizə uyğun ən ucuz seçimdir"
    state.update(choice=p["id"], focus=p["id"], gb=p["gb"], days=p["days"])
    text = context + f"Tövsiyəm — {describe(p)}. Bu paket {why}."
    if cap is not None:
        text += f" Büdcə həddi {money(cap)}."
    if state.get("reserve_mobile"):
        text += f" Mobil balansda ən azı {money(state['reserve_mobile'])} qalır."
    if p["price"] > account["mobile_q"]:
        text += f" Pulqabından {money(p['price'] - account['mobile_q'])} üçün razılığınız lazım olacaq."
    if last and last["used_pct"] < 95:
        text += " Alışdan əvvəl hazırkı qalığı və müddəti yoxlayın."
    return say(text + " Paket avtomatik yenilənir. Ödəniş edilmədi.", p["id"], "HP-05", "HP-06",
               suggestions=[purchase_prompt(p), COMPARE])
