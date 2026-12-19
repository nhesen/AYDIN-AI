"""HackProp evaluation endpoint and optional local-only practice adapter."""

from __future__ import annotations

import os
import secrets
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import transport
from .dialogue import DOC, KB, TARIFFS, assist, say
from .dialogue_ai import respond
from .ingress import IngressMiddleware
from .openai_api import observe_selection
from .payments import PACKS, get_account, public_account, read_account
from .state import Store, key, remember

STATIC = Path(__file__).resolve().parents[1] / "static"
app = FastAPI(title="AYDIN AI", docs_url=None, redoc_url=None, openapi_url=None)
db = Store()
if KB.ai.provider == "qwen" and os.getenv("AYDIN_WARMUP") == "1":
    threading.Thread(target=KB.ai.warmup, daemon=True).start()
FIXTURES = {
    "split": "Bölünmüş ödəniş · 6 + 5 ₼",
    "standard": "Mobil balans · 15 ₼",
    "exact": "Dəqiq məbləğ · 4 ₼",
    "wallet": "Yalnız pulqabı · 12 ₼",
    "low": "Çatışmayan 1 qəpik",
    "blocked": "Birtərəfli bağlı xətt",
    "used94": "6 GB · 94% istifadə",
    "used95": "6 GB · 95% istifadə",
    "weekly": "Həftəlik paket · 42% istifadə",
    "offline": "Rominq bağlıdır",
    "reject_once": "İlk alış rədd edilir",
    "lost_once": "Alışdan sonra cavab itir",
}


class Payload(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True,
        str_min_length=1,
        str_max_length=4096,
        hide_input_in_errors=True,
    )


class Turn(Payload):
    session_id: str = Field(max_length=256)
    request_id: str = Field(max_length=256)
    message: str
    account_token: str = Field(repr=False)


class Start(Payload):
    fixture: str


class PlannerEdit(Payload):
    wallet: bool | None = None
    budget: int | None = Field(default=None, ge=0, le=999999)


class Message(Payload):
    session: str = Field(max_length=128)
    client_id: str = Field(max_length=128)
    message: str
    planner: PlannerEdit | None = None


@app.exception_handler(RequestValidationError)
async def invalid(_request, _exc):
    return JSONResponse({"detail": "Sorğu sahələrini yoxlayın."}, status_code=400)


@app.middleware("http")
async def headers(request: Request, call_next):
    try:
        res = await call_next(request)
    except Exception:
        # Never forward request payloads or exception details to clients or access logs.
        return JSONResponse({"detail": "Xidmət müvəqqəti əlçatan deyil."}, status_code=503)
    res.headers["Cache-Control"] = "no-store"
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Referrer-Policy"] = "no-referrer"
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; "
        "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    return res


app.add_middleware(IngressMiddleware)


