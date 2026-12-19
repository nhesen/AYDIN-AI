"""DigiCell staff board. Never forward transcripts, bearer tokens or account identifiers."""
from __future__ import annotations

import os

from . import config
import secrets
import time
from pathlib import Path
from typing import Literal

from fastapi import Depends, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from . import care, tariffs
from .state import key

WINDOW = 900
CODES = ("connection", "usage", "wifi", "transfer", "topup", "sms", "voice")
ASSETS = Path(__file__).resolve().parent / "staff"
GUIDE = {
    "voice": "Səs xidmətini və serverin giriş icazəsini yoxlayın. Hələlik mesajı mətnlə yazın.",
    "topup": "Pul tutulubsa, təkrar ödəməyin. Kart rekvizitlərini paylaşmayın.",
    "transfer": "Əvvəlki köçürmənin nəticəsini dəqiqləşdirənədək yenidən pul göndərməyin.",
    "connection": "Yenidən paket almağa tələsməyin. Bərpa bildirişindən sonra bağlantını yoxlayın.",
    "sms": "Gecikmiş təsdiq kodlarını paylaşmayın.",
    "wifi": "Araşdırma zamanı mobil datanı söndürüb Wi-Fi bağlantısını yoxlayın.",
    "usage": "Mobil trafik sayğacını paket müddəti üzrə yoxlayın.",
}


def enabled():
    token = config.get("DIGICELL_ADMIN_TOKEN", "")
    return len(token) >= 32 and token.isascii() and token.isalnum()


def authorize(authorization: str = Header(default="")):
    if not enabled() or not secrets.compare_digest(
        authorization.encode(), ("Bearer " + config.get("DIGICELL_ADMIN_TOKEN", "")).encode()
    ):
        raise HTTPException(401, "Giriş açarını yoxlayın.")


def count(record, now):
    return sum(t > now - WINDOW for t in record.get("visits", {}).values())


def incident(db, code, sid, state, request_id=None):
    now = time.time()
    with db.update("incidents", code) as row:
        visits = {k: t for k, t in row.get("visits", {}).items() if t > now - WINDOW}
        if request_id:
            events = {k: t for k, t in row.get("events", {}).items() if t > now - WINDOW}
            event = key("report-event", sid, request_id)
            if event not in events:
                if len(events) >= 4096:
                    events.pop(next(iter(events)))
                events[event] = now
            row["events"] = events
        visitor = key("report", sid)
        visits.pop(visitor, None)
        if len(visits) >= 4096:
            visits.pop(next(iter(visits)))
        visits[visitor] = now
        row["visits"] = visits
        status = row.get("status", "watch")
    state.setdefault("watch", {})[code] = now
    if status == "open":
        return f"DigiCell dəstək qrupu bu mövzuda ümumi nasazlığı təsdiqləyib. {GUIDE[code]}"
    return ""


def alerts(db, state, mark):
    notices = []
    for code, when in list(state.get("watch", {}).items()):
        row = db.snapshot("incidents", code)
        if row.get("changed", 0) <= when:
            continue
        if row["status"] == "resolved":
            if when >= row.get("started", 0) - WINDOW:
                notices.append(f"«{care.GROUPS[code][1]}» üzrə ümumi nasazlıq aradan qaldırılıb. "
                               "Xidməti yenidən yoxlayın." + (" Əvvəlki ödənişi təkrarlamayın." if code in {"transfer", "topup"} else ""))
            if mark:
                state["watch"].pop(code, None)
        elif row["status"] == "open" and when >= row["changed"] - WINDOW:
            notices.append(f"«{care.GROUPS[code][1]}» üzrə nasazlıq təsdiqlənib. {GUIDE[code]}")
            if mark:
                state["watch"][code] = row["changed"]
    return notices


def forward(db, state, sid):
    """Consume only a server-authored summary offered in the last turn."""
    from .dialogue import say
    state.pop("pending", None)
    offered = state.pop("handoff", None)
    if not offered or not enabled():
        return say("Göndərmək üçün əvvəlcə operator xülasəsini hazırlayın. Canlı dəstək üçün onlayn xidmətdə “Operator” yazın.", "SUP-01", "HP-08")
    token = key("handoff", sid, offered["turn"])
    now = time.time()
    with db.update("staff", "queue") as inbox:
        entries = {k: v for k, v in inbox.get("entries", {}).items() if v["at"] > now - 21600}
        if token not in entries:
            if len(entries) >= 200:
                return say("Müraciət növbəsi doludur. Xülasəni rəsmi onlayn dəstəyə kopyalayın.", "SUP-01", "HP-08")
            entries[token] = {"at": now, "text": offered["text"], "topic": offered["topic"]}
        inbox["entries"] = entries
    return say("Yalnız xülasə DigiCell operator panelinə göndərildi. Canlı operatora qoşulma baş verməyib.", "HP-08")


