"""Session state shared by workers on one SQLite host or one Redis primary."""

from __future__ import annotations

import hashlib
import json
import os

from . import config
import random
import secrets
import sqlite3
import threading
import time
from contextlib import closing, contextmanager, nullcontext
from pathlib import Path

TTL = 6 * 3600
# Keep the persisted namespace across branding changes: holds, receipts and
# payment leases must remain visible to both old and new workers.
# Longer than a complete turn, but finite even if a worker dies mid-request.
_LEASE = 35
_WAIT = 6

# One round trip each to claim/read and to commit/release. Expired owners
# cannot overwrite newer state or unlock a different worker's turn.
_CLAIM = """
if not redis.call('SET', KEYS[2], ARGV[1], 'NX', 'EX', ARGV[2]) then return nil end
return redis.call('GET', KEYS[1]) or '{}'
"""
_FINISH = """
if redis.call('GET', KEYS[2]) ~= ARGV[1] then return 0 end
if ARGV[3] ~= '' then redis.call('SET', KEYS[1], ARGV[3], 'EX', ARGV[2]) end
return redis.call('DEL', KEYS[2])
"""
_RENEW = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
return redis.call('EXPIRE', KEYS[1], ARGV[2])
"""


def key(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True).encode()).hexdigest()


def _wait_until(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Session is busy")
    time.sleep(min(remaining, random.uniform(0.01, 0.04)))


def _init_sqlite(path):
    deadline = time.monotonic() + _WAIT
    while True:
        try:
            with closing(sqlite3.connect(path, timeout=1)) as db:
                if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                    raise RuntimeError("Session storage requires SQLite WAL")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS data(k TEXT PRIMARY KEY, v TEXT, expiry REAL)"
                )
                db.execute("CREATE INDEX IF NOT EXISTS expiry ON data(expiry)")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS leases(k TEXT PRIMARY KEY, owner TEXT, expiry REAL)"
                )
                db.execute("CREATE INDEX IF NOT EXISTS lease_expiry ON leases(expiry)")
            return
        except sqlite3.OperationalError as exc:
            # Two newly spawned workers can race while switching the journal mode.
            if "locked" not in str(exc):
                raise
            _wait_until(deadline)


def _claim_sqlite(db, name, owner):
    # BEGIN IMMEDIATE reserves a writer only for the local claim and read.
    # No transaction remains open when the caller contacts an upstream.
    with db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        changed = db.execute(
            "INSERT INTO leases(k, owner, expiry) VALUES(?, ?, ?) "
            "ON CONFLICT(k) DO UPDATE SET owner=excluded.owner, expiry=excluded.expiry "
            "WHERE leases.expiry <= ?",
            (name, owner, now + _LEASE, now),
        )
        if not changed.rowcount:
            return None
        row = db.execute("SELECT v FROM data WHERE k=? AND expiry>?", (name, now)).fetchone()
        return row[0] if row else "{}"


def _finish_sqlite(db, name, owner, payload, ttl=TTL):
    with db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        removed = db.execute(
            "DELETE FROM leases WHERE k=? AND owner=? AND expiry>?", (name, owner, now)
        )
        if not removed.rowcount:
            return False
        if payload:
            db.execute("INSERT OR REPLACE INTO data VALUES(?,?,?)", (name, payload, now + ttl))
        # Bound cleanup even after a long idle period or worker crashes.
        for table in ("data", "leases"):
            db.execute(
                f"DELETE FROM {table} WHERE rowid IN (SELECT rowid FROM {table} WHERE expiry<=? LIMIT 32)",
                (now,),
            )
        return True


def _renew_sqlite(db, name, owner):
    with db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        return bool(db.execute(
            "UPDATE leases SET expiry=? WHERE k=? AND owner=? AND expiry>?",
            (now + _LEASE, name, owner, now),
        ).rowcount)


class Store:
    def __init__(self):
        self._owners = threading.local()
        self.redis = None
        if "REDIS_URL" in os.environ:
            import redis

            self._store_errors = (redis.RedisError, OSError, ValueError, TypeError)
            try:
                self.redis = redis.Redis.from_url(
                    os.environ["REDIS_URL"],
                    socket_timeout=2,
                    socket_connect_timeout=2,
                    decode_responses=True,
                )
            except self._store_errors:
                # Never log a connection URL or silently create an isolated SQLite DB.
                raise RuntimeError("Configured Redis session store unavailable") from None
            if not self.ready():
                raise RuntimeError("Configured Redis session store unavailable")
        else:
            self._store_errors = (sqlite3.Error, OSError)
            # WAL permits one writer. Keep local threads out of SQLite's
            # competing busy-timeout loops. This covers only the short lease
            # transactions, never account I/O, model calls or lease waits.
            self._writer = threading.Lock()
            folder = Path(config.get("DIGICELL_STATE_DIR", ".runtime"))
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.path = folder / "sessions.sqlite3"
            _init_sqlite(self.path)
            self._uri = self.path.resolve().as_uri() + "?mode=rw"

    def ready(self) -> bool:
        """Check the selected store without exposing backend or session details."""
        try:
            if self.redis is not None:
                # PING alone succeeds even on a read-only replica.
                return bool(
                    self.redis.eval(
                        "redis.call('SET', KEYS[1], '1', 'EX', 5); return redis.call('DEL', KEYS[1])",
                        1,
                        "aydin:probe:" + secrets.token_hex(16),
                    )
                )
            with closing(sqlite3.connect(self._uri, uri=True, timeout=0.25)) as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("SELECT data.v, leases.owner FROM data JOIN leases USING(k) LIMIT 0")
                db.rollback()
            return True
        except self._store_errors:
            return False

    def snapshot(self, namespace, session):
        """Read the last committed value. Never use this to authorize a payment."""
        name = "aydin:" + namespace + ":" + key(session)
        if self.redis is not None:
            raw = self.redis.get(name)
        else:
            with closing(sqlite3.connect(self._uri, uri=True, timeout=2)) as db:
                row = db.execute(
                    "SELECT v FROM data WHERE k=? AND expiry>?", (name, time.time())
                ).fetchone()
            raw = row[0] if row else None
        return json.loads(raw) if raw else {}

    def _write(self, operation, *args):
        if not self._writer.acquire(timeout=_WAIT):
            raise TimeoutError("Session writer is busy")
        try:
            return operation(*args)
        finally:
            self._writer.release()

    def renew(self, namespace, session):
        """Recheck ownership immediately before an external side effect.

        A paused worker cannot revive an expired or superseded lease. Extend
        only its still-valid lease to cover the bounded activation call.
        """
        name = "aydin:" + namespace + ":" + key(session)
        owner = getattr(self._owners, "leases", {}).get(name)
        if owner is None:
            return False
        if self.redis is not None:
            return bool(self.redis.eval(_RENEW, 1, name + ":lock", owner, _LEASE))
        with closing(sqlite3.connect(self._uri, uri=True, timeout=2)) as db:
            return self._write(_renew_sqlite, db, name, owner)

    @contextmanager
    def update(self, namespace, session, *, ttl=TTL):
        name = "aydin:" + namespace + ":" + key(session)
        owner = secrets.token_hex(16)
        deadline = time.monotonic() + _WAIT
        remote = self.redis is not None
        connection = (
            nullcontext(self.redis)
            if remote
            else closing(sqlite3.connect(self._uri, uri=True, timeout=2))
        )
        with connection as db:
            while True:
                raw = (
                    db.eval(_CLAIM, 2, name, name + ":lock", owner, _LEASE)
                    if remote
                    else self._write(_claim_sqlite, db, name, owner)
                )
                if raw is not None:
                    break
                _wait_until(deadline)
            owners = getattr(self._owners, "leases", None)
            if owners is None:
                self._owners.leases = owners = {}
            owners[name] = owner
            payload = ""
            try:
                record = json.loads(raw)
                yield record
                encoded = json.dumps(record, ensure_ascii=False)
                # No new sessions or retention extension for rejected / replayed turns.
                if encoded != raw:
                    payload = encoded
            finally:
                owners.pop(name, None)
                committed = (
                    db.eval(_FINISH, 2, name, name + ":lock", owner, ttl, payload)
                    if remote
                    else self._write(_finish_sqlite, db, name, owner, payload, ttl)
                )
                if not committed:
                    raise TimeoutError("Session lease expired")


def remember(state, request, fingerprint, response):
    cache = state.setdefault("cache", {})
    cache[request] = [fingerprint, response]
    while len(cache) > 80:
        del cache[next(iter(cache))]
