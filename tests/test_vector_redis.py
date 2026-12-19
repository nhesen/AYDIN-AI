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

from ayla import vector_store as vs
from ayla.knowledge import Knowledge


@unittest.skipUnless(
    all(find_spec(name) for name in ("faiss", "numpy", "redis")),
    "Vector and Redis dependencies required",
)
class RedisVectors(unittest.TestCase):
    def setUp(self):
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TMP", "TEMP") if k in os.environ}
        isolated = patch.dict(os.environ, env, clear=True)
        isolated.start()
        self.addCleanup(isolated.stop)
        os.environ.update(
            AYDIN_PROVIDER="openai", AYDIN_VECTOR_MODE="hybrid", AYDIN_VECTOR_BACKEND="auto"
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

        folder = tempfile.TemporaryDirectory(prefix="ayla-rag-")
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
        from ayla.state import Store

        self.start_private_redis()
        del os.environ["AYDIN_VECTOR_BACKEND"]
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

    def test_opt_in_redis_recreates_missing_copy_from_verified_release(self):
        self.start_private_redis()
        os.environ["AYDIN_VECTOR_BACKEND"] = "redis"
        index = Knowledge().vectors
        self.assertEqual(self.client.delete(self.key), 1)
        self.assertEqual(Knowledge().vectors.ids, index.ids)
        self.assertTrue(self.client.get(self.key) == self.seed)
        self.assertGreater(self.client.ttl(self.key), 0)

    def test_concurrent_boot_publishes_one_snapshot_and_warm_boot_needs_only_pin(self):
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
        self.assertEqual(set(self.client.scan_iter()), {self.key, session})
        self.assertEqual(self.client.get(session), b"untouched")
        self.assertGreater(self.client.ttl(self.key), 0)
        self.assertTrue(self.client.get(self.key) == self.seed, "Redis release is not byte-identical")

        original = Path.open

        def no_seed(path, *args, **kwargs):
            if path.resolve() == vs.DEFAULT.resolve():
                raise AssertionError("Warm boot re-read the seed")
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", no_seed), patch.dict(os.environ, AYDIN_VECTOR_BACKEND="redis"):
            self.assertEqual(Knowledge().vectors.ids, ids[0])

    def test_corrupt_release_is_never_used_or_overwritten(self):
        self.start_private_redis()
        altered = bytes([self.seed[0] ^ 1]) + self.seed[1:]
        self.client.set(self.key, altered, ex=60)
        with self.assertRaises(RuntimeError):
            Knowledge()
        self.assertTrue(self.client.get(self.key) == altered, "Corrupt release was overwritten")

    def test_search_remains_in_memory_but_new_workers_fail_closed_during_outage(self):
        import numpy as np
        import redis

        self.start_private_redis()
        store = Knowledge().vectors
        self.stop_server()
        query = np.zeros(vs.DIM, dtype="float32")
        query[0] = 1
        with (
            patch.object(redis.Redis, "execute_command", side_effect=AssertionError("Redis during search")),
            patch.object(vs, "embed", return_value=[query]),
        ):
            self.assertTrue(store.search_public("tarif"))
        with self.assertRaises(RuntimeError):
            Knowledge()

    def test_file_mode_and_unconfigured_auto_do_not_access_redis(self):
        import redis

        with patch.object(redis.Redis, "from_url", side_effect=AssertionError("Unexpected Redis")):
            ids = Knowledge().vectors.ids
            with patch.dict(os.environ, AYDIN_VECTOR_BACKEND="file", REDIS_URL="invalid://example"):
                self.assertEqual(Knowledge().vectors.ids, ids)

    def test_missing_or_malformed_redis_config_never_falls_back_or_exposes_credentials(self):
        invalid = "bad-scheme://:synthetic-secret@127.0.0.1"
        for backend, url in (("redis", None), ("redis", invalid), ("auto", invalid)):
            with self.subTest(backend=backend), patch.dict(os.environ, AYDIN_VECTOR_BACKEND=backend):
                if url is not None:
                    os.environ["REDIS_URL"] = url
                with self.assertRaises(RuntimeError) as caught:
                    Knowledge()
                self.assertNotIn("synthetic-secret", str(caught.exception))
