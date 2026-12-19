"""HackProp evaluation endpoint and optional local-only practice adapter."""

from __future__ import annotations

import os
import re
import secrets
import threading
import time
from pathlib import Path

import anyio
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import transport
from .cancellation import withdraws_order
from .constraints import consent, qualified_consent
from .dialogue import DOC, KB, TARIFFS, assist, say
from .dialogue_ai import respond
from .ingress import IngressMiddleware
from .knowledge import normalize, normalize_order
from .openai_api import observe_selection
from .payments import PACKS, get_account, public_account, read_account
from .reconciliation import recover
from .state import Store, key, remember

STATIC = Path(__file__).resolve().parents[1] / "NEBZ_App"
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

# Even a loopback account read can finish before the adjacent withdrawal gets
# CPU time to claim its gate. Count the read itself against this short window.
_CONSENT_WINDOW = 0.075
# Admission wait is asynchronous so confirmations never monopolize the worker
# pool while overlapping withdrawals are waiting to reach a session's gate.
_HTTP_CONSENT_WINDOW = 0.25
_BURST_WINDOW = 1.5
_admission_lock = threading.Lock()
_approvals = 0
_last_burst = float("-inf")


def _approval(raw, pending):
    s = normalize_order(raw)
    return consent(s, raw) or qualified_consent(s, raw, pending) is True


def _interrupts_quote(raw):
    # An intervening cap or a different quantity also breaks continuity.
    return withdraws_order(raw) or bool(re.search(
        r"\b(?:pul ?qabi\w*|wallet\w*|budce\w*|limit\w*|yalniz|ancaq|tekce|"
        r"manat\w*|qepi[ky]\w*|azn|gb|giqa\w*|evezine|yerine)\b", normalize(raw)
    ))


def _hold_withdrawal(turn, token_digest):
    """Let a refusal reach the payment gate even while a confirmation reads /account.

    A new turn invalidates the previous bearer. The service supplies no sequence
    number, so an expired refusal cannot be safely classified as old or new.
    It can only put a hold on the already published quote, never authorize
    anything or overwrite chat state. Never acquire the chat lock inside a hold.
    """
    if not _interrupts_quote(turn["message"]):
        return None
    sid = turn["session_id"]
    previous = db.snapshot("chat", sid)
    quote = previous.get("pending", {}).get("quote_request_id")
    if (
        not quote
        or turn["request_id"] in previous.get("cache", {})
        or token_digest in previous.get("accepted_tokens", [])
        or _approval(turn["message"], previous["pending"])
    ):
        return None
    with db.update("hold", key(sid, quote)) as gate:
        status, account = read_account(turn)
        if status != 403 and (account is None or key(account["account_id"]) == previous["account_key"]):
            gate["held"] = True
    return quote, status, account


def _held_confirmation(turn, state, started, observed_quote):
    pending = state.get("pending")
    if not pending or not _approval(turn["message"], pending):
        return False
    remaining = _CONSENT_WINDOW - (time.monotonic() - started)
    if remaining > 0 and not observed_quote:
        time.sleep(remaining)
    # Wait for any overlapping refusal to finish validating, even across workers.
    with db.update("hold", key(turn["session_id"], pending["quote_request_id"])) as gate:
        if not gate.get("held"):
            return False
    for field in ("pending", "choice", "gb", "days", "minimum"):
        state.pop(field, None)
    return True


