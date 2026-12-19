"""HackProp evaluation endpoint and optional local-only practice adapter."""

from __future__ import annotations

import os
import re
import secrets
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

import anyio
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import transport, shield, care, operations, tariffs
from .cancellation import withdraws_order
from .constraints import asks_for_quote_amount, consent, qualified_consent
from .dialogue import DOC, KB, TARIFFS, assist, say
from .dialogue_ai import respond
from .ingress import IngressMiddleware
from .knowledge import normalize, normalize_order
from .openai_api import observe_selection
from .payments import (
    PACKS, funding_allowed, get_account, public_account, read_account, remember_funding_limits,
    refresh_funding_limits,
)
from .reconciliation import recover, track_pending_receipt
from .state import Store, key, remember

STATIC = Path(__file__).resolve().parents[1] / "DigiCell_App"
app = FastAPI(title="DigiCell", docs_url=None, redoc_url=None, openapi_url=None)
db = Store()
operations.install(app, db)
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
        "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; "
        "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    return res


app.add_middleware(
    IngressMiddleware,
    image_max_bytes=1_350_000 if transport.PRACTICE else None,
    audio_max_bytes=2_570_000 if transport.PRACTICE else None,
)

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
_admission_threads = anyio.lowlevel.RunVar("admission_threads")


class _Admission(NamedTuple):
    # None is a real observation: no visible quote can authorize a debit.
    quote: str | None = None
    terms: str | None = None
    withdrawal: tuple | None = None
    replay: dict | None = None


def _immutable_replay(turn, previous=None):
    previous = previous if previous is not None else db.snapshot("chat", turn["session_id"])
    cached = previous.get("cache", {}).get(turn["request_id"])
    if (cached and cached[0] == key(turn["account_token"], turn["message"])
            and turn["request_id"] not in previous.get("quoted_ids", ())):
        return cached[1]
    return None


def _binding(pending, state):
    """Bind the displayed offer and the subscriber's restrictions together."""
    return key(
        pending, state.get("wallet", True), state.get("wallet_limit"),
        state.get("reserve_mobile", 0), state.get("budget"),
        state.get("mobile_cap"), state.get("wallet_floor"),
    )


def _approval(raw, pending):
    s = normalize_order(raw)
    return consent(s, raw) or qualified_consent(s, raw, pending) is True


def _interrupts_quote(raw, state=None):
    # An intervening cap or a different quantity also breaks continuity.
    if (shield.relevant(raw, state) or asks_for_quote_amount(normalize_order(raw))
            or care.identify(normalize_order(raw)) or raw.strip().casefold() == care.FORWARD.casefold()):
        return True
    return withdraws_order(raw) or bool(re.search(
        r"\b(?:pul ?qabi\w*|wallet\w*|budce\w*|limit\w*|yalniz|ancaq|tekce|"
        r"manat\w*|qepi[ky]\w*|azn|gb|giqa\w*|evezine|yerine)\b", normalize(raw)
    ))


def _hold_withdrawal(turn, previous):
    """Let a refusal reach the payment gate even while a confirmation reads /account.

    A new turn invalidates the previous bearer. The service supplies no sequence
    number, so an expired refusal cannot be safely classified as old or new.
    It can only put a hold on the already published quote, never authorize
    anything or overwrite chat state. Never acquire the chat lock inside a hold.
    """
    sid = turn["session_id"]
    quote = previous.get("pending", {}).get("quote_request_id")
    if (
        key("turn", turn["account_token"]) in previous.get("accepted_tokens", [])
        or key(turn["request_id"]) in previous.get("payment_ids", {})
        or not _interrupts_quote(turn["message"], previous)
    ):
        return None
    with db.update("hold", key(sid, quote)) as gate:
        status, account = read_account(turn)
        if status != 403 and (account is None or key(account["account_id"]) == previous["account_key"]):
            gate["held"] = True
    return quote, status, account


def _admission(turn):
    """Register reversals independently of the chat pool and session lease."""
    # Serialize observation with dispatch across workers. A refusal paused after
    # observing the quote must complete its hold before any payment can pass.
    # This path never takes a chat lease: dispatch uses chat -> admission -> hold.
    with db.update("admission", turn["session_id"]):
        return _observe_admission(turn)


