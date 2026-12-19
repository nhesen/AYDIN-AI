"""Rebranding must not reset authorization, receipts, configuration or sessions."""
import json
import os
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from digicell import config, operations, state


class BrandCompatibility(unittest.TestCase):
    def test_old_settings_and_explicit_empty_precedence(self):
        old = {"AYDIN_PROVIDER": "openai", "AYDIN_OPENAI_MODE": "ultrafast",
               "NEBZ_ADMIN_TOKEN": "S" * 40}
        with patch.dict(os.environ, old, clear=True):
            self.assertEqual(config.get("DIGICELL_PROVIDER"), "openai")
            self.assertEqual(config.get("DIGICELL_OPENAI_MODE"), "ultrafast")
            self.assertTrue(operations.enabled())
            operations.authorize("Bearer " + "S" * 40)
            with patch.dict(os.environ, DIGICELL_ADMIN_TOKEN=""):
                self.assertFalse(operations.enabled())
                with self.assertRaises(HTTPException) as failure:
                    operations.authorize("Bearer " + "S" * 40)
                self.assertEqual(failure.exception.status_code, 401)
            with patch.dict(os.environ, DIGICELL_OPENAI_MODE="fast"):
                self.assertEqual(config.get("DIGICELL_OPENAI_MODE"), "fast")

    def test_children_receive_only_canonical_settings(self):
        env = config.environment({"AYDIN_PROVIDER": "openai", "AYDIN_OPENAI_MODE": "ultrafast",
                                  "DIGICELL_OPENAI_MODE": "fast", "NEBZ_ADMIN_TOKEN": "S" * 40,
                                  "OPENAI_API_KEY": ""})
        self.assertEqual(env["DIGICELL_OPENAI_MODE"], "fast")
        self.assertEqual(env["DIGICELL_ADMIN_TOKEN"], "S" * 40)
        self.assertFalse(any(k.startswith("AYDIN_") or k == "NEBZ_ADMIN_TOKEN" for k in env))

    def test_legacy_database_keeps_holds_and_unresolved_receipts(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(
            os.environ, {"AYDIN_STATE_DIR": temp}, clear=True
        ):
            before = state.Store()
            record = {"shield": {"hold": True}, "unresolved": {"request_id": "old-confirmation"},
                      "budget": 900}
            with sqlite3.connect(before.path) as db:
                db.execute("INSERT INTO data(k,v,expiry) VALUES(?,?,?)",
                           ("aydin:chat:" + state.key("existing-session"),
                            json.dumps(record), time.time() + 600))
            after = state.Store()
            self.assertEqual(after.snapshot("chat", "existing-session"), record)
            self.assertEqual(after.snapshot("chat", "other-session"), {})

