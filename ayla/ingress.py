"""Limit JSON uploads before FastAPI buffers a body or starts a chat turn."""

from __future__ import annotations

import math
import threading

import anyio
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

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
    ):
        if (
            type(max_active) is not int
            or max_active < 1
            or type(max_bytes) is not int
            or max_bytes < 1
            or not (0 < body_timeout < math.inf)
        ):
            raise ValueError("Invalid request limits")
        self.app = app
        self._slots = threading.BoundedSemaphore(max_active)
        self.max_bytes = max_bytes
        self.body_timeout = body_timeout

    async def _read(self, receive: Receive, declared: int | None) -> bytes | None:
        data = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return None
            if event["type"] != "http.request":
                raise _Rejected(400)
            chunk = event.get("body", b"")
            if len(data) + len(chunk) > self.max_bytes:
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
        try:
            await self._post(scope, receive, send)
        finally:
            self._slots.release()

    async def _post(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            declared = _declared_size(scope, self.max_bytes)
            # One deadline for the complete upload. It never wraps a payment.
            with anyio.fail_after(self.body_timeout):
                body = await self._read(receive, declared)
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

            await self.app(scope, replay, send)
            return

        await self._reject(scope, receive, send, status)

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send, status: int) -> None:
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        if status == 503:
            headers["Retry-After"] = "1"
        if scope.get("http_version") in ("1.0", "1.1"):
            # Unread bytes from an early rejection must not survive on a reused socket.
            headers["Connection"] = "close"
        reply = JSONResponse({"detail": _ERRORS[status]}, status_code=status, headers=headers)
        await reply(scope, receive, send)
