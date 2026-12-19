"""Read-only public service follow-ups. Prices, periods and status stay local."""

from __future__ import annotations

import re

from .amounts import currency_values
from .catalogue_context import _answer, _fees, _number
from .constraints import limits
from .knowledge import Knowledge, fibre_promotion, without_commitment
from .pack_status import _PACK, _usage
from .payments import money

_PRICE = r"qiymet|pulsuz|pullu|haqq|ne[cs][ei]y|ne qeder|manat|ayliq|ayda|xerc"
_PAPERS = r"sened|pasport|vesiqe|kagiz|blank|sirket|teskilat|teqdim|ne apar"
_PROXY = r"etibarname|numayende|evezim|yerime|yoldasim|ozum gede bilmir"
_BUNDLES = {
    "FIB-05": ("İnternet və telefon", {"telefon"}),
    "FIB-06": ("İnternet və TV", {"tv"}),
    "FIB-07": ("İnternet, telefon və TV", {"telefon", "tv"}),
}


def _bundle_prices(kb, code):
    rows = re.findall(r"(\d+(?: \d{3})?) Mbit/s-dək (\d+) AZN", kb.docs[code]["text"])
    return {int(speed.replace(" ", "")): int(price) * 100 for speed, price in rows}


def _azn(q):
    return money(q).replace(",00 AZN", " AZN")


def _fastest(prices, budget):
    return max((speed for speed, cost in prices.items() if cost <= budget), default=None)


def _fibre_terms(s):
    speed = re.search(r"\b(\d \d{3}|\d{1,4}) (?:mbit|meqabit|mbps)", s)
    budget = limits(s)[0]
    values = currency_values(s)
    if len(values) == 1 and re.search("budce|maksimum|en cox|asmasin|kecme|qeder", s):
        budget = values[0]
    return budget, int(speed[1].replace(" ", "")) if speed else None


def _bundle(s, old, hints):
    # Only carry an omitted service over when there is one previous selection.
    carry = old and not re.search(r"\b(?:yalniz|tekce|ancaq)\b", s)
    selected = set(_BUNDLES[old][1]) if carry else set()
    aliases = {"tv": r"\b(?:tv|televiz)\w*", "telefon": r"\btelefon\w*"}
    changed = False
    for key, term in aliases.items():
        if not re.search(term, s):
            continue
        changed = True
        if re.search(
            rf"{term}(?:s[ui]z| (?:den |dan |da |de )?(?:lazim deyil|yox|olmasin|olmadan|istemir|cixar|legv|vaz kec))",
            s,
        ):
            selected.discard(key)
        else:
            selected.add(key)
    if re.search(r"\b(?:uc|3) (?:xidmet|bir)|\buclu|\bucu\b", s):
        selected = {"tv", "telefon"}
        changed = True
    if not changed and not old:
        # A vague request with no named bundle needs clarification, even if
        # the model guessed a price document.
        return None
    if not changed and len(hints) == 1 and hints[0] in _BUNDLES and re.search(r"\bdiger|obiri", s):
        return hints[0] if hints[0] != old else None
    return next((k for k, (_, services) in _BUNDLES.items() if selected == services), None)


