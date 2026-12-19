"""The only outbound account client. The endpoint comes from configuration only."""

from __future__ import annotations

import http.client
import json
import os
from urllib.parse import SplitResult, urlsplit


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
PRACTICE = os.getenv("AYDIN_PRACTICE", "1").lower() in {"1", "true", "yes"} and URL.hostname in {
    "127.0.0.1",
    "localhost",
    "::1",
}
_MAX_REPLY = 262_144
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
                type(body[k]) is int and body[k] >= 0 for k in ("version", "mobile_q", "wallet_q")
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
    cls = http.client.HTTPSConnection if URL.scheme == "https" else http.client.HTTPConnection
    client = cls(URL.hostname, URL.port, timeout=2.4)
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        raw = None if body is None else json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
        client.request("GET" if body is None else "POST", URL.path + path, raw, headers)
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