def _observe_admission(turn):
    sid, rid = turn["session_id"], turn["request_id"]
    previous = db.snapshot("chat", sid)
    pending = previous.get("pending")
    cached = previous.get("cache", {}).get(rid)
    if cached and cached[0] == key(turn["account_token"], turn["message"]):
        # Read-only replay of immutable results, including completed debits.
        # A cached price still needs the superseded-quote check under lease.
        if (replay := _immutable_replay(turn, previous)) is not None:
            return _Admission(replay=replay)
        if pending and rid != pending["quote_request_id"]:
            with db.update("hold", key(sid, pending["quote_request_id"])) as gate:
                gate["held"] = True
    if not pending or cached:
        return _Admission()
    if _approval(turn["message"], pending):
        return _Admission(pending["quote_request_id"], _binding(pending, previous))
    return _Admission(withdrawal=_hold_withdrawal(turn, previous))


@contextmanager
def _dispatch_gate(turn, state, admission, pending):
    """The decision point is the POST, after all dialogue and account checks.

    A reversal locks only this quote. It releases the gate before attempting
    the chat lease, so the opposite acquisition order cannot deadlock.
    """
    terms = _binding(pending, state)
    if (
        not admission.quote or admission.quote != pending["quote_request_id"]
        or terms != admission.terms or terms != state.get("quote_binding")
        or "unresolved" in state or not funding_allowed(pending, state)
        or state.get("shield", {}).get("hold")
    ):
        yield False
        return
    name = key(turn["session_id"], admission.quote)
    # Revocation is monotonic. A committed hold can deny immediately without
    # two more SQLite writes. Only the leased path may grant permission.
    with db.update("admission", turn["session_id"]):
        if not db.snapshot("hold", name).get("held"):
            with db.update("hold", name) as gate:
                if not gate.get("held") and db.renew("chat", turn["session_id"]):
                    yield True
                    return
    for field in ("choice", "gb", "days", "minimum"):
        state.pop(field, None)
    yield False


def _no_account():
    return assist(
        "Hesabı yoxlaya bilmədim. Alış sorğusu göndərilmədi.",
        "Hesab məlumatlarımı yoxlamaq mümkün olmur.",
        "HP-04",
    )


