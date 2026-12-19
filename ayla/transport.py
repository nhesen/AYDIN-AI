"""The only outbound account client. The endpoint comes from configuration only."""

from __future__ import annotations

import http.client
import json
import os
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from time import monotonic
from urllib.parse import SplitResult, urlsplit

from .deadline import available


def _endpoint(value: str) -> SplitResult:
    """Validate before startup. Parser exceptions can include credentials."""
    try:
        url = urlsplit(value.rstrip("/"))
        if (
            value.isascii()
            and value.isprintable()
            and not any(ch in value for ch in " ?#\\")
            and url.scheme in {"http", "https"}
            and url.hostname
            and url.username is None
            and url.password is None
            and not url.netloc.endswith(":")
            and url.port != 0
        ):
            return url
    except ValueError:
        pass
    raise RuntimeError("Invalid HP_URL")


URL = _endpoint(os.environ.get("HP_URL", "http://127.0.0.1:8765"))
PRACTICE = os.getenv("AYDIN_PRACTICE", "1").lower() in {
    "1",
    "true",
    "yes",
} and URL.hostname in {
    "127.0.0.1",
    "localhost",
    "::1",
}
_MAX_REPLY = 262_144
_EXCHANGE_SECONDS = 2.4
# Keep slow DNS/TLS and in-progress I/O bounded even after a caller times out.
# Workers start lazily. No unbounded work queue or automatic HTTP retries.
_MAX_IO = 40
_io = ThreadPoolExecutor(max_workers=_MAX_IO, thread_name_prefix="ayla-hp")
_slots = threading.BoundedSemaphore(_MAX_IO)
_ACTIVATION = {"quote_request_id", "pack_id", "version", "mobile_q", "wallet_q"}
_PRACTICE_FIELDS = {
    "/practice/turn": ({"fixture", "message"}, {"session_id", "message"}),
    "/practice/report": ({"session_id"},),
}


def call(path: str, body: dict | None = None, token: str = "") -> tuple[int, dict]:
    """Only send expected endpoint-specific fields. Never follow redirects."""
    if path in {"/account", "/activate"}:
        if (
            not isinstance(token, str)
            or not token
            or not token.isascii()
            or not token.isprintable()
            or " " in token
        ):
            return 401, {}
        if path == "/account" and body is not None:
            return 400, {}
        if path == "/activate" and (
            not isinstance(body, dict)
            or set(body) != _ACTIVATION
            or not all(
                isinstance(body[k], str) and 0 < len(body[k]) < 100
                for k in ("quote_request_id", "pack_id")
            )
            or not all(
                type(body[k]) is int and body[k] >= 0
                for k in ("version", "mobile_q", "wallet_q")
            )
        ):
            return 400, {}
    else:
        if not PRACTICE or token or path not in _PRACTICE_FIELDS:
            return 403, {}
        if (
            not isinstance(body, dict)
            or set(body) not in _PRACTICE_FIELDS[path]
            or not all(isinstance(v, str) for v in body.values())
        ):
            return 400, {}
    # A socket inactivity timeout alone resets on every arriving byte.
    # Bound the entire exchange, including DNS, handshake, headers and body.
    timeout = available(_EXCHANGE_SECONDS)
    if timeout <= 0 or (
        path == "/activate" and available(2 * _EXCHANGE_SECONDS) < 2 * _EXCHANGE_SECONDS
    ):
        # Do not start a charge unless there is also time to read its receipt.
        return 0, {}
    end = monotonic() + timeout
    if not _slots.acquire(blocking=False):
        return 0, {}
    connection = _Exchange(end)
    try:
        task = _io.submit(connection.send, URL, timeout, path, body, token)
    except RuntimeError:
        _slots.release()
        return 0, {}
    task.add_done_callback(lambda _: _slots.release())
    try:
        answer = task.result(timeout=max(0.0, end - monotonic()))
        return answer if monotonic() <= end else (0, {})
    except FutureTimeout:
        connection.abort()
        return 0, {}


class _Exchange:
    """One attempt. A late connection must never send an abandoned activation."""

    def __init__(self, end: float):
        self.end = end
        self.cancelled = threading.Event()
        self.sock = None

    def abort(self):
        self.cancelled.set()
        # Keep the original socket because getresponse() can release the
        # connection while its response is still reading from a file object.
        sock = self.sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except (OSError, ValueError):
                pass

    def expired(self):
        return self.cancelled.is_set() or monotonic() >= self.end

    def send(self, url, timeout, path, body, token):
        if self.expired():
            return 0, {}
        cls = (
            http.client.HTTPSConnection
            if url.scheme == "https"
            else http.client.HTTPConnection
        )
        client = cls(url.hostname, url.port, timeout=timeout)
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            raw = (
                None
                if body is None
                else json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
            )
            client.connect()
            self.sock = client.sock
            client.auto_open = False
            if self.expired():
                return 0, {}
            client.request(
                "GET" if body is None else "POST", url.path + path, raw, headers
            )
            res = client.getresponse()
            payload = res.read(_MAX_REPLY + 1)
            if len(payload) > _MAX_REPLY:
                return 0, {}
            data = json.loads(payload.decode())
            return res.status, data if isinstance(data, dict) else {}
        except (OSError, http.client.HTTPException, ValueError, RecursionError):
            return 0, {}
        finally:
            client.close()
