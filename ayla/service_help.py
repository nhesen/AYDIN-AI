"""Read-only questions whose service may be implicit in the last public answer."""

from __future__ import annotations

import re
from decimal import Decimal

from .knowledge import Knowledge


def _game_cost(s: str, text: str) -> str:
    """Use published daily and per-reply rates, never a claimed account debit."""
    words = "sifir bir iki uc dord bes alti yeddi sekkiz doqquz on".split()
    count = re.search(r"\b(\d{1,4}|[a-z]+) (?:dene |defe )?cavab\b", s)
    rates = re.search(r"günlük haqq (\d+,\d+) AZN, hər cavab isə (\d+,\d+) AZN", text)
    if not count or not rates or (not count[1].isdigit() and count[1] not in words):
        return ""
    # Never take only the last word of a compound number, e.g. "on beş".
    if re.search(
        r"\b(on|iyirmi|otuz|qirx|elli|altmis|yetmis|seksen|doxsan|yuz|min) $", s[: count.start()]
    ):
        return ""
    n = int(count[1]) if count[1].isdigit() else words.index(count[1])
    day, unit = (Decimal(v.replace(",", ".")) for v in rates.groups())
    total = format(day + n * unit, ".2f").replace(".", ",")
    return f"Bir günlük haqq və {n} cavab birlikdə {total} AZN edir. Bu, tarif üzrə hesablamadır."


def service_help(s: str, tariff: str, refs: list[str], kb: Knowledge, matched: list[str]) -> dict | None:
    """Resolve public FAQs before interpreting data allowances as purchase amounts."""

    def has(pattern):
        return bool(re.search(pattern, s))

    if (
        has(r"tarifim|(?:cari|hazirki|indiki) tarif")
        and has(r"instagram|messenger|facebook|whatsapp|tiktok|youtube|sosial sebek")
        and not has(r"digimax|premium|elave paket|sifaris|\b(?:al|qos|aktiv et)\b")
        and tariff in kb.docs
        and tariff.startswith(("DM-", "PP-"))
    ):
        result = kb.render([tariff])
        result["reply"] = "Cari tarifiniz " + result["reply"]
        return result

    # A new, explicitly named service takes precedence over an earlier topic.
    first = matched[0] if matched else ""
    # Coverage and speed are shared by both education plans, but prices and
    # allowances are period-specific. An isolated "daily" can be a follow-up.
    education = {"NET-19", "NET-20", "NET-21"}
    if (
        first in education
        or (
            refs
            and refs[0] in education
            and first in {"", "NET-12", "NET-13"}
            and not has(r"\d+ (?:mb|gb)|\b(?:2525|stop|minus)\b|elave internet|digimax|premium|limitsiz")
        )
    ) and not has(r"\b(?:al|qos|sifaris|aktiv et|tesdiq)\b|dayandir|legv"):
        coverage = has(r"fayl|pdf|sened|video|brauzer|yazisma|sesli|suret|meqabit|mbit")
        terms = has(r"hecm|nece gi|nece gb|neceye|qiymet|haqqi|nece manat|nece gun")
        if coverage or terms:
            daily = has(r"gunluk|gunluy|24 saat|\b(?:bir|1) gun\b")
            monthly = has(r"ayliq|aylig|30 gun|\b(?:bir|1) ay\b")
            plans = [k for k, active in (("NET-20", daily), ("NET-21", monthly)) if active]
            if not plans and terms:
                plans = [k for k in matched if k in {"NET-20", "NET-21"}]
                if not plans:
                    plans = [k for k in refs if k in {"NET-20", "NET-21"}]
            if coverage:
                plans.append("NET-19")
            if plans:
                return kb.render(plans)

    if first in {"NET-14", "NET-15", "NET-19", "OFF-01", "OFF-02"}:
        return kb.render(matched)
    if first.startswith("VAS-") or (
        not first and refs and refs[0].startswith("VAS-") and has(r"\b(bunu|onu|hemin|oyun|abune)")
    ):
        service = first or refs[0]
        if service != "VAS-01" and has("bagla|dayandir|legv|sondur|imtina|stop|hara yaz"):
            result = kb.render([service, "VAS-01"])
            result["reply"] = "Buradan abunəliyi dayandıra bilmirəm. " + result["reply"]
            return result
        if service == "VAS-08" and (cost := _game_cost(s, kb.docs[service]["text"])):
            result = kb.render([service])
            result["reply"] = cost + " " + result["reply"]
            return result

    if not refs:
        return None
    if (
        first in ("", "SUP-06")
        and refs[0].startswith("SIM-")
        and has("qiymet|neceye|hara yaxinlas|ofis")
    ):
        office = has("tbilisi prospekt|inzibati ofis|bas ofis")
        return kb.render(["SIM-01", "SUP-06"] if office else ["SIM-01"])
    if first:
        return None
    if refs[0] in {"NET-19", "NET-20", "NET-21"} and has("fayl|videozeng|brauzer"):
        return kb.render(["NET-19"])
    if refs[0] in {"BAL-01", "BAL-02", "BAL-06", "BAL-07"}:
        if has("bildiris|sms|mesaj") and has("yadda|saxla|sonra oxu"):
            return kb.render(["BAL-07"])
    if any(code.startswith(("ID-", "ESIM-09", "ESIM-10")) for code in refs):
        if has("sertifikat|mobil xidmet") and has("bagla|legv|deaktiv|imtina"):
            return kb.render(["OFF-01", "OFF-02"])
    if has("loyal|7575|sms|acar soz") and has("loyal|sec|qosul|hara|neceye|gonder"):
        plans = [
            code for code in refs if code.startswith(("DM-", "PP-")) and code not in {"DM-07", "PP-03"}
        ]
        if len(plans) == 1 and not has(r"\d+ (?:gb|mb)|paket|rominq|balans"):
            return kb.render([plans[0], "PP-03" if plans[0].startswith("PP-") else "DM-07"])
    return None