def process(turn, *, planner=None, observed_quote=None, admission=None):
    started = time.monotonic()
    rid = turn["request_id"]
    fp = key(turn["account_token"], turn["message"])
    if planner is not None:
        fp = key(fp, planner.model_dump())
    token_digest = key("turn", turn["account_token"])
    http_admitted = admission is not None
    if admission is None:
        admission = _admission(turn)
    if admission.replay is not None and planner is None:
        return admission.replay
    check = admission.withdrawal
    if check and check[1] in (401, 403):
        # This token cannot authorize any chat mutation. Its quote-specific
        # hold (401 only) was already committed before joining the worker pool.
        return _no_account()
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
        if (
            token_digest in state.get("accepted_tokens", [])
            or key(rid) in state.get("payment_ids", {})
        ):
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
                and _interrupts_quote(turn["message"], state)
                and not _approval(turn["message"], state["pending"])
            ):
                with db.update("hold", key(turn["session_id"], quote)) as gate:
                    gate["held"] = True
            if status not in (401, 403):
                state.pop("pending", None)
            return _no_account()
        account_key = key(account["account_id"])
        if state.setdefault("account_key", account_key) != account_key:
            return say("Hesab bu dialoqa aid deyil. Əməliyyat edilmədi.", "HP-03")
        refresh_funding_limits(account, state)
        track_pending_receipt(account, state)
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
            if turn["message"].strip().casefold() == care.FORWARD.casefold():
                result = operations.forward(db, state, turn["session_id"])
            else:
                result = shield.handle(turn, state, KB, account)
            if result is None:
                result = recover(turn, account, state)
            if transport.PRACTICE and result and result.get("kind") == "success":
                # A verified earlier receipt is a read, not a new account transition.
                result["kind"] = "receipt_status"
            if result is None and (
                (observed_quote and quote != observed_quote)
                or (admission.quote and quote != admission.quote)
                or (state.get("pending") and not admission.quote
                    and _approval(turn["message"], state["pending"]))
            ):
                state.pop("pending", None)
                result = say(
                    "Təklif dəyişib və ya ləğv olunub. Yeni alış sorğusu göndərilmədi. "
                    "Almaq istəyirsinizsə, paketi yenidən seçin.",
                    "HP-06",
                )
            if result is None:
                if admission.quote and not http_admitted:
                    remaining = _CONSENT_WINDOW - (time.monotonic() - started)
                    if remaining > 0:
                        time.sleep(remaining)

                def authorize(pending):
                    return _dispatch_gate(turn, state, admission, pending)

                result = respond(dict(turn, _payment_gate=authorize, _board=db if operations.enabled() else None),
                                 account, state, trace)
                if not admission.quote and not result.get("_shield"):
                    remember_funding_limits(normalize_order(turn["message"]), account, state)
                if state.get("pending") and not funding_allowed(state["pending"], state):
                    state.pop("pending")
                    result = say(
                        "Cari balansla ödəniş bölgüsü qoyduğunuz həddə uyğun gəlmir. "
                        "Ödəniş edilmədi. Limitləri yenidən dəqiqləşdirin.",
                        "HP-05", "HP-06",
                    )
        if result.get("_shield") and "unresolved" in state:
            result["reply"] += (
                " Əvvəlki alışın nəticəsi hələ dəqiqləşdirilməyib. "
                "Ödənişi təkrarlamayın. Qəbzi yoxlamaq üçün “Paket qoşulub?” yazın."
            )
            result["source_ids"] = list(dict.fromkeys([*result["source_ids"], "HP-07"]))
        operations.after_turn(db, state, turn, result, account)
        result.pop("_shield", None)
        result.pop("_tariff", None)
        if unresolved := result.pop("_unresolved", None):
            state.setdefault("unresolved", unresolved)
        if result.pop("_unsent", False):
            state["unsent_payment"] = True
        if transport.PRACTICE:
            result["wallet_allowed"] = state.get("wallet", True)
            result["wallet_limit"] = state.get("wallet_limit")
            result["budget"] = state.get("budget")
            result["corporate"] = state.get("corporate", False)
            for field in ("reserve_mobile", "combined_reserve", "mobile_cap", "wallet_floor"):
                result[field] = state.get(field)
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
            state["quote_binding"] = _binding(state["pending"], state)
        elif not result["pending"]:
            state.pop("quote_binding", None)
        # The response cache evicts at 80 turns. Never let an evicted payment
        # identifier become a new order or approval in this session.
        if admission.quote or result["pending"]:
            state.setdefault("payment_ids", {})[key(rid)] = True
        state["accepted_tokens"] = [*state.get("accepted_tokens", [])[-79:], token_digest]
        # The public event contract has no UI fields. Do not retain a separate
        # balance snapshot and an entire pack list for each replayable turn.
        if not transport.PRACTICE:
            result = {field: result[field] for field in ("reply", "source_ids")}
        remember(state, rid, fp, result)
        return result


@app.get("/health")
async def health():
    result = {
        "status": "ok",
        "practice": transport.PRACTICE,
        "sources": len(DOC),
        "provider": KB.ai.provider,
    }
    if transport.PRACTICE:
        result["paid_api_enabled"] = bool(os.getenv("OPENAI_API_KEY", "").strip())
    return result


@app.get("/ready")
def readiness():
    if not db.ready():
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}


def chat(body: Turn, observed_quote=None, admission=None):
    result = process(body.model_dump(), observed_quote=observed_quote, admission=admission)
    return {k: result[k] for k in ("reply", "source_ids")}


async def _admit_approval():
    """Leave workers free to process reversals before accepting a burst of debits."""
    global _approvals, _last_burst
    began = time.monotonic()
    with _admission_lock:
        _approvals += 1
        # Even the first two approvals in a slowly arriving burst overlap.
        # Waiting for eight misses early requests while adjacent withdrawals
        # are still reaching the worker. Extend any overlapping group.
        if _approvals >= 2:
            _last_burst = began
    try:
        await anyio.sleep(_HTTP_CONSENT_WINDOW)
        with _admission_lock:
            burst = _last_burst >= began or _approvals >= 2
        if burst:
            # Extend the shared worker's grace period when more approvals
            # arrive. A fixed deadline from the first request can expire
            # while the same burst is still admitting adjacent reversals.
            while True:
                with _admission_lock:
                    remaining = _last_burst + _BURST_WINDOW - time.monotonic()
                if remaining <= 0:
                    break
                await anyio.sleep(remaining)
    finally:
        with _admission_lock:
            _approvals -= 1


