"""Optional local semantic index and constrained source selection.

No chat history, account data or raw user text crosses this interface.
The caller projects questions onto public KB vocabulary before matching.
"""

from __future__ import annotations

import http.client
import json
import math
import os
import threading
import time


def _ollama(path: str, body: dict | None, timeout: float):
    """Direct loopback only. Never follow redirects or inherit HTTP proxies."""
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=timeout)
    try:
        raw = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        conn.request(
            "GET" if raw is None else "POST", "/api/" + path, raw, {"Content-Type": "application/json"}
        )
        response = conn.getresponse()
        if response.status != 200:
            return {}
        data = json.loads(response.read(2_000_000))
        if isinstance(data, dict) and "error" not in data:
            return data
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        pass
    finally:
        conn.close()
    return {}


def _unit(v):
    if not isinstance(v, list) or not v or len(v) > 8192:
        return ()
    if not all(type(x) in (int, float) and -1e20 < x < 1e20 for x in v):
        return ()
    length = math.sqrt(sum(x * x for x in v))
    return tuple(x / length for x in v) if length else ()


_INSTRUCTION = (
    "Choose the FAQ title matching these Azerbaijani keywords. Reply with its number, or 0 if unclear."
)


class LocalAI:
    """An absent or busy model must not block the rest of the assistant."""

    provider = "qwen"

    def __init__(self):
        mode = os.getenv("AYDIN_OLLAMA", "auto").lower()
        self.enabled = mode not in {"0", "off", "false", "no", "disabled"}
        self.model = os.getenv("OLLAMA_MODEL", "qwen3:4b-instruct").strip()
        self.embed_model = os.getenv("AYDIN_EMBED_MODEL", "").strip()
        self._gate = threading.Lock()
        self._available = set()
        self._probe_after = 0.0
        self._rerank_after = 0.0
        self._reload_after = 0.0
        self._index_after = 0.0
        self._indexing = False
        self._vectors = {}

    def _ready(self, model):
        if not self.enabled or not model or "cloud" in model.lower():
            return False
        now = time.monotonic()
        if now >= self._probe_after:
            self._probe_after = now + 30.0
            result = _ollama("tags", None, 0.16)
            models = result.get("models")
            self._available = {
                row.get("name") or row.get("model")
                for row in (models if isinstance(models, list) else [])
                if isinstance(row, dict)
                and not row.get("remote_host")
                and not row.get("remote_model")
                and isinstance(row.get("name") or row.get("model"), str)
            }
        return model in self._available or model + ":latest" in self._available

    def warmup(self) -> bool:
        """Load the optional local model without tying up a request thread."""
        from .local_plan import _PROMPT

        if not self._ready(self.model) or not self._gate.acquire(blocking=False):
            return False
        try:
            result = _ollama(
                "chat",
                {
                    "model": self.model,
                    "stream": False,
                    "think": False,
                    "messages": [
                        {"role": "system", "content": _PROMPT},
                        {"role": "user", "content": "Salam"},
                    ],
                    "options": {"num_predict": 2, "num_ctx": 2048},
                },
                60,
            )
            return bool(result.get("message"))
        finally:
            self._gate.release()

    def recover_model(self):
        """Called under the planner gate after a failed local request.

        A cold load can take longer than a message deadline. Keep serving
        via Python while Ollama reloads. Never replay the failed request.
        """
        now = time.monotonic()
        if now < self._reload_after:
            self._rerank_after = now + 2
            return
        self._reload_after = now + 60
        self._rerank_after = float("inf")

        def preload():
            ready = False
            try:
                result = _ollama(
                    "generate",
                    {"model": self.model, "stream": False, "options": {"num_ctx": 2048}},
                    60,
                )
                ready = result.get("done") is True
            finally:
                self._rerank_after = 0.0 if ready else time.monotonic() + 15

        try:
            threading.Thread(target=preload, daemon=True, name="ayla-local-reload").start()
        except RuntimeError:
            self._rerank_after = now + 15

    def _embed(self, texts, timeout):
        output = _ollama("embed", {"model": self.embed_model, "input": texts}, timeout)
        rows = output.get("embeddings")
        if not isinstance(rows, list) or len(rows) != len(texts):
            return []
        rows = [_unit(v) for v in rows]
        return rows if all(rows) else []

    def _build(self, corpus):
        # Publish atomically. Lexical retrieval remains live during warmup.
        try:
            vectors = {}
            for offset in range(0, len(corpus), 8):
                batch = corpus[offset : offset + 8]
                rows = self._embed([text for _, text in batch], 15.0)
                if not rows:
                    return
                for (sid, _), row in zip(batch, rows):
                    if vectors and len(row) != len(next(iter(vectors.values()))):
                        return
                    vectors[sid] = row
            self._vectors = vectors
        finally:
            self._index_after = time.monotonic() + 120
            self._indexing = False

    def similarities(self, query: str, corpus: list[tuple[str, str]]) -> dict[str, float]:
        if not query or not self._ready(self.embed_model):
            return {}
        if not self._vectors:
            if not self._gate.acquire(blocking=False):
                return {}
            try:
                if not self._indexing and time.monotonic() >= self._index_after:
                    self._indexing = True
                    threading.Thread(target=self._build, args=(corpus,), daemon=True).start()
            finally:
                self._gate.release()
            return {}
        query_vectors = self._embed([query], 0.32)
        if not query_vectors:
            return {}
        q = query_vectors[0]
        return {
            sid: sum(x * y for x, y in zip(q, vec))
            for sid, vec in self._vectors.items()
            if len(q) == len(vec)
        }

    def choose(self, query: str, candidates: dict[str, str]) -> str | None:
        """Model may choose an existing reference or abstain. No free text is used."""
        from .openai_api import _attempt

        if (
            _attempt.get()
            or not query
            or not candidates
            or self._indexing
            or time.monotonic() < self._rerank_after
            or not self._ready(self.model)
            or not self._gate.acquire(blocking=False)
        ):
            return None
        try:
            # Rank short headings only. An index cannot introduce an invented
            # identifier or place free-form text in a subscriber's answer.
            ids = list(candidates)
            schema = {"type": "integer", "enum": list(range(len(ids) + 1))}
            options = "\n".join(
                f"{i}. {title.split('. ', 1)[0][:100]}" for i, title in enumerate(candidates.values(), 1)
            )
            result = _ollama(
                "chat",
                {
                    "model": self.model,
                    "stream": False,
                    "think": False,
                    "format": schema,
                    "options": {"temperature": 0, "num_predict": 4, "num_ctx": 2048},
                    "messages": [
                        {"role": "system", "content": _INSTRUCTION},
                        {
                            "role": "user",
                            "content": query + "\n" + options,
                        },
                    ],
                },
                2.4,
            )
            msg = result.get("message")
            if not isinstance(msg, dict) or not isinstance(msg.get("content"), str):
                self._rerank_after = time.monotonic() + 15
                return None
            output = json.loads(msg["content"])
            if type(output) is int and 1 <= output <= len(ids):
                return ids[output - 1]
        except (ValueError, RecursionError):
            pass
        finally:
            self._gate.release()
        return None
