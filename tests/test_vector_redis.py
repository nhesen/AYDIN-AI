"""Exercise hybrid startup using only disposable loopback Redis and the reviewed release."""

import hashlib
import os
import shutil
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from digicell import vector_store as vs
from digicell.knowledge import Knowledge


@unittest.skipUnless(
    all(find_spec(name) for name in ("faiss", "numpy", "redis")),
    "Vector and Redis dependencies required",
)
class SessionRedisIsolation(unittest.TestCase):
    def setUp(self):
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TMP", "TEMP") if k in os.environ}
        isolated = patch.dict(os.environ, env, clear=True)
        isolated.start()
        self.addCleanup(isolated.stop)
        os.environ.update(
            DIGICELL_PROVIDER="openai", DIGICELL_VECTOR_MODE="hybrid"
        )
        http = patch.object(vs.http.client, "HTTPSConnection", side_effect=AssertionError("Unexpected HTTP"))
        http.start()
        self.addCleanup(http.stop)

    def start_private_redis(self):
        if not shutil.which("redis-server"):
            self.skipTest("requires redis-server")
        import redis

        from tests.load_chat import start_redis

        class Server(unittest.TestCase):
            env = dict(os.environ)

        folder = tempfile.TemporaryDirectory(prefix="digicell-rag-")
        self.addCleanup(folder.cleanup)
        self.addCleanup(Server.doClassCleanups)
        self.stop_server = Server.doClassCleanups
        url = os.environ["REDIS_URL"] = start_redis(Server, folder.name)
        self.client = redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)
        self.addCleanup(self.client.close)
        self.seed = vs.DEFAULT.read_bytes()
        self.key = b"aydin:rag:v1:" + hashlib.sha256(self.seed).hexdigest().encode()

    def test_default_index_is_independent_of_session_redis_even_after_restart(self):
        import redis
        from digicell.state import Store

        self.start_private_redis()
        sessions = Store()
        self.addCleanup(sessions.redis.close)
        session = b"aydin:chat:example"
        self.client.set(session, b"untouched")
        self.client.set(self.key, b"invalid")
        with (
            patch.object(redis.Redis, "from_url", side_effect=AssertionError("Unexpected Redis")),
            self.assertLogs("uvicorn.error", level="INFO") as logs,
        ):
            index = Knowledge().vectors
        self.assertIn("source=file vectors=153 dim=512", logs.output[0])
        self.assertNotIn(os.environ["REDIS_URL"], str(logs.output))
        self.assertTrue(sessions.ready())
        self.assertEqual(set(self.client.scan_iter()), {session, self.key})
        self.assertEqual(self.client.get(session), b"untouched")
        self.assertEqual(self.client.get(self.key), b"invalid")

        self.stop_server()
        query = index._index.reconstruct(0)
        self.assertEqual(Knowledge().vectors.nearest(query), index.nearest(query))
        self.assertFalse(sessions.ready())
        with self.assertRaisesRegex(RuntimeError, "Redis session store unavailable"):
            Store()

    def test_legacy_settings_never_redirect_the_index(self):
        import redis

        for old in ("auto", "redis", "sqlite", "file"):
            with (
                self.subTest(old=old),
                patch.dict(os.environ, DIGICELL_VECTOR_BACKEND=old,
                           DIGICELL_VECTOR_PATH="gone/knowledge.sqlite3",
                           REDIS_URL="invalid://session-only"),
                patch.object(redis.Redis, "from_url", side_effect=AssertionError("Unexpected Redis")),
            ):
                self.assertEqual(len(Knowledge().vectors.ids), 153)

    def test_concurrent_boot_leaves_session_store_untouched(self):
        self.start_private_redis()
        session = b"aydin:chat:test"
        self.client.set(session, b"untouched")
        gate = threading.Barrier(4, timeout=8)

        def boot():
            gate.wait()
            return Knowledge().vectors.ids

        with ThreadPoolExecutor(4) as pool:
            jobs = [pool.submit(boot) for _ in range(4)]
            ids = [job.result(timeout=15) for job in jobs]
        self.assertEqual(len(ids[0]), 153)
        self.assertTrue(all(result == ids[0] for result in ids))
        self.assertFalse(any(sid.startswith("HP-") for sid in ids[0]))
        self.assertEqual(set(self.client.scan_iter()), {session})
        self.assertEqual(self.client.get(session), b"untouched")

    def test_old_redis_copy_cannot_hide_missing_or_damaged_assets(self):
        self.start_private_redis()
        self.client.set(self.key, self.seed)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "knowledge.npz"
            with patch.object(vs, "DEFAULT", path):
                with self.assertRaises(FileNotFoundError):
                    Knowledge()
                path.with_suffix(".sha256").write_text(hashlib.sha256(self.seed).hexdigest(), encoding="ascii")
                with self.assertRaises(FileNotFoundError):
                    Knowledge()
                path.write_bytes(b"damaged")
                with self.assertRaisesRegex(ValueError, "digest"):
                    Knowledge()

    def test_loaded_index_needs_no_storage_for_search(self):
        import redis

        store = Knowledge().vectors
        row = store._index.reconstruct(0)
        with (
            patch.object(Path, "open", side_effect=AssertionError("Unexpected file read")),
            patch.object(redis.Redis, "execute_command", side_effect=AssertionError("Unexpected Redis")),
            patch.object(vs, "embed", return_value=[row]),
        ):
            self.assertEqual(store.search_public("tarif")[0][0], store.ids[0])
