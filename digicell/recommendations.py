"""Read-only add-on advice, using subscriber-supplied preferences."""
from __future__ import annotations

import re
from decimal import Decimal

from .amounts import currency_values, _NUM, _number
from .payments import PACKS, money, restriction


def requested(s, intent, previous):
    if re.search(r"\b(?:al|alin|alim|alaq|almaq|sifaris|aktiv et|aktivlesdir\w*|qos\w*|legv|imtina|"
                 r"ode|tesdiq\w*|alimmi|muqayise|yoxsa)\b|rominq|ev internet|"
                 r"\btarif(?:ler|i)?\b|digimax|premium|optik|paket istemirem", s):
        return False
    topic = re.search(r"paket|internet|\bgb\b", s)
    personal = re.search(r"mene (?:en )?(?:uygun|yaray|serfeli)|istifademe|ehtiyacima|"
                         r"(?:uygun|serfeli) (?:internet )?paket|menim ucun .*uygun|"
                         r"tovsiy+e|meslehet|teklif et|hansi paket\w* .*uygun", s)
    return bool(topic and (personal or intent == "recommend" and re.search("sec|tap|uygun|teklif|gore", s))
                or previous and re.search(r"gb|gun|ayliq|ayda|hefte|manat|azn|budce|hotspot|video|youtube|"
                                          r"whatsapp|mesaj|yazis|internet paylas|qalsin|qenaet|en ucuz", s))


def usage_values(s):
    """Read quantities, including an elided common unit, without treating
    the month count or a rejected old quantity as consumption."""
    current = re.split(r"\b(?:indi|bu defe|eslinde)\b", s)[-1]
    if re.search(rf"\b{_NUM} (?:gb|gigabayt|giqabayt)\b", current):
        s = current
    s = re.sub(rf"\b{_NUM} gb (?:yox|deyil|evezine|yerine|istemirem|olmasin)\b", "", s)
    unit = r"(?:gb|gigabayt|giqabayt)"
    group = rf"\b{_NUM}(?: {unit})?(?: (?:ve )?{_NUM}(?: {unit})?)* {unit}\b"
    groups = re.findall(group, s)
    values = [str(_number(m[0])) for group_text in groups
              for m in re.finditer(rf"\b({_NUM})\b", re.sub(unit, "", group_text))]
    # Single unit-qualified quantities are not matched by the elision pattern
    # when their unit was consumed as an optional suffix.
    if not values:
        values = [str(_number(v)) for v in re.findall(rf"\b({_NUM}) {unit}\b", s)]
    return values, bool(re.search(r"son .*ay|orta|serfiyyat|isletmis|istifade etmis", s))


def detail(s, state):
    referenced = re.search(r"tovsiy\w*|bu paket|hemin paket", s)
    property_only = re.fullmatch(
        r"(?:bes )?(?:avtomatik )?(?:yenilenmesi|qiymeti|muddeti)(?: necedir| necedi| nedir| ne qederdir)?", s)
    if not (state.get("advice_active") and referenced or
            state.get("choice") in state.get("references", []) and property_only):
        return None
    if re.search(r"yenilen|qiymet|muddet|nece gun", s) and not re.search(r"legv|dayandir|istemirem|olmasin", s):
        from .dialogue import BY_ID, evidence
        selected = state.get("choice")
        if selected in BY_ID:
            return dict(evidence(selected), _care=True, _advice=True)
    return None


