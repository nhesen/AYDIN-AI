"""Session-scoped critical sections. Persist intent slots, pending quote and bounded replies."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path

TTL = 6 * 3600


def key(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode()).hexdigest()


class Store:
    def __init__(self):
        self.redis = None
        if os.getenv("REDIS_URL"):
            import redis

            self.redis = redis.Redis.from_url(
                os.environ["REDIS_URL"],
                socket_timeout=2,
                socket_connect_timeout=2,
                decode_responses=True,
            )
            self.redis.ping()
        else:
            folder = Path(os.getenv("AYDIN_STATE_DIR", ".runtime"))
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.path = folder / "sessions.sqlite3"
            self.locks = {n: [threading.RLock() for _ in range(256)] for n in ("ui", "chat")}
            with closing(sqlite3.connect(self.path)) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("CREATE TABLE IF NOT EXISTS data(k TEXT PRIMARY KEY, v TEXT, expiry REAL)")
                db.execute("CREATE INDEX IF NOT EXISTS expiry ON data(expiry)")
                db.execute("DELETE FROM data WHERE expiry < ?", (time.time(),))
                db.commit()

    @contextmanager
    def update(self, namespace, session):
        name = "aydin:" + namespace + ":" + key(session)
        if self.redis:
            with self.redis.lock(name + ":lock", timeout=35, blocking_timeout=12):
                record = json.loads(self.redis.get(name) or "{}")
                yield record
                self.redis.setex(name, TTL, json.dumps(record, ensure_ascii=False))
            return
        # The local launcher always uses one process. Never hold a DB transaction over HTTP.
        with (
            self.locks[namespace][int(name[-2:], 16)],
            closing(sqlite3.connect(self.path, timeout=3)) as db,
        ):
            row = db.execute("SELECT v FROM data WHERE k=? AND expiry>?", (name, time.time())).fetchone()
            record = json.loads(row[0]) if row else {}
            yield record
            db.execute(
                "INSERT OR REPLACE INTO data VALUES(?,?,?)",
                (name, json.dumps(record, ensure_ascii=False), time.time() + TTL),
            )
            db.execute("DELETE FROM data WHERE expiry<?", (time.time(),))
            db.commit()


def remember(state, request, fingerprint, response):
    cache = state.setdefault("cache", {})
    cache[request] = [fingerprint, response]
    while len(cache) > 80:
        del cache[next(iter(cache))]