def _fibre(s, prior, hints, context, kb):
    def has(pattern):
        return bool(re.search(pattern, s))

    if fibre_promotion(s):
        return kb.render(["FIB-01"])
    if without_commitment(s) or has("modem|adsl|standart muqavile|qosulma haqq"):
        result = kb.render(["FIB-02"])
        if has("cem|birge|birlikde|umumi|toplam|butov|ilkin xerc|ilk odenis") or without_commitment(s):
            amounts = re.findall(r"(\d+) AZN", result["reply"])
            if len(amounts) == 3 and amounts[1] == amounts[2]:
                total = int(amounts[0]) + int(amounts[1])
                result["reply"] += (
                    f" Yeni qoşulmada cəmi {total} AZN, ADSL-dən keçiddə {amounts[2]} AZN."
                )
        return result
    references = []
    if has("sened|vesiqe|qeydiyyat|mulkiyyet|menzil|etibarname"):
        references.append("FIB-03")
    if has(r"\b170\b|nece vaxt|gun|muddet|hazir ol|elaqe"):
        references.append("FIB-04")
    if references:
        return kb.render(references)

    old = prior[0] if prior and prior[0] in _BUNDLES and not _BUNDLES.keys() <= set(prior) else None
    code = _bundle(s, old, hints)
    if not code:
        return None
    prices = _bundle_prices(kb, code)
    label = _BUNDLES[code][0]
    budget, speed = _fibre_terms(s)
    if budget is None:
        budget = context.get("budget_q")
    if speed is None and has("hemin|eyni|ilkin|evvel"):
        speed = context.get("speed")
    if speed not in prices and (speed or budget is None):
        return kb.render([code])
    lines = []
    refs = [code]
    if speed:
        cost = prices[speed]
        lines.append(f"{label} {speed} Mbit/s-dək {_azn(cost)}-dir.")
        if old and old != code and has("ucuz|baha|ferq|muqayise"):
            previous = _bundle_prices(kb, old).get(speed)
            if previous is not None:
                refs.append(old)
                difference = previous - cost
                comparison = "eyni qiymətdir"
                if difference:
                    comparison = _azn(abs(difference)) + (
                        " ucuzdur" if difference > 0 else " bahadır"
                    )
                lines.append(f"{_BUNDLES[old][0]} {_azn(previous)} edir. Yeni seçim {comparison}.")
        if budget is not None and cost > budget:
            lines.append(f"Büdcəni {_azn(cost - budget)} aşır.")
    if budget is not None and (not speed or prices[speed] > budget or has("en suretli|en yuksek")):
        best = _fastest(prices, budget)
        if not best:
            lines.append(f"{label} üçün {_azn(budget)} büdcəyə uyğun sürət yoxdur.")
        else:
            lines.append(
                f"{label} üçün {_azn(budget)} büdcə ilə ən yüksək sürət "
                f"{best} Mbit/s-dəkdir. Qiymət {_azn(prices[best])}."
            )
    return {"reply": " ".join(lines), "source_ids": refs} if lines else None