def process(turn, *, planner=None):
    rid = turn["request_id"]
    fp = key(turn["account_token"], turn["message"])
    if planner is not None:
        fp = key(fp, planner.model_dump())
    with db.update("chat", turn["session_id"]) as state:
        cached = state.get("cache", {}).get(rid)
        if cached:
            if cached[0] != fp:
                return say("Sorğunun məlumatları uyğun gəlmir. Yeni mesaj göndərin.", "HP-03")
            return cached[1]
        # A turn token is single-use across request IDs. Keep only a digest,
        # bounded by the same 80-turn window as response replay.
        token_digest = key("turn", turn["account_token"])
        if token_digest in state.get("accepted_tokens", []):
            return say("Sorğunun məlumatları uyğun gəlmir. Yeni mesaj göndərin.", "HP-03")
        status, account = read_account(turn)
        if account is None:
            # A delayed packet must not erase another turn's valid quote.
            # For unknown upstream failures invalidate stale consent instead.
            if status not in (401, 403):
                state.pop("pending", None)
            return assist(
                "Hesabı yoxlaya bilmədim. Alış sorğusu göndərilmədi.",
                "Hesab məlumatlarımı yoxlamaq mümkün olmur.",
                "HP-04",
            )
        account_key = key(account["account_id"])
        if state.setdefault("account_key", account_key) != account_key:
            return say("Hesab bu dialoqa aid deyil. Əməliyyat edilmədi.", "HP-03")
        # Previews are local. Consume any edits under the same lock as the next
        # turn, before even a typed confirmation can reach the consent handler.
        if planner is not None:
            for field in ("pending", "choice", "gb", "days", "minimum"):
                state.pop(field, None)
            if planner.wallet is not None:
                state["wallet"] = planner.wallet
            if planner.budget is not None:
                state["budget"] = planner.budget
        with observe_selection() as trace:
            result = respond(turn, account, state, trace)
        if transport.PRACTICE:
            result["wallet_allowed"] = state.get("wallet", True)
            result["wallet_limit"] = state.get("wallet_limit")
            result["budget"] = state.get("budget")
        if trace and transport.PRACTICE:
            result["ai_status"] = trace["status"]
            if "elapsed_ms" in trace:
                result["ai_ms"] = trace["elapsed_ms"]
            if trace.get("tier"):
                result["ai_tier"] = trace["tier"]
        if result.get("kind") == "support" and "HP-07" in result["source_ids"]:
            # The response may be missing after an accepted charge. The UI must
            # not label the snapshot taken before the POST as current.
            result["account_stale"] = True
            result["suggestions"] = ["Balansımı göstər", "Operatorla əlaqə"]
        if result.get("summary"):
            state["issue"] = result["summary"]
        result.setdefault("account", public_account(account))
        result["pending"] = bool(state.get("pending"))
        result.setdefault("kind", "info")
        state["accepted_tokens"] = [*state.get("accepted_tokens", [])[-79:], token_digest]
        # The public event contract has no UI fields. Do not retain a separate
        # balance snapshot and an entire pack list for each replayable turn.
        if not transport.PRACTICE:
            result = {field: result[field] for field in ("reply", "source_ids")}
        remember(state, rid, fp, result)
        return result


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "practice": transport.PRACTICE,
        "sources": len(DOC),
        "provider": KB.ai.provider,
    }


@app.get("/ready")
def readiness():
    if not db.ready():
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}


@app.post("/chat")
def chat(body: Turn):
    result = process(body.model_dump())
    return {k: result[k] for k in ("reply", "source_ids")}


if transport.PRACTICE:
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    @app.get("/ui/config")
    def config():
        refs = {k: {f: row[f] for f in ("title", "text")} for k, row in DOC.items()}
        return {
            "fixtures": FIXTURES,
            "packs": PACKS,
            "tariffs": TARIFFS,
            "sources": refs,
            "provider": KB.ai.provider,
            **(
                {"ai_model": KB.ai.model, "ai_mode": KB.ai.tier, "ai_effort": KB.ai.effort}
                if KB.ai.provider == "openai"
                else {}
            ),
        }

    def practice_turn(payload):
        status, turn = transport.call("/practice/turn", payload)
        if status != 200 or not all(isinstance(turn.get(f), str) and turn[f] for f in Turn.model_fields):
            raise HTTPException(410 if status == 404 else 503, "Sınaq hesabına qoşulmaq alınmadı.")
        return turn

    @app.post("/ui/start")
    def start(body: Start):
        if body.fixture not in FIXTURES:
            raise HTTPException(400, "Hesab növünü yoxlayın.")
        turn = practice_turn({"fixture": body.fixture, "message": "Salam"})
        account = get_account(turn)
        if not account:
            raise HTTPException(503, "Hesab əlçatan deyil.")
        handle = secrets.token_urlsafe(24)
        with db.update("ui", handle) as data:
            data["sid"] = turn["session_id"]
        return {"session": handle, "account": public_account(account)}

    @app.post("/ui/message")
    def message(body: Message):
        with db.update("ui", body.session) as data:
            if not data.get("sid"):
                raise HTTPException(410, "Yeni söhbət başladın.")
            fp = key(body.message)
            if body.planner is not None:
                fp = key(fp, body.planner.model_dump())
            cached = data.get("cache", {}).get(body.client_id)
            if cached:
                if cached[0] != fp:
                    raise HTTPException(409, "Təkrar sorğu uyğun gəlmir.")
                return cached[1]
            turn = practice_turn({"session_id": data["sid"], "message": body.message})
            result = process(turn, planner=body.planner)
            if not result.get("account"):
                raise HTTPException(503, "Hesab əlçatan deyil.")
            remember(data, body.client_id, fp, result)
            return result
