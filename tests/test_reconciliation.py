"""Delayed payment recovery without making any outbound network connections."""

import json
import os
import runpy
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from digicell import payments
from digicell.reconciliation import recover
from kit.service import Store as Organizer
from tests.test_payments import account, activation, turn


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(payments.transport, "call")
        self.request = patcher.start()
        self.addCleanup(patcher.stop)
        self.before = account()
        self.after = activation()["account"]
        _, self.pending = payments.quote(turn("offer"), self.before, payments.PACKS[1])

    def interrupted(self):
        self.request.side_effect = [(503, {}), (503, {}), (503, {})]
        answer = payments.confirm(
            turn("accept"), self.pending, current_account=self.before
        )
        self.assertEqual(answer["kind"], "support")
        self.assertEqual(
            [c.args[0] for c in self.request.call_args_list],
            ["/activate", "/account", "/account"],
        )
        self.request.reset_mock()
        self.request.side_effect = AssertionError(
            "Recovery must not make a transport call"
        )
        return {"unresolved": json.loads(json.dumps(answer["_unresolved"]))}

    @staticmethod
    def check(message, current, state, session_id="example"):
        return recover(
            dict(turn("status"), message=message, session_id=session_id), current, state
        )

    def test_recover_status_and_yes_using_original_receipt(self):
        original = self.interrupted()
        for phrase in (
            "Ödəniş baş tutdu?",
            "Nəticə necə oldu?",
            "Alış baş tutub?",
            "Paket aktivləşdirildi?",
            "Alışın nəticəsini de.",
            "Pul tutuldu?",
            "Sifarişim keçib?",
            "Sifariş tamamlandı?",
            "Bəs aldım?",
            "İnternet gəldi?",
            "3 GB telefonuma oturubmu?",
            "Paket nömrəmə əlavə olunub?",
            "Paket qoşulub?",
            "Pul çıxıb, ya yox?",
            "Paketim aktivdir?",
            "Balansımdan pul çıxdı?",
            "Pulumu tutdunuz?",
            "Əvvəlki sifarişim nə yerdədir?",
            "Qəbzi göstər.",
            "Nəticəsi nə oldu?",
            "Alış oldu?",
            "Əməliyyat uğurlu olub?",
            "Paketim aktivləşib?",
            "Əlavə internet paketim alınıb?",
            "Bəli.",
            "Bəli, təsdiq edirəm.",
        ):
            with self.subTest(phrase=phrase):
                state = deepcopy(original)
                state["issue"] = "Temporary support message"
                result = self.check(phrase, self.after, state)
                self.assertEqual(result["kind"], "success")
                self.assertIn("HP-07", result["source_ids"])
                self.assertIn("NET-01", result["source_ids"])
                self.assertIn("2,00 AZN", result["reply"])
                self.assertIn("aktivləşdirildi", result["reply"])
                self.assertNotIn("unresolved", state)
                self.assertNotIn("pending", state)
                self.assertNotIn("issue", state)
                self.assertNotIn("last_receipt", result["account"])
        self.request.assert_not_called()

    def test_repeated_status_rechecks_the_original_receipt_and_scope(self):
        state = self.interrupted()
        self.assertEqual(
            self.check("Ödəniş baş tutdu?", self.after, state)["kind"], "success"
        )
        self.assertNotIn("snapshot", json.dumps(state))
        for q in ("Paket qoşulub?", "Pulumu tutdunuz?", "Paketim aktivdir?"):
            answer = self.check(q, self.after, state)
            self.assertEqual(answer["kind"], "success")
            self.assertIn("HP-07", answer["source_ids"])
            self.assertIn("6,00 AZN", answer["reply"])
            self.assertIn("3,00 AZN", answer["reply"])
            self.assertNotIn("çatışmır", answer["reply"])
        for current in (
            self.before,
            dict(self.after, account_id="another"),
            dict(self.after, wallet_q=201),
            dict(
                self.after,
                last_receipt=dict(self.after["last_receipt"], receipt_id="another"),
            ),
            dict(
                self.after,
                last_receipt=dict(self.after["last_receipt"], request_id="later"),
            ),
        ):
            self.assertEqual(
                self.check("Paket qoşulub?", current, state)["kind"], "support"
            )
        self.assertEqual(
            self.check("Alış oldu?", self.after, state, "another")["kind"], "support"
        )
        self.assertIsNone(self.check("Rominq paketim aktivdir?", self.after, state))
        self.assertNotIn("recovered_payment", state)
        self.request.assert_not_called()

    def test_mismatched_receipt_or_balance_never_resolves(self):
        original = self.interrupted()
        for field, value in (
            ("last_receipt", None),
            ("account_id", "someoneelse"),
            ("version", 3),
            ("wallet_q", 201),
            ("mobile_q", 1),
            ("packs", []),
            ("last_receipt", dict(self.after["last_receipt"], request_id="status")),
            ("last_receipt", dict(self.after["last_receipt"], paid_wallet_q=301)),
            (
                "last_receipt",
                dict(self.after["last_receipt"], quote_request_id="another"),
            ),
            ("last_receipt", dict(self.after["last_receipt"], version=2.0)),
            ("last_receipt", dict(self.after["last_receipt"], pack_id="NET-02")),
        ):
            with self.subTest(field=field, value=value):
                state = deepcopy(original)
                result = self.check(
                    "Ödəniş baş tutdu?", dict(self.after, **{field: value}), state
                )
                self.assertEqual(result["kind"], "support")
                self.assertNotIn("aktivləşdirildi", result["reply"])
                self.assertEqual(state, original)
        self.assertEqual(
            self.check("Nəticə necə oldu?", self.after, original, "another")["kind"],
            "support",
        )
        self.request.assert_not_called()

    def test_unknown_remains_through_unrelated_followup_and_repeat(self):
        state = self.interrupted()
        self.assertIsNone(self.check("Balansım neçədir?", self.after, state))
        self.assertIn("unresolved", state)
        answer = self.check("Bəli.", self.before, state)
        self.assertIn("Alışı təkrar etməyin", answer["reply"])
        self.assertNotIn("Ödəniş edilmədi", answer["reply"])
        self.assertEqual(
            self.check("Alış baş tutub?", self.after, state)["kind"], "success"
        )
        self.assertIsNone(self.check("Balansımı göstər", self.after, state))
        self.request.assert_not_called()

    def test_later_order_requires_an_independent_offer(self):
        state = self.interrupted()
        state["pending"] = dict(self.pending, quote_request_id="later")
        # The first receipt remains uncertain. A second debit is unsafe.
        blocked = self.check("Bəli.", self.before, state)
        self.assertEqual(blocked["kind"], "support")
        self.assertNotIn("pending", state)
        self.assertIn("unresolved", state)
        # A fresh offer can be processed normally once the earlier order is verified.
        state["pending"] = dict(self.pending, quote_request_id="later")
        self.assertIsNone(self.check("Bəli.", self.after, state))
        self.assertNotIn("unresolved", state)
        self.assertEqual(state["pending"]["quote_request_id"], "later")
        self.request.assert_not_called()

    def test_recovery_record_contains_no_tokens_or_private_fields(self):
        self.before["private"] = "sensitive-extra"
        self.pending["extra"] = "sensitive-extra"
        state = self.interrupted()
        serialized = json.dumps(state)
        for secret in (
            "sample-bearer",
            "alice",
            "example",
            "sensitive-extra",
            "account_token",
        ):
            self.assertNotIn(secret, serialized)
        self.assertEqual(
            self.check("Nəticə necə oldu?", self.after, state)["kind"], "success"
        )

    def test_rejected_and_unattempted_activations_are_not_marked_unresolved(self):
        for failure in ((409, {"error": "activation_rejected"}), (400, {}), (401, {})):
            self.request.return_value = failure
            result = payments.confirm(
                turn("accept"), self.pending, current_account=self.before
            )
            self.assertNotIn("_unresolved", result)
        result = payments.confirm(turn("accept"), self.pending, current_account=None)
        self.assertNotIn("_unresolved", result)


