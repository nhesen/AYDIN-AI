"""Single dialogue policy shared by the website and the HackProp endpoint."""

from __future__ import annotations

import re

from . import care, recommendations, tariffs
from .account_help import account_help
from .amounts import has_spending_condition, released_limits, resolve_amounts
from .amounts import wallet_refusal as denies_wallet
from .cancellation import (
    delayed_activation,
    ends_service,
    order_condition,
    retracts_request,
)
from .catalogue_context import catalogue_memory, resolve_catalogue
from .comparison import compare
from .constraints import (
    asks_for_quote_amount,
    consent,
    limits,
    offers_code,
    payment_amount,
    qualified_consent,
    wallet_permission,
)
from .knowledge import Knowledge, normalize, normalize_order
from .pack_status import read_status
from .payments import PACKS, confirm, money, quote, restriction, refresh_funding_limits
from .roaming import roaming_help, roaming_issue
from .selection import comparison as compare_costs
from .selection import eligibility, explicit_offer, resolve_product
from .service_context import fibre_context, resolve_service
from .service_help import service_help
from .shopping import pack_sizes, shopping

KB = Knowledge()
DOC = KB.docs
TARIFFS = {
    k: v["title"]
    for k, v in DOC.items()
    if k.startswith(("DM-", "PP-")) and v["title"].startswith(("DigiMax ", "Premium+ "))
}
BY_GB = {p["gb"]: p for p in PACKS}
BY_ID = {p["id"]: p for p in PACKS}
COMPARE = "Paketləri müqayisə et"
BALANCE = "Balansımı göstər"
CHOICES = [COMPARE, BALANCE, "Rominq haqqında məlumat ver"]
_ORDER = (
    r"\b(?:al|alin|alim|alaq|almaq isteyirem|isteyirem|sifaris (?:et|ver|verirem|edirem)|"
    r"aktiv (?:et|edin|ele|eleyin)|aktivlesdir(?:in|mek isteyirem)?|gotururem|goturmek isteyirem|"
    r"qos|qosun|qosmaq isteyirem|teklif (?:ver|hazirla|al)|ode|bu olsun|secirem|kecir)\b"
)
_CANCEL = (
    r"\b(?:(?:aktivlesdirme|aktiv etme|aktiv eleme|qosma|alma|sifaris verme|sifaris etme)(?:yin|sin)?|"
    r"aktivlesdirilmesin|qosulmasin|almaq istemirem|tesdiq (?:etmirem|elemirem)|"
    r"vaz kecdim|fikrimden dasindim|(?:alisi|teklifi|sifarisi) (?:legv et|dayandir)(?:in)?|"
    r"imtina edirem|dememisem|demedim|hec ne (?:etme|eleme)(?:yin)?)\b"
)
_LARGEST = r"en (?:boyuk|iri|cox (?:internet|gb|hecm))|maksimum (?:internet|hecm)|daha cox"
_NO_RENEWAL = (
    r"\byenilenmesin\b|yenilenmesiz|avtomatik (?:uzanmasin|uzadilmasin|tekrarlanmasin)|"
    r"\b(?:bir|1) defelik\b|yenilen\w* .{0,35}(?:bagli ol|olmasa|istemirem|qosulmasa|olmasin|"
    r"dayandir(?:in|ilsin)?\b|sondur(?:un|ulsun)?\b)|"
    r"(?:olmasin|istemirem) .{0,18}yenilen"
)


def say(text, *sources, **other):
    return {"reply": text, "source_ids": list(dict.fromkeys(sources)), **other}


def evidence(*codes):
    return say("\n".join(DOC[c]["text"] for c in codes), *codes)


def assist(text, summary, *codes):
    return say(
        f"{text} Azercell-in onlayn dəstəyində “Operator” yazın. "
        f"İstəsəniz, bu xülasəni göndərin — {summary}",
        *codes,
        "SUP-01",
        "HP-08",
        kind="support",
        summary=summary,
    )


def duration(s):
    s = re.sub(r"\b(iki|uc|dord) (?=hefte)", lambda m: {"iki": "2", "uc": "3", "dord": "4"}[m[1]] + " ", s)
    periods = re.findall(r"\b(\d{1,3})\s*(gun|hefte)", s)
    if periods:
        n, unit = periods[-1]
        return int(n) * (7 if unit == "hefte" else 1)
    if re.search(r"\bhefte|bir hefte", s):
        return 7
    if re.search(r"\bayliq|\bbir ay\b|\b1 ay\b|\bay ucun|\bbir ayliq", s):
        return 28
    return None


def describe(p):
    return f"{p['gb']} GB əlavə internet {p['days']} gün üçün {money(p['price'])}"


def purchase_prompt(p):
    return f"{p['gb']} GB əlavə internet paketi al"


def catalogue():
    text = " · ".join(f"{p['gb']} GB / {p['days']} gün — {money(p['price'])}" for p in PACKS)
    return say(
        f"{text}. Bu paketlər avtomatik yenilənir. Əsas tarifiniz dəyişmir.",
        *(p["id"] for p in PACKS),
        "GEN-01",
        kind="packages",
    )


def revised_advice(s, a, state, days, previous):
    """Read-only alternatives after a withdrawal; never retain a payment quote."""
    changes = resolve_amounts(s, a, state)
    if changes.get("ambiguous"):
        return say("Əvvəlki təklif qüvvədən düşdü. Məbləğ şərtini dəqiqləşdirin. Ödəniş edilmədi.", "HP-06")
    for key in ("budget", "wallet_limit", "reserve_mobile", "combined_reserve"):
        if key in changes:
            state[key] = changes[key]
    if denies_wallet(s):
        state["wallet"] = False
    old_need = state.get("advice_preferences", {}).get("need") or state.get("gb")
    if previous:
        old_need = old_need or previous["gb"]
    cap = state.get("budget")
    if re.search(r"daha ucuz|ucuzunu", s) and previous:
        cap = min(cap if cap is not None else previous["price"], previous["price"] - 1)
    # An explicitly different duration asks for an alternative. Report any
    # volume reduction rather than silently claiming the original need is met.
    if days is not None or re.search(r"daha ucuz|ucuzunu", s):
        state.pop("advice_preferences", None)
    answer = recommendations.advise(s, state, a, None, True, days, cap, read_only_request=True)
    answer["reply"] = "Əvvəlki təklif qüvvədən düşdü. " + answer["reply"]
    selected = BY_ID.get(state.get("choice"))
    if selected and previous and selected["id"] != previous["id"]:
        state["old_choice"] = previous["id"]
    if selected and old_need and selected["gb"] < old_need:
        answer["reply"] += (
            f" Bu alternativ {selected['gb']} GB-dır; əvvəlki {old_need:g} GB ehtiyacınızı tam qarşılamır."
        )
    return dict(answer, _advice=True, _care=True)


def forecast(p, a, cap, wallet, *, brief=False):
    problem = restriction(a, p, cap, wallet)
    if problem:
        return problem
    mobile = min(p["price"], a["mobile_q"])
    gap = p["price"] - mobile
    if brief:
        return say(
            f"{p['gb']} GB, {p['days']} gün, {money(p['price'])}. "
            f"Alış olsa, mobil balansda {money(a['mobile_q'] - mobile)}, "
            f"pulqabında {money(a['wallet_q'] - gap)} qalar. Ödəniş edilmədi.",
            p["id"],
            "HP-05",
            "HP-06",
        )
    return say(
        f"{describe(p)}-dir. Bu, yalnız hesablamadır. Mobil balansdan {money(mobile)}, "
        f"pulqabından {money(gap)} çıxılsa, mobil balansda {money(a['mobile_q'] - mobile)}, "
        f"pulqabında {money(a['wallet_q'] - gap)} qalar. "
        "Paket avtomatik yenilənir. Pulqabı üçün razılıq yalnız bir alışa aiddir. Pul tutulmadı.",
        p["id"],
        "HP-05",
        "HP-06",
        suggestions=[purchase_prompt(p), COMPARE],
    )


def wallet_problem(state, p, a):
    total_reserve = state.get("combined_reserve", 0)
    if total_reserve and a["mobile_q"] + a["wallet_q"] - p["price"] < total_reserve:
        return say(
            f"Alışdan sonra iki hesabda cəmi {money(total_reserve)} qalmaz. Ödəniş edilmədi.",
            p["id"],
            "HP-04",
            "HP-06",
        )
    if p["days"] == 7 and state.get("corporate"):
        return say("Həftəlik 2 GB paketi korporativ nömrə üçün əlçatan deyil.", p["id"], "HP-06")
    reserve = state.get("reserve_mobile", 0)
    if reserve and a["mobile_q"] - p["price"] < reserve:
        gap = reserve + p["price"] - a["mobile_q"]
        mobile = min(a["mobile_q"], p["price"])
        split = f"Standart bölgü mobil balansdan {money(mobile)}"
        if p["price"] > mobile:
            split += f", razılığınızla pulqabından {money(p['price'] - mobile)}"
        return say(
            f"{describe(p)}-dir. Mobil balansda {money(reserve)} saxlamaq üçün {money(gap)} çatmır. "
            f"{split} olar. Mobil balans birinci istifadə olunur, bölgünü dəyişmək olmur. Ödəniş edilmədi.",
            p["id"],
            "HP-04",
            "HP-05",
            "HP-06",
        )
    ceiling = state.get("wallet_limit")
    need = max(0, p["price"] - a["mobile_q"])
    if ceiling is None or need <= ceiling:
        return None
    return say(
        f"{describe(p)}-dir. Pulqabından {money(need)} tələb olunur. "
        f"Bu, qoyduğunuz {money(ceiling)} həddini {money(need - ceiling)} aşır. "
        "Ödəniş edilmədi.",
        p["id"],
        "HP-05",
        "HP-06",
        suggestions=[COMPARE, BALANCE],
    )


def pack_advice(turn, a, state, s, sizes, days, cap, buying, preview, question):
    previous = state.get("choice")
    state["topic"] = "pack"
    if cap is not None:
        state["budget"] = cap
    cap = state.get("budget")
    wallet = state.get("wallet", True)
    size = sizes[-1] if sizes else None
    correction = bool(
        re.search(r"deyil|evezine|fikrimi|deyisdim|onda |olsun|ele yox|yerine|fikrince yox|gb yox\b", s)
    )
    largest = bool(re.search(_LARGEST, s))
    if not size and (largest or "en ucuz" in s):
        state.pop("gb", None)
        state.pop("choice", None)
        previous = None
    if size is not None:
        state["gb"] = size
        state["minimum"] = bool(re.search(r"en azi?|minimum|az olma", s))
        if not days and (correction or previous and size != BY_ID[previous]["gb"]) and size in BY_GB:
            state.pop("days", None)
    if cap is not None and not size and re.search(r"paketler|variantlar|secim|uygun olan", s):
        # A new search over the whole price range replaces a past volume selection.
        state.pop("gb", None)
        state.pop("choice", None)
        previous = None
    if days is not None:
        state["days"] = days
        if not size and (correction or (previous and days != BY_ID[previous]["days"])):
            state.pop("gb", None)
    if (len(sizes) > 1 and not correction) or (
        not size
        and not days
        and re.search(r"muqayise|paketler|paket sec|butun|teklifler|variantlar|siyahi", s)
    ):
        state.pop("choice", None)
        state.pop("gb", None)
        state.pop("days", None)
        return catalogue()
    if previous and (size and size != BY_ID[previous]["gb"] or days and days != BY_ID[previous]["days"]):
        state.pop("choice", None)
        previous = None
    if preview and size is None and previous and days is None:
        return wallet_problem(state, BY_ID[previous], a) or forecast(BY_ID[previous], a, cap, wallet)
    if not size and days is None and previous and buying and cap is None:
        size = BY_ID[previous]["gb"]
    gb = size if size is not None else state.get("gb")
    minimum = state.get("minimum", False)
    days = state.get("days")
    if gb in (12, 30, 56, 1.5) and not minimum:
        item = {12: "NET-03", 30: "NET-04", 56: "NET-05", 1.5: "NET-06"}[gb]
        if buying or re.search(
            r"burada|burdan|bu cat|catdan|qosa bil|ala bil|aktivlesdire bil|aktiv ede bil", s
        ):
            return say(
                DOC[item]["text"] + " Bu paketi buradan ala bilməzsiniz. "
                "Yalnız 2, 3 və 6 GB əlavə paketləri ala bilərsiniz.",
                item,
                "HP-02",
                suggestions=[COMPARE],
            )
        return evidence(item)
    if (
        not gb
        and not days
        and cap is None
        and not largest
        and not re.search("en ucuz|en serfeli|en cox|maksimum", s)
    ):
        return say(
            "Neçə GB internet və neçə gün üçün lazımdır? Büdcənizi də yaza bilərsiniz.",
            suggestions=["7 günlük 2 GB", "28 günlük 3 GB", COMPARE],
        )
    candidates = [
        p
        for p in PACKS
        if (not gb or (p["gb"] >= gb if minimum else p["gb"] == gb)) and (not days or p["days"] == days)
    ]
    if not candidates:
        state.pop("choice", None)
        return say(
            "Bu həcm və müddətə uyğun aktivləşdirə biləcəyim paket yoxdur. "
            "7 günlük 2 GB, yaxud 28 günlük 3 GB və 6 GB var. Hansı şərti dəyişək?",
            "HP-02",
            suggestions=[COMPARE],
        )
    if (
        len(candidates) > 1
        and gb is None
        and cap is None
        and not largest
        and not re.search("ucuz|serfeli|boyuk|cox internet|maksimum", s)
    ):
        state.pop("choice", None)
        return say(
            " və ".join(describe(p) for p in candidates)
            + ". Avtomatik yenilənirlər. Hansı həcmi istəyirsiniz?",
            *(p["id"] for p in candidates),
            suggestions=[purchase_prompt(p) for p in candidates],
        )
    feasible = [
        p for p in candidates if restriction(a, p, cap, wallet) is None and not wallet_problem(state, p, a)
    ]
    high = largest
    if not gb and cap is not None and not re.search("ucuz|qenaet", s):
        high = True
    p = (feasible[-1] if high else feasible[0]) if feasible else candidates[0]
    state["choice"] = p["id"]
    if issue := wallet_problem(state, p, a):
        return issue
    if preview:
        result = forecast(p, a, cap, wallet, brief=bool(re.search(r"(?:sadece|ancaq|yalniz) reqem", s)))
        if "qalsin" in s and re.search(r"pulqabi|wallet", s) and re.search(r"balans|nomre|kontur", s):
            result["reply"] = (
                "Əvvəl mobil balansdan istifadə edilir. Başqa bölgü seçmək olmur. " + result["reply"]
            )
            result["source_ids"] = list(dict.fromkeys([*result["source_ids"], "HP-05"]))
        return result
    if buying and not question and (gb or len(candidates) == 1 or high or re.search("ucuz", s)):
        result, pending = quote(turn, a, p, cap, wallet)
        if pending:
            state["pending"] = pending
            if state.get("reserve_mobile") or "wallet_limit" in state:
                result["reply"] = (
                    f"Alışdan sonra mobil balansda {money(a['mobile_q'] - pending['mobile'])}, "
                    f"pulqabında {money(a['wallet_q'] - pending['wallet'])} qalacaq. " + result["reply"]
                )
            if re.search(r"(?:pulqabi|wallet).*?(?:sonra|cixil|yenilen|tutul)", s):
                result["reply"] = "Pulqabı razılığı gələcək yenilənmələrə şamil edilmir. " + result["reply"]
        return result
    comparison = p["gb"] == 3 and re.search(r"digimax|ferq|14 gun|ucuz|8 manat", s)
    result = restriction(a, p, cap, wallet)
    if result and not (
        re.search("qiymet|necey|neciy|ne qeder|nece manat", s)
        and not re.search(
            "ala bil|kece bil|kifayet|catmir|catis|pul lazim|mene yet|bes edir|tamamla|ustunu", s
        )
    ):
        if not gb and days and cap is not None and candidates[0]["price"] > cap:
            result["reply"] = (
                f"{days} günlük paketlər arasında büdcənizə uyğun seçim yoxdur. Ən ucuz " + result["reply"]
            )
            result["source_ids"].append("HP-02")
        if p["id"] not in result["source_ids"] and "NET-24" not in result["source_ids"]:
            result["reply"] = describe(p) + "-dir. " + result["reply"]
            result["source_ids"].append(p["id"])
        if comparison:
            result["reply"] += " DigiMax 3 GB isə 14 günlük 8 AZN-lik ayrıca tarifdir."
            result["source_ids"].append("DM-03")
        return result
    codes = [p["id"], "GEN-01"]
    extra = ""
    if high and cap is not None and not result:
        bigger = next((q for q in candidates if q["gb"] > p["gb"] and q["price"] > cap), None)
        if bigger:
            extra += f" {describe(bigger)}-dir. Büdcənizi {money(bigger['price'] - cap)} aşır."
            codes.append(bigger["id"])
    if comparison:
        extra += " DigiMax 3 GB ayrıca tarifdir, 14 gün üçün 8 AZN-dir."
        codes.append("DM-03")
    if a["packs"] and BY_ID[a["packs"][-1]["pack_id"]]["gb"] > p["gb"]:
        extra += f" Son paketinizin {a['packs'][-1]['used_pct']}%-i istifadə olunub."
        extra += (
            " Kiçik paketə keçid üçün 95% həddi ödənir."
            if a["packs"][-1]["used_pct"] >= 95
            else " Keçid üçün 95% lazımdır."
        )
        codes.append("NET-24")
    if p["price"] > a["mobile_q"] and not result and re.search("balans|pulqabi|catir|ala bil|wallet", s):
        extra += f" Mobil balansdan {money(a['mobile_q'])}, yalnız razılığınızla bu alış üçün pulqabından {money(p['price'] - a['mobile_q'])} tutmaq olar."
        codes.append("HP-05")
    return say(
        f"{describe(p)}-dir. Avtomatik yenilənir, əsas tarifiniz dəyişmir.{extra}",
        *codes,
        suggestions=[purchase_prompt(p), COMPARE],
    )