def _identity(s, prior, hints, kb):
    """Distinguish replacement, number migration and certificate procedures."""

    def has(pattern):
        return bool(re.search(pattern, s))

    esim = has(r"\besim|\beid\b|\bqr\b")
    sim = has(r"\bsim\b|plastik|fiziki kart")
    signing = has("asan ?imza") or (
        any(k.startswith(("ID-", "ESIM-09", "ESIM-10", "PAY-07", "OFF-")) for k in prior)
        and has(
            r"imza|sertifikat|mobil xidmet|\bmmc|ucillik|tranzaksiya|\basxm|uzad|uzat|sahibkar|\bpuk\b"
        )
    )
    if signing:
        months = _number(s, r"(?:ay\b|ayda|ayliq)")
        if (
            months
            and months <= 36
            and has("sahibkar|huquqi sexs|mmc")
            and has("ucillik|ilk|cem|umumi")
        ):
            fees = _fees(kb, "ID-02")
            if len(fees) == 5:
                initial, monthly = fees[1:3]
                return _answer(
                    kb,
                    ["ID-02"],
                    f"Sahibkar və hüquqi şəxs üçün ilk {months} ayda "
                    f"{_azn(initial)} + {months} × {_azn(monthly)} = {_azn(initial + months * monthly)}. "
                    "Tranzaksiyalar pulsuzdur.",
                    details=False,
                )
        if (
            has("legv|imtina|deaktiv et|baglat|baglamaq|sondur")
            and has("sertifikat|mobil xidmet|imza")
            and not has("muveqqeti|mehdud")
        ):
            return kb.render(["OFF-01", "OFF-02"])
        if esim or (has("pin|puk") and any(k.startswith("ESIM-") for k in prior)):
            return kb.render(["ESIM-10" if has("pin|puk|blok") else "ESIM-09"])
        if has("ode|haqq") and has("90 gun|deaktivles"):
            return kb.render(["PAY-07", "LINE-05"])
        docs = []
        if has("mehdud|muveqqeti|uzad|uzat|baglan|muddet.*bit|berpa|sms"):
            docs.append("ID-04")
        if has("xett|nomre") and has("ode|haqq") and has("vaxt|aktiv|muddet|uzan|aciq|baglan"):
            docs.append("PAY-07")
        if docs:
            return kb.render(docs)
        if has(_PRICE) or has("tranzaksiya|odenis"):
            docs.append("ID-02")
        paperwork = has("mektub|mohur|blank|sened|vesiqe|kagiz|teqdim")
        if has("sertifikat|hara|nece qosul|nece ac|asxm") or (has("ilk defe") and not paperwork):
            docs.append("ID-01")
        if paperwork or (has(_PAPERS) and (not docs or has("ad[iy]na"))):
            docs.append("ID-03")
        return kb.render(docs) if docs else None

    migration = has(r"fakturali.*(?:fakturasiz|simsim)|xett nov") or (
        has("fakturasiza|simsim e") and has("kec|borc|cevir|deyis")
    )
    if migration or (
        any(k.startswith("MIG-") for k in prior)
        and not esim
        and has(rf"{_PROXY}|{_PAPERS}|kontakt|kec|yaddas|kitabca|borc|hansi ofis")
    ):
        docs = []
        if has("borc|haqq|qiymet|xidmet|yaddas|kontakt|kitabca|neceye"):
            docs.append("MIG-01")
        if has(rf"{_PAPERS}|{_PROXY}|ofis|hara|ecnebi|xarici"):
            docs.append("MIG-02")
        if has(_PROXY):
            docs.append("MIG-03")
        return kb.render(docs or ["MIG-01"])

    previous_esim = any(k.startswith("ESIM-") for k in prior)
    if esim or previous_esim:
        if "ESIM-05" in prior and has("qiymet|neceye|haqq|odenis|pulsuz|evez|deyis"):
            return None
        if "ESIM-04" in prior and has("silim|silmek") and has("menyu|qurasdir|wi fi|internet"):
            if has("bitib|etibarli deyil|limit yox|itirm|itib"):
                return kb.render(["ESIM-05"])
            return kb.render(["ESIM-04", "ESIM-03"])
        if has("oxut|oxud|skan") and has("nece defe|nece kere|maksimum nece"):
            return kb.render(["ESIM-04"])
        if has("oxut|skan") and has("defe|cehd|limit"):
            used = _number(s, r"(?:defe|kere|skan)")
            window = _number(s, "ay")
            text = kb.docs["ESIM-04"]["text"].lower()
            valid, quota = _number(text, "ay"), _number(text, "dəfə")
            if (
                valid
                and quota
                and ((window and window >= valid) or (used is not None and used >= quota))
            ):
                return _answer(
                    kb,
                    ["ESIM-04", "ESIM-05"],
                    f"QR kodun həddi {valid} ayda {quota} skandır. " + kb.docs["ESIM-05"]["text"],
                    details=False,
                )
            if (
                quota
                and used is not None
                and has("oxutmus|skan etmis|oxutdum|skan etdim|istifade etmis")
            ):
                return _answer(
                    kb, ["ESIM-04"], f"Kod hələ etibarlıdırsa, {quota - used} skan qalır."
                )
        if sim and has(r"qay[i]?t|don|geri kec|esim ?den"):
            return kb.render(["ESIM-08"])
        if has(r"(?:telefon|cihaz).{0,18}(?:itir|itib|ogur)|(?:profil|esim).{0,18}sil") and not has(
            "limit|silim|yeni qr|nece defe|kod.*itib"
        ):
            return kb.render(["ESIM-07"])
        if (
            previous_esim
            and has("qr|kod")
            and has("itird|itirm|itib|yeni qr")
            and not has("silim|limit|qiymet|pulsuz|kart|1001")
        ):
            return kb.render(["ESIM-05"])
        if has(r"qr|kod") and has(r"itirm|itib|limit|bitib|yeni qr|silim"):
            return None  # Existing safe QR replacement and retry flow.
        if has("uygun|destekle|imei|yoxla|goturur|goturub|evvelce|taniyir") and esim:
            return kb.render(["ESIM-01"])
        if has("qurasdir|menyu|parametr|wifi|wi fi|baglanti|oxud") and (
            esim or has("profil|kod|haradan")
        ):
            return kb.render(["ESIM-03"])
        if esim and has("kec|kocur|movcud") and has("sayt|tarif|deqiqe|qal|ofis|xidmet|internet"):
            return kb.render(["ESIM-02"])
    previous_sim = any(k.startswith("SIM-") for k in prior)
    if not esim and (sim or previous_sim or has("dublikat")):
        if has("bas ofis|inzibati ofis|tbilisi prospekt"):
            return kb.render(["SIM-01", "SUP-06"])
        if has(r"ecnebi|xarici vetendas|yasamaq|pasport|yasayis icaze"):
            return kb.render(["SIM-01", "SIM-02"])
        if has(_PROXY):
            return kb.render(["SIM-01", "SIM-03"])
    # Elliptical questions about a previous public service may omit the noun.
    # Restrict planner choices to that service, never to account or action IDs.
    if prior and hints and has("bes|hemin|bunun|bunu|onu|neceye|hansi sened"):
        family = prior[0].split("-")[0]
        if (
            family in {"SIM", "ESIM", "ID", "MIG"}
            and hints[0].startswith(family + "-")
            and hints[0] != "ESIM-04"
            and not kb.matched(s)
        ):
            return kb.render([hints[0]])
    return None