class EventRecoveryTests(unittest.TestCase):
    def test_event_reopens_session_and_recovers_without_another_activation(self):
        from digicell import dialogue, transport

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                os.environ,
                {
                    "DIGICELL_STATE_DIR": tmp,
                    "DIGICELL_PRACTICE": "0",
                    "DIGICELL_PROVIDER": "openai",
                    "OPENAI_API_KEY": "",
                },
                clear=True,
            ),
            patch.object(transport, "PRACTICE", False),
            patch.object(dialogue.KB.ai, "enabled", False),
            patch(
                "socket.create_connection",
                side_effect=AssertionError("Network disabled"),
            ),
        ):
            hp = Organizer(Path(tmp) / "hp.sqlite3")
            sid = hp.start("late-payment", "split")
            path = str(Path(dialogue.__file__).with_name("api.py"))
            activated = 0
            failed_read = False
            seen = []

            def dispatch(route, body=None, token=""):
                nonlocal activated, failed_read
                if route == "/account":
                    return (503, {}) if failed_read else hp.account(token)
                self.assertEqual(route, "/activate")
                activated += 1
                response = hp.activate(token, body)
                self.assertEqual(response[0], 200)
                if activated == 1:
                    failed_read = True
                    return 503, {"error": "outcome_unknown"}
                return response

            def submit(api, message):
                payload = hp.turn(sid, message)
                seen.append(payload)
                result = api["chat"](api["Turn"](**payload))
                self.assertEqual(set(result), {"reply", "source_ids"})
                return result

            with patch.object(transport, "call", side_effect=dispatch) as calls:
                api = runpy.run_path(path, run_name="digicell._before_restart")
                buy = "2 GB əlavə internet paketi al."
                self.assertIn("HP-06", submit(api, buy)["source_ids"])
                unknown = submit(api, "Bəli.")
                self.assertIn("təkrar etməyin", unknown["reply"])
                self.assertEqual(activated, 1)
                failed_read = False

                # Instantiate a new store and route set over the same disk.
                fresh = runpy.run_path(path, run_name="digicell._after_restart")
                self.assertIsNot(api["db"], fresh["db"])
                persisted = fresh["db"].snapshot("chat", sid)
                self.assertIn("unresolved", persisted)
                self.assertNotIn("pending", persisted)
                self.assertNotIn("_unresolved", json.dumps(persisted["cache"]))
                self.assertNotIn(
                    hp.inspect(sid)["state"]["account_id"], json.dumps(persisted)
                )
                calls.reset_mock()
                self.assertEqual(fresh["process"](seen[-1]), unknown)
                calls.assert_not_called()

                self.assertIn(
                    "2,00 AZN", submit(fresh, "Mobil balansım nə qədərdir?")["reply"]
                )
                result = submit(fresh, "Ödəniş baş tutdu?")
                self.assertIn("aktivləşdirildi", result["reply"])
                self.assertIn("HP-07", result["source_ids"])
                self.assertEqual(activated, 1)
                self.assertEqual(hp.inspect(sid)["purchases"], 1)
                for question in ("Paket qoşulub?", "Paketim aktivdir?", "Pul çıxıb?"):
                    repeated = submit(fresh, question)
                    self.assertIn("HP-07", repeated["source_ids"])
                    self.assertIn("aktivləşdirildi", repeated["reply"])
                    self.assertNotIn("Ödəniş edilmədi", repeated["reply"])
                    self.assertEqual(activated, 1)
                after = fresh["db"].snapshot("chat", sid)
                self.assertNotIn("unresolved", after)
                for payload in seen:
                    self.assertNotIn(
                        payload["account_token"], json.dumps([persisted, after, result])
                    )

                # A separate purchase still needs its own quote and confirmation.
                self.assertIn("HP-06", submit(fresh, buy)["source_ids"])
                self.assertEqual(activated, 1)
                self.assertIn("HP-07", submit(fresh, "Bəli.")["source_ids"])
                self.assertEqual(activated, 2)
                self.assertEqual(hp.inspect(sid)["purchases"], 2)
