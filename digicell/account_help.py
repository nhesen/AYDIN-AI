"""Read-only account rules that depend on a balance, a calculation or a previous FAQ."""

from __future__ import annotations

import re

from .constraints import limits, no_wallet, payment_amount
from .payments import money


def account_help(s: str, a: dict, last_refs: list[str], docs: dict) -> dict | None:
    def has(pattern):
        return bool(re.search(pattern, s))

    def answer(text, *refs):
        return {"reply": text, "source_ids": list(refs)}

    blocked = a.get("line_status") == "outgoing_blocked"
    if (
        has("pul ?qabi|wallet")
        and has(r"balans|nomre|xett")
        and has(r"kocur|transfer|(?:nomre|balans)\w* (?:pul |mebleg\w* )?kecir")
        and not no_wallet(s)
        and limits(s)[1] is None
    ):
        text = "Buradan pul köçürə və balansı artıra bilmirəm. Ödəniş edilmədi."
        if blocked:
            return answer(text + " " + docs["LINE-04"]["text"], "HP-01", "LINE-04")
        return answer(text, "HP-01")

    # A FAQ follow-up must never handle a fresh purchase or a wallet instruction.
    if has(r"\b(?:al|alin|qos|qosun|aktiv et|aktivlesdir|sifaris|tesdiq|pulqabi\w*|wallet)\b"):
        return None

    # Keep the previous public service for an elliptical follow-up. A new
    # number, another product or a payment instruction changes the subject.
    if (
        any(k in last_refs for k in ("SUP-02", "SUP-03"))
        and has(r"zeng|danis|yigsa|cavab ver|telefon merkezi")
        and has(r"gece|saat|deqiqe|neceye|pul tutur|qepik")
        and not has(r"\b\d{3,}\b|ev telefon|seher|rominq|xaric|tarif|paket|\bgb\b|olkedaxili")
    ):
        codes = ["SUP-02"]
        if has("premium") and not has(r"premium\w* .{0,30}(?:deyil|daxil olma)"):
            codes.append("SUP-03")
        return answer("\n".join(docs[k]["text"] for k in codes), *codes)

    if (
        "ESIM-04" in last_refs
        and has(r"profil|qr|esim|skan|oxut|oxud")
        and has(r"sil|yenisi|yeni kod|deyis|dublikat|limit|besinci|5 ci")
        and not has(r"kart|balans|asan ?imza|pin|puk|sifre|qiymet|pulsuz")
    ):
        return answer(
            "QR kod 12 ayda ən çox 5 dəfə oxudulur. Bu həddə çatmısınızsa, yeni kod lazımdır. "
            + docs["ESIM-05"]["text"],
            "ESIM-04",
            "ESIM-05",
        )

    if (
        "PAY-06" in last_refs
        and has(r"acim|acmaq|acdir|berpa|blok|gozleye bilmir|gozlemeden")
        and has(r"sms|mesaj|hara yaz|ne yaz|nomreye|ne gonder|neceye|neciye")
        and not has(r"\b(?!1001\b)\d{3,}\b|sim|rominq|paket|tarif|abune|seriya|xett")
    ):
        return answer(docs["PAY-06"]["text"], "PAY-06")

    if (
        has(r"\b1111\b")
        and has(r"zeng|danis|deqiqe|qepik")
        and not has(r"\b012\b|seher|ev telefon|olkedaxili|tarif.*deqiqe|rominq|xaric")
    ):
        if has("premium") and not has(r"premium\w* .{0,30}(?:deyil|daxil olma)"):
            return answer(docs["SUP-03"]["text"], "SUP-03")
        return answer(
            "Premium seqmentinə daxil olmayan Azercell abunəçisi üçün *1111-ə bir zəng "
            "müddətindən asılı olmayaraq cəmi 10 qəpikdir (0,10 AZN). "
            "Digər yerli operatorun abunəçisinə öz tarifinin şəbəkəxarici zəng qiyməti tətbiq olunur.",
            "SUP-02",
        )

    card = has(r"danisiq kart|odenis kart|kontur kart|yukleme kod|13 reqem|kart\w* kod")
    failures = re.search(r"\b(bir|iki|1|2) (?:defe|cehd|kere) (?:seh[vf]|yanlis)", s)
    if card and failures:
        remaining = 1 if failures[1] in ("iki", "2") else 2
        return answer(f"{remaining} cəhdiniz qalır. " + docs["PAY-06"]["text"], "PAY-06")
    if (
        "BAL-05" in last_refs
        and has(r"balans\w* artir|nomre\w* yukle")
        and has(r"kod|hansi|nece yig|prefiks")
        and not has("rominq|xaric|sehv|blok|yoxla|bura yaz|sene gonder")
    ):
        return answer(docs["PAY-04"]["text"] + " Kodu çata yazmayın.", "PAY-04")
    if card and has(r"istifade olun|islenib|yuklenib|yuklemis|seriya|bura yaz|sene gonder"):
        return answer(
            "Kartın yükləmə kodunu çata göndərməyin. " + docs["BAL-05"]["text"], "BAL-05", "HP-08"
        )

    if (
        "NET-15" in last_refs
        and has(r"trafik|qali[qg]|pul cixmasin|yenilenmesin")
        and has(r"saxla|isle[dty]|itirme|qalsin|sonuna|bitir")
        and not has(r"\bstop\b|heftelik|ayliq|28 gun|7 gun|\d+ gb")
    ):
        return answer(
            docs["NET-14"]["text"] + " Bu paketlərin hər biri 24 saat qüvvədədir.",
            "NET-14",
            "NET-12",
            "NET-13",
        )

    if has("asan ?imza") and has("ode|haqq") and has(r"\b90 gun|deaktivles"):
        return answer(docs["PAY-07"]["text"] + " " + docs["LINE-05"]["text"], "PAY-07", "LINE-05")
    if has("yukle") and has("nece gun|ne qeder muddet") and has("xett|nomre|aciq|aktiv"):
        # PAY-01 covers 1.00–19.99 AZN. Leave the unpublished 20–24.99 range
        # and questions about multiple amounts to the existing FAQ workflow.
        q = payment_amount(s)
        if q is not None and 100 <= q < 2000 and len(re.findall(r"\d+ (?:manat|azn)", s)) <= 1:
            days = max(n for n in (1, 2, 3, 5, 10) if n * 100 <= q)
            text = (
                f"Tarif yenilənməsə, {money(q)} yüklədiyiniz gündən xətt {days} gün aktiv qalar. "
                "Əvvəlki balans bu müddəti uzatmır."
            )
            if blocked:
                return answer(
                    f"Mobil balansınızda {money(a['mobile_q'])} olsa da, xəttiniz birtərəfli bağlıdır. "
                    + text,
                    "LINE-03",
                    "LINE-01",
                    "PAY-01",
                )
            return answer(text, "LINE-01", "PAY-01")
    return None
