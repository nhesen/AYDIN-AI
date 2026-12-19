"""Exercise event session boundaries with the organizer's local account store."""

import asyncio
import json
import os
import runpy
import sqlite3
import tempfile
import unittest
from contextlib import ExitStack, closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from kit.service import Store as Organizer
from tests.e2e import BUY, YES


class EventIsolation(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = stack.enter_context(
            tempfile.TemporaryDirectory(prefix="ayla-isolation-")
        )
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "AYDIN_STATE_DIR": folder,
                    "AYDIN_PRACTICE": "0",
                    "AYDIN_PROVIDER": "qwen",
                    "AYDIN_OLLAMA": "off",
                },
                clear=True,
            )
        )
        stack.enter_context(
            patch("socket.create_connection", side_effect=AssertionError)
        )
        from ayla import dialogue, transport

        # Other tests can already have imported the dialogue and transport.
        stack.enter_context(patch.object(transport, "PRACTICE", False))
        stack.enter_context(patch.object(dialogue.KB.ai, "enabled", False))
        self.hp = Organizer(Path(folder) / "organizer.sqlite3")
        self.sid = self.hp.start("isolation", "split")
        self.calls = stack.enter_context(
            patch.object(transport, "call", side_effect=self.dispatch)
        )
        # A fresh app and DB for every case without replacing any imported app.
        self.api = SimpleNamespace(
            **runpy.run_path(
                str(Path(dialogue.__file__).with_name("api.py")),
                run_name="ayla._test_event",
            )
        )

    def dispatch(self, path, body=None, token=""):
        if path == "/account":
            self.assertIsNone(body)
            return self.hp.account(token)
        self.assertEqual(path, "/activate")
        return self.hp.activate(token, body)

    def rows(self):
        with closing(sqlite3.connect(self.api.db.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM leases").fetchone()[0], 0)
            return db.execute("SELECT k,v,expiry FROM data ORDER BY k").fetchall()

    def quote(self):
        turn = self.hp.turn(self.sid, BUY)
        reply = self.api.process(turn)
        self.assertIn("HP-06", reply["source_ids"])
        return turn, reply

    def test_stale_turn_cannot_cancel_a_live_quote(self):
        stale = self.hp.turn(self.sid, "Xeyr, istəmirəm.")
        quote, _ = self.quote()
        before = self.rows()
        self.assertIn("HP-04", self.api.process(stale)["source_ids"])
        self.assertEqual(self.rows(), before)
        with patch.object(self.api.transport, "call", return_value=(403, {})):
            self.assertIn("HP-04", self.api.process(stale)["source_ids"])
        self.assertEqual(self.rows(), before)
        confirmation = self.hp.turn(self.sid, YES)
        reply = self.api.process(confirmation)
        self.assertIn("HP-07", reply["source_ids"])
        self.calls.reset_mock()
        self.assertEqual(self.api.process(confirmation), reply)
        self.calls.assert_not_called()
        report = self.hp.inspect(self.sid)
        self.assertEqual(report["purchases"], 1)
        self.assertEqual(
            report["state"]["last_receipt"]["quote_request_id"], quote["request_id"]
        )

    def test_id_and_token_reuse_requires_an_exact_replay(self):
        quote, answer = self.quote()
        before = self.rows()
        self.calls.reset_mock()
        for change in (
            {"request_id": "different-id", "message": YES},
            {"message": YES},
            {"account_token": "different-token"},
        ):
            with self.subTest(fields=tuple(change)):
                rejected = self.api.process(dict(quote, **change))
                self.assertEqual(rejected["source_ids"], ["HP-03"])
                self.assertNotEqual(rejected["reply"], answer["reply"])
        self.assertEqual(self.api.process(quote), answer)
        self.calls.assert_not_called()
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 0)

    def test_other_account_cannot_read_or_replace_session(self):
        self.quote()
        before = self.rows()
        other = self.hp.start("isolation", "standard")
        turn = self.hp.turn(other, YES)
        rejected = self.api.process(dict(turn, session_id=self.sid))
        self.assertEqual(rejected["source_ids"], ["HP-03"])
        self.assertEqual(self.rows(), before)
        self.api.process(self.hp.turn(self.sid, YES))
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 1)
        self.assertEqual(self.hp.inspect(other)["purchases"], 0)

    def test_event_replay_retains_only_public_fields_and_token_digests(self):
        quote, answer = self.quote()
        confirm = self.hp.turn(self.sid, YES)
        purchased = self.api.process(confirm)
        self.assertEqual(len(self.rows()), 1)
        raw = self.rows()[0][1]
        state = json.loads(raw)
        for turn, reply in [(quote, answer), (confirm, purchased)]:
            cached = state["cache"][turn["request_id"]][1]
            self.assertEqual(set(cached), {"reply", "source_ids"})
            self.assertEqual(cached, reply)
            self.assertNotIn(turn["account_token"], raw)
        self.assertEqual(len(state["accepted_tokens"]), 2)

    def test_unverified_requests_do_not_create_sessions(self):
        turn = self.hp.turn(self.sid, BUY)
        self.hp.finish(self.sid, turn["request_id"])
        self.assertEqual(self.api.read_account(turn), (401, None))
        self.assertIn("HP-04", self.api.process(turn)["source_ids"])
        for status, expected in ((403, 403), (200, 502), (503, 503)):
            with (
                self.subTest(status=status),
                patch.object(self.api.transport, "call", return_value=(status, {})),
            ):
                self.assertEqual(self.api.read_account(turn), (expected, None))
                self.assertIn("HP-04", self.api.process(turn)["source_ids"])
        self.assertEqual(self.rows(), [])

    def test_account_outage_invalidates_previous_consent(self):
        self.quote()
        cancelled = self.hp.turn(self.sid, "Ləğv et.")
        with patch.object(self.api.transport, "call", return_value=(503, {})):
            self.assertIn("HP-04", self.api.process(cancelled)["source_ids"])
        self.assertNotIn("pending", json.loads(self.rows()[0][1]))
        self.calls.reset_mock()
        self.api.process(self.hp.turn(self.sid, YES))
        self.assertEqual([c.args[0] for c in self.calls.call_args_list], ["/account"])
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 0)

    async def readiness(self):
        sent = []

        async def receive():
            await asyncio.Event().wait()

        async def send(event):
            sent.append(event)

        scope = {
            "type": "http",
            "method": "GET",
            "path": "/ready",
            "headers": [],
            "query_string": b"",
        }
        await asyncio.wait_for(self.api.app(scope, receive, send), timeout=2)
        return sent[0]["status"], json.loads(b"".join(e.get("body", b"") for e in sent))

    def test_readiness_detects_missing_database_without_recreating_it(self):
        self.assertEqual(asyncio.run(self.readiness()), (200, {"status": "ready"}))
        path = self.api.db.path
        path.unlink()
        self.assertEqual(
            asyncio.run(self.readiness()), (503, {"status": "unavailable"})
        )
        self.assertFalse(path.exists())
        self.calls.assert_not_called()