def fibre_context(s, previous, source_ids, kb):
    """Return just the comparison anchor, independently of any mobile budget."""
    if not source_ids or source_ids[0] not in _BUNDLES or source_ids[0] not in kb.docs:
        return None
    budget, speed = _fibre_terms(s)
    if budget is None and speed is None and previous:
        return previous
    prices = _bundle_prices(kb, source_ids[0])
    if speed:
        anchor = speed
        if budget is None and previous:
            budget = previous.get("budget_q")
    elif budget is not None:
        anchor = _fastest(prices, budget)
    else:
        return None
    return {"budget_q": budget, "speed": anchor if anchor in prices else None}


def _validity(s, a, prior, kb):
    """Compare only periods starting on the same day, never predict a debit."""
    amounts = currency_values(s)
    if not amounts or len(amounts) > 4:
        return None
    ongoing = any(k in ("PAY-01", "PAY-02", "LINE-02") for k in prior)
    if not (ongoing or re.search(r"yukle|danisiq kart|balans.*artir|kontur|kartla", s)):
        return None
    if not re.search(r"muddet|nece gun|aciq qal|aktiv qal|gun ver|gunleri", s):
        return None
    if any(2000 <= q < 2500 for q in amounts):
        return {
            "reply": "20–24,99 AZN aralığı üçün aktivlik müddəti göstərilmir. "
            "Məbləği yuvarlaqlaşdırmadan müddəti onlayn dəstəkdən dəqiqləşdirin.",
            "source_ids": ["PAY-02"],
        }
    # A past failure ("yenilənmədi") and a conditional ("yenilənməsə")
    # both exclude the plan period. The noun "yenilənmə" alone does not.
    failed = re.search(
        r"\b(?:yenilen|tezelen|oden(?:il)?)(?:mir|med|mese|meyecek|meyib|meyen|memis|mesin|mez)"
        r"|(?:yenilenme|tezelenme) (?:bas tutma|olma)",
        s,
    )
    if min(amounts) < 100 or (
        re.search("evvelki balans|kohne balans|qalan pul", s)
        and not (failed and len(amounts) == 1)
    ):
        return None
    renew = re.search("yenilen|tezele|tarif.*oden", s)
    if not failed and not renew and len(amounts) == 1 and amounts[0] < 2000:
        return None
    refs = list(dict.fromkeys("PAY-01" if q < 2000 else "PAY-02" for q in amounts))
    # Published lower bounds. The last range is open-ended and gives 50 days too.
    bands = {}
    for code in refs:
        for low, days in re.findall(
            r"(\d+)(?:–\d+,\d+)? AZN (?:və daha çox məbləğ )?üçün (?:də )?(\d+) gün",
            kb.docs[code]["text"],
        ):
            bands[int(low) * 100] = int(days)
    if not bands or min(bands) > min(amounts):
        return kb.render(refs)
    periods = [bands[max(x for x in bands if x <= q)] for q in amounts]
    summary = ", ".join(f"{_azn(q)} üçün {n} gün" for q, n in zip(amounts, periods))
    reply = f"Kartın müddəti {summary}."
    if failed:
        reply = (
            "Tarif yenilənmədikdə xəttin aktivlik müddəti son yükləmədən hesablanır. "
            f"{summary}. Əvvəlki balans əlavə gün vermir."
        )
        refs.insert(0, "LINE-01")
        if a.get("line_status") == "outgoing_blocked":
            reply = (
                f"Mobil balansınızda {money(a['mobile_q'])} olsa da, xəttiniz birtərəfli bağlıdır. "
                + reply
            )
            refs.insert(0, "LINE-03")
    elif renew:
        tariff = a.get("tariff", "")
        refs.append("LINE-02")
        doc = kb.docs.get(tariff, {})
        duration = re.search(r"(\d+) gün üçün", doc.get("text", ""))
        if not tariff.startswith(("DM-", "PP-")) or not duration:
            reply += " " + kb.docs["LINE-02"]["text"]
        else:
            refs.append(tariff)
            days = int(duration[1])
            reply += (
                f" {doc['title']} həmin gün yenilənsə, tarif {days} gün verir. Müddətlər toplanmır."
            )
            results = ", ".join(
                f"{_azn(q)} üçün {max(n, days)} gün" for q, n in zip(amounts, periods)
            )
            reply += f" Xətt {results} ikitərəfli açıq qalar."
    return {"reply": reply, "source_ids": refs}


