"""Staff-approved notices overlay the frozen catalogue without changing billing."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import re

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .payments import money
from .shopping import _BASE

PERIOD = {"DM-01": 1, "DM-02": 7, "DM-03": 14}
BAKU = timezone(timedelta(hours=4))


def today():
    return datetime.now(BAKU).date().isoformat()


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    code: str = Field(max_length=12)
    revision: int = Field(ge=0)
    cancel: bool = False
    price: int | None = Field(default=None, ge=1, le=99999)
    mb: int | None = Field(default=None, ge=0, le=1000000)
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d\d-\d\d$")


def current(data, code, when):
    price, gb = _BASE[code]
    return next((h for h in reversed(data.get(code, {}).get("events", []))
                 if not h.get("cancelled") and h["date"] <= when), {"price": price, "mb": round(gb * 1000)})


def publish(db, body):
    if body.code not in _BASE:
        raise HTTPException(400, "Tarif tapılmadı.")
    with db.update("notice", "tariffs", ttl=365 * 86400) as data:
        item = data.setdefault(body.code, {"revision": 0, "events": []})
        if body.revision != item["revision"]:
            raise HTTPException(409, "Tarif dəyişib. Paneli yeniləyin.")
        log = item["events"]
        day = today()
        scheduled = log and not log[-1].get("cancelled") and log[-1]["date"] > day
        if body.cancel:
            if not scheduled:
                raise HTTPException(409, "Ləğv ediləcək gələcək dəyişiklik yoxdur.")
            log[-1]["cancelled"] = True
        else:
            if scheduled:
                raise HTTPException(409, "Əvvəlki planlaşdırılmış elanı əvvəlcə ləğv edin.")
            try:
                date.fromisoformat(body.date or "")
            except ValueError:
                raise HTTPException(400, "Tarixi yoxlayın.") from None
            if body.date < day or body.mb is None or body.price is None:
                raise HTTPException(400, "Tarix bu gündən əvvəl ola bilməz. Qiymət və trafik tələb olunur.")
            previous = current(data, body.code, day)
            if (body.price, body.mb) == (previous["price"], previous["mb"]):
                raise HTTPException(400, "Qiymət və ya trafik dəyişməlidir.")
            log.append(dict(date=body.date, price=body.price, mb=body.mb,
                            old_price=previous["price"], old_mb=previous["mb"]))
            item["events"] = log[-32:]
        item["revision"] += 1
    return {"ok": True}


def volume(mb):
    return f"{mb // 1000} GB" if mb and mb % 1000 == 0 else f"{mb} MB"


def describe(code, h, day):
    from .dialogue import DOC
    status = "Planlaşdırılıb" if h["date"] > day else "Qüvvəyə minib"
    if h.get("cancelled"):
        status = "Plan ləğv edilib"
    delta = h["price"] - h["old_price"]
    info = []
    if delta:
        info.append(f"{money(h['old_price'])} → {money(h['price'])} ({money(abs(delta))} {'artım' if delta > 0 else 'azalma'})")
    if h["old_mb"] != h["mb"]:
        info.append(f"ümumi internet {volume(h['old_mb'])} → {volume(h['mb'])}")
    return f"{DOC[code]['title']} · {status} · {h['date']}. " + ", ".join(info) + "."


def overview(db):
    from .dialogue import DOC
    data = db.snapshot("notice", "tariffs")
    day = today()
    plans, history = [], []
    for code in _BASE:
        row = data.get(code, {})
        now = current(data, code, day)
        plans.append(dict(code=code, name=DOC[code]["title"], price=now["price"], mb=now["mb"],
                          revision=row.get("revision", 0)))
        for h in reversed(row.get("events", [])):
            history.append(dict(code=code, revision=row["revision"], text=describe(code, h, day),
                                date=h["date"], cancel=h["date"] > day and not h.get("cancelled")))
    return dict(today=day, plans=plans, history=sorted(history, key=lambda h: h["date"], reverse=True))


def notification(db, account, state, mark):
    code = account["tariff"]
    row = db.snapshot("notice", "tariffs").get(code)
    if not row:
        return None
    day = today()
    latest = row["events"][-1]
    marker = [code, row["revision"], day >= latest["date"] and not latest.get("cancelled")]
    if state.get("tariff_seen") == marker:
        return None
    if mark:
        state["tariff_seen"] = marker
    return "DigiCell operatorunun elanı · " + describe(code, latest, day) + " Elan rəsmi bilik bazasında təsdiqlənməyib."


def answer(s, a, db, decision):
    from .dialogue import DOC, say
    if not a or not re.search(r"tarif|digimax|premium", s):
        return None
    if re.search(r"tarifimi (?:deyis|kec)|kecsem|deyissem|kecid|deyisende|deyismeden|deyisdir|dayandir|avtomatik|sifaris|\bal\b|kampaniya|guzest|ucuzlasdir", s):
        return None
    asking = re.search(r"deyisib|deyisiklik|deyisec|deyisdi|deyisirmi|bahalas|ucuzlas|qiymet.*(?:art|qalx|enib)|evvelki qiymet|qiymet tarix|yeni qiymet|bildirisleri", s)
    if not asking and (decision or {}).get("intent") == "tariff_change":
        asking = re.search(r"deyis|bahala|evvel|artim|ucuzlas|yenilik|qiymet.*ferq", s)
    if not asking and not (db and re.search(r"tarifim|cari tarif|indiki tarif", s) and re.search(r"qiymet|necey|ne qeder|haqqi|necedir|nedir|nece gb", s)):
        return None
    code = a["tariff"]
    if re.search(r"digimax|premium", s):
        from .knowledge import normalize
        named = [c for c in _BASE if normalize(DOC[c]["title"]) in s]
        if len(named) == 1:
            code = named[0]
        elif "tarifim" not in s:
            return say("Hansı tarifin qiymətindəki dəyişikliyi yoxlayım? Tarifin tam adını yazın.", _tariff=True)
    if code not in _BASE:
        if not asking:
            return None
        return say("Bu tarif üzrə təsdiqlənmiş dəyişiklik tarixçəsi yoxdur. Variantınızı tətbiqdə yoxlayın və ya onlayn dəstəkdə “Operator” yazın.", "TAR-09", "SUP-01", _tariff=True)
    data = db.snapshot("notice", "tariffs") if db else {}
    events = data.get(code, {}).get("events", [])
    if not asking and not events:
        return None
    day = today()
    # The operator's notice is not a replacement for the official source.
    live = current({}, code, day)
    period = PERIOD.get(code, 28)
    ids = [code]
    msg = f"Rəsmi bilik bazasına görə {DOC[code]['title']} · {period} gün üçün {money(live['price'])}, {volume(live['mb'])} ümumi internet."
    if code == "DM-01":
        msg += " Qoşulma saatından asılı olmayaraq növbəti yenilənmə 00:00-dan sonra olur."
    if not events:
        msg += " Əvvəlki qiymət və dəyişiklik tarixi barədə təsdiqlənmiş məlumat yoxdur."
    else:
        msg += "\nDigiCell operatorunun elanları (rəsmi bilik bazasında təsdiqlənməyib) · " + "\n".join(describe(code, row, day) for row in reversed(events[-3:]))
        price = live["price"]
        cheaper = [(_BASE[c][0], c) for c in _BASE
                   if PERIOD.get(c, 28) == period and _BASE[c][0] < price]
        if cheaper:
            cost, alt = max(cheaper)
            mb = current({}, alt, day)["mb"]
            msg += (f"\nRəsmi bilik bazasına görə daha ucuz seçim — {DOC[alt]['title']}, {money(cost)}, "
                    f"{volume(mb)} ümumi internet. Keçid zamanı əvvəlki tarifin qalıq bonusları silinir.")
            ids += [alt, "TAR-02"]
    return say(msg, *ids, _tariff=code, suggestions=["Tarifləri müqayisə et", "Mənə uyğun paket tap"])
