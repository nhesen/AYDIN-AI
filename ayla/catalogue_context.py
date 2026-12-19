"""Compound catalogue questions. Only local release records supply facts and fees."""

from __future__ import annotations

import re

from .constraints import payment_amount
from .knowledge import Knowledge, normalize
from .payments import money


def _fees(kb, sid):
    """AZN amounts in the published order, as integer qəpik."""
    amounts = re.findall(r"(\d+)(?:,(\d{2}))? AZN", kb.docs[sid]["text"])
    return [int(m) * 100 + int(q or 0) for m, q in amounts]


def _price(q):
    return money(q).replace(",00 AZN", " AZN")


def _number(s, unit):
    """Spoken counts, grouped thousands and 'dörd min' before the requested unit."""
    ones = ["sifir", "bir", "iki", "uc", "dord", "bes", "alti", "yeddi", "sekkiz", "doqquz"]
    tens = ["on", "iyirmi", "otuz", "qirx", "elli", "altmis", "yetmis", "seksen", "doxsan"]
    small = rf"(?:{'|'.join(ones)})"
    spoken = rf"(?:{'|'.join(tens)})(?: {small})?|{small}"
    m = re.search(rf"(?<![\d.])\b(\d{{1,3}} \d{{3}}|\d{{1,5}}|{spoken})( min)? (?:de )?{unit}", s)
    if not m or re.search(r"\b(yuz|min) $", s[: m.start()]):
        return None
    if m[1][0].isdigit():
        n = int(m[1].replace(" ", ""))
    else:
        n = sum(ones.index(w) if w in ones else 10 * (1 + tens.index(w)) for w in m[1].split())
    return n * (1000 if m[2] else 1)


def _allowances(s):
    return [_number(s, r"(?:olkedaxili )?" + unit) for unit in ("deqiqe", "sms")]


def _answer(kb, ids, lead="", *, details=True):
    result = kb.render(ids) if details else {"source_ids": ids, "reply": ""}
    result["reply"] = (lead + " " + result["reply"]).strip()
    return result


def _fit(s, plans, kb):
    needs = _allowances(s)
    if not any(needs):
        return None
    good, bad = [], []
    for sid in plans:
        limits = _allowances(normalize(kb.docs[sid]["text"]))
        if None in limits:
            return None
        ok = all((want or 0) <= limit for want, limit in zip(needs, limits))
        (good if ok else bad).append(sid)

    def labels(codes):
        return ", ".join(kb.docs[k]["title"] for k in codes)

    lead = f"{labels(good)} tələbinizə çatır. " if good else ""
    if bad:
        lead += f"{labels(bad)} çatmır."
    return _answer(kb, good + bad, lead)