def resolve_service(s: str, a: dict, prior_refs: list[str], plan: dict | None, kb: Knowledge):
    """Resolve a public question after the caller's action and privacy checks."""

    def has(pattern):
        return bool(re.search(pattern, s))

    if (
        not s
        or not kb.relevant(s)
        or has(r"\b(?:al|alin|aktiv et|aktivlesdir|qos|sifaris|tesdiqleyirem)\b")
    ):
        return None
    prior = [k for k in prior_refs if k in kb.docs and not k.startswith("HP-")]
    if (not has("pulqabi|wallet") or has("hesaba qatma|toxunma|sayma|istifade etme")) and (
        answer := _subscription(s, a, prior, kb)
    ):
        return answer
    if has(r"pulqabi|wallet|\d+ (?:gb|mb)\b"):
        return None
    # The public renewal rule is independent of how many packs the caller owns.
    if (
        has("paket")
        and has("yenilen|tezele|pulu cix")
        and not has("tarif|teklif|almaq|qosmaq|legv")
        and len(a.get("packs", [])) < 2
        and kb.matched(s) == ["NET-25"]
    ):
        return kb.render(["NET-25"])
    if (
        has(r"\b100\b|2525")
        and not has("2112")
        and has("paket|internet")
        and has("qaliq|qalig|qalan|sorgu")
        and has("pulsuz|fakturali|qiymet|neceye")
    ):
        return kb.render(["NET-28"])
    if (
        has("inzibati ofis|bas ofis|office azercell")
        and has("poct|mail|indeks")
        and not has("sim kart|dublikat")
    ):
        return kb.render(
            ["SUP-06", "SUP-05"] if has("sikayet|destek|musteri xidmet") else ["SUP-06"]
        )
    if answer := _abroad(s, a, prior, kb):
        return answer
    if (
        a.get("line_status") == "outgoing_blocked"
        and "mobile_q" in a
        and not has("paket|esim|rominq")
    ):
        status = f"Mobil balansda {_azn(a['mobile_q'])} var, xətt birtərəfli bağlıdır. "
        if has("zeng") and has("bilmir|getmir|bagli") and has("sms|internet|pul"):
            return _answer(kb, ["LINE-03"], status.strip())
        if (
            has("danisiq kart|odenis kart|kontur kart")
            and has("minimum|en az|acil|berpa")
            and not has("kod|sehv|blok")
        ):
            return kb.render(["PAY-04", "LINE-04"])
        if (
            "LINE-04" in prior
            and has("status|deyis|tetbiq")
            and has("gor|bax|yoxla|vurub|yukleyib")
        ):
            return _answer(
                kb,
                ["LINE-06", "LINE-03"],
                status + "Yeni ödənişi təsdiqləyə bilmirəm. " + kb.docs["LINE-06"]["text"],
                details=False,
            )
    plan = plan or {}
    hints = []
    if plan.get("intent") in ("faq", "compare", "support"):
        hints = [k for k in plan.get("refs", []) if k in kb.docs and not k.startswith("HP-")]
    if "FIB-01" in kb.docs and (
        has("aztele[kc]om|adsl|optik internet|ev internet|mbit|meqabit|mbps")
        or (
            prior
            and prior[0].startswith("FIB-")
            and has(
                "suret|telefon|televiz|tv|modem|ohdelik|muqavile|sened|vesiqe|menzil|qeydiyyat|is gun|budce"
            )
            and not has("esim|sim kart|rominq|mobil|zeng|destek|imza|e poct|email")
        )
    ):
        return _fibre(s, prior, hints, plan.get("_fibre") or {}, kb)

    if has(r"\b1111\b") and has(r"prefiks|\b(?:050|051|010)\b|dasin") and not has("olkedaxili"):
        return kb.render(["GEN-04", "SUP-02"] + (["SUP-03"] if has("premium") else []))
    if has("ev telefon|seher telefon|stasionar") and has(r"poct|mail|yazili"):
        return kb.render(["SUP-04", "SUP-05"])
    if (
        ("SUP-02" in prior or "SUP-03" in prior)
        and has("zeng|danis")
        and has("operator|dasiy|basqa sebek")
        and not has("rominq|xaric|tarifdaxili|olkedaxili")
    ):
        return kb.render(["SUP-02"])

    if "ESIM-01" in kb.docs and (answer := _identity(s, prior, hints, kb)):
        return answer
    roaming = has(r"rominq|roming|roaming|rouminq|xaricde|olkeden kenar|seferde")
    if (
        (roaming or "ROAM-04" in prior)
        and has("sms|mesaj")
        and has("gelm|almir|qebul|catm|qadaga|mehdud|yaddas")
        and not has("kart|1005|2112|balans")
    ):
        result = kb.render(["ROAM-04"])
        if type(a.get("roaming_active")) is bool and a.get("line_status") in (
            "active",
            "outgoing_blocked",
        ):
            status = "aktivdir" if a["roaming_active"] else "aktiv deyil"
            line = "ikitərəfli açıqdır" if a["line_status"] == "active" else "birtərəfli bağlıdır"
            result["reply"] = f"Hesabda rominq {status}, xətt {line}. " + result["reply"]
        return result
    if (
        a.get("line_status") == "outgoing_blocked"
        and ("ROAM-04" in prior or "LINE-04" in prior or has("birterefli"))
        and has("yukle|vursam|odesem|artir")
        and has("acil|berpa|status|kifayet|baxim|yoxla")
    ):
        refs = ["LINE-04"]
        if has("bax|yoxla|tetbiq|status"):
            refs.append("LINE-06")
        result = kb.render(refs)
        amounts = currency_values(s)
        if len(amounts) == 1 and amounts[0] < 100:
            result["reply"] = "Bu məbləğ kifayət etmir. " + result["reply"]
        return result
    if (
        has("danisiq kart|kontur kart|odenis kart|kartla")
        and (roaming or "PAY-05" in prior or has("olkedeki|xaric|buradan|basqa olke"))
        and not has("sehv|blok|gonder|istifade olun|seriya|cehd|islenib|yuklenib|yuklemis|bura yaz")
    ):
        return kb.render(["PAY-05", "PAY-04"])
    return _validity(s, a, prior, kb)


