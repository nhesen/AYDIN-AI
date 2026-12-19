"""The only outbound account client. The endpoint comes from configuration only."""

from __future__ import annotations

import http.client
import json
import os
from urllib.parse import urlsplit

BASE = os.environ.get("HP_URL", "http://127.0.0.1:8765").rstrip("/")
URL = urlsplit(BASE)
if (
    URL.scheme not in {"http", "https"}
    or not URL.hostname
    or URL.username
    or URL.password
    or URL.query
    or URL.fragment
):
    raise RuntimeError("Invalid HP_URL")
PRACTICE = os.getenv("AYDIN_PRACTICE", "1").lower() in {"1", "true", "yes"} and URL.hostname in {
    "127.0.0.1",
    "localhost",
    "::1",
}


def call(path: str, body: dict | None = None, token: str = "") -> tuple[int, dict]:
    if path not in {"/account", "/activate"}:
        if not PRACTICE or token or path not in {"/practice/turn", "/practice/report"}:
            return 403, {}
    if token and (not token.isascii() or not token.isprintable()):
        return 401, {}
    cls = http.client.HTTPSConnection if URL.scheme == "https" else http.client.HTTPConnection
    client = cls(URL.hostname, URL.port, timeout=2.4)
    raw = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        client.request("GET" if body is None else "POST", URL.path + path, raw, headers)
        res = client.getresponse()
        data = json.loads(res.read(262145).decode())
        return res.status, data if isinstance(data, dict) else {}
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        return 0, {}
    finally:
        client.close()
