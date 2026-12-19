"""Read-only answers for compound usage, renewal and account questions."""

from __future__ import annotations

import re

from .payments import PACKS, money

_PACK = {p["id"]: p for p in PACKS}


def _answer(text, *ids):
    return {"reply": text, "source_ids": list(dict.fromkeys(ids))}


def _usage(item):
    gb = _PACK[item["pack_id"]]["gb"]
    used = item["used_pct"]
    renewal = "aktivdir" if item["auto_renew"] else "söndürülüb"
    return (
        f"{gb} GB paketinin {used}%-i istifadə olunub, {100 - used}%-i qalıb. "
        f"Avtomatik yenilənmə {renewal}."
    )


def _threshold(account, kb):
    if not account["packs"]:
        tariff = account["tariff"]
        row = kb.docs.get(tariff)
        title = row["title"] if row and tariff.startswith(("DM-", "PP-")) else ""
        return _answer(
            (f"Əsas tarifiniz {title}. " if title else "")
            + "Aktiv əlavə internet paketiniz yoxdur. Tarifdəki internet üçün 95% istifadə "
            "şərti tətbiq edilmir. Bu hədd yalnız daha kiçik əlavə paketə keçidə aiddir.",
            *([tariff] if title else []),
            "HP-04",
            "NET-24",
        )
    last = account["packs"][-1]
    delta = max(0, 95 - last["used_pct"])
    met = f"hələ ödənmir, {delta} faiz bəndi çatmır" if delta else "ödənir"
    return _answer(
        ("Hədd son alınmış paketə aiddir. " if len(account["packs"]) > 1 else "")
        + _usage(last)
        + f" Daha kiçik paket üçün 95% şərti {met}. "
        "Eyni və ya daha böyük həcm üçün minimum istifadə həddi yoxdur.",
        last["pack_id"],
        "NET-24",
    )


