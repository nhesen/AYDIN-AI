"""Troubleshoot subscriber issues and prepare short, structured operator notes."""
from __future__ import annotations

import re

from .payments import PACKS

GROUPS = {
    "voice": ("Səsli giriş", "Səs mətnə çevrilmir", "Səs xidmətinin əlçatanlığını yoxlayın."),
    "connection": ("İnternet", "Mobil internet işləmir", "Şəbəkəni və xəttin internetə çıxışını yoxlayın."),
    "usage": ("İnternet", "Trafik tez bitir", "Trafikin hesablanmasını və paketin müddətini yoxlayın."),
    "wifi": ("İnternet", "Wi-Fi zamanı mobil trafik azalır", "Mobil trafik qeydlərini yoxlayın."),
    "social": ("İnternet", "Sosial şəbəkə trafiki", "Tarifdə sosial trafik bölgüsünü yoxlayın."),
    "transfer": ("Ödənişlər", "Pul köçürməsi alınmır", "Köçürmə kanalını və əməliyyatın statusunu yoxlayın."),
    "topup": ("Ödənişlər", "Kartdan balans artırmaq olmur", "Balans yükləmə kanalını və ödəniş statusunu yoxlayın."),
    "sms": ("Mesajlar", "SMS çatmır", "SMS çatdırılmasını yoxlayın."),
    "other": ("Dəstək", "Sual açıq qaldı", "Məsələni abunəçi ilə dəqiqləşdirin."),
}
CHECKS = {
    "restart": ("Telefonu yenidən başlatdı", r"(?:yeniden (?:baslat?|yandir)|restart et|sondurub yandir|acib bagla)(?:di[mn]|mis|mus|tim|dum)|yeniden baslatmisam"),
    "airplane": ("Təyyarə rejimini sınadı", r"teyyare.{0,32}(?:yoxladi|sinadi|bagladi|sondurdu|acdi)"),
    "data": ("Mobil interneti yoxladı", r"mobil (?:internet|data)\w* (?:aciq|aktiv|yoxladi|acdi)"),
    "sim": ("Başqa telefonda sınadı", r"basqa telefonda.{0,20}(?:yoxladi|sinadi|islemi|eyni)"),
    "hotspot": ("İnternet paylaşımını söndürdü", r"(?:hotspot|internet paylasim)\w*.{0,20}(?:bagladim|sondurdum|sonuludur|baglidir)"),
    "apps": ("Tətbiqlərin sərfiyyatına baxdı", r"(?:tetbiq|serfiyyat|trafik).{0,36}(?:yoxladim|baxdim)"),
    "period": ("Paketin müddətini yoxladı", r"muddet\w*.{0,18}(?:yoxladim|baxdim)"),
    "debit": ("Pulun tutulduğunu bildirir", r"(?:kart|pul|mebleg)\w*.{0,18}(?:tutulub|cixib|silinib)"),
}
FAIL = r"hele de|yene (?:de )?(?:islemi|olm|alinm)|alinmadi|alinmir|duzelmedi|xeyri olmadi|komek etmedi|hell (?:olm|edilm)|eyni problem|davam edir|netice (?:yox|verm)|faydasi olmadi|problem qalir"
AGENT = r"operatorla (?:elaqe|danis)|operatora (?:qos|bagla|yonlendir|otur|ne yaz|ne dey)|canli operator|musteri xidmet\w* (?:qos|yonlendir)|xulase\w* (?:hazirla|ver|goster)|^operator$|^destek$"
HELP = "Operator üçün xülasə hazırla"
FORWARD = "Xülasəni operatora göndər"
DATA = {p["id"]: p for p in PACKS}
APPS = ("Instagram", "TikTok", "Facebook", "Messenger", "YouTube", "WhatsApp")


def snapshot(a):
    if not a:
        return ""
    status = "Xətt aktivdir." if a["line_status"] == "active" else "Xətt birtərəfli bağlıdır."
    if not a["packs"]:
        return status + " Əlavə paket görünmür. Əsas tarifin qalıq trafiki məlum deyil."
    packs = []
    for item in a["packs"][-3:]:
        pack = DATA.get(item["pack_id"])
        if pack:
            packs.append(f"{pack['gb']} GB paketin {item['used_pct']}%-i işlənib")
    return status + (" " + ", ".join(packs) + "." if packs else "")


