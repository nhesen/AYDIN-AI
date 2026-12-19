"""Limit JSON uploads before FastAPI buffers a body or starts a chat turn."""

from __future__ import annotations

import hashlib
import math
import threading
from dataclasses import dataclass, field

import anyio
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .deadline import available, turn_budget

_ERRORS = {
    400: "Sorğu sahələrini yoxlayın.",
    408: "Sorğunun göndərilmə vaxtı bitdi.",
    413: "Sorğu çox böyükdür.",
    415: "JSON tələb olunur.",
    503: "Xidmət məşğuldur. Eyni sorğunu bir qədər sonra təkrarlayın.",
}


class _Rejected(Exception):
    def __init__(self, status: int):
        self.status = status


@dataclass
class _ChatQueue:
    lock: anyio.Lock = field(default_factory=anyio.Lock)
    users: int = 0


def _declared_size(scope: Scope, limit: int) -> int | None:
    # Inspect the raw list. A mapping can hide duplicate framing headers.
    headers = {}
    for name, value in scope.get("headers", ()):
        name = name.lower()
        if name not in (
            b"content-length",
            b"transfer-encoding",
            b"content-type",
            b"content-encoding",
        ):
            continue
        if name in headers:
            raise _Rejected(400)
        headers[name] = value.strip(b" \t")
    size = headers.get(b"content-length")
    transfer = headers.get(b"transfer-encoding")
    if transfer is not None and (size is not None or transfer.lower() != b"chunked"):
        raise _Rejected(400)
    declared = None
    if size is not None:
        if len(size) > 8 or not size.isdigit() or int(size) > limit:
            raise _Rejected(413)
        declared = int(size)
    media = headers.get(b"content-type", b"").partition(b";")[0].strip().lower()
    if (
        media != b"application/json"
        or headers.get(b"content-encoding", b"identity").lower() != b"identity"
    ):
        raise _Rejected(415)
    return declared


class IngressMiddleware:
    """Read a bounded POST once, retaining the ASGI disconnect channel for the app."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_bytes: int = 65536,
        body_timeout: float = 5.0,
        max_active: int = 128,
        duplicate_timeout: float = 6.0,
        image_max_bytes: int | None = None,
        audio_max_bytes: int | None = None,
    ):
        if (
            type(max_active) is not int
            or max_active < 1
            or type(max_bytes) is not int
            or max_bytes < 1
            or not (0 < body_timeout < math.inf)
            or not (0 < duplicate_timeout < math.inf)
        ):
            raise ValueError("Invalid request limits")
        self.app = app
        self._slots = threading.BoundedSemaphore(max_active)
        self._queues: dict[tuple[object, bytes], _ChatQueue] = {}
        self._guard = threading.Lock()
        self._per_body = min(max_active, 64)
        self.duplicate_timeout = duplicate_timeout
        self.max_bytes = max_bytes
        self.body_timeout = body_timeout
        self.image_max_bytes = image_max_bytes
        self.audio_max_bytes = audio_max_bytes
        self._image_slots = threading.BoundedSemaphore(2)

    async def _read(self, receive: Receive, declared: int | None, limit=None) -> bytes | None:
        data = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return None
            if event["type"] != "http.request":
                raise _Rejected(400)
            chunk = event.get("body", b"")
            if len(data) + len(chunk) > (limit or self.max_bytes):
                raise _Rejected(413)
            if declared is not None and len(data) + len(chunk) > declared:
                raise _Rejected(400)
            data.extend(chunk)
            if not event.get("more_body", False):
                if declared is not None and len(data) != declared:
                    raise _Rejected(400)
                return bytes(data)
            # Even an immediately-ready stream of empty chunks must be cancellable.
            await anyio.lowlevel.checkpoint()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        # Refuse overload before buffering or touching an account. A rejected
        # call has no side effects. Health checks bypass this POST bulkhead.
        if not self._slots.acquire(blocking=False):
            await self._reject(scope, receive, send, 503)
            return
        audio = self.audio_max_bytes is not None and scope.get("path") == "/ui/transcribe"
        image = audio or (self.image_max_bytes is not None and scope.get("path") == "/ui/ocr")
        image_acquired = image and self._image_slots.acquire(blocking=False)
        try:
            if image and not image_acquired:
                await self._reject(scope, receive, send, 503)
                return
            with turn_budget(35 if audio else 15):
                await self._post(scope, receive, send)
        finally:
            if image_acquired:
                self._image_slots.release()
            self._slots.release()

    async def _post(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            limit = self.image_max_bytes if scope.get("path") == "/ui/ocr" and self.image_max_bytes else self.max_bytes
            if scope.get("path") == "/ui/transcribe" and self.audio_max_bytes:
                limit = self.audio_max_bytes
            declared = _declared_size(scope, limit)
            # One deadline for the complete upload. It never wraps a payment.
            with anyio.fail_after(available(self.body_timeout)):
                body = await self._read(receive, declared, limit)
        except _Rejected as exc:
            status = exc.status
        except TimeoutError:
            status = 408
        except OSError:
            return  # Disconnected while sending the body.
        else:
            if body is None:
                return

            async def replay() -> Message:
                nonlocal body
                if body is None:
                    return await receive()
                payload, body = body, None
                return {"type": "http.request", "body": payload, "more_body": False}

            if scope.get("path") == "/chat":
                await self._chat(scope, replay, send, hashlib.sha256(body).digest())
            else:
                await self.app(scope, replay, send)
            return

        await self._reject(scope, receive, send, status)

    async def _chat(
        self, scope: Scope, receive: Receive, send: Send, digest: bytes
    ) -> None:
        # Queue byte-identical requests before FastAPI allocates a worker thread.
        # The token is part of the digest. No payload or response is shared and
        # each caller still runs validation and the authoritative replay check.
        key = (anyio.lowlevel.current_token(), digest)
        with self._guard:
            queue = self._queues.get(key)
            if queue is None:
                queue = self._queues[key] = _ChatQueue()
            admitted = queue.users < self._per_body
            if admitted:
                queue.users += 1
        if not admitted:
            await self._reject(scope, receive, send, 503)
            return

        acquired = False
        try:
            # Stop waiting before entering the application. Never cancel a
            # payment or reinterpret an application timeout as a queue timeout.
            with anyio.move_on_after(available(self.duplicate_timeout)):
                await queue.lock.acquire()
                acquired = True
            if acquired:
                await self.app(scope, receive, send)
            else:
                await self._reject(scope, receive, send, 503)
        finally:
            if acquired:
                queue.lock.release()
            with self._guard:
                queue.users -= 1
                if queue.users == 0:
                    del self._queues[key]

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send, status: int) -> None:
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        if status == 503:
            headers["Retry-After"] = "1"
        if scope.get("http_version") in ("1.0", "1.1"):
            # Unread bytes from an early rejection must not survive on a reused socket.
            headers["Connection"] = "close"
        reply = JSONResponse(
            {"detail": _ERRORS[status]}, status_code=status, headers=headers
        )
        await reply(scope, receive, send)
