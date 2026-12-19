"""A skipped activation and a possibly committed activation are distinct outcomes."""

import os
import runpy
import tempfile
import threading
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

from digicell import payments, transport
from digicell.deadline import turn_budget
from kit.service import Store as Organizer
from tests.test_payments import account, turn


class DispatchBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.before = account()
        _, self.pending = payments.quote(turn("offer"), self.before, payments.PACKS[1])
        self.connection = Mock()
        for guard in (
            patch.object(transport, "URL", transport._endpoint("http://127.0.0.1:1")),
            patch.object(
                transport.http.client, "HTTPConnection", return_value=self.connection
            ),
            patch(
                "socket.create_connection",
                side_effect=AssertionError("Unexpected network access"),
            ),
        ):
            guard.start()
            self.addCleanup(guard.stop)

    def confirm(self):
        return payments.confirm(
            turn("accept"), self.pending, current_account=self.before
        )

    def assert_unsent(self, result):
        self.assertTrue(result["_unsent"])
        self.assertNotIn("_unresolved", result)
        self.assertIn("göndərilmədi", result["reply"])
        self.assertNotIn("sample-bearer", str(result))
        self.connection.request.assert_not_called()

    def test_capacity_and_cutoff_never_submit(self):
        with patch.object(transport._io, "submit") as submit:
            with turn_budget(0.5):
                self.assert_unsent(self.confirm())
            with patch.object(transport._slots, "acquire", return_value=False):
                self.assert_unsent(self.confirm())
            submit.assert_not_called()

    def test_executor_refusal_releases_slot(self):
        slots = threading.BoundedSemaphore(1)
        with (
            patch.object(transport, "_slots", slots),
            patch.object(transport._io, "submit", side_effect=RuntimeError),
        ):
            self.assert_unsent(self.confirm())
            self.assertTrue(slots.acquire(blocking=False))
            slots.release()

    def test_connect_error_never_becomes_unresolved(self):
        self.connection.connect.side_effect = OSError
        with patch.object(payments, "get_account") as readback:
            self.assert_unsent(self.confirm())
            readback.assert_not_called()

    def test_late_connect_never_dispatches_after_return(self):
        entered, release, closed = (
            threading.Event(),
            threading.Event(),
            threading.Event(),
        )

        def stall():
            entered.set()
            release.wait(3)

        self.connection.connect.side_effect = stall
        self.connection.close.side_effect = closed.set
        with patch.object(transport, "_EXCHANGE_SECONDS", 0.2):
            try:
                self.assert_unsent(self.confirm())
                self.assertTrue(entered.is_set())
            finally:
                release.set()
            self.assertTrue(closed.wait(1))
            self.connection.request.assert_not_called()

    def test_write_and_response_failures_stay_ambiguous(self):
        for failed_operation in ("request", "getresponse"):
            with self.subTest(operation=failed_operation):
                self.connection.reset_mock(side_effect=True)
                getattr(self.connection, failed_operation).side_effect = TimeoutError
                with patch.object(
                    payments, "get_account", return_value=None
                ) as readback:
                    result = self.confirm()
                self.connection.request.assert_called_once()
                readback.assert_called_once()
                self.assertNotIn("_unsent", result)
                self.assertIn("_unresolved", result)
                self.assertIn("təkrar etməyin", result["reply"])

    def test_post_started_before_deadline_is_never_labelled_unsent(self):
        release, closed = threading.Event(), threading.Event()
        self.connection.sock.shutdown.side_effect = lambda *args: release.set()
        self.connection.getresponse.side_effect = lambda: (release.wait(3), Mock())[1]
        self.connection.close.side_effect = closed.set
        with (
            patch.object(transport, "_EXCHANGE_SECONDS", 0.2),
            patch.object(payments, "get_account", return_value=None),
        ):
            result = self.confirm()
            self.assertTrue(release.is_set())
            self.assertTrue(closed.wait(1))
            self.connection.request.assert_called_once()
            self.assertIn("_unresolved", result)
            self.assertNotIn("_unsent", result)

    def test_plain_failure_payload_cannot_claim_no_charge(self):
        for response in ((0, {}), (0, {"_unsent": True}), (503, {"_unsent": True})):
            with (
                patch.object(transport, "call", return_value=response) as call,
                patch.object(payments, "get_account", return_value=None),
            ):
                result = self.confirm()
                call.assert_called_once()
                self.assertIn("_unresolved", result)
                self.assertNotIn("_unsent", result)


class UnsentOrderTests(unittest.TestCase):
    def test_fresh_quote_and_confirmation_after_known_skipped_order(self):
        from digicell import dialogue

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(
                os.environ,
                {
                    "DIGICELL_STATE_DIR": folder,
                    "DIGICELL_PRACTICE": "0",
                    "DIGICELL_PROVIDER": "openai",
                    "OPENAI_API_KEY": "",
                },
                clear=True,
            ),
            patch.object(dialogue.KB.ai, "enabled", False),
            patch.object(transport, "PRACTICE", False),
            patch("socket.create_connection", side_effect=AssertionError("No network")),
        ):
            api = runpy.run_path(
                str(Path(dialogue.__file__).with_name("api.py")),
                run_name="digicell._unsent",
            )
            hp = Organizer(Path(folder) / "hp.sqlite3")
            for reason in ("busy", "cutoff"):
                with self.subTest(reason=reason):
                    self._exercise_fresh_order(api, hp, reason)

    def _exercise_fresh_order(self, api, hp, reason):
        original = transport.call
        sid = hp.start("test", "split")
        posted = []

        def dispatch(path, body=None, token=""):
            if path == "/account":
                return hp.account(token)
            self.assertEqual(path, "/activate")
            if skipped:
                return original(path, body, token)
            posted.append(body["pack_id"])
            return hp.activate(token, body)

        def ask(message):
            data = hp.turn(sid, message)
            result = api["process"](data)
            self.assertEqual(set(result), {"reply", "source_ids"})
            self.assertEqual(api["process"](data), result)
            return result

        with patch.object(transport, "call", side_effect=dispatch):
            skipped = True
            ask("3 GB əlavə internet paketi al.")
            with (
                patch.object(
                    transport._io,
                    "submit",
                    side_effect=AssertionError("Not scheduled"),
                ),
                turn_budget(0.5) if reason == "cutoff" else nullcontext(),
                patch.object(transport._slots, "acquire", return_value=False)
                if reason == "busy"
                else nullcontext(),
            ):
                failed = ask("Bəli, təsdiqləyirəm.")
            skipped = False
            self.assertIn("pul tutulmadı", failed["reply"])
            state = api["db"].snapshot("chat", sid)
            self.assertTrue(state["unsent_payment"])
            self.assertNotIn("unresolved", state)
            self.assertNotIn("pending", state)
            for follow in ("Alışın nəticəsi necədir?", "Bəli."):
                self.assertIn("göndərilmədi", ask(follow)["reply"])
            quote = ask("Həftəlik 2 GB əlavə internet al.")
            self.assertIn("HP-06", quote["source_ids"])
            self.assertNotIn("unsent_payment", api["db"].snapshot("chat", sid))
            self.assertEqual(posted, [])
            response = ask("Bəli, təsdiqləyirəm.")
            self.assertIn("aktivləşdirildi", response["reply"])
            self.assertNotIn("unsent_payment", api["db"].snapshot("chat", sid))
            self.assertEqual(posted, ["NET-09"])
            self.assertEqual(hp.inspect(sid)["purchases"], 1)