def after_turn(db, state, turn, result, account):
    code = result.pop("_report", None)
    group = result.pop("_case_code", None)
    result.pop("_care", None)
    state.pop("handoff", None)
    if not enabled():
        return
    state["subscriber_tariff"] = account["tariff"]
    if (result.get("kind") in {"quote", "success", "receipt_status"} or result.get("_shield")
            or result.get("account_stale") or "HP-07" in result["source_ids"]):
        return
    if result.get("summary"):
        state["handoff"] = {"text": result["summary"][:700], "topic": group or "other", "turn": key(turn["request_id"])}
        result["suggestions"] = [care.FORWARD, *result.get("suggestions", [])][:3]
        result["reply"] += f" Yalnız xülasəni DigiCell panelinə ötürmək üçün “{care.FORWARD}” yazın."
    if code in CODES:
        message = incident(db, code, turn["session_id"], state, turn["request_id"])
        if message:
            result["reply"] = message + "\n" + result["reply"]
    notices = alerts(db, state, True)
    note = tariffs.notification(db, account, state, mark=True)
    if note and result.get("_tariff") != account["tariff"]:
        notices.append(note)
    if notices:
        result["reply"] += "\n\n" + "\n".join(notices)


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    code: str = Field(max_length=32)
    action: Literal["open", "resolved"]
    revision: int = Field(ge=0)


class Close(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ticket: str = Field(pattern=r"^[a-f0-9]{64}$")


def overview(db):
    now = time.time()
    groups = []
    visitors = {}
    for code in CODES:
        row = db.snapshot("incidents", code)
        parent, name, _ = care.GROUPS[code]
        visitors.setdefault(parent, set()).update(
            sid for sid, stamp in row.get("visits", {}).items() if stamp > now - WINDOW
        )
        n = count(row, now)
        events = sum(t > now - WINDOW for t in row.get("events", {}).values())
        groups.append(dict(reports=max(n, events), code=code, parent=parent, name=name, count=n, status=row.get("status", "watch"),
                           level="high" if n >= 10 else "rising" if n >= 3 else "normal",
                           revision=row.get("revision", 0), guide=GUIDE[code]))
    tickets = [dict(ticket=k, **v) for k, v in db.snapshot("staff", "queue").get("entries", {}).items()
               if v["at"] > now - 21600]
    categories = [{"name": name, "count": len(ids),
                   "level": "high" if len(ids) >= 10 else "rising" if len(ids) >= 3 else "normal"}
                  for name, ids in visitors.items()]
    return dict(groups=groups, categories=categories, tickets=tickets[::-1], tariffs=tariffs.overview(db), at=now)


def install(app, db):
    if not enabled():
        return

    @app.get("/admin")
    def home():
        return FileResponse(ASSETS / "index.html")

    @app.get("/admin/app.js")
    def script():
        return FileResponse(ASSETS / "app.js", media_type="text/javascript")

    protected = [Depends(authorize)]

    @app.get("/admin/data", dependencies=protected)
    def data():
        return overview(db)

    @app.post("/admin/status", dependencies=protected)
    def edit(change: Command):
        if change.code not in CODES:
            raise HTTPException(400, "Mövzu tanınmadı.")
        with db.update("incidents", change.code) as record:
            if record.get("revision", 0) != change.revision:
                raise HTTPException(409, "Status dəyişib. Paneli yeniləyin.")
            now = time.time()
            if change.action == "open":
                if record.get("status") == "open" or not count(record, now):
                    raise HTTPException(409, "Aktiv müraciət tələb olunur.")
                record["started"] = now
            elif record.get("status") != "open":
                raise HTTPException(409, "Əvvəl nasazlığı təsdiqləyin.")
            record.update(status=change.action, changed=now, revision=change.revision + 1)
        return {"ok": True}

    @app.post("/admin/close", dependencies=protected)
    def close(body: Close):
        with db.update("staff", "queue") as inbox:
            inbox.get("entries", {}).pop(body.ticket, None)
        return {"ok": True}

    @app.post("/admin/tariff", dependencies=protected)
    def publish(body: tariffs.Change):
        return tariffs.publish(db, body)