def advise(s, state, account, decision, previous, days, cap, *, read_only_request=False):
    from .dialogue import BY_ID, COMPARE, describe, purchase_prompt, say, wallet_problem
    previous = previous or state.get("advice_active", False)
    if not account or not (read_only_request or requested(s, (decision or {}).get("intent"), previous)):
        return None
    fresh = re.search(r"evvelki .*unut|yeni ehtiyac|(?:ayrica|yeni) (?:secim|tovsiye)|"
                      r"(?:basdan|sifirdan).*(?:sec|tap|tovsiye)", s)
    if fresh or not previous:
        # Product habits belong to this recommendation, while funding limits
        # and explicit renewal restrictions remain binding until changed.
        state.pop("advice_preferences", None)
    periods = set(int(n) * (7 if unit == "hefte" else 1)
                  for n, unit in re.findall(r"\b(\d{1,3}) (gun|hefte)", s))
    if len(periods) > 1 and not re.search(r"evezine|yerine|sehv dedim|yox |deyil|eslinde|indi", s):
        return say("Fərqli müddətlər qeyd etdiniz. Hansı müddəti əsas götürüm?", suggestions=[COMPARE])
    if re.search(r"yenilenmeyen|yenilenmesin|yenilenmesiz|bir defelik|1 defelik|yenilenme\w* istemirem", s):
        state["requires_no_renewal"] = True
        state["topic"] = "pack"
        state.setdefault("advice_preferences", {})["days"] = days
    if state.get("requires_no_renewal"):
        return say("Bu üç əlavə paket avtomatik yenilənir. Onları yenilənmə söndürülmüş halda qoşa bilmirəm. "
                   "Alışdan sonra uyğun qayda ilə yenilənməni dayandırmaq olar. "
                   "28 günlük paketdə AY-, həftəlikdə 2000- mətnini 2525-ə göndərmək və ya *100*00# yığmaq olar. "
                   "Qalıq öz müddətinin sonunadək saxlanır. Ödəniş edilmədi.",
                   "HP-02", "GEN-02", "NET-07", "NET-10")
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
    prefs = state.setdefault("advice_preferences", {})
    # The latest explicitly requested need takes precedence over earlier history.
    volumes, history = usage_values(s)
    if len(volumes) > 1 and not history:
        return say("Hər dövr üçün təxminən neçə GB lazımdır?", suggestions=[COMPARE])
    if volumes:
        prefs["need"] = float(sum(map(Decimal, volumes)) / len(volumes))
        prefs["average"] = len(volumes) > 1
        prefs["rate_days"] = 1 if re.search(r"gunde|her gun", s) else 7 if re.search(r"heftede|her hefte", s) else None
    if days is None and re.search(r"\bayda\b|\bson (?:\w+ )?ay", s):
        days = 28
    if days is not None:
        prefs["days"] = days
    days = prefs.get("days")
    need = prefs.get("need")
    if prefs.get("rate_days"):
        if days is None:
            state["advice_waiting"] = True
            return say("Göstərdiyiniz sərfiyyata əsasən neçə günlük paket hesablayım?")
        need *= days / prefs["rate_days"]
    high = re.search(r"hotspot|video|youtube|tiktok|internet paylas|cox internet", s)
    light = re.search(r"mesaj|yazis|whatsapp|qenaet|en ucuz", s)
    if high or light:
        prefs["high"] = bool(high)
    high = prefs.get("high", False)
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
        estimate = f"Dediyiniz sərfiyyat {days} günə təxminən {need:g} GB edir. " if need and prefs.get("rate_days") else ""
        return say(estimate + "Bildirdiyiniz həcm və müddəti tək əlavə paketlə qarşılamaq olmur. "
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
        op = "hesablanan" if prefs.get("rate_days") else "dediyiniz orta" if prefs.get("average") else "dediyiniz"
        why = f"{op} {float(need):.2f}".rstrip("0").rstrip(".").replace(".", ",") + " GB üçün ən ucuz uyğun seçimdir"
    elif high:
        p = available[-1]
        why = "şərtlərinizə uyğun ən böyük həcmdir"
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
    funding = ("HP-05",) if p["price"] > account["mobile_q"] or state.get("reserve_mobile") else ()
    return say(text + " Paket avtomatik yenilənir. Əsas tarifiniz dəyişmir. Ödəniş edilmədi.", p["id"], "GEN-01", *funding,
               suggestions=[purchase_prompt(p), COMPARE])