def read_status(s: str, a: dict, refs: list[str], kb) -> dict | None:
    """Read the current service snapshot, never a customer's estimate of it."""

    def has(pattern):
        return bool(re.search(pattern, s))

    if not s or has(
        r"\b(?:al|alin|alim|qos|qosun|aktiv et|aktivlesdir|ode|sifaris|tesdiqleyirem)\b|"
        r"esim|asan imza|rominq|kart|parol|kocur|operator|deaktiv|yenilenme\w* dayandir"
    ):
        return None
    packs = a["packs"]
    pack_context = any(k in _PACK for k in refs)
    if has(r"\b2525 (?:e )?20\b|\b20 (?:yaz\w* )?2525\b") and has("manat|giqa|hefte"):
        return _answer(
            "“20” SMS açar sözüdür, həcm və ya məbləğ bildirmir. " + kb.docs["NET-09"]["text"],
            "NET-09",
        )
    if (
        has("kod|ussd")
        and has("yoxla|sorgu|oyren")
        and not has("tarif|bonus|2112|artir")
        and (has("elave paket|internet qal") or pack_context and has(r"\b(?:bunu|onu|hemin)\b"))
    ):
        return _answer(kb.docs["NET-28"]["text"], "NET-28")
    if has("video|tetbiq|proqram") and has("meqabayt|mb|trafik") and has("balans|kontur"):
        return _answer(
            "Hesabda ayrıca video və ya tətbiq üzrə sərf olunan trafik göstərilmir. "
            f"Mobil balansda {money(a['mobile_q'])} var.",
            "NET-30",
        )
    # The account reports aggregate usage, never a breakdown by application.
    if (
        (pack_context or "NET-28" in refs or "NET-30" in refs or has(r"internet|trafik|meqabayt"))
        and has(r"tetbiq|proqram|video")
        and has(r"serf|apar|xerc|isled|istifade|tez (?:bit|ged|qurtar)|yeyir")
        and not has(r"loyalliq|premium|tehsil|limitsiz|pulqabi|tarif|balans")
    ):
        return _answer(
            "Hesabda tətbiqlər üzrə ayrıca sərfiyyat göstərilmir. " + kb.docs["NET-30"]["text"],
            "NET-30",
        )
    if (
        has("saatliq|limitsiz")
        and has("evvelki|aldigim|tezeden qos|birlikde")
        and (has("28 gun") or any(_PACK[i["pack_id"]]["days"] == 28 for i in packs))
    ):
        return _answer(kb.docs["NET-18"]["text"], "NET-18")
    if (
        has("teklif")
        and has("yazsam|desem")
        and has("beli|tesdiq|raziyam")
        and has("sabah|seher|sonra|kohne")
    ):
        return _answer(
            "Əvvəlki təkliflə ödəniş edilməyəcək. Yeni təklifə ayrıca razılığınız lazımdır.",
            "HP-06",
        )
    if packs and has("faiz bendi") and has("catmi|eskik|lazim|qeder"):
        return _threshold(a, kb)
    targets = re.findall(r"\b(\d+(?:\.\d+)?) gb\b", s)
    if (packs and len(targets) == 1 and has(r"kecim|kece biler|kecmek|deyisim")
            and float(targets[0]) < _PACK[packs[-1]["pack_id"]]["gb"]
            and has("faiz|qalib|istifade|islen")):
        return _threshold(a, kb)
    if len(packs) > 1 and has("qalig|qaliq|qalan") and has("novbeti dovr|gelen ay|kecir|kecek"):
        old = _PACK[packs[-2]["pack_id"]]
        current = _PACK[packs[-1]["pack_id"]]
        status = "yenilənir" if packs[-1]["auto_renew"] else "yenilənmir"
        return _answer(
            f"Əvvəlki {old['gb']} GB paketin qalığı yalnız öz müddətinin sonunadək saxlanır. "
            f"Növbəti dövrə keçmir. Son alınan {current['gb']} GB paket avtomatik {status}.",
            "NET-25",
            "NET-26",
        )
    if has("minimum|en az") and has("vursam|yuklesem|artirsam") and has("pulqabi") and has("hefte"):
        weekly = _PACK["NET-09"]
        mobile = a["mobile_q"] + 100  # PAY-03 minimum electronic top-up
        gap = max(0, weekly["price"] - mobile)
        extra = max(0, gap - a["wallet_q"])
        remainder = (
            f"Pulqabı ilə birlikdə də {money(extra)} çatmaz."
            if extra
            else f"Razılığınızla pulqabından {money(gap)} lazım olar."
            if gap
            else "Pulqabına ehtiyac olmaz."
        )
        return _answer(
            f"Minimum 1 AZN yükləsəniz, mobil balans {money(mobile)} olar. "
            f"Həftəlik 2 GB {money(weekly['price'])} edir. {remainder} Ödəniş edilmədi.",
            "PAY-03",
            "NET-09",
            "HP-05",
        )
    if packs and not has(r"\d+ gb|tarif|dayandir|legv"):
        item = packs[-1]
        pack = _PACK[item["pack_id"]]
        gap = max(0, pack["price"] - a["mobile_q"])
        if has("yenilen|tezelen") and has("eskik|catma|catmi|qepik|mebleg") and has("pulqabi|balans"):
            if not item["auto_renew"]:
                return _answer("Son paket üçün avtomatik yenilənmə söndürülüb.", pack["id"])
            missing = f"{gap} qəpik çatmır" if gap else "mobil balans kifayətdir"
            return _answer(
                f"{pack['gb']} GB paketinin yenilənməsi {money(pack['price'])} edir. "
                f"Mobil balansda {money(a['mobile_q'])} var, {missing}. "
                "Əvvəlki razılıqla pulqabından yenilənmə haqqı tutula bilməz.",
                pack["id"],
                "HP-05",
            )
        if (
            has("pulqabi.*(?:toxunma|deyme|istifade etme)")
            and has("vurmali|yuklemeli|artirmali")
            and has("hemin paket|o paketden|eyni paket|son paket")
        ):
            top_up = f"{money(gap)} yükləməlisiniz" if gap else "əlavə yükləmə lazım deyil"
            return _answer(
                f"Son {pack['gb']} GB paketinin qiyməti {money(pack['price'])} edir. "
                f"Mobil balansda {money(a['mobile_q'])} var. Pulqabına toxunmadan {top_up}. Alış edilmədi.",
                pack["id"],
                "HP-05",
            )
    if (
        has(r"sms|mesaj")
        and has("tesdiq|aktivlesme")
        and has("trafik|internet|paket|istifade|video")
        and has("gelme|evvel|gozle|catma|hele|gelene|almamis")
    ):
        return _answer("Təsdiq SMS-ini gözləyin. " + kb.docs["NET-27"]["text"], "NET-27")

    if (
        has("kod|ussd")
        and has("gotur|qosul|almaq|aktivlesdirme")
        and not has(r"\d+ gb|legv|dayan|saxla|sondur|tarife kec|yukle|balans|\bqr\b|dublikat|ofis")
    ):
        # Only resolve "that one" when the reference is unique. A past
        # comparison must never select an activation code on the user's behalf.
        choices = list(dict.fromkeys(k for k in refs if k in _PACK))
        if len(choices) == 1 and has(r"\b(?:bunu|hemin|onu|eyni|budur)\b|son paket"):
            code = choices[0]
            return _answer(
                kb.docs[code]["text"] + " Əsas tarifinizi dəyişməyə ehtiyac yoxdur.",
                code,
                "GEN-01",
            )

    if (
        has("tarif|bonus")
        and has("pulsuz|odenissiz")
        and has("qalig|qaliq|qalib")
        and has("bax|oyren|yoxla|goru")
    ):
        text = kb.docs["BAL-01"]["text"]
        if has(r"\b(?:alma|qosma|gozle|dayan)\b"):
            return _answer(text + " Yeni alış edilmədi.", "BAL-01", "HP-06")
        return None

    if has(
        "alsam|gotursem|odesem|odeyerdim|alsaydim|cixsa|qalar|hesabla|kifayet|catir|catma|"
        "istesem|qiymet|yenilenme.*pulqabi|yukle|vurum|tarif haqq|odemeyi|pulunu|sece biler"
    ):
        return None

    threshold = has(r"(?<![.])\b95\b(?![.]| (?:manat|azn|qepik|gb|mb|gun))")
    if (not packs and threshold and has("tarif|gb|giqa|internet|paket")) or (
        packs
        and has("balaca|kicik|boyu[ky]")
        and (threshold or has("faiz|islet|istifade|isled|hedd"))
        and not has(r"\d+ gb.*\d+ gb")
    ):
        return _threshold(a, kb)

    usage = has("faiz|islet|istifade|islen|serf") and has("qalib|qaliq|qalig|nece|ne qeder|yoxla")
    renewal = has("yenilen|tezelen|tezele") and has("aciq|bagli|sondurul|aktiv|hansi|ozu|avtomatik")
    count = has(r"paket\w* say|nece (?:dene )?(?:elave )?paket")
    show_packs = count or (
        (usage or renewal)
        and has("paketim|paketlerim|hefteliyim|ayligim|heresi|iki paket|evvelki paket|ikisi|o birinin")
        and not has("nece dayandir|stop|sil|legv|deyis|nece oyren|kod|tarif deyi")
    )
    line = has(r"(?:xett|nomre)\w* (?:hazirda |indi )?(?:status|veziyyet|aciq|bagli|aktiv)")
    refusal = has(r"imtina edirem|fikrimden dasindim|\b(?:alma|qosma|dayan)\b")
    both = has(
        r"her iki (?:qal|balans)|iki balans|pulqabi.*(?:balans|nomre|kontur)|"
        r"(?:balans|nomre|kontur).*pulqabi"
    )
    funds = both or has("balans|pulqabi|manat|azn|kontur|wallet")
    if not (
        show_packs
        and (renewal or funds or has("heresi|iki paket|evvelki paket"))
        or funds
        and (line or refusal and has("qal|balans|pul cix|tutul"))
        or both
        and has("gorunur|cem[il]|toplam")
    ):
        return None
    if has("pulqabi.*(?:toxunma|istifade etme|deyme)|budce|hesabdan|avtomatik tut|almaq isteyirem"):
        return None
    rows, ids = [], []
    if refusal:
        rows.append("Yeni alış edilmədi. Bu sorğu üzrə pul tutulmadı.")
        ids.append("HP-06")
    if line:
        if a["line_status"] == "outgoing_blocked":
            rows.append("Xəttiniz birtərəfli bağlıdır.")
            ids.append("LINE-03")
        else:
            rows.append("Xəttiniz aktivdir.")
    if show_packs:
        if not packs:
            rows.append("Aktiv əlavə internet paketiniz yoxdur.")
        else:
            rows.append(f"Hesabınızda {len(packs)} aktiv əlavə internet paketi var.")
            rows.extend(_usage(item) for item in packs)
            ids.extend(item["pack_id"] for item in packs)
            if len(packs) > 1 and renewal:
                ids.append("NET-25")
    if funds:
        rows.append(f"Mobil balansda {money(a['mobile_q'])}, pulqabında {money(a['wallet_q'])} var.")
        if has(r"cem[il]|birlikde|toplam|umumi mebleg"):
            rows.append(f"Cəmi {money(a['mobile_q'] + a['wallet_q'])}.")
    return _answer(" ".join(rows), *ids)