def process(turn, *, planner=None, observed_quote=None):
    started = time.monotonic()
    rid = turn["request_id"]
    fp = key(turn["account_token"], turn["message"])
    if planner is not None:
        fp = key(fp, planner.model_dump())
    token_digest = key("turn", turn["account_token"])
    check = _hold_withdrawal(turn, token_digest)
    with db.update("chat", turn["session_id"]) as state:
        cached = state.get("cache", {}).get(rid)
        if cached:
            if cached[0] != fp:
                return say("Sorğunun məlumatları uyğun gəlmir. Yeni mesaj göndərin.", "HP-03")
            active = state.get("pending", {}).get("quote_request_id")
            if active and active != rid and rid in state.get("quoted_ids", ()):
                # The exact old answer may be displayed after a newer price.
                # A bare "yes" can no longer identify which quote was seen.
                with db.update("hold", key(turn["session_id"], active)) as gate:
                    gate["held"] = True
            return cached[1]
        # A turn token is single-use across request IDs. Keep only a digest,
        # bounded by the same 80-turn window as response replay.
        if token_digest in state.get("accepted_tokens", []):
            return say("Sorğunun məlumatları uyğun gəlmir. Yeni mesaj göndərin.", "HP-03")
        quote = state.get("pending", {}).get("quote_request_id")
        if check and check[0] == quote:
            _, status, account = check
        else:
            status, account = read_account(turn)
        if account is None:
            # The quote might have been issued while this turn was queued.
            if (
                status == 401
                and quote
                and (not check or check[0] != quote)
                and _interrupts_quote(turn["message"])
                and not _approval(turn["message"], state["pending"])
            ):
                with db.update("hold", key(turn["session_id"], quote)) as gate:
                    gate["held"] = True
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
            result = recover(turn, account, state)
            if result is None and observed_quote and quote != observed_quote:
                state.pop("pending", None)
                result = say(
                    "Təklif dəyişib və ya ləğv olunub. Yeni alış sorğusu göndərilmədi. "
                    "Almaq istəyirsinizsə, paketi yenidən seçin.",
                    "HP-06",
                )
            if result is None and _held_confirmation(turn, state, started, observed_quote):
                result = say(
                    "Təsdiqdən əvvəlki mesajı dəqiqləşdirə bilmədim. Əvvəlki təklif qüvvədən düşdü. "
                    "Ödəniş edilmədi. Almaq istəyirsinizsə, paketi yenidən seçin.",
                    "HP-06",
                )
            if result is None:
                result = respond(turn, account, state, trace)
        if unresolved := result.pop("_unresolved", None):
            state.setdefault("unresolved", unresolved)
        if result.pop("_unsent", False):
            state["unsent_payment"] = True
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
        if result["kind"] == "quote" and result["pending"]:
            state["quoted_ids"] = [*state.get("quoted_ids", [])[-79:], rid]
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


def chat(body: Turn, observed_quote=None):
    result = process(body.model_dump(), observed_quote=observed_quote)
    return {k: result[k] for k in ("reply", "source_ids")}


def _observed_quote(body):
    # Admission can only delay or disallow an approval. All authorization still
    # happens with fresh account data under the session lease inside process().
    if withdraws_order(body.message):
        return None
    state = db.snapshot("chat", body.session_id)
    if body.request_id in state.get("cache", {}):
        return None
    pending = state.get("pending")
    if pending and _approval(body.message, pending):
        return pending["quote_request_id"]
    return None


async def _admit_approval():
    """Leave workers free to process reversals before accepting a burst of debits."""
    global _approvals, _last_burst
    began = time.monotonic()
    with _admission_lock:
        _approvals += 1
        # With a large synchronized burst, a connection or queue delay can
        # exceed the ordinary grace period. Extend the whole overlapping group.
        if _approvals >= 8:
            _last_burst = began
    try:
        await anyio.sleep(_HTTP_CONSENT_WINDOW)
        with _admission_lock:
            burst = _last_burst >= began or _approvals >= 8
        if burst:
            await anyio.sleep(max(0, began + _BURST_WINDOW - time.monotonic()))
    finally:
        with _admission_lock:
            _approvals -= 1


def _route_turn(body):
    # A reversal must reach its gate in this worker, without rejoining a
    # potentially saturated worker queue behind the approvals it cancels.
    observed = _observed_quote(body)
    if not observed:
        return chat(body), None
    return None, observed


@app.post("/chat")
async def receive_chat(body: Turn):
    response, observed = await run_in_threadpool(_route_turn, body)
    if response is not None:
        return response
    await _admit_approval()
    return await run_in_threadpool(chat, body, observed)


if transport.PRACTICE:
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def home():
        return RedirectResponse(url="/static/index.html")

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