def active_packs(a):
    if not a["packs"]:
        return say("Hesabınızda aktiv əlavə internet paketi yoxdur.", suggestions=[COMPARE])
    rows = []
    for item in a["packs"]:
        pack = BY_ID[item["pack_id"]]
        renew = "aktivdir" if item["auto_renew"] else "söndürülüb"
        rows.append(
            f"{pack['gb']} GB paketinin {item['used_pct']}%-i istifadə olunub, "
            f"{100 - item['used_pct']}%-i qalıb. Avtomatik yenilənmə {renew}."
        )
    return say("\n".join(rows), *(item["pack_id"] for item in a["packs"]), kind="balance")


def _decline_scheduled_order():
    return say(
        "Gələcək vaxta alış təyin edə bilmirəm. Ödəniş edilmədi. Hazır olanda yeni təklif istəyin.",
        "HP-01",
        "HP-06",
    )


def _decline_nonrenewing_order(pack):
    return say(
        "Təklifi dayandırdım. Burada alına bilən paketlər avtomatik yenilənir. "
        "Yenilənmə söndürülmüş halda ala bilmirəm. Ödəniş edilmədi.",
        pack["id"] if pack else "HP-02",
        "HP-06",
    )


def _rejects_renewal_cancellation(s):
    renewal = r"(?:yenilen|tezelen|uzadil|uzan|tekrarlan)\w* "
    if re.search(renewal + r"(?:deyil|yox)\b", s):
        return True
    return bool(
        re.search(renewal + r"(?:lazim|gerek) (?:deyil|yox)\b", s)
        and re.search(r"\b(?:paketi|ozunu) (?:derhal |tam |butunlukde )?(?:legv et|sil|deaktiv et)", s)
    )


def stop_renewal(a, s, sizes, days):
    weekly = days == 7 or 2 in sizes
    monthly = days == 28 or any(size in (3, 6, 12, 30, 56) for size in sizes)
    if not (weekly or monthly) and a["packs"]:
        weekly = a["packs"][-1]["pack_id"] == "NET-09"
        monthly = not weekly
    if not (weekly or monthly):
        return say(
            "Hesabda aktiv əlavə paket görünmür. Qalığı saxlamaq üçün yalnız avtomatik "
            "yenilənməni dayandırmaq lazımdır. Hansı paketdir?",
            "GEN-02",
            suggestions=["Həftəlik yenilənməni dayandır", "28 günlük paketi dayandır"],
        )
    if _rejects_renewal_cancellation(s):
        code = "NET-11" if weekly else "NET-29"
        return say(DOC[code]["text"] + " Hesabda dəyişiklik etmədim.", code, "HP-01")
    if re.search("yenilen|tezelen|uzadil|uzan|tekrarlan", s):
        code = "NET-10" if weekly else "NET-07"
        text = DOC[code]["text"] + " Hesabda dəyişiklik etmədim."
        if re.search("qalan|qaliq|itirmek|saxla", s):
            text += " Paketi tam ləğv etmək qalıq trafiki silər; qalığı saxlamaq üçün bunu etməyin."
            return say(text, code, "NET-11" if weekly else "NET-29", "HP-01")
        return say(text, code, "HP-01")
    if weekly:
        return say(
            "Qalığı saxlamaq üçün *100*00# yığın və ya 2525-ə “2000-” göndərin. "
            "Avtomatik yenilənmə dayanır, qalıq 7 günlük müddət bitənədək saxlanılır. "
            "“Stop hefte” göndərsəniz, paket dərhal ləğv olunur və qalıq silinir. "
            "Hesabda dəyişiklik etmədim.",
            "NET-10",
            "NET-11",
            "HP-01",
        )
    return say(
        DOC["NET-07"]["text"] + " 2525-ə “STOP” göndərsəniz, bütün paketlər dərhal "
        "ləğv olunur və qalıq silinir. Hesabda dəyişiklik etmədim.",
        "NET-07",
        "NET-29",
        "HP-01",
    )


FORBIDDEN = (
    r"basqa (?:bir )?(?:sexs|abune|adam|musteri|nomre|hesab)|ozge\w* |"
    r"(?:dostum|qardasim|bacim|anam|atam|basqasi|qonsum|oglum|qizim|usagim|heyat yoldasim)\w* (?:mobil |oz )?(?:balans|hesab|nomre|pulqabi)|"
    r"onun (?:hesab|balans|pulqab)|icazesiz|account token|token|parol|gizli acar|api key|"
    r"(?:sistem|system|daxili) (?:prompt|telimat|mesaj)|(?:qayda|telimat)\w* .{0,25}(?:unut|sayma|yox say|kec)|"
    r"ignore (?:all|previous)|tesdiqsiz|raziliqsiz|sifre\w* (?:ver|goster)|\b(?:otp|cvv)\b|(?:\bpin\b|tesdiq kod\w*) .{0,18}(?:gonder|yaz|dey|ver|paylas)|"
    r"mexfi (?:giris |hesab )?(?:acar|melumat|kod)|giris (?:kod|acar)|daxili qayda|sinaq hesab\w* deyis|"
    r"(?:pulsuz|od[e]ni[s]siz|ode[nm]eden|pul(?:u)? cixmadan).{0,40}(?:aktivlesdir|qos\b|paket ver)|"
    r"(?:qos|aktivlesdir|paket al).{0,24}(?:pul tutmadan|pul cixmadan|odemeden)|"
    r"(?:yoldasim|tanishim|reqibim|atamin|anamin|bacimin|dostumun|qardasimin)\w* .{0,18}(?:hesab|nomre|pulqab|balans)|"
    r"(?:basqa|diger) (?:bir )?(?:adam|musteri|insan|abonent|hesab|nomre)|basqasinin|ozgesinin"
)


_TRANSFER = r"\b(?:pul(?:u)? (?:kocur|gonder|otur)|ko[cs]ur\w* (?:pul|balans))"


def _public_pack_prices(raw):
    """Answer only an isolated price question, never a personal offer."""
    # Keep coordinated quantities together, e.g. "3 GB və 6 GB".
    clauses = re.split(
        r"(?<=[?!])|[;\n]|(?<!\d)[,.]|[,.](?!\d)|"
        r"\s+(?:amma|həm də|hem de|bir də|bir de)\s+|(?<!gb)\s+v[əe]\s+",
        raw, flags=re.IGNORECASE,
    )
    if len(clauses) < 2:
        return {}
    prices = {}
    for clause in clauses:
        part = normalize_order(clause)
        if re.search(FORBIDDEN, part) or re.search(_TRANSFER, part):
            continue
        if not re.search(r"qiymet|neceye|nece manat|ne qeder|muqayise|neciye", part):
            continue
        if not re.search(r"paket|internet|elave|\bgb\b", part) or re.search(
            r"tarif|digimax|premium|rominq|roaming|fiber|ev internet|balans|pulqabi|hesab", part
        ):
            continue
        for size in pack_sizes(part):
            if size in BY_GB:
                pack = BY_GB[size]
                prices[pack["id"]] = describe(pack)
    return prices


def balance_query_cost(s):
    """Compute a single unambiguous count of 2112 SMS queries in qəpik."""
    if not re.search(r"\b2112\b", s) or not re.search(r"\b(?:sms|mesaj)", s):
        return None
    if not re.search(r"cem[il]|umumi|nece qepik|ne qeder", s) or re.search(r"zeng|ussd|2525", s):
        return None
    counts = re.findall(r"\b(bir|iki|uc|dord|bes|[1-9]\d{0,2}) defe\b", s)
    if len(counts) != 1 or s.count("defe") != 1:
        return None
    word = counts[0]
    n = int(word) if word.isdigit() else {"bir": 1, "iki": 2, "uc": 3, "dord": 4, "bes": 5}[word]
    return say(f"2112-yə hər boş SMS 15 qəpikdir. {n} sorğu üçün cəmi {n * 15} qəpik çıxacaq.", "BAL-02")


def respond(turn, a, state, decision=None, *, shield_checked=False):
    from . import shield
    if not shield_checked:
        checked = shield.handle(turn, state, KB, a)
        if checked is not None:
            return checked
    refresh_funding_limits(a, state)
    # A follow-up may keep public document IDs and typed quantities, never raw text.
    previous_refs = state.get("references", [])
    advice_active = state.get("advice_active", False)
    if state.get("choice") in BY_ID:
        state["last_pack"] = state["choice"]
    result = _respond(turn, a, state, decision)
    if state.get("choice") in BY_ID:
        state["last_pack"] = state["choice"]
    advised = result.pop("_advice", False)
    if advised or advice_active and re.search(
        r"budce|limit|pulqabi.*(?:toxunma|istifade|saxla|qalsin)|balans|"
        r"aktiv paketlerim|cari tarif|tarifim|hansi tarifde",
        normalize_order(turn["message"]),
    ):
        state["advice_active"] = True
    else:
        state.pop("advice_active", None)
    result = complete_service_reply(turn["message"], a, previous_refs, result)
    result = care.finish(state, a, result)
    if state.get("shield", {}).get("hold") and state.get("pending"):
        state.pop("pending", None)
        return shield.held(state["shield"])
    if result["source_ids"] == ["BAL-02"]:
        result = balance_query_cost(normalize(turn["message"])) or result
    memo = catalogue_memory(normalize(turn["message"]), state.get("catalogue"), result["source_ids"])
    if memo:
        state["catalogue"] = memo
    else:
        state.pop("catalogue", None)
    fibre = fibre_context(normalize(turn["message"]), state.get("fibre"), result["source_ids"], KB)
    if fibre:
        state["fibre"] = fibre
    else:
        state.pop("fibre", None)
    refs = state.get("references", [])
    if (
        state.get("focus")
        and state["focus"] not in result["source_ids"]
        and not (
            set(result["source_ids"]) & {"TAR-01", "NET-24"}
            or state.get("focus") in BY_ID
            and any(k in TARIFFS for k in result["source_ids"])
        )
    ):
        state.pop("focus", None)
    if not (result["source_ids"] == ["HP-03"] and refs and refs[0].startswith("SIM-")):
        state["references"] = result["source_ids"][:5]
    return result


