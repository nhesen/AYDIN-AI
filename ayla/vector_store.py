"""Build a versioned SQLite snapshot and serve an immutable exact FAISS index.

Index builds are explicit and offline from the web process. Only public KB
documents and already-projected search terms may go to the embeddings API.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import sqlite3
import tempfile
import threading
from collections import OrderedDict
from concurrent.futures import Future, TimeoutError as FutureTimeout
from contextlib import closing
from pathlib import Path

MODEL = "text-embedding-3-large"
DIM = 512
DEFAULT = Path(__file__).resolve().parents[1] / "data" / "knowledge.sqlite3"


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


def build(corpus, destination=DEFAULT):
    """Write in the target directory, verify by loading, then swap atomically."""
    digest = fingerprint(corpus)
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as tmp:
        candidate = Path(tmp.name)
    try:
        with closing(sqlite3.connect(candidate)) as db, db:
            db.execute("CREATE TABLE manifest(version TEXT, model TEXT, dimension INTEGER)")
            db.execute("INSERT INTO manifest VALUES (?,?,?)", (digest, MODEL, DIM))
            db.execute(
                "CREATE TABLE vectors(source_id TEXT PRIMARY KEY, vector BLOB NOT NULL, checksum TEXT NOT NULL)"
            )
            for start in range(0, len(corpus), 48):
                batch = corpus[start : start + 48]
                rows = embed([text for _, text in batch], timeout=35)
                for (sid, _), row in zip(batch, rows, strict=True):
                    raw = row.astype("<f4").tobytes()
                    db.execute(
                        "INSERT INTO vectors VALUES (?,?,?)",
                        (sid, raw, hashlib.sha256(sid.encode() + raw).hexdigest()),
                    )
        VectorStore(corpus, candidate)
        os.replace(candidate, target)
    finally:
        candidate.unlink(missing_ok=True)


class VectorStore:
    """One read-only in-memory index per process. No native file deserialization."""

    def __init__(self, corpus, path=DEFAULT):
        import faiss
        import numpy as np

        signature = fingerprint(corpus)
        self.ids = tuple(sid for sid, _ in corpus)
        uri = Path(path).resolve().as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            if db.execute("SELECT * FROM manifest").fetchall() != [(signature, MODEL, DIM)]:
                raise ValueError("Vector snapshot is stale")
            rows = list(db.execute("SELECT source_id, vector, checksum FROM vectors ORDER BY rowid"))
        if tuple(row[0] for row in rows) != self.ids:
            raise ValueError("Source list mismatch")
        vectors = []
        for sid, raw, checksum in rows:
            if len(raw) != DIM * 4 or hashlib.sha256(sid.encode() + raw).hexdigest() != checksum:
                raise ValueError("Corrupt vector")
            vectors.append(np.frombuffer(raw, dtype="<f4"))
        matrix = np.stack(vectors)
        if not np.isfinite(matrix).all() or not np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-5):
            raise ValueError("Invalid vector normalization")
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
    parser.add_argument("--path", type=Path, default=DEFAULT)
    args = parser.parse_args()
    os.environ["AYDIN_VECTOR_MODE"] = "off"
    kb = Knowledge()
    if args.action == "build":
        build(kb._corpus, args.path)
    store = VectorStore(kb._corpus, args.path)
    print(f"Verified {len(store.ids)} public vectors ({MODEL}, {DIM} dimensions)")


if __name__ == "__main__":
    main()