def brief(case, a):
    code = case["code"]
    _, issue, next_step = GROUPS[code]
    parts = [issue + "."]
    if code in {"connection", "usage", "wifi", "social"}:
        parts.append(snapshot(a))
    if case.get("app"):
        parts.append("Tətbiq — " + case["app"] + ".")
    if case.get("checks"):
        parts.append("Abunəçinin bildirdiyi addımlar — " + ". ".join(CHECKS[item][0] for item in case["checks"]) + ".")
    if case.get("failed"):
        parts.append("Problem davam edir.")
    parts.append(next_step)
    return " ".join(parts)


def handoff(case, a):
    from .dialogue import assist
    result = assist("Problemi burada həll edə bilmədim.", brief(case, a))
    return dict(result, _case_code=case["code"], _care=True)


def finish(state, a, result):
    from .dialogue import CHOICES
    if not result.get("_care") and result.get("suggestions") == CHOICES and result.get("source_ids") == ["HP-03"]:
        state["misses"] = state.get("misses", 0) + 1
        if state["misses"] >= 2:
            state.pop("misses")
            return handoff({"code": "other"}, a)
    else:
        state.pop("misses", None)
    return result


def identify(s, intent=""):
    s = re.sub(r"\bintenet", "internet", s)
    s = re.sub(r"\bislemr\b", "islemir", s)
    def has(pattern):
        return re.search(pattern, s)

    if has(r"rominq|rouminq|roaming|xaric|turkiye|gurcustan|tbilisi|seferde|esim|aztelekom|ev internet|simsim|13 reqem|asan imza|kontur kart|danisiq kart|kart\w* kod"):
        return None
    trouble = has(r"bilmir|olm[uia]|alinm|bas tutm|islemi|kecmir|getmir|catmir|ugursuz|xeta|problem|redd edi|dayanib|mumkun deyil|oturmur|qayidir")
    if trouble and has(r"kart\w*|balans\w* (?:artir|yukle)") and has(r"\bat[aı]?\b|yukle|balans|odenis|kontur|artir|medaxil|v[uı]r"):
        return "topup"
    if trouble and has(r"pul\w*|vesait|kocurme|transfer") and has(r"kocur|transfer|pul\w* (?:gonder|otur|yolla)"):
        return "transfer"
    if trouble and intent in {"transfer", "topup"} and has(r"pul|vesait|kart|odenis|balans"):
        return intent
    if (has(r"\bsms\w* (?:gelmir|catmir|almiram|qebul ede bilmir|gecikir)")
            or intent == "sms" and trouble and has(r"\bsms|mesaj")) and not has(r"2525|1001|1111|kod|aktivles|yukle|kart"):
        return "sms"
    if any(app.lower() in s for app in APPS) and (has(r"pulsuz|limitsiz|niye.*(?:ged|azal|cix|yey|mb|gb)") or
            intent == "social" and has("trafik|serf|azal|limit")) and not has(r"digimax|premium|supersen|kinon|yandex|tehsil|muqayise"):
        return "social"
    if has(r"wi ?fi") and has(r"mb|gb|trafik|internet|mobil data") and (has(r"azal|ged|xerc|bit|yey|cix|serf|tuken") or intent == "wifi" and has("niye|nece")):
        return "wifi"
    if has(r"internet|sebeke|siqnal|mobil data|baglanti") and (
        has(r"islemi|islemedi|acilmir|yuklenmir|cekmir|tutmur|sebeke yox|siqnal yox|baglanti yox|gire bilmir|daxil ola bilmir|zeif|yavas|kesilir|donur")
        or intent == "connection" and has(r"yox|var amma|problem|alinm|yavas|cetinlik|bilmir")
    ) and not has(r"qosulma kod|aktivlesdir|paket ala|tarif ala|kocur"):
        return "connection"
    if has(r"(?:paket|internet)\w* (?:muddeti|vaxti) (?:bitib|bitdi|kecib|qurtarib)(?:mi)?$"):
        return "usage"
    if has(r"\b(?:gb|mb|internet\w*|trafik\w*|paket\w*|meqabayt\w*)\b") and (
        has(r"tez (?:bit|qurt|tuken)|bir gune (?:bit|qurt)|dunen.*(?:bit|tuken|qurt)|(?:telefon|istifade|isletmi|oz ozune|hec ne).*(?:azal|gedir|bit|yey)|(?:internet|trafik|mb|gb)\w* (?:oz ozune |niye |tez )?(?:azalir|yeyilir|tukenir|qurtarir|serf olunur)|niye.*(?:bitdi|gedir|azal)|hara (?:gedir|getdi)|cox (?:serf|yey)|muddeti bitibmi")
        or intent == "usage" and has(r"azal|tuken|yey|serf|bitdi|qurtar|gedib|gedir|getdi")
    ) and not has(r"avtomatik yenilen|legv|imtina|tarifimi deyis"):
        return "usage"
    return None