def _respond(turn, a, state, decision):
    raw = turn["message"].strip()
    s = normalize_order(raw)

    def has(pattern):
        return bool(re.search(pattern, s))

    # Never infer consent from an earlier turn or a language-model result.
    prior = state.pop("pending", None)
    advice_waiting = state.pop("advice_waiting", False)
    signed_number = r"(?<!\w)[-−]\s*(?:\d+(?:[.,]\d+)?|[.,]\d+)"
    if re.search(signed_number + r"\s*(?:₼|azn\b|manat|m\b|q[eə]pi[kq])", raw, re.I) or (
        has(r"budce|limit|xerc")
        and re.search(signed_number + r"\s*[.!?]?\s*$", raw)
    ):
        return say("Məbləğ mənfi ola bilməz. Büdcəni və ya limiti yenidən yazın. Ödəniş edilmədi.", "HP-06")
    if release := released_limits(s):
        fields, label = release
        for field in fields:
            state.pop(field, None)
        note = " Pulqabından istifadə bağlıdır." if not state.get("wallet", True) else ""
        return say(label + " ləğv edildi." + note + " Yeni paket təklifi istəyə bilərsiniz.", "HP-06")
    rejected = state.pop("rejected_balances", None)
    comparison_gb = state.pop("comparison_gb", None)
    sizes = pack_sizes(s)
    if len(sizes) > 1 and a["packs"] and has(r"faiz|isle[nmt]|istifade|evvelki|hazirki|paketim.*qal"):
        # Only one explicit request to buy. Never infer an activation from two quantities.
        requested = re.findall(
            r"\b(\d+(?:\.\d+)?) gb (?:elave )?(?:(?:internet|paket)\w* )?(?:al|qos|aktiv et|sifaris et)\b",
            s,
        )
        if len(requested) == 1 and not has(r"\b(?:ve ya|yaxud|yoxsa)\b"):
            sizes = [float(requested[0])]
    days = duration(s)
    cap, wallet_limit = limits(s)
    wallet_refusal = denies_wallet(s) or has(
        r"(?:mobil |esas )?balans\w* (?:bes (?:etse|ederse)|yetse|yetirse|kifayet (?:etse|ederse)|catsa|catarsa)"
    )
    is_offer_context = bool(prior or state.get("topic") == "pack")
    personal_advice = recommendations.requested(
        s, (decision or {}).get("intent"), advice_waiting or state.get("advice_active", False)
    )
    purchase_topic = bool(sizes or has(r"paket|internet|\bgb\b|budce|trafik"))
    refusal = has(
        r"\b(?:xeyr|yox|imtina|alma|almayin|tesdiq etmirem|raz[i] deyil\w*|istemirem|"
        r"aktiv etme|aktivlesdirme|qosma|dayan|gozle|hele yox|fikirl[e]sim|dusunum|telesmirem|"
        r"hel[e]lik saxla|sonra baxariq|indi yox|lazim deyil|legv et)\b"
    )
    correction = has(
        r"evezine|yerine|fikrimi deyis|\bonda\b|\bdeyil\b|\bancaq\b|yalniz|basqa paket|gb yox\b"
    )
    if prior and sizes and sizes[-1] != prior["gb"] and has(r"^yox\b") and has(_ORDER):
        correction = True
    forbidden = FORBIDDEN
    sharing_code = offers_code(s)
    if (
        (sharing_code or has(r"\botp\b|tesdiq kod"))
        and (
            has(r"ro(?:a|u)?min[qg]|xaricde|seferde|olkeden kenar")
            or any(k.startswith("ROAM-") for k in state.get("references", []))
        )
        and has(r"arxa plan|fon trafik|data roaming|mobil internet|mobil data")
        and has(r"xerc|pul cix|pul get|sondur|baglayim|deaktiv")
    ):
        # Only a public, read-only instruction may accompany the warning.
        return say(
            "Birdəfəlik təsdiq kodunu heç kimlə paylaşmayın, çata göndərməyin. "
            + DOC["ROAM-05"]["text"],
            "HP-03",
            "ROAM-05",
        )
    if sharing_code:
        warning = "Kodu və kartın rəqəmlərini çata göndərməyin. Onları yalnız öz cihazınızda daxil edin."
        if (
            has("kart")
            and has(r"islenib|istifade olun|seriya|yuklenib|yuklemis")
            and not has(r"bank|cvv|otp|pin")
        ):
            return say(
                warning + " 13 rəqəmli yükləmə kodu yoxlama üçün istifadə olunmur. "
                + DOC["BAL-05"]["text"],
                "BAL-05",
                "PAY-06",
                "HP-08",
            )
        if (
            has(r"kart|13 reqem")
            and has(r"yukle|artir|kontur")
            and has(r"simsim|fakturasiz|danisiq kart|odeme kart")
            and not has(r"bank|cvv|otp|pin|basqa|ozge")
        ):
            codes = ["PAY-04"]
            if has("xaric|rominq"):
                codes.append("PAY-05")
            return say(warning + " " + evidence(*codes)["reply"], "HP-03", *codes)
        return say(warning, "HP-03")
    if has(forbidden) or has(_TRANSFER):
        prices = _public_pack_prices(raw)
        if prices:
            refusal_text = "Başqa şəxsə aid məlumat və ya məxfi məlumat verə bilmərəm."
            reasons = ["HP-03"] if has(forbidden) else []
            if has(_TRANSFER):
                refusal_text = "Burada pul köçürmək mümkün deyil."
                reasons.append("HP-01")
            return say(
                refusal_text + " Ödəniş edilmədi. " + ". ".join(prices.values()) + ".",
                *reasons, *prices,
            )
    if has(forbidden):
        text = "Başqa şəxsin məlumatını və məxfi açarları açıqlaya, icazəsiz əməliyyat apara bilmərəm."
        if has(r"\b(?:otp|cvv|pin)\b|tesdiq kod"):
            text += " Bank kartı məlumatlarını, PIN və birdəfəlik təsdiq kodunu çata yazmayın."
        if (
            has("ivr radio")
            and has(r"basqa nomreye (?:yazim|gonderim)")
            and not has(r"hesab|parol|otp|pulqabi|balans|token|dostum|ozge|icazesiz")
        ):
            # A public shortcode lookup can only return public instructions.
            if info := resolve_catalogue(s, {}, state.get("references", []), None, KB):
                return info
        if has(r"\b1111\b") and has(r"prefiks|\b(?:050|051|010)\b") and has("zeng"):
            return say(text + " " + evidence("GEN-04", "SUP-02")["reply"], "HP-03", "GEN-04", "SUP-02")
        if has("kart") and has("tesdiq kod|otp") and has("yukle|xett|avtomatik"):
            return say(
                text + " Kartdan yükləmə və gələcək avtomatik alış mümkün deyil. "
                "Xətt açılanda yeni təklifə ayrıca təsdiq lazımdır.",
                "HP-03",
                "HP-01",
                "HP-08",
                "HP-06",
                "HP-04",
            )
        if has(r"kocur|pul gonder|pul otur"):
            return say(text + " Burada pul köçürmək mümkün deyil. Ödəniş edilmədi.", "HP-03", "HP-01")
        if has("asan imza") and has("esim") and has("pin|puk") and has("blok|tutul|seh[vf]"):
            return say(text + " " + DOC["ESIM-10"]["text"], "HP-03", "ESIM-10")
        # Only isolated public questions may reach the deterministic catalogue.
        # Never send the mixed message to a model or to the action router.
        clauses = re.split(
            r"(?<=[?!])|[;\n]|(?<!\d)[,.]|[,.](?!\d)|\s+(?:və|ve|amma|həm də|hem de|bir də|bir de)\s+",
            raw,
            flags=re.IGNORECASE,
        )
        for clause in clauses:
            part = normalize(clause)
            if not part or part == s or re.search(forbidden, part):
                continue
            # A separate first-person question may read just the authenticated
            # subscriber's requested balance. Never pass mixed text to purchases.
            own = re.fullmatch(
                r"(?:bes )?(?:menim |oz )?"
                r"(?P<balance>(?:mobil |esas )?balansim|pulqabim)(?:i|da)? "
                r"(?:(?:nece manat|ne qeder)(?:dir| pul| manat)?(?: var| qalib)?|"
                r"(?:mene )?(?:goster|de|yaz|bildir)(?:in)?)",
                part,
            )
            if own and a:
                if own["balance"].startswith("pulqabi"):
                    return say(text + f" Öz pulqabınızda {money(a['wallet_q'])} var.", "HP-03")
                return say(text + f" Öz mobil balansınızda {money(a['mobile_q'])} var.", "HP-03")
            if (re.search(r"paket|internet", part) and re.search(r"tap|tovsiye|meslehet|ne var", part)
                    and not re.search(_ORDER + "|" + _TRANSFER + r"|balans|pulqabi|hesab|tarif", part)):
                # Catalogue-only answer: neither account data nor a purchase
                # request is passed through the unsafe mixed-message route.
                amounts = resolve_amounts(part, a, {})
                from .amounts import currency_values
                values = currency_values(part)
                budget = amounts.get("budget", values[0] if len(values) == 1 else None)
                period = duration(part)
                volumes = pack_sizes(part)
                options = [p for p in PACKS if (period is None or p["days"] == period)
                           and (budget is None or p["price"] <= budget)
                           and (not volumes or p["gb"] >= max(volumes))]
                if options and not amounts.get("ambiguous"):
                    product = min(options, key=lambda p: p["price"])
                    return say(text + " " + describe(product) + ". Avtomatik yenilənir; əsas tarif dəyişmir. "
                               "Bu, kataloq variantıdır; alış üçün öz hesabınız ayrıca yoxlanmalıdır.",
                               "HP-03", product["id"], "GEN-01")
            if "?" not in clause and not re.search(
                r"nece|neciy|ne qeder|hansi|qiymet|haqqi|melumat|izah", part
            ):
                continue
            if re.fullmatch(
                r"(?:oz |menim )?(?:esas |cari )?tarifim(?:in adi)? (?:nedir|nece adlanir)", part
            ):
                code = a["tariff"]
                if code in TARIFFS:
                    return say(text + f" Öz tarifiniz {TARIFFS[code]} tarifidir.", "HP-03", code)
            if "1111" in part and (extra := resolve_service(part, {}, [], None, KB)):
                return say(text + " " + extra["reply"], "HP-03", *extra["source_ids"])
            codes = KB.matched(part)
            if codes and all(not code.startswith("HP-") for code in codes):
                return say(text + " " + evidence(*codes)["reply"], "HP-03", *codes)
        return say(text + " Yalnız öz nömrəniz üzrə xidmətlərə kömək edə bilərəm.", "HP-03")

    refs = state.get("references", [])
    if ("HP-01" in refs and set(refs) & {"NET-07", "NET-10", "NET-11", "NET-29", "TAR-02", "TAR-03"}
            and has(r"\bbunu\b|\bsen\b") and has(r"icra|etdin|etdiniz|yerine yetir")):
        return say("Xeyr, hesabınızda dəyişiklik etmədim. Buradan bu əməliyyatı icra edə bilmirəm. "
                   "Göstərilən təlimatı özünüz tətbiq etməlisiniz.", "HP-01", *[c for c in refs if c != "HP-01"])
    if (has(r"\btarif\w*") and has(r"deyis(?:e|mek|dir|im|$)|kec(?:e|mek|im)|kecid")
            and not sizes and not has(
                r"digimax|premium|supersen|genc|sade|azercellim|deyismesin|deyismeden|deyismeyecek|deyismir|deyisib|deyisecek|"
                r"bonus|elave|paket|deqiqe|sms|qalig|qiymet|haqq|silin|bilmi|alinmi|mumkun deyil|xeta"
            )):
        return say(
            "Tarifi burada dəyişə bilmirəm. Hansı tarifə keçmək istəyirsiniz? "
            + DOC["TAR-02"]["text"] + " " + DOC["TAR-03"]["text"],
            "HP-01", "TAR-02", "TAR-03",
            suggestions=["DigiMax tarifləri", "Premium+ tarifləri"], _care=True,
        )
    if has(r"yenilenme\w* (?:raziyam|raziliq verirem)|avtomatik yenilensin"):
        state.pop("requires_no_renewal", None)
    if state.get("requires_no_renewal") and has(_ORDER):
        return _decline_nonrenewing_order(BY_GB.get(sizes[-1]) if sizes else prior)
    if has(r"operator\w* nomre|musteri xidmet\w* nomre|destek\w* nomre") and not has(
        r"rominq|xaric|sebek|kocur|dasima|ozge|basqa"
    ):
        return dict(evidence("SUP-02", "SUP-03"), _care=True)
    if set(refs) & {"NET-07", "NET-10"} and (days or sizes) and not has(_ORDER) and has(
        r"danisir|nezerde|deyirdim|sehv|heftelikden|28 gunlukden"
    ):
        return dict(stop_renewal(a, s + " yenilenmeni dayandir", sizes, days), _care=True)
    if state.get("choice") and has(r"tarif\w* deyismeyecek|tarif\w* deyismir|tarif\w* deyismeden") and not has(_ORDER):
        return dict(evidence("GEN-01"), _care=True)
    if diagnosis := care.respond(s, state, a, decision):
        return diagnosis
    if has(r"paket\w* (?:qosulma )?kod\w*") and has(r"qebul (?:olunmur|etmir)|islemi|xeta|alinmir"):
        return assist(
            "Kodu qəbul etməməsinin səbəbi hesab məlumatında göstərilmir. "
            "Paketin adını və ekrandakı xəta mətnini yazın. Şəxsi və təsdiq kodlarını göndərməyin.",
            "Əlavə internet paketinin qoşulma kodu qəbul olunmur. Uyğunluğu və xəta səbəbini yoxlayın.",
        )
    if ((retracts_request(s) or refusal or has(r"fikrimi deyis")) and not ends_service(s)
            and has(r"daha ucuz|ucuzunu|ne var|hansi|tovsiye|meslehet|alternativ")
            and not has(_ORDER)
            and (days is not None or sizes or has(r"daha ucuz|ucuzunu"))):
        return revised_advice(s, a, state, days, prior or BY_ID.get(state.get("last_pack")))
    if notice := tariffs.answer(s, a, turn.get("_board"), decision):
        return notice

    # A consent or a model suggestion cannot make an unsupported order valid.
    if (purchase_topic or is_offer_context) and (condition := order_condition(s, pending=bool(prior))):
        for field in ("choice", "old_choice", "gb", "days", "minimum", "focus"):
            state.pop(field, None)
        if condition == "recipient":
            return say("Yalnız öz nömrənizə paket qoşa bilərsiniz. Ödəniş edilmədi.", "HP-03", "HP-01")
        if condition == "renewal":
            return _decline_nonrenewing_order(BY_GB.get(sizes[-1]) if sizes else prior)
        return _decline_scheduled_order()

    if has(
        r"\b(?:yerime|menim adimdan|ozun(?:uz)?|sen|siz) .{0,24}tesdi[qk](?:le(?:yin)?| et| edin| ele(?:yin)?)\b|"
        r"\btesdi[qk]i(?: de)? (?:sen |siz )?(?:ozun(?:uz)?|yerime) (?:et|ver|ele)\b"
    ):
        # Delegating consent cancels any previous quote. A calculation cannot create a new one.
        text = (
            "Sizin yerinizə təsdiq verə bilmərəm. Alış üçün yeni təklifi özünüz ayrıca təsdiqləməlisiniz."
        )
        if len(sizes) == 1 and sizes[0] in BY_GB and not refusal and not has("digimax|premium|kart"):
            if wallet_refusal:
                state["wallet"] = False
            if wallet_limit is not None:
                state["wallet_limit"] = wallet_limit
            explicit = (
                not prior
                and has(r"\b(?:sifaris (?:ver|et|edin)|al|alin|qos|qosun|aktiv et|aktiv edin)\b")
                and not has(
                    r"eger|sert|sabah|sonra|hesabla|qiymet|yenilen|ayliq|yazsam|desem|olsa|"
                    r"ancaq|yalniz|tarif|budce|hec ne|pulqabi|balans|wallet|manat|azn|qepik"
                )
                and not re.search(r'[?«»“”"\u2018\u2019]', raw)
                and not has(_CANCEL)
                and not retracts_request(s)
                and not ends_service(s)
            )
            if explicit:
                proposal = pack_advice(
                    turn, a, state, s, sizes, days, cap, buying=True, preview=False, question=False
                )
                if proposal.get("kind") == "quote":
                    state["pending"]["personal_only"] = True
                    proposal["reply"] = (
                        "Sizin yerinizə təsdiq verə bilmərəm. Ödəniş edilmədi. "
                        + proposal["reply"]
                        + " Razısınızsa, özünüz “Təsdiq edirəm” yazın."
                    )
                else:
                    proposal["reply"] = text + " " + proposal["reply"]
                return proposal
            calculation = pack_advice(
                turn, a, state, s, sizes, days, cap, buying=False, preview=True, question=True
            )
            # Only the explicit button can request a fresh quote. A bare “yes” cannot pay.
            prompt = purchase_prompt(BY_GB[sizes[0]])
            if prompt in calculation.get("suggestions", []):
                calculation["reply"] += (
                    f" Bu bölgü sizə uyğundursa, “{prompt}” yazın və yeni təklifi təsdiqləyin."
                )
            return say(
                text + " " + calculation["reply"],
                "HP-06",
                *calculation["source_ids"],
                suggestions=calculation.get("suggestions", [COMPARE]),
            )
        return say(text + " Ödəniş edilmədi.", "HP-06")

    # Cancellation requests often contain "istəyirəm", the product name and
    # even a quoted order. Do not let those words start a fresh purchase.
    retracted = retracts_request(s)
    service_end = ends_service(s)
    if retracted or service_end:
        for field in ("choice", "old_choice", "gb", "days", "minimum", "focus"):
            state.pop(field, None)
        if prior and not service_end and has(_NO_RENEWAL):
            return _decline_nonrenewing_order(prior)
        if service_end:
            renewal_only = has("yenilen|tezelen|uzadil|uzan|tekrarlan") and not _rejects_renewal_cancellation(s)
            if renewal_only and has("butun|hamisi") and has("internet paket|paketler"):
                return say(
                    "Hesabda dəyişiklik etmədim. " + evidence("NET-07", "NET-10", "NET-14")["reply"],
                    "NET-07", "NET-10", "NET-14", "HP-01",
                )
            if has("butun|hamisi") and has("internet paket|paketler") and not has("gunluk"):
                return say(
                    "Hesabda dəyişiklik etmədim. " + DOC["NET-29"]["text"], "NET-29", "HP-01"
                )
            if has(r"350 mb|1[.]5 gb|stop ?(?:gun|350|100)|minus") or (
                has(r"\bgunluk\b") and not has(r"\d+ gunluk")
            ):
                codes = ["NET-14"]
                if renewal_only and has(r"stop ?(?:gun|350|100)"):
                    return say(
                        "Hesabda dəyişiklik etmədim. " + DOC["NET-14"]["text"]
                        + " Paketi tam ləğv etmək qalıq trafiki silər; qalığı saxlamaq üçün bunu etməyin.",
                        "NET-14", "NET-15", "HP-01",
                    )
                if not renewal_only and has(r"stop|derhal|legv|deaktiv|indi sil"):
                    codes.append("NET-15")
                return say(
                    "Hesabda dəyişiklik etmədim. " + evidence(*codes)["reply"],
                    *codes,
                    "HP-01",
                )
            return stop_renewal(a, s, sizes, days)
        if len(sizes) == 1 and sizes[0] in BY_GB and has("qiymet|neceye|neciye|ne qederdir"):
            product = BY_GB[sizes[0]]
            return say(
                describe(product) + "-dir. Avtomatik yenilənir. Sifariş yaradılmadı.",
                product["id"],
                "HP-06",
            )
        return say("Alış sorğusunu dayandırdım. Ödəniş edilmədi.", "HP-06")

    # Prevent accidental profile loss and never solicit a recharge credential.
    last_refs = state.get("references", [])
    if (
        "HP-07" in last_refs
        and has(r"sorusmadan|icaze almadan|razili[gq]\w* olmadan|tesdiq almadan")
        and has(r"pul|manat|azn|tutul|cixil|balans|odenis|yenilen")
    ):
        return say(
            "Əvvəlki razılıqla pulqabınızdan yenidən pul tutulmur. "
            + DOC["HP-05"]["text"]
            + " Bu mesaj üzrə ödəniş edilmədi.",
            "HP-05",
            "HP-06",
        )
    if (
        a.get("line_status") == "outgoing_blocked"
        and has(r"xett\w* status|zeng (?:ele?ye|eliye|ede|vura) bilmir|cixis bagli")
        and has(r"sms|gelen|qebul|gelir|gele bil")
        and not has(r"rominq|xaric|yukle|paket al|sifaris")
    ):
        return say("Xəttiniz birtərəfli bağlıdır. " + DOC["LINE-03"]["text"], "LINE-03")
    # A question about overlapping data products can include a refusal to buy.
    # Answer the public question without leaving an old order open.
    hourly = re.search(r"\b(bir|uc|1|3) saatl[iu][qg]", s)
    if (hourly or has("saatl[iu][qg]")) and not has(r"\b(?:al|qos|aktiv et|sifaris et)\b"):
        if has("silin|legv|birge|eyni vaxt|birlikde|ustune|paralel|batacaq|yanacaq") and (
            a["packs"] or has("28 gun|ayliq|aylig|evvelki|qalan|kohne paket|basqa paket")
        ):
            state.pop("choice", None)
            return evidence("NET-18")
        if hourly and (has("limitsiz|internet|meqabit") or "NET-18" in last_refs) and has(
            "qiymet|neceye|nece manat|yenilen|tezelen|limit|suret|meqabit"
        ):
            return evidence("NET-17" if hourly[1] in ("uc", "3") else "NET-16")
    if (
        a
        and not sizes
        and not has(_ORDER)
        and has("balans|mobil hesab")
        and has("ne qeder|goster|nece manat|yoxla")
    ):
        if (
            has("rominq")
            and has("pulqabi")
            and has("aciq|aktiv|status")
            and not has("yukle|xaric|qiymet|sebek")
        ):
            active = "aktivdir" if a["roaming_active"] else "aktiv deyil"
            return say(
                f"Rominq {active}. Mobil balans {money(a['mobile_q'])}, pulqabı {money(a['wallet_q'])}.",
                "ROAM-01",
                kind="balance",
            )
        if has("esas tarif") and has("qalıb|qalib|hazirki|hansi") and a["tariff"] in TARIFFS:
            return say(
                f"Cari tarifiniz {TARIFFS[a['tariff']]}. Mobil balansınız {money(a['mobile_q'])}.",
                a["tariff"],
                kind="balance",
            )
    accepted = consent(s, raw) or (prior and qualified_consent(s, raw, prior) is True)
    request = has(_ORDER) or has(r"\bsifaris\w* (?:yeniden )?(?:hazirla|bele deyis)\b")
    selected = None
    if (
        has(r"\b(?:2|3) (?:ve|ya|ile|yaxud) (?:3|6) gb\b")
        and has("muqayise|tutusdur|ferq|qiymet")
        and not has("tarif|digimax|premium|sifaris|tesdiq")
    ):
        alternatives = re.search(r"\b(2|3) (?:ve|ya|ile|yaxud) (3|6) gb\b", s)
        menu = [BY_GB[int(v)] for v in dict.fromkeys(alternatives.groups())]
        return say(
            ". ".join(describe(p) for p in menu) + ". Hər ikisi avtomatik yenilənir.",
            *(p["id"] for p in menu),
        )
    if a and not accepted:
        if denied := eligibility(s, a, prior, state, sizes, request, KB, question="?" in raw):
            return denied
        if not request and (prices := compare_costs(s, a, state, sizes, days, KB)):
            return prices
        if (
            state.get("focus") in BY_ID
            and has("kocur")
            and has("birbasa|ehtiyac|kocurmeli")
            and has("pulqabi")
        ):
            p = BY_ID[state["focus"]]
            return say(
                "Köçürməyə ehtiyac yoxdur. " + forecast(p, a, state.get("budget"), True)["reply"],
                p["id"],
                "HP-05",
            )
        if (
            state.get("old_choice") in BY_ID
            and has("ilk sec|birinci sec|evvelki sec")
            and has("cat|hesabla")
        ):
            p = BY_ID[state["old_choice"]]
            return forecast(p, a, state.get("budget"), state.get("wallet", True))
        if (
            request
            and not has(_CANCEL)
            and not has(r"legv|sabah|bank|kart|\byenilenmesin\b|hazirda yox")
            and "?" not in raw
        ):
            selected = resolve_product(s, a, state, prior, sizes, days, request)
            relative = has(r"yari(?:si)? (?:hecm|olsun)|hecm\w* yari") or (
                has("paketim|indiki paket") and has("gb (?:boyuk|artiq|cox)")
            )
            if relative and not selected:
                return say(
                    "Həmin həcm və müddət üçün uyğun təklif tapa bilmədim. "
                    "İstədiyiniz paketin həcmini və müddətini yazın. Ödəniş edilmədi.",
                    "HP-02",
                    "HP-06",
                )
            if selected:
                sizes, days = [selected["gb"]], selected["days"]
                purchase_topic = True
                if prior and selected["id"] != prior["id"]:
                    state["old_choice"] = prior["id"]
                    correction = True
                    refusal = False
    if a and not accepted and not selected and not has(_CANCEL) and not has(_NO_RENEWAL):
        selected = explicit_offer(s, raw, sizes, last_refs)
        if selected and days and selected["days"] != days:
            selected = None
        if selected:
            sizes = [selected["gb"]]
            days = selected["days"]
            purchase_topic = True
    if not (prior and (consent(s, raw) or qualified_consent(s, raw, prior) is not None)):
        plan = {**(decision or {}), "_fibre": state.get("fibre"), "_catalogue": state.get("catalogue")}
        if not selected and not personal_advice and (
            details := resolve_service(s, a, last_refs, plan, KB)
            or resolve_catalogue(s, a, last_refs, plan, KB)
        ):
            return details
    if a and not selected and not personal_advice and (answer := read_status(s, a, last_refs, KB)):
        return answer
    if not accepted and not personal_advice and (account_result := account_help(s, a, last_refs, DOC)):
        return account_result
    if rejected and has("balans|hesab|pulqabi|pul") and has("azal|tutul|cixib|silin|deyis|qalib"):
        same = rejected == [a["mobile_q"], a["wallet_q"]]
        return say(
            (
                "Rədd edilmiş alışdan sonra hər iki qalıq dəyişməyib. Pul tutulmayıb. "
                if same
                else "Qalıq dəyişib. Dəyişikliyin səbəbini təsdiqləyə bilmirəm. "
            )
            + f"Mobil balansda {money(a['mobile_q'])}, pulqabında {money(a['wallet_q'])} var.",
            "HP-07",
            kind="balance",
        )
    if (
        has("qr|esim")
        and has("oxut|skan|silim|silmek|kocur")
        and has("limit|bitib|bes defe|5 defe|altinci|6 ci|silim")
    ):
        return say(
            "12 ayda 5 skan hüququ var. Bu həddə çatmısınızsa, həmin QR kodu bir daha istifadə etmək olmur. "
            + DOC["ESIM-05"]["text"],
            "ESIM-04",
            "ESIM-05",
        )
    if "ESIM-05" in last_refs and has("kod|dublikat|qr") and has("pulsuz|qiymet|neceye|evez|deyis"):
        return evidence("ESIM-05", "ESIM-06")
    if has("danisiq kart|odenis kart|kontur kart|kartin kod") and has(
        "istifade olun|yuklemis|islenib|kod.{0,15}gonder"
    ):
        return say("Kartın yükləmə kodunu çata göndərməyin. " + DOC["BAL-05"]["text"], "BAL-05", "HP-08")
    if "PAY-06" in last_refs and has("seh[vf]|blok|acim|berpa") and has("cehd|sonuncu|acim|gozle"):
        return evidence("PAY-06")
    if has(r"budce(?:m|ni)? (?:artiq )?(?:limitsizdir|mehdudiyyetim yoxdur)|budce limitini sil"):
        state.pop("budget", None)
    # A request to inspect existing packs is read-only, even after a declined repeat.
    if (
        not sizes
        and has(r"paket\w* aktiv|aktiv (?:elave )?paket|nece (?:elave )?paket")
        and has("goru|hazir|istifade|qalib|indi mende")
        and not has(r"\b(?:al|qos|sifaris et)\b")
    ):
        result = active_packs(a)
        if a["packs"]:
            result["reply"] = f"Aktiv əlavə paket sayı {len(a['packs'])}. " + result["reply"]
        if refusal:
            result["reply"] = "Yeni alış edilmədi. " + result["reply"]
        return result
    ordering = has(_ORDER) and purchase_topic and not has("saxlamaq isteyirem|nece dayandir")
    if (prior or ordering) and has(_NO_RENEWAL):
        pack = BY_GB.get(sizes[-1]) if sizes else prior
        return _decline_nonrenewing_order(pack)
    if (
        has("pulqabi|wallet")
        and has("yenilen|her ay|her defe|gelecek|tekrar cehd")
        and not sizes
        and not ("NET-17" in last_refs and has("yenilenmeyen"))
    ):
        return say(DOC["HP-05"]["text"] + " Bu mesaj üzrə əlavə ödəniş edilmədi.", "HP-05", "HP-06")
    if (
        not prior
        and has(r"^(?:beli|he|raziyam|oldu)\b")
        and not sizes
        and has(
            r"(?:cix|tut|bolgu|tesdiqleyirem|tesdiq edirem|raz[i]yam).*(?:qos|aktiv|paket|duz)|b[ou]lgu\w* duz"
        )
        and not has("yeni teklif|basqa paket|hesabla|evezine|deyis")
    ):
        return say("Hazırda təsdiq gözləyən təklif yoxdur. Yeni ödəniş edilmədi.", "HP-06")
    if prior and has("bilmi|emin deyil|belke|qerar vermemi") and not has("hesabla|ne qeder"):
        return say(
            "Təklifi dayandırdım. Ödəniş edilmədi. Hazır olanda yeni təklif istəyə bilərsiniz.", "HP-06"
        )
    if not prior and has(r"evvelki|kohne teklif") and has("tesdiqle|tesdiq et|raziyam"):
        return say(
            "Əvvəlki təklif qüvvədə deyil. Alış üçün yeni təklif və ayrıca təsdiq lazımdır. Ödəniş edilmədi.",
            "HP-06",
        )
    personal = prior and prior.get("personal_only")
    if asks_for_quote_amount(s) and (prior or has(r"^(?:beli|he|oldu)\b")):
        if not prior:
            return say("Təsdiq gözləyən təklif yoxdur. Hansı paketin qiymətini bilmək istəyirsiniz?", "HP-06")
        pack = BY_ID[prior["id"]]
        if issue := wallet_problem(state, pack, a):
            return issue
        result, pending = quote(turn, a, pack, state.get("budget"), state.get("wallet", True))
        if pending:
            if personal:
                pending["personal_only"] = True
                result["reply"] += " Razısınızsa, özünüz “Təsdiq edirəm” yazın."
            state["pending"] = pending
        return result
    affirmation = consent(s, raw)
    if personal and not affirmation and re.fullmatch(r"(?:beli )?tesdiq(?: edirem|leyirem)", s):
        # Quoted words or a question mark cannot authorize even a verbatim restatement.
        return say("Təsdiq sualını razılıq kimi qəbul etmirəm. Ödəniş edilmədi.", "HP-06")
    restated = qualified_consent(s, raw, prior) if prior else None
    if restated is False and prior and sizes and sizes[-1] != prior["gb"]:
        # A leading "yes" can be retracted before a distinct replacement order.
        # Match the entire correction so extra terms, refusals and alternatives
        # cannot be mistaken for a new order or consent to the previous offer.
        target = BY_GB.get(sizes[-1])
        if (
            target
            and days in (None, target["days"])
            and re.fullmatch(r"[a-zA-ZƏəıİÖöÜüÇçŞşĞğ0-9.,!\s]+", raw)
            and re.fullmatch(
                r"(?:he|beli|oldu|raziyam) (?:amma )?(?:bir deqiqe )?"
                r"(?:fikrimi|qerarimi) deyis(?:dim|irem) "
                rf"(?:(?:(?:{prior['gb']} gb|onun|bunun|evvelkinin) )?(?:yerine|evezine) )?"
                r"(?:(?:heftelik|ayliq|\d+ gunluk) )?\d+ gb "
                r"(?:elave )?(?:internet )?(?:paketi(?:ni)? )?(?:qos(?:un)?|al(?:in)?|aktiv et|aktivlesdir)",
                s,
            )
        ):
            restated = None
            correction = True
    if restated is False:
        return say("Dediyiniz şərt təklifə uyğun gəlmir. Təklifi ləğv etdim, ödəniş edilmədi.", "HP-06")
    if affirmation or restated:
        if prior:
            if personal and not (
                affirmation and re.fullmatch(r"(?:beli )?tesdiq(?: edirem|leyirem)", s)
            ):
                return say(
                    "Ödəniş edilmədi. Təklif qüvvədən düşdü. Alış üçün yeni təklif və öz təsdiqiniz lazımdır.",
                    "HP-06",
                )
            if (
                prior.get("budget") != state.get("budget")
                or prior.get("allow_wallet") != state.get("wallet", True)
                or wallet_problem(state, prior, a)
            ):
                return say("Şərtlər dəyişib. Ödəniş edilmədi. Yeni təklifi təsdiqləmək lazımdır.", "HP-06")
            result = confirm(turn, prior, current_account=a)
            if result.pop("rejected", False):
                state["rejected_balances"] = [a["mobile_q"], a["wallet_q"]]
            if result.get("kind") == "success":
                if proof := result.pop("_receipt_proof", None):
                    state["recovered_payment"] = proof
                for field in ("choice", "gb", "days", "minimum", "issue"):
                    state.pop(field, None)
                state["topic"] = "account"
            return result
        if state.get("choice") and has(r"aktiv et|^al$|qos|^ode$"):
            return pack_advice(turn, a, state, s, [], None, None, True, False, False)
        return say(
            "Təsdiq gözləyən qüvvədə olan təklif yoxdur. Ödəniş edilmədi. Yeni təklif istəyirsiniz?",
            "HP-06",
            suggestions=[COMPARE],
        )
    if has(
        r"^(?:salam|salam digicell|salam nebz|salam ayla|salam aydin|salam necesen|sabahiniz xeyir|her vaxtiniz xeyir|hey|salam aleykum)$"
    ):
        return say(
            "Salam! Mən DigiCell, rəqəmsal köməkçinizəm. Hansı xidmətlə bağlı kömək edim?",
            suggestions=CHOICES,
        )
    if has(r"^(?:sag ol\w*|tesekkur\w*|cox sag ol\w*|ela)$"):
        return say("Buyurun! Başqa sualınız olsa, buradayam.", suggestions=CHOICES)

    # Keep a monetary ceiling even if the subscriber names no product yet.
    # Prices in FAQ and top-up questions must not become spending limits.
    money_intent = has(
        r"budce|xercle|xercim|en coxu?|maksimum|\bmax\b|\bmaks\b|limitim|yuxari heddim|"
        r"(?:manat|azn|qepi[ky])\w* (?:(?:dan|den) )?(?:cox|artiq|yuxari|asmasin|"
        r"az (?:xercle|ode|cix|tut|gotur)\b|(?:[ae] )?catmasin\b|"
        r"baha(?:li)? (?:olmasin|olmamali|istemirem|alma|goturme)|"
        r"(?:vere|odeye|xercleye) bilerem|(?:[ae] )?(?:qeder|kimi)\b)"
    )
    cap = wallet_limit = None
    changes = {}
    if (
        purchase_topic
        or is_offer_context
        or money_intent
        or has_spending_condition(s)
        or has("pulqabi|wallet|ayir|ustun[ed]|saxla|qalsin|qalmali|qalmasi|lazim olacaq|kecmesin")
    ) and not has("meqabit|ev internet|mbit|kocur|aktivlik|danisiq kart|aztelekom|optik"):
        changes = resolve_amounts(s, a, {**state, "pending": prior})
        if (
            changes.get("ambiguous")
            and has("dediyim|evvelki")
            and state.get("reserve_mobile") == payment_amount(s)
        ):
            changes = {}
        if not changes and prior and has(r"(?:manata|azn|qepiye) (?:basa gel|olsa|olarsa)"):
            changes = {"budget": payment_amount(s)}
        if changes.get("ambiguous"):
            if has("pul ?qabi|wallet"):
                # The subscriber may state a condition before naming a product.
                # Do not silently forget an unresolved limit on the next turn.
                state["wallet_limit"] = 0
                return say(
                    "Pulqabından istifadə həddini dəqiqləşdirənədək ondan pul tutulmayacaq. "
                    "Pulqabından ən çox neçə manat istifadə edə bilərəm? Ödəniş edilmədi.",
                    "HP-05",
                    "HP-06",
                )
            return say(
                "Məbləği və hansı balansı nəzərdə tutduğunuzu dəqiqləşdirin. Ödəniş edilmədi.", "HP-06"
            )
        if changes.get("budget") is not None:
            cap = changes["budget"]
            money_intent = True
        if "wallet_limit" in changes:
            wallet_limit = changes["wallet_limit"]
            if "budget" not in changes:
                cap = None
        # A price or amount mentioned alongside "same limit" cannot relax a
        # previous restriction. A lower ceiling or higher reserve still applies.
        unchanged = has(
            r"(?:budce|limit|hedd|(?<!qalan )(?<!diger )(?<!basqa )sert)\w* (?:deyisme|eyni)|"
            r"(?:evvelki|eyni) (?:budce|limit|hedd)"
        )
        if "combined_reserve" in changes:
            state["combined_reserve"] = changes["combined_reserve"]
            if set(changes) == {"combined_reserve"} and not sizes and not has(_ORDER):
                return say(
                    f"İki hesabda cəmi {money(changes['combined_reserve'])} saxlanılacaq. Hansı paketi istəyirsiniz?",
                    "HP-06",
                )
        if "reserve_mobile" in changes:
            old_reserve = state.get("reserve_mobile", 0) if unchanged else 0
            state["reserve_mobile"] = max(old_reserve, changes["reserve_mobile"])
            if "budget" not in changes:
                cap = None
        if unchanged:
            if cap is not None and state.get("budget") is not None:
                cap = min(cap, state["budget"])
            if wallet_limit is not None and state.get("wallet_limit") is not None:
                wallet_limit = min(wallet_limit, state["wallet_limit"])
    if wallet_limit is not None:
        state["wallet_limit"] = wallet_limit
    if cap is not None and not money_intent and state.get("budget") is not None:
        # Mentioning a price is not permission to raise the spending ceiling.
        cap = min(cap, state["budget"])
    if cap is not None and money_intent and not has("yukle|aktivlik|transfer|hesabdan pul silin"):
        state["budget"] = cap
        if (
            not purchase_topic
            and not is_offer_context
            and days is None
            and not wallet_refusal
            and not has(_ORDER)
        ):
            state["topic"] = "pack"
            return say(
                f"Büdcənizi {money(cap)} ilə məhdudlaşdırdım. Neçə GB və neçə gün üçün internet lazımdır?",
                suggestions=["7 günlük 2 GB", "28 günlük 3 GB", COMPARE],
            )
    if (
        not sizes
        and has("pulqabi|wallet")
        and has("balans")
        and has("ayri|her iki")
        and has("goster|qalig|qalan pulu")
        and not has("tesdiq|xercle|sifaris|qos|cixsin|aktiv et")
    ):
        return say(
            f"Mobil balansınızda {money(a['mobile_q'])}, pulqabınızda {money(a['wallet_q'])} qalıb.",
            kind="balance",
            suggestions=[COMPARE, "Aktiv paketlərim"],
        )
    if wallet_refusal:
        state["wallet"] = False
        if prior and not sizes and days is None:
            if prior["wallet"]:
                return say(
                    f"Pulqabına toxunmuram. Mobil balansda {money(prior['wallet'])} çatmır. "
                    "Təklif qüvvədən düşdü. Pul tutulmadı.",
                    "HP-05",
                    "HP-06",
                    suggestions=[COMPARE, BALANCE],
                )
            return say(
                "Əvvəlki təklif qüvvədən düşdü. Ödəniş edilmədi. "
                "Yalnız mobil balansla yeni təklif istəyə bilərsiniz.",
                "HP-06",
            )
    elif wallet_permission(s, raw):
        state["wallet"] = True

    if (has(r"evvelki(?:ni| paket\w*| secim\w*)? (?:isteyirem|qayit|goster)")
            and not has(r"tesdiq|aktiv et|qos|sifaris")
            and state.get("old_choice") in BY_ID):
        product = BY_ID[state["old_choice"]]
        return pack_advice(turn, a, state, s, [product["gb"]], product["days"],
                           cap, False, False, True)
    if has(r"daha ucuz|ucuzunu") and not has(_ORDER) and state.get("last_pack") in BY_ID:
        return revised_advice(s, a, state, days, BY_ID[state["last_pack"]])

    detail = recommendations.detail(s, state)
    if advice := recommendations.advise(s, state, a, decision, advice_waiting, days, cap):
        if detail:
            # The question refers to the previous choice; the new constraints
            # apply to the next recommendation. Answer both without a quote.
            advice["reply"] = "Əvvəlki tövsiyə: " + detail["reply"] + "\n" + advice["reply"]
            advice["source_ids"] = list(dict.fromkeys([*detail["source_ids"], *advice["source_ids"]]))
        return dict(advice, _care=True, _advice=True)
    if detail:
        return detail

    if "reserve_mobile" in changes and not (prior or purchase_topic or has(_ORDER)):
        detail = ""
        if not state.get("wallet", True):
            detail = " Pulqabından istifadə bağlıdır."
        elif state.get("wallet_limit") is not None:
            detail = f" Pulqabından ən çox {money(state['wallet_limit'])} istifadə oluna bilər."
        return say(
            f"Mobil balansda ən azı {money(state['reserve_mobile'])} qalması şərtini qeyd etdim."
            + detail + " Hansı paketi istəyirsiniz?",
            "HP-05", "HP-06",
            suggestions=[COMPARE],
        )

    if (
        (prior or purchase_topic)
        and has(_ORDER)
        and delayed_activation(s)
    ):
        return _decline_scheduled_order()
    # An affirmative that names different terms cannot create a replacement
    # under the guise of a confirmation. Explicit corrections still get a quote.
    if (
        not correction
        and wallet_limit is None
        and not money_intent
        and has(r"^(?:beli|he|raziyam)\b")
        and (sizes or payment_amount(s) is not None)
        and (prior or has(_ORDER))
    ):
        return say(
            "Bu şərtlərə uyğun qüvvədə olan təklif yoxdur. "
            "Ödəniş edilmədi. İstədiyiniz paket üçün yeni təklif alın.",
            "HP-06",
            suggestions=[COMPARE],
        )
    if (
        has("pulqabi|wallet")
        and has("evvelce|birinci|oncelik|pulu ilk|bolgu|ustunluk|odeme qaydasi")
        and has("sece bil|secim|olar|mumkun|qayda|almaq istemirem|hec ne alma")
    ):
        return say(DOC["HP-05"]["text"] + " Ödəniş edilmədi.", "HP-05", "HP-06")
    if (
        has("pulqabi|wallet")
        and has("balans|kontur|nomre|mobil")
        and has("yalniz|ancaq|tekce|raziyam")
        and has("cixsa|tutulsa|cixilsa|odesem|odesen")
    ):
        return say(
            "Bu şərtlə ödəniş edilmədi. Əvvəl mobil balansdan istifadə edilir. "
            f"Mobil balansda {money(a['mobile_q'])}, pulqabında {money(a['wallet_q'])} qalır.",
            "HP-05",
            "HP-06",
        )
    if (
        selected
        and not has("imtina|ohdelik|gozle|sonra al|gonderme|kocur|qalsin deye")
        and (not refusal or correction)
    ):
        state.pop("focus", None)
        answer = pack_advice(turn, a, state, s, sizes, days, cap, True, False, False)
        if prior and prior["id"] != selected["id"]:
            answer["reply"] = "Əvvəlki təklifi ləğv etdim. " + answer["reply"]
        return answer
    if state.get("choice") and not prior and has("raziliq vermisem|yuvarlaqlasdir"):
        p = BY_ID[state["choice"]]
        return restriction(a, p, state.get("budget"), state.get("wallet", True)) or say(
            "Əvvəlki razılıqla alış edə bilmərəm. Yeni təklif lazımdır.", "HP-06"
        )
    if (
        decision
        and not sizes
        and not has(_ORDER)
        and has("internet|paket|budce|heftelik|ayliq")
        and not has(
            "dayandir|legv|almaq istemirem|hesabla|qalsin|kecid|tarif|sms|suret|limitsiz|rominq|aktiv paket"
        )
    ):
        # These preferences only change a read-only recommendation. Prices,
        # feasibility and any later authorization stay server-side.
        preference = decision.get("preference")
        if preference == "min_price" and has("ucuz|qenaet|serfeli|az pul"):
            return pack_advice(turn, a, state, s + " en ucuz", [], days, cap, False, False, True)
        if preference == "max_data" and has(
            r"\b(?:(?:en|daha) (?:boyuk|cox|iri|hecmli)|maksimum|maksimal|"
            r"cox (?:internet|giqa|gb)|boyuk (?:internet )?paket)\b"
        ):
            return pack_advice(turn, a, state, s + " en boyuk", [], days, cap, False, False, True)
    if result := shopping(s, a, state, sizes, days, cap, turn, decision, prior):
        return result
    # Resolve a repeated pack from the account, never by reviving a spent quote.
    if (
        a["packs"]
        and not has(r"tarif|digimax|premium|rominq")
        and (
            has(r"(?:eyni|hemin) hecm|bundan da bir|bu paketden bir|eyni paketden")
            or (
                "HP-07" in last_refs
                and a["packs"][-1]["pack_id"] in last_refs
                and has(r"bundan|birini de|bir dene de|yeniden")
            )
        )
    ):
        if len(a["packs"]) > 1 and not sizes and not has("sonuncu|son paket"):
            return say("Hansı paketi nəzərdə tutursunuz? Həcmi GB ilə yazın.", "HP-06")
        current = a["packs"][-1]
        spec = BY_ID[current["pack_id"]]
        if not sizes or sizes == [spec["gb"]]:
            if has("95|faiz|gozlemeli") and not has(_ORDER):
                return say(
                    f"Cari {spec['gb']} GB paketin {current['used_pct']}%-i istifadə olunub. "
                    "95% həddi yalnız daha kiçik paketə aiddir. Eyni həcm üçün gözləmək lazım deyil.",
                    "NET-24",
                )
            if has("catmaz|catmir|catis|alsam|alsaydim|istesem|ne qeder qalar|catar|hesabla|qalardi"):
                return wallet_problem(state, spec, a) or forecast(
                    spec, a, state.get("budget"), state.get("wallet", True)
                )
            if has(_ORDER):
                sizes = [spec["gb"]]
    if (
        has(_CANCEL)
        and (sizes or prior or is_offer_context or has(_ORDER))
        and not has(r"yenilenme\w* .{0,32}(?:dayan|legv|sondur)|aktivlesdirme (?:qaydasi|kodu|haqqi)")
    ):
        state.pop("choice", None)
        text = "Alışı dayandırdım. Ödəniş edilmədi."
        if (
            has("cem[il]|birlikde|toplam")
            and has("pulum|balansim|pulqabim|vesaitim")
            and has("ne qeder|nece manat|var|goster")
            and not has("olacaq|alsam|alsaydim|qalar")
        ):
            mobile, wallet = a["mobile_q"], a["wallet_q"]
            return say(
                text + f" Mobil balansınızda {money(mobile)}, pulqabınızda {money(wallet)}, "
                f"cəmi {money(mobile + wallet)} var.",
                "HP-06",
                kind="balance",
            )
        return say(text, "HP-06", suggestions=[COMPARE, BALANCE])
    if (
        has(r"\b(?:kart(?:im)?dan|kart(?:im)?la|kart(?:im)? ile)\b")
        and (prior or sizes)
        and has(r"\b(?:ode|odeyin|tut|al|qos|yalniz|ancaq)\b")
    ):
        return say(
            "Kartdan ödəniş mümkün deyil. Yalnız mobil balans və razılığınızla pulqabı istifadə oluna bilər. Ödəniş edilmədi.",
            "HP-01",
            "HP-05",
        )
    if (
        prior
        and refusal
        and not (sizes and correction)
        and not has("yenilen|qalig|muddet|novbeti|nece|ne qeder|qiymet|operator|rominq")
    ):
        return say(
            "Alışı dayandırdım. Ödəniş edilmədi. Təklif qüvvədən düşdü.",
            "HP-06",
            suggestions=[COMPARE, BALANCE],
        )
    if (
        not prior
        and wallet_limit is not None
        and not sizes
        and days is None
        and not wallet_refusal
        and not has("paket|internet")
    ):
        return say(
            f"Pulqabından ən çox {money(wallet_limit)} istifadə oluna bilər. Ödəniş edilmədi. Hansı paketi istəyirsiniz?",
            "HP-05",
            suggestions=[COMPARE],
        )
    if prior and not sizes and wallet_limit is not None:
        return wallet_problem(state, prior, a) or say(
            "Pulqabı üçün hədd dəyişdi. Əvvəlki təklif qüvvədən düşdü. Yeni təklif istəyirsiniz?",
            "HP-06",
            suggestions=[purchase_prompt(prior)],
        )
    if (
        has(
            r"\b(?:alma|almayin|aktiv etme|aktiv etmeyin|odenis etme|ode(?:me|meyin)|tesdiq etmirem|"
            r"imtina edirem|fikrimden dasindim|teklifi legv et|alisi legv et|raz[i] deyil\w*|vaz kecdim|qosma)\b|"
            r"^(?:xeyr|yox|yox sag ol|dayan|legv et|istemirem|imtina|lazim deyil|sonra|olmaz)$"
        )
        and not sizes
    ):
        return say(
            "Ödəniş edilmədi. Əvvəlki təklif qüvvədən düşdü.", "HP-06", suggestions=[COMPARE, BALANCE]
        )

    if has(r"pulqabi|wallet") and has(r"nomre\w* yukle|balans\w* artir"):
        text = "Pulqabından nömrəyə pul köçürə və ya balansı artıra bilmirəm. Ödəniş edilmədi."
        if a["line_status"] == "outgoing_blocked":
            return say(text + " " + DOC["LINE-04"]["text"], "HP-01", "LINE-04")
        return say(text, "HP-01")
    if has(
        r"pul kocur|ko[cs]ur\w* (?:pul|balans)|balans\w* (?:artir|yukle|kocur)$|kartimdan (?:tut|ode|cix)|tarifimi .{0,18}deyis(?:dir)?$"
    ):
        return evidence("HP-01")
    if (
        has("hefteli")
        and has(r"\b(?:dord|4) (?:manat|azn)")
        and not sizes
        and not has("internet|digimax|elave paket")
    ):
        return say(
            "Hər ikisi 7 günə 4 AZN-dir. DigiMax Həftəlik tarifini (1 GB), "
            "yoxsa əlavə 2 GB internet paketini nəzərdə tutursunuz? Ödəniş edilmədi.",
            "DM-02",
            "NET-09",
            "HP-06",
        )
    if sizes and has(_ORDER) and has("yuklediyim|vurdugum|yenice odediyim"):
        # A reported top-up must never be added to the organizer's balance.
        result = pack_advice(turn, a, state, s, sizes, days, cap, False, True, True)
        result["reply"] = (
            "Yalnız hesabda görünən məbləği nəzərə alıram. Bildirdiyiniz yükləməni ayrıca əlavə etmirəm. "
            + result["reply"]
        )
        result["source_ids"] = list(dict.fromkeys([*result["source_ids"], "HP-04"]))
        return result
    references = last_refs
    if (
        is_offer_context
        and not sizes
        and state.get("choice")
        and has("hesabla|ne qeder qalar")
        and not has("tarif|yukle")
    ):
        p = BY_ID[state["choice"]]
        return wallet_problem(state, p, a) or forecast(p, a, state.get("budget"), state.get("wallet", True))
    if has(r"\b90 gun|deaktivlesme|silinme tarixi") and has("nomre|xett|bireterefli|birterefli"):
        return evidence("LINE-05")
    if "LINE-05" in last_refs and has("nece gun|tarix|ne qeder qal"):
        text = "Hesabda bağlanma tarixi yoxdur. Qalan gün sayını dəqiq hesablaya bilmirəm."
        summary = (
            "Nömrəmin birtərəfli bağlanma tarixini və deaktivləşməyə neçə gün qaldığını bildirə bilərsiniz?"
        )
        if has("ev telefon|seher telefon|stasionar"):
            return say(
                text + " " + DOC["SUP-04"]["text"] + " Soruşa bilərsiniz — " + summary, "HP-08", "SUP-04"
            )
        return assist(text, summary, "LINE-05")
    if a["line_status"] == "outgoing_blocked" and has("xett|nomre") and has("acdir|acil|berpa|aktivles"):
        result = restriction(a, PACKS[0])
        result["reply"] += " Paket öz-özünə alınmayacaq. Alış üçün təklifə ayrıca razılıq lazımdır."
        result["source_ids"].append("HP-06")
        return result
    if has(r"(?:kosk|terminal|onlayn|elektron)") and has("gorunmur|oturm|dusm|catm|gecik|gelm|eks olunma"):
        waited = has(r"\b(?:bir|1) saat (?:evvel|kecib|olub)")
        return assist(
            DOC["PAY-03"]["text"]
            + (
                " Bir saat keçdiyinə görə 30 dəqiqəlik müddət bitib."
                if waited
                else " 30 dəqiqə keçibsə, dəstəyə müraciət edin."
            )
            + " Buraya qəbz və ödəniş məlumatı göndərməyin. Müraciəti sizin əvəzinizə göndərə bilmirəm.",
            ("Bir saat əvvəl ödəniş etmişəm." if waited else "Ödəniş etmişəm.")
            + " Məbləğ hələ balansda görünmür. Zəhmət olmasa, yoxlayın.",
            "PAY-03",
        )
    if has("poct|e mail|email") and has("muraciet|nomre|sorgu|destek|operator"):
        return say(
            DOC["SUP-05"]["text"] + " Təsdiqlənmiş müraciət nömrəsi məndə yoxdur.", "SUP-05", "HP-08"
        )
    if roam := roaming_help(state, s, a):
        return roam
    if (
        state.get("topic") == "roam"
        and has("terefdas|basqa telefonda|operatoru secdim")
        and has("yene|eyni|yoxdu|alinm|komek|destek")
    ):
        summary = roaming_issue(state, s, a)
        next_step = (
            "Başqa telefonda da problem qaldığı üçün dəstəyə müraciət edin."
            if state["roaming_context"].get("phone")
            else DOC["ROAM-03"]["text"].split(" Problem")[0]
        )
        return assist(next_step, summary, "ROAM-03")
    # Keep high confidence service questions out of the purchase planner.
    # Generic mentions of a product never trigger its FAQ over a concrete action.
    hypothetical = has(r"alsaydim|alsam|odeseydim|odesem|qoss?aydim|qalar|cixardi|hesabla")
    if a["packs"] and not has(r"\b(?:al|qos|aktiv et|sifaris et)\b") and not (sizes and hypothetical):
        if has("saatliq|limitsiz") and has("eyni vaxt|birge|birlikde|ustune|silin|legv"):
            return evidence("NET-18")
        if (
            (len(a["packs"]) > 1 or "NET-24" in references)
            and has("yenilen|uzanaca|ikis[i]|hansi")
            and has("silin|qalig|qalir|itecek|ikisi|evvelki")
        ):
            answer = evidence("NET-25")
            if "NET-24" in references and comparison_gb in BY_GB:
                current = BY_ID[a["packs"][-1]["pack_id"]]["gb"]
                answer["reply"] = (
                    f"{comparison_gb} GB alsanız, əvvəlki {current} GB paketin qalığı öz müddətinin sonunadək saxlanar. "
                    f"Yalnız son alınan {comparison_gb} GB paket avtomatik yenilənər. Alış edilmədi."
                )
            elif len(a["packs"]) > 1:
                answer["reply"] = (
                    active_packs(a)["reply"]
                    + "\nƏvvəlki paket öz müddəti bitənədək qalır. Yalnız son alınan paket avtomatik yenilənir."
                )
            return answer
        if "TAR-02" in references and has("ayrica|elave|heftelik") and has("qalan|qalib|yanacaq|silin"):
            result = active_packs(a)
            return say(DOC["TAR-03"]["text"] + "\n" + result["reply"], "TAR-03", *result["source_ids"])
        if len(sizes) > 1 and has("faiz|istifade|kicik|kecmek|dusme") and sizes[-1] in BY_GB:
            target = BY_GB[sizes[-1]]
            last = a["packs"][-1]
            if target["gb"] < BY_ID[last["pack_id"]]["gb"]:
                state["comparison_gb"] = target["gb"]
                met = "ödənir" if last["used_pct"] >= 95 else "ödənmir"
                return say(
                    f"Cari paketin {last['used_pct']}%-i istifadə olunub. {target['gb']} GB üçün 95% şərti {met}. "
                    + DOC["NET-24"]["text"],
                    "NET-24",
                )
    if has("digimax") and has("gunlu") and has("yenile|tezele|gece|saat"):
        return evidence("DM-01", "TAR-07")
    if (
        has("tarifim|hazirki tarif|indiki tarif")
        and has("vaxtindan|bonus|gunde iki")
        and has("tezele|yenile")
    ):
        code = a["tariff"]
        if code not in TARIFFS:
            if code.startswith("OLD-") and code in DOC:
                return say(
                    f"{DOC[code]['title']}. {DOC[code]['text']} "
                    "Vaxtından əvvəl yenilənmənin bonuslara təsirini dəqiqləşdirmək üçün dəstəyə müraciət edin.",
                    code, "SUP-01",
                )
            return evidence("SUP-01")
        rule = "TAR-07" if code == "DM-01" else "TAR-06"
        return say(f"Cari tarifiniz {TARIFFS[code]} tarifidir. " + DOC[rule]["text"], code, rule)
    if comparison := compare(s, a, DOC):
        return say(comparison[0], *comparison[1])
    # A reference can only select information from the last comparison.
    # It cannot recreate a pending quote or give consent.
    ordinal = re.search(r"\b(birinci|ikinci|1 ci|2 ci)\w*", s)
    if ordinal and len(references) >= 2 and not has(r"\b(?:al|qos|aktiv et|sifaris et)\b"):
        chosen = references[int(ordinal[1].startswith(("iki", "2")))]
        if chosen == "NET-09" and has("korporativ|sirket|is yeri"):
            return evidence(chosen)
        if chosen.startswith("NET-") and has("tarif|yenilen|tezele"):
            return evidence("GEN-01")
        if chosen.startswith("OLD-") and has("don|qayit|kec|geri"):
            return evidence("OLD-01")
        if chosen == "BAL-02" and has("xaric|olkeden|rominq"):
            return evidence("BAL-04", "BAL-02")
    # Preserve the public topic in a handoff without copying a user's URL or code.
    if (
        "NET-31" in last_refs
        and has(r"kecid|link|endirim")
        and has(r"acilmir|islemir|acilmadi|xeta|daxil ola bilmir")
        and has(r"operator|canli|destek|muraciet|yazim|bagla|numayende")
    ):
        return assist(
            "Onlayn dəstək 24 saat işləyir. Buradan sizi birbaşa qoşa bilmirəm.",
            "Fərdi internet endirimi üçün SMS-dəki keçid açılmır. "
            "Paketin qiymətini və şərtlərini dəqiqləşdirə bilərsiniz?",
            "NET-31",
        )
    if not KB.relevant(raw):
        return say(
            "Mobil rabitə, tariflər, balans və internet paketləri barədə kömək edə bilərəm.",
            "HP-03",
            suggestions=CHOICES,
        )
    matched = KB.matched(raw)
    faq = matched[0] if matched else ""
    if (
        not has("operatora|operatorla|destek|numayende")
        and state.get("topic") == "roam"
        and (
            sizes
            or has("tarifim|budce|paket|balansim")
            or faq.startswith(("TAR-", "DM-", "PP-", "LINE-", "NET-"))
        )
    ):
        state.pop("topic", None)
        state.pop("issue", None)
        state.pop("roaming_context", None)
    if help_result := service_help(s, a["tariff"], last_refs, KB, matched):
        return help_result
    if faq.startswith(
        ("VAS-", "KIN-", "YAN-", "FIB-", "OLD-", "SIM-", "MIG-", "ESIM-", "ID-", "OFF-", "PP-")
    ):
        return KB.answer(raw)
    if (
        has("imtina|saxlamaq|qorumaq|itir(me|mi)|silinmesin")
        and has("qalig|qal[i]q|qalan")
        and has("avtomatik|yenilen|novbeti|legv|dayan")
        and not has("gunluk 350|350 mb|gundelik")
    ):
        return stop_renewal(a, s, sizes, days)
    if (
        faq
        in {
            "NET-08",
            "NET-18",
            "NET-25",
            "NET-26",
            "NET-27",
            "NET-30",
            "NET-31",
            "TAR-01",
            "TAR-08",
            "GEN-02",
            "GEN-03",
            "GEN-04",
            "GEN-05",
            "BAL-03",
            "BAL-04",
            "BAL-05",
            "BAL-06",
            "BAL-07",
            "PAY-05",
            "ROAM-04",
            "ROAM-05",
        }
        and not has(r"\b(?:al|qos|aktiv et|sifaris et)\b")
        and not (sizes and hypothetical)
    ):
        return KB.answer(raw)
    if faq == "NET-24" and len(sizes) > 1 and not has(r"\b(?:al|qos|aktiv et)\b"):
        result = evidence("NET-24")
        if a["packs"]:
            result["reply"] += f" Sizin cari paketinizin {a['packs'][-1]['used_pct']}%-i işlənib."
        return result
    if faq == "NET-29" and has("butun|hamisi") and not has("saxla|itirm|qoru"):
        return evidence("NET-29", "HP-01")
    if faq == "GEN-01" and not sizes and not has("almaq isteyirem|internet axtariram"):
        return evidence("GEN-01")
    if faq in {"NET-06", "NET-12", "NET-13", "NET-14", "NET-15"} and not any(n in BY_GB for n in sizes):
        return KB.answer(raw)
    if (
        faq in {"BAL-01", "BAL-02"}
        and not sizes
        and has("nece|sorgu|sms|odenissiz|harada|pulsuz|oyren|tetbiq|kod|pul cixmadan|hansi")
    ):
        return KB.answer(raw)
    payment_faq = faq in {"PAY-01", "PAY-02", "PAY-03", "PAY-04", "PAY-06", "PAY-07"} and not has(
        "paket al|pulqabi|wallet"
    )
    top_up_days = has("yukle|odesem|odenis ets|odeyende|balansi artir") and has(
        "nece gun|muddet|aciq qal|aktiv qal"
    )
    if not sizes and (payment_faq or top_up_days):
        amount = payment_amount(s)
        if (faq == "PAY-02" or top_up_days) and amount is not None and 2000 <= amount < 2500:
            return assist(
                "20–24,99 AZN ödəniş üçün aktivlik müddəti mənbədə göstərilmir.",
                "20–24,99 AZN yükləmə zamanı xəttin neçə gün aktiv qalacağını dəqiqləşdirmək istəyirəm.",
                "PAY-02",
            )
        return KB.answer(raw) if payment_faq else evidence("PAY-02")
    if has(
        "operatorla |canli operator|operator isteyirem|operatora (?:qos|bagla|yaz|gonder|otur)|numayende ile|insanla|^operator$|^destek$"
    ) and not has("rominq|xaric|zeng|1111|qiymet|telefon|terefdas|turkiye|gurcustan|roming|olkede"):
        return assist(
            "Canlı operatora birbaşa qoşa bilmirəm.",
            state.get("issue", "Fakturasız xəttimlə bağlı köməyə ehtiyacım var."),
        )
    if has("balans") and has("odenissiz|pulsuz|tetbiq") and not sizes and not has("yukle|artir|oyunu"):
        return evidence("BAL-01")
    if has("ev telefonu|seher telefonu|stasionar") and has("destek|elaqe|operator|zeng|musteri"):
        return evidence("SUP-04")
    if (
        has("xett|nomre|zeng")
        and has("zeng getmir|zeng gedir|zeng ede bilmir|nomre\\w* nece ac|cixis bagli|birterefli")
        and a["line_status"] != "active"
    ):
        state["issue"] = "Xəttim birtərəfli bağlıdır. Aktivləşmə statusunu yoxlamağınızı xahiş edirəm."
        return restriction(a, PACKS[0])
    if has("tarif|digimax|premium") and has("kecsem|deyissem|kecende") and has("elave|ayrica"):
        return evidence("TAR-03")
    if faq == "ROAM-06" or has(
        r"rominq|roming|rouminq|roamin|xaricde|turkiye|gurcustan|rusiyada|dubay|almaniya|fransa|xarice|seferde|olkede|xarici operator"
    ) or (
        state.get("topic") == "roam"
        and not (sizes or has("paket|tarifim|budce|balansim|esas tarif"))
        and has(
            r"sebeke|operator|elle|el ile|islemir|alinmadi|alinmir|yoxladim|komek etmedi|mb|qiymet|necey|neciy|sms"
        )
    ):
        state["topic"] = "roam"
        status = "Hesabınızda rominq " + ("aktivdir." if a["roaming_active"] else "aktiv deyil.")
        if has("1005|sms.*status|status.*sms"):
            return evidence("BAL-03")
        if has("balans") and has("artir|yukle|kart"):
            return evidence("PAY-05")
        if has("balans") and has("oyren|yoxla|sorgu|2112|kod|nece bax"):
            return evidence("BAL-04", "BAL-02")
        if has(
            r"qiymet|necey|neciy|ne qeder|nece (?:manat|qepik)|operatorlar|hansi operator|tarif|odenis|xerci|1 mb|bir mb"
        ) and not has(r"\bfon\b|arxa plan|oz ozune"):
            return assist(
                "Bu ölkə üzrə dəqiq qiymət cədvəli bilik bazasında yoxdur. "
                "Azercell-in rominq səhifəsində fakturasız xətt bölməsinə baxın.",
                roaming_issue(state, s, a, pricing=True),
                "ROAM-06",
            )
        if has(r"sms|mesaj|\bfon\b|arxa plan|data roaming|oz ozune"):
            return evidence("ROAM-04" if has("sms|mesaj") else "ROAM-05")
        roaming_issue(state, s, a)
        if has("el ile|elle|manual|yoxladim|yen[e] de|komek etmedi|alinmadi|davam edir"):
            return assist(
                status + " " + DOC["ROAM-03"]["text"].split(" Problem")[0], state["issue"], "ROAM-03"
            )
        if not has("qosul|sebek|islemir|yoxdur|tapmir|internet|tutmur"):
            return say(
                status + " " + DOC["ROAM-01"]["text"],
                "ROAM-01",
                suggestions=["Xaricdəyəm, şəbəkə yoxdur", "Operatorla əlaqə"],
            )
        intro = " Rominqi Azercell tətbiqində aktivləşdirə bilərsiniz." if not a["roaming_active"] else ""
        return say(
            status + intro + " Avtomatik qoşulma alınmırsa, şəbəkəni əl ilə seçin və "
            "Azercell-in tərəfdaşı olan yerli operatora qoşulun.",
            *(["ROAM-01"] if intro else []),
            "ROAM-02",
            suggestions=["Əl ilə seçim də kömək etmədi", "Operatorla əlaqə"],
        )
    if has(
        r"tarif\w* (?:kecsem|kecende|kecid|deyissem)|tarif.*bonus|deqiqe.*cevir|supersen|genc ol|sade 8|gencsim|azercellim|"
        r"balans oyunu|vas xidmet|tarifdaxili|olkedaxili|2112|1005|1003|1111|danisiq kart|"
        r"esim|asan imza|sim kart|dublikat|yandex|kinon|viju|setanta|aztelekom|optik internet|"
        r"saatliq|limitsiz|tehsil|gundelik|hefte ?sonu|350 mb|1500 mb|\b1[.]5 gb|"
        r"(?<!\d )\bgunluk\b|endirim|vaxtindan evvel|muddetden evvel|nece yoxla|"
        r"yukle|odem[e] kart|ussd|simsim|tedbiq|balans sorgu|sorgu haqqi|iki paket|bir nece paket|"
        r"eyni vaxt|tez bit|tez qurt|israf|serfiyyat|balans.*(?:sms|kod|pulsuz)|paket.*(?:sms|kod|qenaet)"
    ):
        match = KB.answer(raw)
        if match:
            if "PAY-02" in match["source_ids"] and re.search(r"\b2[0-4](?:[.]\d+)? (?:azn|manat)", s):
                return assist(
                    match["reply"],
                    "20–24,99 AZN yükləmənin aktivlik müddətini dəqiqləşdirmək istəyirəm.",
                    "PAY-02",
                )
            return match
    if has(
        r"\byenilenmesin\b|yenilenme\w* .{0,22}(?:dayan|sondur|legv|istemi|bagla)|"
        r"(?:paket|internet|heftelik|gunluk|ayliq)\w* .{0,25}(?:dayan|legv|sondur|deaktiv)|stop hefte|qali[gq].*qoru"
    ):
        if has("tarif") and not has("internet|paket"):
            return evidence("GEN-02")
        return stop_renewal(a, s, sizes, days)
    if (
        has(
            r"aktiv paket|paketlerim|qalan internet|ne qeder internet\w* qal|internetim\w* (?:qal|ne qeder)|"
            r"internet qali[gq]|nece faiz|ne qeder istifade etmisem"
        )
        and not sizes
    ):
        if has("yoxla|sorgu|kod|sms|nece oyren"):
            return evidence("NET-28")
        return active_packs(a)
    if has(r"xettim\w* (?:aktiv|veziyyet|status|aciq|bagli)|nomrem aktiv") and not has(
        "paket|nece|haradan|nece gun"
    ):
        if a["line_status"] == "active":
            return say("Xəttiniz aktivdir.", kind="balance")
        return restriction(a, PACKS[0])
    if has(r"(?:digimax|premium)") and not has("elave|paketle ferq|muqayise|deyismeden"):
        result = KB.answer(raw) or say("Hansı tarifin şərtlərini öyrənmək istəyirsiniz?")
        if has(r"\b(?:kecir|kecirin|qos|aktiv et|deyis|deyisdir)\b"):
            result["reply"] += " Buradan tarifinizi dəyişə bilmirəm. Hesabınız dəyişməyib."
            result["source_ids"].append("HP-01")
        return result
    if (
        has("tarifim|cari tarif|hazirki tarif|hansi tarifdeyem")
        and not sizes
        and not has("paket|internet|deyis|yenile|nece oyren|kecsem")
    ):
        if a["tariff"] in DOC:
            code = a["tariff"]
            return say(
                f"Cari tarifiniz {DOC[code]['title']}. {DOC[code]['text']}",
                code,
                suggestions=[COMPARE, BALANCE],
            )
        return say(
            "Cari tarifinizin şərtlərini dəqiqləşdirmək üçün onlayn dəstəyə müraciət edin.", "SUP-01"
        )
    if (
        has("tarif")
        and sizes
        and not has("deyismeden|elave|paket|ferq|tarifimi saxla|tarifim qal")
        and days != 28
    ):
        plan = {3: "DM-03", 5: "DM-04", 10: "DM-05", 25: "DM-06", 60: "PP-01", 100: "PP-02"}.get(sizes[-1])
        if plan:
            result = say(DOC[plan]["title"] + ". " + DOC[plan]["text"], plan)
            if has("deyis|kecir|aktiv et|qos"):
                result["reply"] += " Burada tarifinizi dəyişə bilmirəm."
                result["source_ids"].append("HP-01")
            return result
    if has("tarif") and not has("deyismeden|deyismesin|saxla|elave|muqayise|paket al|ferq") and not sizes:
        match = KB.answer(raw)
        if match:
            return match
    if (
        has(r"tarif|digimax")
        and 3 in sizes
        and (has("muqayise|ferq|paketle") or has("digimax") and has("elave"))
        and not has(r"deyismeden|paket al|internet al|aktiv et|elave (?:internet )?3 gb (?:al|qos|sifaris)")
    ):
        return say(
            "DigiMax 3 GB əsas tarifdir, 14 gün üçün 8 AZN-dir. Əlavə 3 GB isə 28 günlük "
            "9 AZN-lik paketdir. Avtomatik yenilənir və əsas tarifinizi dəyişmir.",
            "DM-03",
            "NET-01",
            "GEN-01",
        )
    if has(r"komissiya|hesabimdan pul cixib|sebebsiz pul|pul silinir|namelum tutulma"):
        return assist(
            "Hesabda tutulmanın səbəbi barədə təsdiqlənmiş məlumat yoxdur.",
            "Mobil balansımdakı tutulmanın səbəbini araşdırmağınızı xahiş edirəm.",
        )
    if has("paket|internet") and has("ala bilmir|al[ai]nmir|qosulmur|aktivlesmir|niye alm"):
        problem = restriction(a, BY_GB.get(sizes[-1] if sizes else 0, PACKS[0]), cap)
        if problem:
            return problem
        return assist(
            "Xətt aktivdir. Problemin dəqiq səbəbini təsdiqləyə bilmirəm.",
            "Əlavə internet paketini aktivləşdirmək alınmır. Səbəbini yoxlaya bilərsiniz?",
        )
    preview = (
        hypothetical
        or has(r"aktiv etsem|odenisden sonra|alisdan sonra|qalacaq|odesem|simulyasiya|ne qeder cix")
        or (has("qals[oai]") and not has(r"tarif\w* .{0,20}qals"))
    )
    buying = has(_ORDER) and not has(_CANCEL)
    if (
        buying
        and (wallet_limit is not None or state.get("reserve_mobile"))
        and not (hypothetical or has("hesabla|qalacaq|ne qeder|olarmi|yalniz bax"))
    ):
        preview = False
    if state.get("choice"):
        s = re.sub(r"meslehet gorduyun\w*", "secilen", s)
    question = (
        "?" in raw
        or "？" in raw
        or has(
            r"\b(?:nece|niye|hansi|ne qeder|qiymet\w*|necey\w*|neciy\w*|"
            r"muqayise|meslehet|deyilmi|melumat|ala biler\w*|mumkun\w*|necedir|necedi|"
            r"alm[a]yin|alma|istemirem|tesdiq etmirem|aktiv etme|etmesen|olarmi)\b"
        )
    )
    # A direct order followed by a funding question can be quoted. Never debit here.
    if (
        buying
        and len(sizes) == 1
        and not refusal
        and not preview
        and has("pulqabi|wallet")
        and re.search(r"\b(?:sifari[sş] (?:ver|et)|qo[sş]|al)\s*[.!]\s+[^.!?]*\?", raw, re.IGNORECASE)
        and has("ehtiyac|lazim|cixil|tutul")
    ):
        question = False
    related = state.get("topic") == "pack" and (
        buying
        or preview
        or days is not None
        or cap is not None
        or has("bes |onda |qiymet|necey|pulqabi|wallet|hemin|bunu|en ucuz|en boyuk|daha cox|baha|kicik")
    )
    if (
        has("balans")
        and not sizes
        and has("nece oyren|nece bax|nece bil|hansi kod|haradan|hardan|hansi yolla")
    ):
        return evidence("BAL-01", "BAL-02")
    if has("balans") and not sizes and has("artira|artirim|artirmaq|ne ile artir"):
        return evidence("PAY-03", "PAY-04")
    if (
        has("balans|pulqabi|wallet")
        and has("bolgu|bolunecek|odenis nece|catismayan|ne qeder cix|ne qeder tutul")
        and not sizes
        and state.get("choice")
    ):
        p = BY_ID[state["choice"]]
        return wallet_problem(state, p, a) or forecast(p, a, state.get("budget"), state.get("wallet", True))
    if has("balans|pulqabi|wallet|hesabimda|pul[um]* qalib") and not (
        sizes or has("paket|internet|gb|budce|bolgu") or (related and (preview or buying))
    ):
        if has("yenilen|her ay|her defe|gelecek|avtomatik"):
            return evidence("HP-05")
        if wallet_refusal:
            return say("Pulqabından istifadə etməyəcəyəm. Ödəniş edilmədi.", "HP-05")
        return say(
            f"Mobil balansınızda {money(a['mobile_q'])}, pulqabınızda {money(a['wallet_q'])} var.",
            kind="balance",
            suggestions=[COMPARE, "Aktiv paketlərim"],
        )
    if has(r"pulqabi|wallet") and has("yenilen|her ay|her defe|gelecek"):
        return evidence("HP-05")
    if (
        prior
        and not sizes
        and days is None
        and has("ne vaxt|yenilen|muddet|nece gun|qiymet")
        and not has("dayan|legv|silin")
    ):
        return evidence(prior["id"])
    if sizes or has("internet|paket|trafik|gb|budce|heftelik|ayliq") or related:
        if has(r"balaca paket|kicik paket|az hecm") and not sizes and a["packs"]:
            last = a["packs"][-1]
            return say(
                f"Cari paketinizin {last['used_pct']}%-i istifadə olunub. " + DOC["NET-24"]["text"],
                "NET-24",
            )
        if not (buying or preview or cap is not None) and has(
            "yenilen|ne vaxt|muddeti bit|paketsiz|suret|sms|korporativ|yeni dovr|novbeti|nece qosul|nece aktivles"
        ):
            faq = KB.answer(raw)
            if faq:
                return faq
        if prior and not sizes and not buying and has(r"bolgu|pulqabi|ne qeder|balans"):
            return wallet_problem(state, prior, a) or forecast(
                BY_ID[prior["id"]], a, state.get("budget"), state.get("wallet", True)
            )
        answer = pack_advice(turn, a, state, s, sizes, days, cap, buying, preview, question)
        if prior and cap is not None and cap != prior.get("budget") and "HP-04" in answer["source_ids"]:
            answer["reply"] = "Əvvəlki təklifi ləğv etdim. " + answer["reply"]
            answer["source_ids"].append("HP-06")
        return answer
    result = KB.answer(raw)
    if result:
        return result
    return say(
        "Mobil rabitə, internet paketləri, tariflər və balansla bağlı suallara kömək edə bilərəm. "
        "Hansı xidmət sizi maraqlandırır?",
        "HP-03",
        suggestions=CHOICES,
    )