def _subscription(s, a, prior, kb):
    """Current base tariff and separately billed packs share no usage counter."""

    def has(pattern):
        return bool(re.search(pattern, s))

    key = a.get("tariff")
    if key not in kb.docs or not key.startswith(("DM-", "PP-")) or "mobile_q" not in a:
        return None
    row = kb.docs[key]
    price = _fees(kb, key)
    if not price or not row["title"].startswith(("DigiMax", "Premium+")):
        return None
    title, fee, mobile = row["title"], price[0], a["mobile_q"]
    days = re.search(r"(\d+) gün üçün", row["text"])
    period = f"{days[1]} günlük" if days else "günlük"
    label = f"{title} tarifinin {period} haqqı {_azn(fee)}"
    packs = a.get("packs", [])
    pack = packs[0] if len(packs) == 1 and packs[0]["pack_id"] in _PACK else None
    if (
        pack
        and has("tarif")
        and has("faiz|qalig|qaliq")
        and has("ayri|ikisi|ferq")
        and has("internet|paket|giqa|gb")
    ):
        return _answer(
            kb,
            [key, pack["pack_id"]],
            _usage(pack)
            + f" Bu faiz əlavə paketə aiddir. {title} tarifinin cari qalığı hesabda göstərilmir.",
            details=False,
        )
    if has(r"\d+ (?:gb|mb)\b"):
        return None
    if (
        has("tarif|bonus")
        and has("yenilen|tezele|vaxt.*bit|muddet.*bit")
        and not has("paket|elave internet|vaxtindan evvel|nece gun")
    ):
        amounts = currency_values(s)
        if (
            len(amounts) == 1
            and has("yukle|vurum|vursam|ustune|artir|qoysam")
            and not has(r"pulqabi.*(?:gotur|tut|cix|kocur)")
        ):
            total = mobile + amounts[0]
            if total < fee:
                note = f"{_azn(fee - total)} çatmır, yeni bonuslar verilməz."
            elif a.get("line_status") == "active":
                note = (
                    "Xəttiniz aktivdir. Gözləyən tarif avtomatik yenilənir, ayrıca kod lazım deyil."
                )
            else:
                note = "Yenilənmə üçün xətt də aktiv olmalıdır."
            return _answer(
                kb,
                [key, "TAR-05"],
                f"{label} təşkil edir. Mobil balans {_azn(mobile)} + {_azn(amounts[0])} = {_azn(total)} olar. {note}",
                details=False,
            )
    if "TAR-05" in prior and has("tarif|yenilen") and has("islemir|alinmir|yenilenmir|kime|destek"):
        return _answer(
            kb,
            [key, "TAR-10", "SUP-01"],
            "Balans kifayətdirsə, texniki problem ola bilər. Onlayn dəstəyə “Operator” yazıb soruşun. "
            f"“Balansım {_azn(fee)} həddinə çatsa da, {title} yenilənmir. Yoxlaya bilərsiniz?”",
            details=False,
        )
    if not pack:
        return None
    code = pack["pack_id"]
    p = _PACK[code]
    if code == "NET-09" and has("2525|2000|stop hefte") and has("sil|derhal|legv|indi|dayan|bagla"):
        return kb.render(["NET-10", "NET-11"])
    if (
        has("legv|silsem|tam bagla|derhal bagla")
        and has("itir|faiz|trafik")
        and has("paket|internet")
    ):
        rule = "NET-11" if code == "NET-09" else "NET-29"
        return _answer(
            kb,
            [code, rule],
            _usage(pack)
            + f" Dərhal ləğv etsəniz, qalan {100 - pack['used_pct']}% silinər. "
            + kb.docs[rule]["text"],
            details=False,
        )
    if (
        set(prior).intersection({"NET-10", "NET-11", "NET-29", "NET-07"})
        and has("sms|mesaj")
        and has("gonder|yerime|evezime")
    ):
        return _answer(
            kb,
            ["HP-01", code],
            "Buradan SMS göndərə və paketi ləğv edə bilmirəm. " + _usage(pack),
            details=False,
        )
    if (
        has("tarif")
        and has("elave internet|paket")
        and has("yenilen|tezele|dovr")
        and has("cemi|birlikde|umumi|catmir|eskik")
    ):
        total = fee + p["price"]
        note = (
            "Mobil balans kifayətdir."
            if mobile >= total
            else f"Mobil balansda {_azn(mobile)} var, {_azn(total - mobile)} çatmır."
        )
        return _answer(
            kb,
            [key, code, "GEN-01"],
            f"{label}, {p['gb']} GB paketin {p['days']} günlük haqqı {_azn(p['price'])} təşkil edir. Hər ikisi yenilənsə, cəmi {_azn(total)} lazımdır. {note}",
            details=False,
        )
    if "GEN-01" in prior and has("tarix|eyni gun|eyni saat|novbe|ardicil|evvel tutul"):
        if has("evvel|birinci|ardicil|novbe|zemanet"):
            return _answer(
                kb,
                ["HP-08", "SUP-01"],
                "Tutulma ardıcıllığı göstərilmir, zəmanət verə bilmirəm. Onlayn dəstəkdə “Operator” yazıb soruşun. "
                f"“Mobil balansım {_azn(mobile)} olsa, {title} və {p['gb']} GB paket eyni vaxtda yenilənəndə hansı əvvəl tutulacaq?”",
                details=False,
            )
        return _answer(
            kb,
            ["GEN-01"],
            "Müddətin eyni olması yenilənmə tarixlərinin eyni olacağı demək deyil. Dəqiq tarixlər hesabda görünmür.",
        )
    return None


