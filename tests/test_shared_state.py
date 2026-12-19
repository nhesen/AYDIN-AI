"""Test multiple real processes against isolated stores, never a deployment database."""

from __future__ import annotations

import multiprocessing
import os
import shutil
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from digicell import state

_NAME = "aydin:chat:" + state.key("shared")


def _worker(gate, worker):
    # Race through startup as well as the first read of an empty session.
    gate.wait()
    store = state.Store()
    gate.wait()
    for index in range(5):
        with store.update("chat", "shared") as data:
            if "rid" not in data.get("cache", {}):
                state.remember(data, "rid", "fingerprint", {"reply": "Ödənildi"})
                data["accepted"] = worker
            data.setdefault("turns", []).append([worker, index, data["accepted"]])
            time.sleep(0.005)


class SharedState(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="digicell-state-")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        env = patch.dict(os.environ, DIGICELL_STATE_DIR=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("REDIS_URL", None)

    def run_workers(self):
        ctx = multiprocessing.get_context("spawn")
        gate = ctx.Barrier(4, timeout=12)
        processes = [ctx.Process(target=_worker, args=(gate, i)) for i in range(4)]
        try:
            for p in processes:
                p.start()
            for p in processes:
                p.join(20)
                self.assertEqual(p.exitcode, 0)
        finally:
            for p in processes:
                if p.is_alive():
                    p.terminate()
                    p.join(3)
        store = state.Store()
        self.assertTrue(store.ready())
        with store.update("chat", "shared") as data:
            self.assertEqual(len(data["turns"]), 20)
            self.assertEqual(data["cache"]["rid"][1]["reply"], "Ödənildi")
            for i in range(4):
                turns = [row for row in data["turns"] if row[0] == i]
                self.assertEqual(turns, [[i, j, data["accepted"]] for j in range(5)])
        return store

    def test_sqlite_processes_and_restart(self):
        self.run_workers()

    def test_unrelated_turns_progress_and_busy_session_times_out(self):
        first, other = state.Store(), state.Store()
        with first.update("chat", "shared") as original:
            original["customer"] = 1
            with other.update("chat", "different") as independent:
                independent["customer"] = 2
            with other.update("ui", "shared") as ui:
                self.assertEqual(ui, {})
            with (
                patch.object(state, "_WAIT", 0.05),
                self.assertRaises(TimeoutError),
                other.update("chat", "shared"),
            ):
                self.fail("Concurrent writer entered a busy session")
        with other.update("chat", "shared") as data:
            self.assertEqual(data, {"customer": 1})
        with first.update("chat", "different") as data:
            self.assertEqual(data, {"customer": 2})

    def test_sqlite_no_write_on_replay_or_failure(self):
        store = state.Store()
        with store.update("chat", "unknown"):
            pass
        with store.update("chat", "shared") as data:
            data["pending"] = "offer"
        with closing(sqlite3.connect(store.path)) as db:
            expiry = time.time() + 60
            db.execute("UPDATE data SET expiry=?", (expiry,))
            db.commit()
            with self.assertRaises(ValueError), store.update("chat", "shared") as data:
                data.clear()
                raise ValueError("abort")
            with store.update("chat", "shared") as data:
                self.assertEqual(data, {"pending": "offer"})
            self.assertEqual(db.execute("SELECT k,expiry FROM data").fetchall(), [(_NAME, expiry)])
            self.assertEqual(db.execute("SELECT * FROM leases").fetchall(), [])
        store.path.unlink()
        self.assertFalse(store.ready())

    def test_sqlite_expired_worker_cannot_overwrite_successor(self):
        store = state.Store()
        with self.assertRaisesRegex(TimeoutError, "expired"), store.update("chat", "shared") as old:
            old["revision"] = 1
            with closing(sqlite3.connect(store.path)) as db:
                db.execute("UPDATE leases SET expiry=0")
                db.commit()
            with store.update("chat", "shared") as new:
                new["revision"] = 2
        with store.update("chat", "shared") as current:
            self.assertEqual(current["revision"], 2)

    def test_bad_redis_url_does_not_fall_back_or_expose_credentials(self):
        for url in ("", "bad-scheme://synthetic-secret@invalid"):
            with patch.dict(os.environ, REDIS_URL=url), self.assertRaises(RuntimeError) as caught:
                state.Store()
            self.assertNotIn("synthetic-secret", str(caught.exception))
        self.assertFalse((self.folder / "sessions.sqlite3").exists())

    @unittest.skipUnless(shutil.which("redis-server"), "requires redis-server")
    def test_real_redis_processes_lease_loss_ttl_and_outage(self):
        import redis

        from tests.load_chat import start_redis

        class Server(unittest.TestCase):
            pass

        Server.env = {
            k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TMP", "TEMP") if k in os.environ
        }
        self.addCleanup(Server.doClassCleanups)
        os.environ["REDIS_URL"] = start_redis(Server, str(self.folder))
        store = self.run_workers()
        client = store.redis
        self.addCleanup(client.close)
        self.assertGreater(client.ttl(_NAME), state.TTL - 30)
        client.expire(_NAME, 30)
        with store.update("chat", "shared"):
            pass
        self.assertLessEqual(client.ttl(_NAME), 30)
        with (
            self.assertRaisesRegex(TimeoutError, "expired"),
            store.update("chat", "shared") as stale,
        ):
            stale["late"] = True
            client.set(_NAME + ":lock", "successor", ex=10)
        self.assertEqual(client.get(_NAME + ":lock"), "successor")
        self.assertNotIn("late", client.get(_NAME))
        Server.doClassCleanups()
        self.assertFalse(store.ready())
        with self.assertRaises(redis.RedisError), store.update("chat", "shared"):
            self.fail("Disconnected worker served isolated state")
        self.assertFalse((self.folder / "sessions.sqlite3").exists())