def diagnose(code, s, a):
    from .dialogue import DOC, TARIFFS, say
    if code in {"transfer", "topup"}:
        msg = ("Kartdan mobil balansa yükləmə alınmır. Elektron ödənişin minimumu 1 AZN-dir. "
               "Ödəniş edilibsə, balansda əks olunması 30 dəqiqəyədək çəkə bilər."
               if code == "topup" else
               "Köçürmə alınmır. Hansı mərhələdə dayanır — məbləği daxil edəndə, yoxsa təsdiqdən sonra?")
        return say(msg + " Burada əməliyyat icra edilmir. Pul tutulubsa, təkrar ödəməyin. Kart məlumatı və kod göndərməyin.",
                   "HP-01", "HP-03", *(["PAY-03"] if code == "topup" else []))
    if code == "sms":
        return say("SMS bir göndəricidən gəlmir, yoxsa hamısından? Şəbəkə siqnalını və SMS filtrlərini yoxlayın. Təsdiq kodunu paylaşmayın.", "HP-03")
    if code == "social":
        t = a["tariff"]
        app = next(n for n in APPS if n.lower() in s)
        if t not in TARIFFS:
            return say(f"{app} üzrə ayrıca limiti təsdiqləmək üçün tarif variantını dəqiqləşdirin. Tətbiqdə hansı tarif görünür?", "TAR-09")
        scope = next((part for part in DOC[t]["text"].split(". ") if app in part), None)
        detail = (scope.rstrip(".") + ". Qalan xüsusi limit hesabda göstərilmir." if scope else
                  f"Tarif şərtlərində {app} üçün ayrıca trafik göstərilmir.")
        return say(f"{TARIFFS[t]} tarifiniz var. {detail} Xüsusi limitdən kənar trafik ümumi internetdən çıxa bilər.", t)
    status = snapshot(a)
    if a["line_status"] == "outgoing_blocked" and code == "connection":
        return say("Xətt birtərəfli bağlıdır. Paketdə trafik qalsa belə, internet işləmir. "
                   "Aktiv statusu bərpa etmək üçün ən azı 1 AZN yükləyib xətti yenidən yoxlayın.", "LINE-03", "LINE-04")
    if code == "connection":
        return say(status + " Mobil internet üçün doğru SIM seçilib? Təyyarə rejimini açıb bağlayın. "
                   "Başqa yerdə də bütün tətbiqlər açılmırsa, şəbəkə problemini yoxlamaq lazımdır. "
                   "Paketin müddətini və qalığı tətbiqdə yoxlayın.", "NET-28")
    if code == "wifi":
        return say(status + " Wi-Fi zəifləyəndə telefon mobil internetə keçə bilər. Mobil datanı müvəqqəti söndürün. "
                   "Wi-Fi ilə bağlantı kəsilirsə, avtomatik mobil keçid parametrini və tətbiqlərin mobil sərfiyyatını yoxlayın.", "NET-30")
    if re.search(r"hotspot|paylas|modem", s):
        check = "Hotspot aktivdirsə, bağlı cihazların trafiki də sərfiyyata daxil ola bilər. Paylaşımı söndürüb fərqi yoxlayın."
    elif re.search(r"isletmi|istifade etmi|telefon|arxa plan|oz ozune|yenilenme", s):
        check = ("Arxa planda işləyən tətbiqləri, bulud ehtiyat nüsxələrini və avtomatik yenilənmələri yoxlayın. "
                 "Yenilənmələri yalnız Wi-Fi ilə məhdudlaşdırın.")
    elif re.search(r"muddet|vaxti bit", s):
        check = "Müddəti bitən paketin istifadə olunmamış trafiki növbəti dövrə keçmir."
    else:
        check = ("Yüksək keyfiyyətli video, avtomatik yenilənmələr, arxa plan tətbiqləri və hotspot sərfiyyatı artıra bilər. "
                 "Həmin gün internetinizi paylaşmısınız?")
    return say(f"{status} {check} Konkret tətbiq üzrə sərfiyyat və bitmə tarixi hesabda göstərilmir. "
               "Telefonda mobil trafik statistikasına, tətbiqdə paketin müddətinə baxın.", "NET-30", "NET-26", "NET-28")