@app.post("/chat")
async def receive_chat(body: Turn):
    # Never queue a reversal behind chat leases, inference or receipt reads.
    # The separate limiter is scoped to this event loop, not a global lock.
    # Register simple approvals at ingress, before their snapshot jobs compete
    # with withdrawals for admission threads. Waiting after the snapshot can
    # miss an overlapping burst when the thread queue is already saturated.
    limiter = _admission_threads.get(None)
    if limiter is None:
        limiter = anyio.CapacityLimiter(32)
        _admission_threads.set(limiter)
    raw = body.message
    waited = consent(normalize_order(raw), raw)
    if waited:
        # Replayed receipts are immutable and cannot pay again. Do not make a
        # serialized queue of identical requests each wait through consent grace.
        replay = await anyio.to_thread.run_sync(_immutable_replay, body.model_dump(), limiter=limiter)
        if replay is not None:
            return {k: replay[k] for k in ("reply", "source_ids")}
        await _admit_approval()
    admission = await anyio.to_thread.run_sync(_admission, body.model_dump(), limiter=limiter)
    if admission.quote and not waited:
        await _admit_approval()
    return await run_in_threadpool(chat, body, admission=admission)


if transport.PRACTICE:
    class AlertQuery(Payload):
        session: str = Field(max_length=128)

    @app.post("/ui/alerts")
    def service_alerts(body: AlertQuery):
        ui = db.snapshot("ui", body.session)
        sid = ui.get("sid")
        if not sid:
            raise HTTPException(410, "Yeni söhbət başladın.")
        if not operations.enabled():
            return {"notices": []}
        state = db.snapshot("chat", sid)
        notices = operations.alerts(db, state, False)
        code = state.get("subscriber_tariff", ui.get("tariff"))
        if code and (note := tariffs.notification(db, {"tariff": code}, state, mark=False)):
            notices.append(note)
        return {"notices": notices}

    class Screenshot(Payload):
        session: str = Field(max_length=128)
        image: str = Field(max_length=1_333_336, repr=False)

    @app.post("/ui/ocr")
    def screenshot(body: Screenshot):
        from .ocr import ImageError, extract
        if not db.snapshot("ui", body.session).get("sid"):
            raise HTTPException(410, "Yeni söhbət başladın.")
        try:
            return {"text": extract(body.image)}
        except ImageError as exc:
            raise HTTPException(400, str(exc)) from None

    class Voice(Payload):
        session: str = Field(max_length=128)
        client_id: str = Field(max_length=128)
        audio: str = Field(max_length=2_565_464, repr=False)

    @app.post("/ui/transcribe")
    def transcribe_audio(body: Voice):
        from .audio import AudioError, dictation
        try:
            return {"text": dictation(db, body.session, body.client_id, body.audio)}
        except AudioError as exc:
            if exc.status in (400, 422, 429, 502, 503) and operations.enabled():
                # Reporting is best effort and must never trigger a provider retry.
                try:
                    sid = db.snapshot("ui", body.session).get("sid")
                    if sid:
                        operations.incident(db, "voice", sid, {}, body.client_id)
                except Exception:
                    pass
            raise HTTPException(exc.status, str(exc)) from None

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
            data["issued"] = {}
            data["tariff"] = account["tariff"]
        return {"session": handle, "account": public_account(account)}

    @app.post("/ui/message")
    def message(body: Message):
        fp = key(body.message)
        if body.planner is not None:
            fp = key(fp, body.planner.model_dump())
        with db.update("ui-serial", body.session):
            with db.update("ui", body.session) as data:
                if not data.get("sid"):
                    raise HTTPException(410, "Yeni söhbət başladın.")
                cached = data.get("cache", {}).get(body.client_id)
                if cached:
                    if cached[0] != fp:
                        raise HTTPException(409, "Təkrar sorğu uyğun gəlmir.")
                    return cached[1]
                # Legacy sessions have no record of IDs evicted from their
                # response cache. A new session starts with a complete ledger.
                if "issued" not in data:
                    raise HTTPException(410, "Yeni söhbət başladın.")
                digest = key(body.client_id)
                if digest in data["issued"]:
                    raise HTTPException(409, "Bu sorğu artıq qəbul edilib.")
                data["issued"][digest] = True
                sid = data["sid"]
            # Commit the reservation before allocating a signed turn. An
            # interrupted request must never allocate another payment turn.
            turn = practice_turn({"session_id": sid, "message": body.message})
            result = process(turn, planner=body.planner)
            if not result.get("account"):
                raise HTTPException(503, "Hesab əlçatan deyil.")
            with db.update("ui", body.session) as data:
                remember(data, body.client_id, fp, result)
            return result