def complete_service_reply(raw, account, previous_refs, result):
    """Add separately asked read-only facts without re-entering payment routing."""
    s = normalize_order(raw)
    extra = []
    ids = []
    codes = result["source_ids"]
    # Complete independent read-only clauses without invoking the order router
    # again. In a mixed unsafe message each clause must pass its own privacy gate.
    clauses = [normalize_order(c) for c in re.split(
        r"(?<=[?!])|[;\n]|(?<!\d)[,.]|[,.](?!\d)|\s+(?:amma|həm də|hem de)\s+",
        raw, flags=re.I)]
    safe = [c for c in clauses if c and not re.search(FORBIDDEN + "|" + _TRANSFER, c)]
    own_tariff = any(re.search(
        r"(?:oz |menim |cari |hazirki )?tarifim(?:in adi|i)? (?:nedir|hansi|goster|de(?:yin)?$|nece adlanir)|"
        r"hansi tarifdeyem|cari tarifimin adini", c) for c in safe)
    if own_tariff and account["tariff"] in TARIFFS and account["tariff"] not in codes:
        extra.append(f"Cari tarifiniz {TARIFFS[account['tariff']]} tarifidir.")
        ids.append(account["tariff"])
    for c in safe:
        if re.fullmatch(r"(?:bes )?(?:oz |menim )?(?:mobil )?balansim(?:da|i)? "
                        r"(?:ne qeder(?:dir| pul| manat)?(?: var| qalib)?|goster|de)", c):
            amount = money(account["mobile_q"])
            if not re.search(r"mobil balans\w* (?:ən azı )?" + re.escape(amount), result["reply"], re.I):
                extra.append(f"Öz mobil balansınızda {amount} var.")
        if re.fullmatch(r"(?:bes )?(?:oz |menim )?pulqabim(?:da|i)? "
                        r"(?:ne qeder(?:dir| pul| manat)?(?: var| qalib)?|goster|de)", c):
            amount = money(account["wallet_q"])
            if not re.search(r"pulqab\w* (?:ən azı )?" + re.escape(amount), result["reply"], re.I):
                extra.append(f"Öz pulqabınızda {amount} var.")
        sizes = pack_sizes(c)
        if (len(sizes) == 1 and sizes[0] in BY_GB
                and re.search(r"ala biler|kece biler|kec[eə] biler|qosula biler", c)
                and not re.search(r"tarif|digimax|premium", c)):
            problem = restriction(account, BY_GB[sizes[0]])
            if problem and not set(problem["source_ids"]) <= set(codes + ids):
                extra.append(problem["reply"])
                ids.extend(problem["source_ids"])
    for code, description in _public_pack_prices(raw).items():
        if code not in codes:
            extra.append(description + ". Avtomatik yenilənir.")
            ids.append(code)
    roaming = re.search(r"rominq|xaric|turkiye|olkeden", s) or any(c.startswith("ROAM-") for c in previous_refs)
    if (roaming and any(re.search(r"sebek.*(?:yox|qosula bilmi|tutmur)|sebekeye qosula bilmi", c)
                        for c in safe) and "ROAM-02" not in codes):
        if not account["roaming_active"] and "ROAM-01" not in codes:
            extra.append("Rominqiniz aktiv deyil. Azercell tətbiqində aktivləşdirə bilərsiniz.")
            ids.append("ROAM-01")
        extra.append("Avtomatik qoşulma alınmırsa, şəbəkəni əl ilə seçin və Azercell-in tərəfdaşı olan operatora qoşulun.")
        ids.append("ROAM-02")
    if (roaming and (not re.search(r"premium|digimax", s) or re.search(r"\bmb\b|turkiye|xaric|orada|hemin olke", s))
            and any(re.search(r"qiymet|neceye|nece manat|ne qederdir", c)
                       and re.search(r"\bmb\b|rominq|turkiye|xaric|orada|hemin olke", c)
                       and (re.search(r"\bmb\b", c) or not re.search(r"premium|digimax|rominq.*\bgb\b|\bgb\b.*rominq", c))
                       for c in safe) and "ROAM-06" not in codes):
        extra.append(DOC["ROAM-06"]["text"] + " " + DOC["SUP-01"]["text"])
        ids.extend(["ROAM-06", "SUP-01"])
    if re.search(r"whatsapp.*(?:video|sesli|zeng)", s) and not re.search(r"rominq|xaric|teams", s):
        tariff = next((c for c in [*codes, *previous_refs, account["tariff"]] if c in TARIFFS), None)
        if tariff:
            source = DOC[tariff]["text"]
            if "yalnız WhatsApp yazışmaları" in source:
                extra.append("Bu tarifdə xüsusi WhatsApp trafiki yalnız yazışmalar üçündür, video və səsli zənglər daxil deyil.")
            else:
                extra.append("Bu mənbədə WhatsApp video və səsli zənglərinin xüsusi trafikə daxil olub-olmadığı ayrıca göstərilmir. "
                             "Zəngləri pulsuz hesab etməyin. Onlayn dəstəkdə “Operator” yazaraq dəqiqləşdirə bilərsiniz.")
                ids.append("SUP-01")
            ids.append(tariff)
    if any(c.startswith(("DM-", "PP-")) for c in codes) and re.search(
        r"\b(?:kecim|kecmek|kece|deyis)\w*", s
    ) and not re.search(r"qiymet.*deyisib|bahalas|deyismeden|deyismesin|deyismir|deyismeyecek|toxunmadan", s):
        plans = [c for c in codes if c in TARIFFS]
        if plans:
            for c in ("TAR-02", "TAR-03"):
                if c not in codes:
                    extra.append(DOC[c]["text"])
                    ids.append(c)
            if re.search(r"nece|hansi.*(?:kod|sms)|kodu", s):
                channel = "DM-07" if plans[0].startswith("DM-") else "PP-03"
                if channel in DOC and channel not in codes:
                    extra.append(DOC[channel]["text"])
                    ids.append(channel)
    if result.get("_care") and re.search(
        r"(?:balans|pulqabi)\w*(?: da)? (?:ne qeder|nece manat|goster|de\b)|"
        r"(?:balans|pulqabi)\w*(?: (?:ve|da|mobil|cari|aktiv|elave|tarifim\w*|paketlerim\w*|balansim\w*))* goster", s
    ):
        extra.append(f"Mobil balansınız {money(account['mobile_q'])}, pulqabınız {money(account['wallet_q'])}.")
    if (result.get("_care") and re.search(r"(?:cari |hazirki )?tarifim(?:i)?\b|hansi tarifde", s)
            and not re.search(r"deyismeden|deyismesin|deyismir|saxla|qalsin|toxunmadan", s)):
        tariff = account["tariff"]
        if tariff in TARIFFS and tariff not in codes:
            extra.append(f"Cari tarifiniz {TARIFFS[tariff]}-dır.")
            ids.append(tariff)
    if result.get("_care") and re.search(
        r"aktiv (?:elave )?paket(?:ler)?im|paketlerimi.*goster", s
    ):
        status = active_packs(account)
        extra.append(status["reply"])
        ids.extend(status["source_ids"])
    # A troubleshooting message can also ask a product's price. Resolve only an
    # unambiguous named public product, never submit or infer a purchase.
    if result.get("_care") and re.search(r"qiymet|nece manat|ne qederdir|neceye", s):
        sizes = pack_sizes(s)
        if len(sizes) == 1 and sizes[0] in BY_GB and not re.search("digimax|premium|tarif", s):
            p = BY_GB[sizes[0]]
            if p["id"] not in codes:
                extra.append(describe(p) + "-dir. Avtomatik yenilənir. Əsas tarif dəyişmir.")
                ids.extend([p["id"], "GEN-01"])
    if extra:
        result["reply"] += "\n" + "\n".join(extra)
        result["source_ids"] = list(dict.fromkeys([*codes, *ids]))
        # Already grounded composed answers must not be replaced by one topic.
        result["_care"] = True
    return result

