"""Versioned public embeddings, served by an exact in-process FAISS index.

Only explicit builds call the embedding API for corpus documents. Redis clients
are scoped to startup. They never see queries, user data or model credentials.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import logging
import os
import re
import tempfile
import threading
from collections import OrderedDict
from concurrent.futures import Future, TimeoutError as FutureTimeout
from pathlib import Path
from zipfile import BadZipFile

MODEL = "text-embedding-3-large"
DIM = 512
DEFAULT = Path(__file__).resolve().parents[1] / "data" / "knowledge.npz"
MAX_BYTES = 8 * 1024 * 1024
REDIS_TTL = 7 * 24 * 3600


def embed(texts, timeout):
    """Fixed HTTPS origin. Never copy an exception, token or response body to logs."""
    import numpy as np

    if not 1 <= len(texts) <= 64 or any(not s or len(s) > 8000 for s in texts):
        raise ValueError("Invalid public embedding input")
    secret = os.getenv("OPENAI_API_KEY", "").strip()
    if not secret or not secret.isascii() or not secret.isprintable():
        raise RuntimeError("Missing OpenAI credentials")
    conn = http.client.HTTPSConnection("api.openai.com", timeout=timeout)
    try:
        body = json.dumps({"model": MODEL, "input": texts, "dimensions": DIM, "encoding_format": "float"})
        conn.request(
            "POST",
            "/v1/embeddings",
            body.encode(),
            {"Authorization": "Bearer " + secret, "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Embedding HTTP {response.status}")
        payload = json.loads(response.read(2_000_000))
    finally:
        conn.close()
    if payload.get("model") != MODEL:
        raise ValueError("Embedding model mismatch")
    items = sorted(payload["data"], key=lambda row: row["index"])
    if [row["index"] for row in items] != list(range(len(texts))):
        raise ValueError("Incomplete embedding response")
    matrix = np.asarray([row["embedding"] for row in items], dtype="<f4")
    if matrix.shape != (len(texts), DIM) or not np.isfinite(matrix).all():
        raise ValueError("Invalid embedding dimensions")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or np.any(norms < 1e-8):
        raise ValueError("Invalid vector norm")
    return matrix / norms


def fingerprint(corpus):
    if (
        not corpus
        or len({sid for sid, _ in corpus}) != len(corpus)
        or any(sid.startswith("HP-") for sid, _ in corpus)
    ):
        raise ValueError("Only unique public sections may be indexed")
    raw = json.dumps([1, MODEL, DIM, corpus], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def encode(corpus, matrix):
    """Portable little-endian floats. No Python objects or native FAISS files."""
    import numpy as np

    matrix = np.ascontiguousarray(matrix, dtype="<f4")
    stream = io.BytesIO()
    np.savez(
        stream,
        signature=fingerprint(corpus),
        ids=np.asarray([sid for sid, _ in corpus], dtype=str),
        vectors=matrix,
        checksum=hashlib.sha256(matrix.tobytes()).hexdigest(),
    )
    return stream.getvalue()


def decode(corpus, raw):
    import numpy as np

    signature = fingerprint(corpus)
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("Corrupt vector release size")
    try:
        with np.load(io.BytesIO(raw), allow_pickle=False) as data:
            if sorted(data.files) != ["checksum", "ids", "signature", "vectors"]:
                raise ValueError("Corrupt vector release fields")
            if data["signature"].item() != signature:
                raise ValueError("Vector release is stale")
            if data["ids"].tolist() != [sid for sid, _ in corpus]:
                raise ValueError("Source list mismatch")
            matrix = data["vectors"]
            if (
                matrix.shape != (len(corpus), DIM)
                or matrix.dtype != "<f4"
                or hashlib.sha256(matrix.tobytes()).hexdigest() != data["checksum"].item()
            ):
                raise ValueError("Corrupt vector matrix")
    except (BadZipFile, EOFError, TypeError, KeyError, OSError) as exc:
        raise ValueError("Corrupt vector release") from exc
    if not np.isfinite(matrix).all() or not np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-5):
        raise ValueError("Invalid vector normalization")
    return matrix


def build(corpus, destination=DEFAULT):
    """Validate new vectors before replacing the candidate. Never publish to Redis."""
    import numpy as np

    fingerprint(corpus)
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    batches = []
    for start in range(0, len(corpus), 48):
        batch = corpus[start : start + 48]
        batches.append(embed([text for _, text in batch], timeout=35))
    raw = encode(corpus, np.concatenate(batches))
    decode(corpus, raw)
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as tmp:
        candidate = Path(tmp.name)
    try:
        candidate.write_bytes(raw)
        os.replace(candidate, target)
    finally:
        candidate.unlink(missing_ok=True)


def _release_pin(path):
    pin = path.with_suffix(".sha256").read_text(encoding="ascii").strip()
    if not re.fullmatch("[0-9a-f]{64}", pin):
        raise ValueError("Invalid vector release pin")
    return pin


def _read_release(path):
    with path.open("rb") as source:
        return source.read(MAX_BYTES + 1)


def _verified(corpus, raw, pin):
    # Check bytes against the independently shipped pin before opening the archive.
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("Corrupt vector release digest")
    return decode(corpus, raw)


def _redis_matrix(corpus, path, pin, url):
    """One immutable binary value per release. Allow rolling updates and rollback."""
    import redis

    key = "aydin:rag:v1:" + pin
    try:
        if not url or not url.startswith(("redis://", "rediss://", "unix://")):
            raise ValueError("Invalid Redis configuration")
        with redis.Redis.from_url(
            url, socket_connect_timeout=2, socket_timeout=2, decode_responses=False
        ) as client:
            raw = client.getrange(key, 0, MAX_BYTES)
            if not raw:
                seed = _read_release(path)
                matrix = _verified(corpus, seed, pin)
                if client.set(key, seed, nx=True, ex=REDIS_TTL):
                    return matrix
                # Another worker won publication. Check its bytes too.
                raw = client.getrange(key, 0, MAX_BYTES)
            return _verified(corpus, raw, pin)
    except (redis.RedisError, OSError, TypeError, ValueError, OverflowError):
        # Do not leak a DSN, connection details or response contents.
        raise RuntimeError("Redis vector release unavailable or invalid") from None


class VectorStore:
    """Load a release once. Queries use no storage connections."""

    @classmethod
    def for_runtime(cls, corpus):
        path = Path(os.environ.get("AYDIN_VECTOR_PATH") or DEFAULT)
        pin = _release_pin(path)
        # A Redis session store must not implicitly become an index dependency.
        backend = os.environ.get("AYDIN_VECTOR_BACKEND", "file").strip().lower()
        if backend not in ("auto", "redis", "file"):
            raise ValueError("AYDIN_VECTOR_BACKEND must be auto, redis or file")
        if backend == "auto":
            backend = "redis" if "REDIS_URL" in os.environ else "file"
        if backend == "redis":
            matrix = _redis_matrix(corpus, path, pin, os.getenv("REDIS_URL"))
        else:
            matrix = _verified(corpus, _read_release(path), pin)
        store = cls(corpus, _verified_matrix=matrix)
        logging.getLogger("uvicorn.error").info(
            "Ayla FAISS ready source=%s vectors=%d dim=%d release=%s",
            backend, len(store.ids), DIM, pin[:12],
        )
        return store

    def __init__(self, corpus, path=DEFAULT, *, _verified_matrix=None):
        import faiss

        matrix = _verified_matrix
        if matrix is None:
            matrix = decode(corpus, _read_release(Path(path)))

        self.ids = tuple(sid for sid, _ in corpus)
        self._index = faiss.IndexFlatIP(DIM)
        self._index.add(matrix)
        self._lock = threading.Lock()
        self._cache = OrderedDict()
        self._inflight = {}

    def nearest(self, row, limit=8):
        import numpy as np

        query = np.asarray(row, dtype="float32").reshape(1, DIM)
        if not np.isfinite(query).all() or limit < 1:
            return ()
        scores, indices = self._index.search(query, min(limit, len(self.ids)))
        return tuple((self.ids[i], float(score)) for i, score in zip(indices[0], scores[0]) if i >= 0)

    def search_public(self, projection):
        """Bound duplicate cold requests. Keep only hashes and public rankings in RAM."""
        if not projection or len(projection) > 400:
            return ()
        digest = hashlib.sha256(projection.encode()).digest()
        with self._lock:
            if digest in self._cache:
                self._cache.move_to_end(digest)
                return self._cache[digest]
            task = self._inflight.get(digest)
            owner = task is None
            if owner:
                task = self._inflight[digest] = Future()
        if not owner:
            try:
                return task.result(timeout=0.5)
            except FutureTimeout:
                return ()
        ranking = ()
        try:
            ranking = self.nearest(embed([projection], timeout=0.55)[0])
        except (
            OSError,
            http.client.HTTPException,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            OverflowError,
            RuntimeError,
            IndexError,
        ):
            pass  # A failed embedding leaves lexical retrieval and rules available.
        finally:
            with self._lock:
                if ranking:
                    if len(self._cache) >= 512:
                        self._cache.popitem(last=False)
                    self._cache[digest] = ranking
                self._inflight.pop(digest, None)
                task.set_result(ranking)
        return ranking


def main():
    import argparse

    from .knowledge import Knowledge

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["build", "verify"])
    parser.add_argument("--path", type=Path, help="Override the file for an offline candidate")
    args = parser.parse_args()
    os.environ["AYDIN_VECTOR_MODE"] = "off"
    kb = Knowledge()
    path = args.path or DEFAULT
    if args.action == "build":
        # A paid refresh stages a candidate. Review it before changing the release pin.
        path = args.path or Path(".runtime/knowledge.npz")
        build(kb._corpus, path)
    raw = _read_release(path)
    digest = hashlib.sha256(raw).hexdigest()
    if args.action == "verify" and (path == DEFAULT or path.with_suffix(".sha256").exists()):
        matrix = _verified(kb._corpus, raw, _release_pin(path))
    else:
        matrix = decode(kb._corpus, raw)
    store = VectorStore(kb._corpus, _verified_matrix=matrix)
    print(f"Verified {len(store.ids)} public vectors ({MODEL}, {DIM} dimensions) SHA256 {digest}")


if __name__ == "__main__":
    main()
