"""A stale worker must never revive permission to perform an external action."""
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from digicell.state import Store, key


class LeaseAuthorization(unittest.TestCase):
    def exercise(self, first, other, expire):
        self.assertFalse(first.renew("chat", "lease"))
        with first.update("chat", "lease") as record:
            record["version"] = 1
            self.assertTrue(first.renew("chat", "lease"))
            self.assertFalse(other.renew("chat", "lease"))
            self.assertFalse(first.renew("chat", "different"))
        self.assertFalse(first.renew("chat", "lease"))
        with self.assertRaises(TimeoutError), first.update("chat", "lease") as record:
            expire(first)
            self.assertFalse(first.renew("chat", "lease"))
            with other.update("chat", "lease") as successor:
                successor["version"] = 2
                self.assertFalse(first.renew("chat", "lease"))
                self.assertTrue(other.renew("chat", "lease"))
            record["version"] = 3
        self.assertEqual(other.snapshot("chat", "lease")["version"], 2)

    def test_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"DIGICELL_STATE_DIR": tmp}, clear=True):
            def expire(store):
                with sqlite3.connect(store.path) as db:
                    db.execute("UPDATE leases SET expiry=0")
            self.exercise(Store(), Store(), expire)

    @unittest.skipUnless(shutil.which("redis-server"), "requires isolated redis-server")
    def test_redis(self):
        from tests.load_chat import start_redis
        class Server(unittest.TestCase):
            pass
        Server.env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TMP", "TEMP") if k in os.environ}
        with ExitStack() as stack:
            tmp = stack.enter_context(tempfile.TemporaryDirectory())
            stack.callback(Server.doClassCleanups)
            url = start_redis(Server, tmp)
            stack.enter_context(patch.dict(os.environ, {"REDIS_URL": url}, clear=True))
            first, other = Store(), Store()
            stack.callback(first.redis.close)
            stack.callback(other.redis.close)
            self.exercise(first, other, lambda store: store.redis.delete("aydin:chat:" + key("lease") + ":lock"))

