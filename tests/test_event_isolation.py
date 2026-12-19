"""Exercise event session boundaries with the organizer's local account store."""

import asyncio
import json
import os
import runpy
import shutil
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from kit.service import Store as Organizer
from tests.e2e import BUY, YES


class EventFixture:
    def setUp(self):
        self.paths = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = stack.enter_context(
            tempfile.TemporaryDirectory(prefix="digicell-isolation-")
        )
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "DIGICELL_STATE_DIR": folder,
                    "DIGICELL_PRACTICE": "0",
                    "DIGICELL_PROVIDER": "openai",
                    "OPENAI_API_KEY": "",
                },
                clear=True,
            )
        )
        stack.enter_context(
            patch("socket.create_connection", side_effect=AssertionError)
        )
        from digicell import dialogue, transport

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
                run_name="digicell._test_event",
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


class EventIsolation(EventFixture, unittest.TestCase):
    def test_stale_unrelated_turn_cannot_cancel_a_live_quote(self):
        stale = self.hp.turn(self.sid, "Balansımı göstər.")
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

    def test_expired_refusal_has_no_ordering_proof_and_requires_new_quote(self):
        stale = self.hp.turn(self.sid, "Xeyr, istəmirəm.")
        self.quote()
        before = self.api.db.snapshot("chat", self.sid)
        self.assertIn("HP-04", self.api.process(stale)["source_ids"])
        self.assertEqual(before, self.api.db.snapshot("chat", self.sid))
        self.assertNotIn(stale["account_token"], str(self.rows()))
        self.assertNotIn(stale["message"], str(self.rows()))
        for text in (YES, "Təsdiq edirəm."):
            reply = self.api.process(self.hp.turn(self.sid, text))
            self.assertIn("HP-06", reply["source_ids"])
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 0)
        fresh, _ = self.quote()
        self.api.process(self.hp.turn(self.sid, YES))
        report = self.hp.inspect(self.sid)
        self.assertEqual(report["purchases"], 1)
        self.assertEqual(report["state"]["last_receipt"]["quote_request_id"], fresh["request_id"])

    def test_wrong_account_and_replayed_refusals_do_not_poison_new_quote(self):
        cancel = self.hp.turn(self.sid, "İmtina edirəm.")
        answer = self.api.process(cancel)
        self.quote()
        before = self.rows()
        self.assertEqual(self.api.process(cancel), answer)
        other = self.hp.start("isolation", "standard")
        wrong = dict(self.hp.turn(other, "Yox, ləğv et."), session_id=self.sid)
        self.assertEqual(self.api.process(wrong)["source_ids"], ["HP-03"])
        with patch.object(self.api.transport, "call", return_value=(403, {})):
            self.assertIn("HP-04", self.api.process(wrong)["source_ids"])
        self.assertEqual(before, self.rows())
        self.api.process(self.hp.turn(self.sid, YES))
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 1)

    def test_replayed_old_price_cannot_charge_a_different_active_quote(self):
        first = self.hp.turn(self.sid, "2 GB al.")
        original = self.api.process(first)
        self.assertIn("NET-09", original["source_ids"])
        self.quote()
        self.assertEqual(self.api.process(first), original)
        self.api.process(self.hp.turn(self.sid, YES))
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 0)

    def test_waiting_confirmation_is_bound_to_the_observed_quote(self):
        first, _ = self.quote()
        self.api.process(self.hp.turn(self.sid, "Fikrimi dəyişdim. 2 GB al."))
        self.calls.reset_mock()
        answer = self.api.chat(
            self.api.Turn(**self.hp.turn(self.sid, YES)), observed_quote=first["request_id"]
        )
        self.assertIn("HP-06", answer["source_ids"])
        self.assertNotIn("HP-07", answer["source_ids"])
        self.assertEqual([c.args[0] for c in self.calls.call_args_list], ["/account"])
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 0)

    def test_overlapping_cost_or_package_changes_require_fresh_terms(self):
        for text in ("Pulqabıma toxunma.", "Pulqabımdan maksimum 2 manat götür.",
                     "Yalnız mobil balansdan ödə.", "Büdcəmi iki manat azaltdım.", "2 GB al."):
            with self.subTest(text=text):
                self.quote()
                change = self.hp.turn(self.sid, text)
                confirmation = self.hp.turn(self.sid, YES)
                self.assertIn("HP-04", self.api.process(change)["source_ids"])
                self.assertIn("HP-06", self.api.process(confirmation)["source_ids"])
                self.assertEqual(self.hp.inspect(self.sid)["purchases"], 0)

    def _overlap(self):
        # Reverse worker scheduling deliberately. The confirmation obtains the
        # chat lease first. Its authenticated account read remains in flight
        # while the expired refusal reaches the independent quote gate.
        self.quote()
        cancel = self.hp.turn(self.sid, "Yox, sifarişi ləğv et.")
        confirm = self.hp.turn(self.sid, YES)
        reading, refused = threading.Event(), threading.Event()

        def dispatch(path, body=None, token=""):
            self.assertEqual(path, "/account")
            if token == confirm["account_token"]:
                reading.set()
                self.assertTrue(refused.wait(3))
            if token == cancel["account_token"]:
                refused.set()
            return self.hp.account(token)

        self.calls.side_effect = dispatch
        with ThreadPoolExecutor(max_workers=2) as workers:
            payment = workers.submit(self.api.process, confirm)
            self.assertTrue(reading.wait(3))
            refusal = workers.submit(self.api.process, cancel)
            result = payment.result(timeout=5)
            self.assertIn("HP-06", result["source_ids"])
            self.assertIn("HP-04", refusal.result(timeout=5)["source_ids"])
        self.assertEqual(self.api.process(confirm), result)
        report = self.hp.inspect(self.sid)
        self.assertEqual(report["purchases"], 0)
        self.assertEqual((report["state"]["mobile_q"], report["state"]["wallet_q"]), (600, 500))

    def test_concurrent_withdrawal_sqlite(self):
        self._overlap()

    def test_refusal_is_registered_before_normal_worker_queue(self):
        # Simulate worker A having no free chat threads. Worker B can already
        # read the current (affirmative) token. No timer can order these calls.
        self.quote()
        cancel = self.api.Turn(**self.hp.turn(self.sid, "Fikrimi dəyişdim, alma."))
        yes = self.api.Turn(**self.hp.turn(self.sid, YES))
        queued, release = asyncio.Event(), asyncio.Event()
        run = self.api.run_in_threadpool

        async def saturated(fn, *args, **kwargs):
            if cancel in args:
                queued.set()
                await release.wait()
            return await run(fn, *args, **kwargs)

        async def exercise():
            task = asyncio.create_task(self.api.receive_chat(cancel))
            try:
                await asyncio.wait_for(queued.wait(), 3)
                return await self.api.receive_chat(yes)
            finally:
                release.set()
                await task

        with patch.dict(self.api.receive_chat.__globals__, run_in_threadpool=saturated):
            answer = asyncio.run(exercise())
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 0)
        self.assertIn("HP-06", answer["source_ids"])

    def test_refusal_during_dialogue_prevents_dispatch(self):
        from digicell import dialogue

        self.quote()
        cancel = self.hp.turn(self.sid, "Bəli, amma hələ aktivləşdirmə.")
        yes = self.hp.turn(self.sid, YES)
        checking, held = threading.Event(), threading.Event()
        original = dialogue.confirm
        hold = self.api._hold_withdrawal

        def before_post(*args, **kwargs):
            checking.set()
            self.assertTrue(held.wait(3))
            return original(*args, **kwargs)

        def observe(*args, **kwargs):
            result = hold(*args, **kwargs)
            if result:
                held.set()
            return result

        with (
            patch.object(dialogue, "confirm", before_post),
            patch.dict(self.api.process.__globals__, _hold_withdrawal=observe),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            payment = pool.submit(self.api.process, yes)
            self.assertTrue(checking.wait(3))
            withdrawal = pool.submit(self.api.process, cancel)
            answer = payment.result(timeout=5)
            withdrawal.result(timeout=5)
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 0)
        self.assertIn("HP-06", answer["source_ids"])
        self.assertFalse(any(c.args[0] == "/activate" for c in self.calls.call_args_list))

    def test_confirmation_without_visible_offer_cannot_adopt_queued_quote(self):
        self.quote()
        yes = self.api.Turn(**self.hp.turn(self.sid, YES))
        # At admission the quote is still uncommitted. It becomes visible
        # when the confirmation subsequently acquires the chat lease.
        with patch.object(self.api.db, "snapshot", return_value={}):
            answer = asyncio.run(self.api.receive_chat(yes))
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 0)
        self.assertIn("HP-06", answer["source_ids"])

    @unittest.skipUnless(shutil.which("redis-server"), "requires redis-server")
    def test_concurrent_withdrawal_redis(self):
        from tests.load_chat import start_redis

        class Server(unittest.TestCase):
            pass

        Server.env = self.paths
        self.addCleanup(Server.doClassCleanups)
        with patch.dict(os.environ, self.paths):
            os.environ["REDIS_URL"] = start_redis(Server, os.environ["DIGICELL_STATE_DIR"])
            store = self.api.Store()
            self.addCleanup(store.redis.close)
            with patch.dict(self.api.process.__globals__, db=store):
                self._overlap()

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

    def test_status_followup_uses_latest_verified_receipt_only(self):
        for lose_response in (False, True):
            with self.subTest(lose_response=lose_response):
                sid = self.hp.start("isolation", "split")
                calls = []

                def send(path, body=None, token="", *, calls=calls, lose_response=lose_response):
                    result = self.dispatch(path, body, token)
                    if path == "/activate":
                        calls.append(path)
                        if lose_response:
                            raise TimeoutError
                    return result

                self.calls.side_effect = send
                self.api.process(self.hp.turn(sid, "Əlavə 3 GB internet al"))
                answer = self.api.process(self.hp.turn(sid, YES))
                self.assertIn("HP-07", answer["source_ids"])
                self.assertNotIn("_receipt_proof", answer)
                for msg in ("Paketim qoşulub?", "Ödəniş baş tutdu?"):
                    status = self.api.process(self.hp.turn(sid, msg))
                    self.assertIn("Qəbzə əsasən", status["reply"])
                    self.assertIn("NET-01", status["source_ids"])
                    self.assertIn("3,00 AZN", status["reply"])
                self.assertEqual(calls, ["/activate"])
                self.assertEqual(self.hp.inspect(sid)["purchases"], 1)
                self.api.process(self.hp.turn(sid, "Balansımı göstər"))
                self.assertNotIn("recovered_payment", self.api.db.snapshot("chat", sid))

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