def _tariff(s, a, refs, hints, kb):
    def has(pattern):
        return bool(re.search(pattern, s))

    old = [k for k in refs if k.startswith("OLD-")]
    if has(r"\bistesen(?:de|in|le)?\b") and has("supersen"):
        code = "OLD-03" if has(r"\b(?:11|22|32) gb") else "OLD-02"
        text = kb.docs["OLD-05"]["text"].split(" Sadə 8")[0]
        super_text = kb.docs[code]["text"]
        return _answer(kb, ["OLD-05", code], f"{text}\nSuperSən. {super_text}", details=False)
    if old and not has("digimax|premium|paket"):
        if has(r"\b(?:kece|kecim|qosul|qayit|qala bil)") and has(r"tarif|ora|hemin|supersen|istesen"):
            return kb.render(["OLD-01"])
        if has("messenger|whatsapp|yazisma") and set(old) & {"OLD-02", "OLD-03"} and "OLD-05" in old:
            text = (
                "İstəsəndə 1 GB yalnız WhatsApp yazışmaları, "
                "SuperSəndə isə WhatsApp və Messenger yazışmaları üçündür."
            )
            return _answer(kb, old, text, details=False)

    tariff = a.get("tariff")
    packs = [p["pack_id"] for p in a.get("packs", []) if p.get("pack_id") in kb.docs]
    if (
        tariff in kb.docs
        and len(packs) == 1
        and has(r"tarif")
        and has(r"ayrica|elave")
        and has("nomrem|mende|tarifim|paketim")
        and has("ikisi|heresi|her biri")
        and not has(r"\d+ gb|digimax|premium")
    ):
        return _answer(
            kb, [tariff, packs[0], "GEN-01"], "Nömrənizdəki əsas tarif və ayrıca paket bunlardır."
        )
    if (
        has(r"esas tarif")
        and has(r"yigisdir|tam sil|legv|secmeden|kecmeden|olmadan|dayandir")
        and not has(r"\b(?:ay|minus|stop|100)\b|elave paket")
    ):
        return kb.render(["TAR-01", "GEN-02"])

    keyword = re.search(r"\bd (1|7|3|5|10|25)\b", s)
    target = None
    if keyword:
        target = next(
            (
                sid
                for sid, row in kb.docs.items()
                if sid.startswith("DM-") and f"D{keyword[1]}-" in row["text"]
            ),
            None,
        )
    if has("endirim|kampaniya") and (target or "TAR-04" in refs or has("tarif|digimax|hefteli|premium")):
        return kb.render(["TAR-04"] + ([target] if target else []))
    if has("digimax") and has("gunlu") and has(r"catma|gozley|yenilenme[yibd]|tezelenme[yibd]"):
        if has("hefteli"):
            target = "DM-02"
        if target and target != "DM-01":
            total = _fees(kb, "DM-01")[0] + _fees(kb, target)[0]
            lead = f"Balans sıfırdırsa, standart qiymətlə cəmi {_price(total)} lazımdır."
            return _answer(kb, ["TAR-07", "DM-01", target], lead)

    plans = [k for k in refs if k.startswith(("DM-", "PP-")) and k not in ("PP-03", "DM-07")]
    if has(r"premium(?:\+| pl[yu]+s)") and not has("kohne|klassik"):
        plus = ["PP-01", "PP-02"]
        plans = [k for k in plus if has(r"\b" + kb.docs[k]["title"].split()[1] + r"\b")] or plus
    elif has("digimax"):
        plans = [
            k
            for k in kb.docs
            if k.startswith("DM-")
            and k != "DM-07"
            and has(r"\b" + normalize(kb.docs[k]["title"]).removeprefix("digimax "))
        ]
    if (
        len(plans) >= 2
        and has(r"catar|yet[ei]|kifayet|hansi|uygun|lazim|bes ed")
        and (fit := _fit(s, plans, kb))
    ):
        return fit
    social = has("whatsapp|tiktok|facebook|instagram|messenger|youtube")
    if plans and social and not has("kinon|yandex|elave paket"):
        if has("tarifim|cari tarif") and not has("digimax|premium"):
            return None
        if len(plans) > 1 and not has("digimax|premium"):
            bonus = re.search(r"\b(\d+) gb", s)
            if bonus:
                plans = [
                    k
                    for k in plans
                    if re.search(rf"\b{bonus[1]} GB", kb.docs[k]["text"].split("ümumi internet")[-1])
                ]
            elif has("hemin|uygun|secdi|variant|dediyin"):
                # The model can break a tie only within the preceding comparison.
                plans = [k for k in plans if k in hints]
        if len(plans) == 1:
            sid = plans[0]
            if has(r"deqiqe") and has(r"internet") and has("deyis|cevir"):
                lead = "WhatsApp yazışma bonusu videozəngə aid deyil." if sid == "DM-04" else ""
                return _answer(kb, [sid, "TAR-01"], lead)
            if has(r"rominq|xaric|ikisi|birlikde|videozeng|hemin|variant"):
                return kb.render([sid])
    if has(r"\b012\b") and has("saniye") and not has(r"1111|rominq|xaric"):
        count, seconds = _number(s, r"(?:defe|ayri zeng|zeng)"), _number(s, "saniye")
        if count and seconds:
            total = count * ((seconds + 59) // 60)
            lead = f"Hər biri {seconds} saniyə olan {count} ayrı zəngə cəmi {total} dəqiqə sərf olunur."
            return _answer(kb, ["TAR-08"], lead)


def _internet(s, refs, kb):
    def has(pattern):
        return bool(re.search(pattern, s))

    if has("hefte ?sonu") and has("limitsiz") and has("saat"):
        hours = _number(s, "saat")
        ids = {1: ["NET-16"], 3: ["NET-17"]}.get(hours, ["NET-16", "NET-17"])
        return kb.render(["NET-23", *ids])
    if has("2525") and not has("stop|minus"):
        # Same-price daily and hourly options have different SMS keywords and renewals.
        if has(r"\b350\b") and ("NET-16" in refs or has("1 saat|bir saat")):
            return _answer(kb, ["NET-12", "NET-16"], "“350” günlük, “S” bir saatlıq limitsiz paketdir.")
        if has(r"\bgun\b|1\.5 gb") and ("NET-17" in refs or has("3 saat|uc saat")):
            return _answer(kb, ["NET-13", "NET-17"], "“Gun” günlük, “3S” üç saatlıq limitsiz paketdir.")
    edu = any(k in refs for k in ("NET-19", "NET-20", "NET-21"))
    if has("tehsil|teams") or (edu and has("ders|imtahan|hemin paket")):
        if has(r"dayandir|bagla|legv|stop|imtina"):
            return kb.render(["NET-22", "NET-29"] if has(r"stop\b|qali[gq]|hamisi") else ["NET-22"])
        options = [
            k
            for k, cue in (("NET-21", r"ayliq|100 gb|30 gun"), ("NET-20", r"gunluk|10 gb|24 saat"))
            if has(cue)
        ]
        if options:
            return _answer(kb, options + ["NET-19"], "Zoom daxil deyil." if has("zoom") else "")


def _media(s, refs, kb):
    def has(pattern):
        return bool(re.search(pattern, s))

    if has(r"yandex|kinopoisk|5055") or (
        any(k.startswith("YAN-") for k in refs)
        and not has(r"kinon|tarif|internet paketi|\d+ gb|2525|oyun|balans")
    ):
        if has(r"dayan|bagla|legv|stop|deaktiv|imtina"):
            return kb.render(["YAN-06"])
        if has(r"qosul|aktivles|start|hara yaz|sms") and has(r"hesab|nomre|\bid\b|qosul"):
            return kb.render(["YAN-04", "YAN-05"])
        if has(r"gunluk|gunu|her gun") and has("ayliq|ayda"):
            daily, month = _fees(kb, "YAN-02")
            days = _number(s, r"gun\b")
            if days == 0:
                return None
            days = days or 30
            total = days * daily
            cost = ((days + 29) // 30) * month
            cheaper = "Aylıq" if cost < total else "Günlük"
            diff = f"{cheaper} ödəniş {_price(abs(cost - total))} ucuzdur."
            if total == cost:
                diff = "Xərclər eynidir."
            trial = "Başqa ID eyni nömrəyə yeni sınaq vermir. " if has("pulsuz|sinaq") else ""
            lead = (
                f"{trial}{days} ödənişli gün üçün günlük seçim {_price(total)}, "
                f"aylıq {_price(cost)} edir. {diff}"
            )
            return _answer(kb, ["YAN-02"], lead)
    if has("kinon|viju|premier|setanta") or (
        any(k.startswith("KIN-") for k in refs)
        and not has(r"tarif|2525|yandex|oyun|balans|internet paketi")
    ):
        if has("5 gb|hediyye|trafik") and has("tv|televiz|serial|film|premier|bax|kinon"):
            return kb.render(["KIN-02"])
        if has("silsem|silmek|sildim|legv|dayandir|stop") and not has("viju|premier|setanta"):
            if "KIN-02" in refs and not has("kinon"):
                # The TV-only allowance belongs to Plus. Avoid giving two stop commands.
                text = re.sub(r"Kinon üçün .*?(?=Kinon Plus üçün)", "", kb.docs["KIN-04"]["text"])
                return _answer(kb, ["KIN-04"], text, details=False)
            return kb.render(["KIN-04"])
        if has("ayliq|ayda") and has("kinon") and has("viju|premier|setanta"):
            names = ("Viju", "Premier", "Setanta Sports + TV")
            rates = _fees(kb, "KIN-05") + _fees(kb, "KIN-06")
            chosen = [(name, q) for name, q in zip(names, rates) if has(name.lower().split()[0])]
            total, bundle = sum(q for _, q in chosen), _fees(kb, "KIN-01")[-1]
            parts = ", ".join(f"{name} {_price(q)}" for name, q in chosen)
            cheaper = "Kinon Plus" if bundle < total else "Ayrı seçim"
            ids = ["KIN-01"] + (["KIN-05"] if has("viju|premier") else [])
            if has("setanta"):
                ids.append("KIN-06")
            text = (
                f"{parts}, cəmi ayda {_price(total)}. Aylıq Kinon Plus bu xidmətləri əhatə edir "
                f"və {_price(bundle)} tutur. {cheaper} {_price(abs(total - bundle))} ucuzdur."
            )
            return _answer(kb, ids, text, details=False)


def _games(s, refs, kb):
    def has(pattern):
        return bool(re.search(pattern, s))

    if has("ivr radio|5555") and has("tetbiq|sms|mesaj|ayrica|tekce"):
        ids = ["VAS-11", "VAS-01"]
        lead = ""
        if "VAS-12" in refs:
            lead = "InfoCELL üçün SMS IVR Radio xidmətini bağlamır. "
            ids.append("VAS-12")
        single = kb.docs["VAS-11"]["text"].split(". ")[-1]
        text = f"{lead}Alpina Solutions-un bu xidməti Azercell tətbiqindən ləğv edilmir. {single}"
        return _answer(kb, ids, text, details=False)
    all_services = has(r"hamisi|ucunu|ikisi|bir sms|bir mesaj|butun") and not has("paket|tarif")
    if has("infocell|7027|7029|7023|rusca danis|7048") or (
        refs and refs[0] == "VAS-12" and all_services and not has("oyun")
    ):
        sms, day = _fees(kb, "VAS-12")
        if has(r"tekce|yalniz|ayrica") and has("rusca|dil"):
            single = kb.docs["VAS-12"]["text"].split(". ")[-1]
            return _answer(kb, ["VAS-12"], f"Rusça Danış gündə {day} qəpikdir. {single}", details=False)
        return _answer(kb, ["VAS-12"], f"Bütün InfoCELL xidmətləri üçün SMS {sms} qəpikdir.")
    if has("balans oyun") and has("krossvord"):
        q1, q2 = _fees(kb, "VAS-04")[0], _fees(kb, "VAS-03")[1]
        lead = f"Balans Oyunu gündə {q1}, Krossvord {q2} qəpikdir. Cəmi {q1 + q2} qəpik edir."
        if has(r"krossvord\w* (?:qalsin|saxla)"):
            return _answer(kb, ["VAS-04", "VAS-03"], lead + " " + kb.docs["VAS-04"]["text"], details=False)
        return _answer(kb, ["VAS-04", "VAS-03"], lead)
    if refs and refs[0] in {"VAS-02", "VAS-03", "VAS-04"} and not has("paket|tarif|internet|sms balans"):
        if has("oyun|krossvord|sirket|ikisi|hamisi") and has("destek|sirket|nomreden|zeng"):
            contact = kb.docs["VAS-02"]["text"].split(" 4027")[0]
            if has("bazar gunu"):
                contact = contact.replace("Hər gün", "Hər gün, o cümlədən bazar günü")
            lead = "Buradan abunəliyi ləğv edə bilmirəm. BG Mobile."
            return _answer(kb, ["VAS-02", "HP-01"], f"{lead} {contact}", details=False)
        if all_services and has("bagla|dayandir|legv|oyun|sil") and not has("infocell|alpina|ivr radio"):
            if has("tetbiq|app|proqram"):
                return kb.render(["VAS-01", "VAS-02"])
            return _answer(kb, ["VAS-02"], "Bu SMS yalnız BG Mobile xidmətlərinin hamısını dayandırır.")


def resolve_catalogue(s: str, a: dict, prior_refs: list[str], plan: dict | None, kb: Knowledge):
    """Return a read-only answer, or defer to the normal single-topic FAQ path."""
    if (
        not s
        or (not kb.relevant(s) and "KIN-06" not in prior_refs)
        or re.search(
            r"\b(?:al|alin|qos|qosun|aktiv et|aktivlesdir|sifaris et|ode|tesdiqleyirem|pulqabi\w*|wallet)\b",
            s,
        )
    ):
        return None
    refs = [k for k in prior_refs if k in kb.docs]
    context = (plan or {}).get("_catalogue") or {}
    if result := _subscriptions(s, refs, context, kb) or _periods(s, a, refs, context, kb):
        return result
    hints = plan.get("refs", []) if plan and plan.get("intent") in ("faq", "compare") else []
    # A newly named service supersedes an unrelated earlier subscription.
    for pattern, prefix in (
        ("yandex|kinopoisk|5055", "YAN-"),
        ("kinon|premier|viju|setanta", "KIN-"),
        ("ivr radio|infocell|rusca danis|krossvord|balans oyun|7027|7029|5555", "VAS-"),
    ):
        if re.search(pattern, s):
            refs = [k for k in refs if k.startswith(prefix)]
            break
    else:
        if refs and refs[0].startswith(("YAN-", "KIN-", "VAS-")):
            matched = kb.matched(s)
            if matched and matched[0].split("-")[0] != refs[0].split("-")[0]:
                refs = []
    return (
        _tariff(s, a, refs, hints, kb)
        or _internet(s, refs, kb)
        or _media(s, refs, kb)
        or _games(s, refs, kb)
    )


def catalogue_memory(s, previous, ids):
    """Carry only bounded quantities for a public comparison, never subscriber text."""
    prior = previous or {}
    if {"NET-20", "NET-21"} <= set(ids):
        gb = _number(s, "gb") or prior.get("daily_gb")
        return {"daily_gb": gb} if gb and 0 < gb <= 100 else None
    if sum(sid.startswith(("DM-", "PP-")) for sid in ids) >= 2:
        days = _number(s, "gun") or prior.get("days")
        return {"days": days} if days and 0 < days <= 366 else None


def _periods(s, a, refs, context, kb):
    """Compare recurring tariffs on one time base, counting grants, not rollover."""
    sizes = list(dict.fromkeys(re.findall(r"(?<![\d.])\b(\d+) (?=gb|giqa|(?:ve|la|le) \d+ gb)", s)))
    plans = [k for k in refs if k.startswith(("DM-", "PP-")) and k not in ("DM-07", "PP-03")]
    named = [
        k
        for k, row in kb.docs.items()
        if k.startswith(("DM-", "PP-"))
        and row["title"].endswith(" GB")
        and row["title"].split()[1] in sizes
        and ("digimax" if k.startswith("DM-") else "premium") in s
    ]
    if "digimax" in s and "hefteli" in s:
        named.insert(0, "DM-02")
    if re.search("tarifim|cari tarif", s) and a.get("tariff") in kb.docs:
        named.insert(0, a["tariff"])
    named = list(dict.fromkeys(named))
    days = _number(s, "gun") or context.get("days")
    if (
        days
        and days <= 366
        and re.search("tarif|digimax|premium|topla|ikisi|cemi", s)
        and not re.search("tehsil|teams|kinon|yandex|ayrica paket", s)
    ):
        ids = list(dict.fromkeys(named + (plans if len(named) <= 1 and context.get("days") else [])))
        if len(ids) >= 2 and all(k.startswith(("DM-", "PP-")) for k in ids):
            totals, lines = [], []
            for k in ids:
                text = normalize(kb.docs[k]["text"])
                period = _number(text, "gun")
                gb = _number(text, "gb")
                if not period or not gb or None in _allowances(text):
                    return None
                n = (days + period - 1) // period
                cost = _fees(kb, k)[0]
                mins, sms = _allowances(text)
                totals.append((n * cost, n * mins))
                lines.append(
                    f"{kb.docs[k]['title']} — {period} gündən bir, {n} × {_price(cost)} = "
                    f"{_price(n * cost)}. Cəmi {n * gb} GB, {n * mins} dəqiqə, {n * sms} SMS."
                )
            if len(set(totals[1:])) == 1:
                price, mins = (b - a for a, b in zip(*totals[:2]))
                if price > 0 and mins > 0:
                    lines.append(f"İlk seçim {_price(price)} ucuzdur, {mins} dəqiqə az verir.")
            return _answer(kb, ids, f"{days} gün üzrə verilənlər:\n" + "\n".join(lines), details=False)
    if len(named) == 2 and "digimax" in s and "premium" in s:
        fields = []
        for k in named:
            text = normalize(kb.docs[k]["text"])
            match = re.search(r"whatsapp ucun (\d+) gb", text)
            if match:
                fields.append((_fees(kb, k)[0], _allowances(text)[0], int(match[1])))
        lead = ""
        if len(fields) == 2 and "ikiqat" in s:
            doubled = [
                term
                for term, x, y in zip(("qiymət", "dəqiqə", "WhatsApp"), *fields)
                if max(x, y) == 2 * min(x, y)
            ]
            lead = "İkiqat olan göstəricilər — " + ", ".join(doubled) + "." if doubled else ""
        return _answer(kb, named, lead)
    if (
        plans
        and not named
        and re.search("sms|acar soz|kod yig", s)
        and not re.search("paket|2525|balans", s)
        and (len(plans) == 1 or "ucuz" in s or "baha" in s)
    ):
        key = max if "baha" in s else min
        sid = key(plans, key=lambda k: _fees(kb, k)[0])
        channel = "DM-07" if sid.startswith("DM-") else "PP-03"
        price, fee = _fees(kb, sid)[0], _fees(kb, channel)[0]
        lead = ""
        if "sms" in s and re.search("haqq|sigir|manat|cemi", s):
            lead = f"SMS-lə cəmi {_price(price)} + {_price(fee)} = {_price(price + fee)}."
            cap = payment_amount(s)
            if cap and cap < price + fee:
                lead += f" Həddi {price + fee - cap} qəpik keçir."
        if re.search("qosul|acar soz|kod yig|secim|haqq", s):
            return _answer(kb, [sid, channel], lead)
    if "genc ol" in s and re.search("bolge|gencsim|azercellim|basqa tarif", s):
        return _answer(
            kb, ["OLD-06", "GEN-03"], "Gənc Ol dəqiqələrini başqa tarifə zəngə sərf etmək olmur."
        )
    if "supersen" in s or "OLD-03" in refs:
        code = "OLD-03"
        rows = re.findall(r"(\d+) GB və (\d+) dəqiqə (\d+) AZN", kb.docs[code]["text"])
        old = [(int(m), int(q) * 100) for size, m, q in rows if size in sizes]
        if len(old) == 2:
            return _answer(
                kb,
                [code],
                f"Fərq {_price(abs(old[0][1] - old[1][1]))} və "
                f"{abs(old[0][0] - old[1][0])} dəqiqədir. Yazışma bonusları eynidir.",
            )
        if len(old) == 1 and len(named) == 1:
            k = named[0]
            # Archived records cover several variants. Their first fee and
            # allowance cannot identify the subscriber's current variant.
            if not k.startswith(("DM-", "PP-")):
                return _answer(kb, list(dict.fromkeys([k, code])))
            text = normalize(kb.docs[k]["text"])
            minutes = _allowances(text)[0] - old[0][0]
            price = old[0][1] - _fees(kb, k)[0]
            period = 1 if k == "DM-01" else _number(text, "gun")
            if not period:
                return None
            duration = _number(normalize(kb.docs[code]["text"]), "gun") - period
            lead = (
                f"{kb.docs[k]['title']} {_price(abs(price))} {'ucuz' if price > 0 else 'baha'}, "
                f"{abs(minutes)} dəqiqə {'çox' if minutes > 0 else 'az'}, {duration} gün qısadır."
            )
            return _answer(kb, [k, code], lead)
    if (
        len(sizes) == 2
        and not named
        and re.search("ferq|muqayise", s)
        and not re.search("tarif|digimax|premium|supersen", s)
    ):
        packs = [f"NET-0{i}" for i in range(1, 6) if kb.docs[f"NET-0{i}"]["text"].split()[0] in sizes]
        if len(packs) == 2 and set(packs) & {"NET-04", "NET-05"}:
            q = abs(_fees(kb, packs[0])[0] - _fees(kb, packs[1])[0])
            return _answer(
                kb, packs, f"Əlavə {_price(q)} müqabilində {abs(int(sizes[0]) - int(sizes[1]))} GB çoxdur."
            )


def _subscriptions(s, refs, context, kb):
    def has(pattern):
        return bool(re.search(pattern, s))

    if has("teams|tehsil") or (
        "NET-20" in refs and has("ders|qalan|gun") and not has("kinon|yandex|digimax|premium")
    ):
        count = _number(s.replace("ayri gun", "gun"), "gun")
        usage = _number(s, "gb") or context.get("daily_gb")
        if usage and count and count <= 30 and has("ucuz|ferq|catar|neceye"):
            day, month = "NET-20", "NET-21"
            daily = count * _fees(kb, day)[0]
            monthly = _fees(kb, month)[0]
            total = count * usage
            quota, limit = [_number(normalize(kb.docs[k]["text"]), "gb") for k in (day, month)]
            text = (
                f"{count} × {usage} GB = {total} GB. Günlük paket {quota} GB verir, "
                f"{count} günə {_price(daily)} edir. Aylıq {limit} GB {_price(monthly)}."
            )
            if total > limit:
                text += f" Aylıq paketdə {total - limit} GB çatmır."
            if usage > quota:
                text += " Günlük həcm kifayət etmir."
            if total <= limit and usage <= quota:
                text += " Hər ikisi kifayətdir."
                if daily != monthly:
                    text += f" {'Günlük' if daily < monthly else 'Aylıq'} seçim {abs(daily - monthly)} qəpik ucuzdur."
            return _answer(kb, [day, month, "NET-19"], text)
    if has("digimax") and has("gunlu") and ("NET-06" in refs or has(r"1\.5 gb|350 mb")):
        pack = "NET-12" if has("350 mb") else "NET-13"
        when = re.search(r"(gece|axsam|saat) (\d{1,2})\b", s)
        lead = ""
        if when:
            hour = int(when[2])
            if when[1] != "saat" and 6 <= hour < 12:
                hour += 12
            if hour < 24:
                lead = f"İnternet paketi sabah saat {hour:02}:00-da yenilənər."
        return _answer(kb, [pack, "DM-01"], lead)
    if (
        "NET-13" in refs
        and has("sms|2525")
        and has("derhal|silmek|legv")
        and has("qosmaq|aktiv")
        and (not has("350 mb") or has("toxunma|qalsin|saxla"))
    ):
        return _answer(
            kb,
            ["NET-13", "NET-15"],
            "2525-ə “Gun” 1,5 GB paketi qoşur, “STOP GUN” yalnız onu qalığı ilə silir.",
            details=False,
        )
    if has("kinon") and has("smart tv|wi fi|cihaz") and has("kod|qosul|acil"):
        return kb.render(["KIN-07", "KIN-01", "KIN-03"])
    if has("setanta") and any(k.startswith("KIN-") for k in refs) and has("bagla|legv|dayandir"):
        return _answer(kb, ["KIN-06", "KIN-04"], "Setanta Sports + TV üçün SMS 6660-a göndərilir.")
    if refs and refs[0] == "KIN-06" and has("abune|axirinci|hemin") and has("cixmaq|legv|sms|kod"):
        return kb.render(["KIN-06"])
    games = ["tap qazan", "foto priz", "zunigames"]
    if sum(name in s for name in games) >= 2:
        same, other = _fees(kb, "VAS-07")
        rates = [same, same, other]
        total = sum(q for name, q in zip(games, rates) if name in s)
        lead = f"Gündə cəmi {_price(total)}."
        if "ucuz" in s and other < same and games[2] in s:
            command = kb.docs["VAS-07"]["text"].split(", ")[-1]
            lead += f" Ən ucuz ZuniGames üçün {command}"
        return _answer(kb, ["VAS-07"], lead)
    if (
        "VAS-07" in refs
        and has("ikisi|qalan|foto priz|tap qazan")
        and has("stop|yolla|cixmaq")
        and not has("zuni")
    ):
        keys = re.findall(r"\d{4}-\w+ “\w+”", kb.docs["VAS-07"]["text"])
        if len(keys) == 3:
            return _answer(
                kb,
                ["VAS-07"],
                f"Tap Qazan üçün {keys[0]}, Foto Priz üçün {keys[1]} göndərilir.",
                details=False,
            )
    if has("mobiclub") and has("8181|resept|perhiz|romantika"):
        daily, once = _fees(kb, "VAS-13")
        return _answer(
            kb,
            ["VAS-13"],
            f"Bir alış və günlük haqq cəmi {_price(daily + once)}. Sabah yalnız MobiClub üçün {_price(daily)} tutulur.",
        )
    if (
        has("brandsbox")
        and ("VAS-13" in refs or has("mobiclub"))
        and has("legv|dayandir|saxla")
        and has("gundeli|gunluk|mobiclub")
    ):
        text = kb.docs["VAS-15"]["text"].split(". ")[0] + ". " + kb.docs["VAS-13"]["text"].split("8181")[0]
        return _answer(kb, ["VAS-15", "VAS-13"], text, details=False)
    if "VAS-15" in refs and has("ayliq|brandsbox") and has("zeng|elaqe|destek|mesaj|sms"):
        return kb.render(["VAS-15"])