def respond(s, state, a, decision):
    from .dialogue import say
    from .amounts import resolve_amounts, wallet_refusal
    if not a:
        return None
    intent = (decision or {}).get("intent", "")
    current = state.get("care")
    code = identify(s, intent)
    reported = code is not None
    if not code and current and current["code"] in {"usage", "wifi"} and re.search(
            r"hotspot|paylasmisam|video izlemisem|arxa plan|isletmirem|istifade etmirem|wifi aciqdir", s):
        code = "usage"
    if current and re.fullmatch(r"(?:sag ol )?(?:duzeldi|hell olundu|problem hell oldu|indi isleyir|artiq isleyir)", s):
        state.pop("care", None)
        state.pop("issue", None)
        return say("Sevindim ki, məsələ həll olundu. Yoxlamanı bağladım.", _care=True)
    checks = [name for name, (_, pattern) in CHECKS.items() if re.search(pattern, s)]
    agent = bool(re.search(AGENT, s))
    failed = bool(re.search(FAIL, s) or intent == "still_failing" and re.search("yene|hele|qalmis|alinm|duzelm", s))
    if not code and current and (checks or agent or failed):
        code = current["code"]
    if not code and current and re.fullmatch(r"(?:beli|he|xeyr|yox|bes ne edim|ne edim)", s):
        return say("Problem davam edirsə, hansı yoxlamanı etdiyinizi yazın. Məxfi məlumat göndərməyin.",
                   suggestions=["Problem davam edir", HELP], _care=True)
    if not code:
        if current and current["code"] == "connection" and re.fullmatch(
                r"(?:mobil )?balansim(?:da)? (?:pul )?var|internetim var|paketim var", s):
            # An answer to diagnosis is context, not a switch to a new topic.
            return say(snapshot(a) + " Balansın olması təkbaşına bağlantıya zəmanət vermir. "
                       "Mobil internet üçün doğru SIM seçilib? Problem davam edir?",
                       "NET-28", suggestions=["Problem davam edir", HELP], _care=True)
        if current:
            state.pop("care", None)
            if state.get("issue") == current.get("summary"):
                state.pop("issue", None)
        return None
    constraints = resolve_amounts(s, a, state)
    if constraints.get("ambiguous"):
        return say("Məbləğ şərtini dəqiqləşdirin. Büdcə və balansda qalacaq məbləğ ayrıdır. Ödəniş edilmədi.",
                   "HP-06", _care=True)
    for field in ("budget", "wallet_limit", "reserve_mobile", "combined_reserve"):
        if field in constraints:
            state[field] = constraints[field]
    if wallet_refusal(s):
        state["wallet"] = False
    new_case = not current or code != current["code"]
    case = {"code": code, "checks": [], "round": 0} if new_case else current
    case["checks"] = list(dict.fromkeys(case["checks"] + checks))
    if failed:
        case["failed"] = True
    if code == "social":
        case["app"] = next((n for n in APPS if n.lower() in s), case.get("app"))
    case["round"] += 1
    state["care"] = case
    state["issue"] = case["summary"] = brief(case, a)
    if agent or case["round"] >= 3 or not new_case and failed and case["checks"]:
        result = handoff(case, a)
    elif not new_case and (checks or failed):
        if code == "connection":
            step = ("Başqa telefonda da mobil interneti yoxlamaq imkanınız varmı?"
                    if "restart" in case["checks"] or "airplane" in case["checks"] else
                    "Təyyarə rejimini açıb bağlayın və telefonu yenidən başladın. Problem davam edir?")
        elif code in {"transfer", "topup"}:
            step = "Pul tutulubsa, ödənişi təkrarlamayın. Əməliyyat tarixçəsində nəticəni yoxlayın."
        elif code == "sms":
            step = "Telefonu yenidən başladın. Problem bir göndəricidədir, yoxsa bütün SMS-lərdə?"
        else:
            step = "Mobil trafik statistikasında vaxt aralığını paket dövrünə uyğunlaşdırın. Sərfiyyat yenə uyğun gəlmir?"
        result = say(step)
    else:
        result = diagnose(code, s, a)
    if not result.get("summary"):
        result["suggestions"] = ["Problem davam edir", HELP]
    if ((new_case or reported) and code != "social" and not (code == "connection" and a["line_status"] != "active")
            and not (code == "usage" and re.search(r"(?:muddeti|vaxti) (?:bit|kec|qurtar)", s))):
        result["_report"] = code
    return dict(result, _care=True)