def _abroad(s, a, prior, kb):
    def has(pattern):
        return bool(re.search(pattern, s))

    if not (
        any(k.startswith("ROAM-") for k in prior)
        or "TAR-08" in prior
        and has("oradan|xaric|sefer")
        or has("rominq|roming|roaming|xaricde|gurcustan|turkiye|seferde")
    ):
        return None
    if has("balans") and has("sorgu|yoxla|2112") and not has("artir|yukle"):
        count = _number(s, r"(?:defe|sorgu|yoxlama)")
        if count:
            unit = _fees(kb, "BAL-02")[0]
            return _answer(
                kb,
                ["BAL-04", "BAL-02"],
                f"{count} sorğu üçün {count} × {_azn(unit)} = {_azn(count * unit)}. "
                + kb.docs["BAL-04"]["text"],
                details=False,
            )
    if has("sms|mesaj") and has("arxa plan|wi fi|fon |data roaming|yenileme.*pul"):
        return kb.render(["ROAM-04", "ROAM-05"])
    if (
        has("sms|mesaj")
        and has("status|veziyyet|tarif")
        and has("rominq|roaming")
        and has("oyren|yoxla|ac|aktiv")
    ):
        status = "aktivdir" if a.get("roaming_active") else "aktiv deyil"
        return _answer(
            kb,
            ["HP-01", "ROAM-01", "BAL-03"],
            f"Hesabda rominq {status}. Buradan xidməti aktivləşdirə bilmirəm. Rominqi Azercell tətbiqindən aça bilərsiniz. "
            + kb.docs["BAL-03"]["text"],
            details=False,
        )
    if has("operator|terefdas") and has("siyahi|qabaqcadan|hazirliq|evvelce"):
        return kb.render(["ROAM-01", "ROAM-06"])
    key = a.get("tariff")
    if (
        has("deqiqe")
        and has("tarifim|cari tarif")
        and has("012|olkedaxili|seher")
        and key in kb.docs
    ):
        doc = kb.docs[key]
        minutes = re.search(r"([\d ]+) ölkədaxili dəqiqə", doc["text"])
        if minutes:
            return _answer(
                kb,
                [key, "TAR-08"],
                f"{doc['title']} tarifinizdə {minutes[1].strip()} ölkədaxili dəqiqə var. "
                + kb.docs["TAR-08"]["text"],
                details=False,
            )
    if (
        "TAR-08" in prior
        and has("oradan|xaric|rominq")
        and has("danis|zeng|deqiqe")
        and has("ne qeder|qiymet|neceye")
    ):
        return kb.render(["ROAM-06", "SUP-01"])
    return None
