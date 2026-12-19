"""Audit consent, actual simulator balances and receipts, including post-commit faults."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from digicell import payments, transport
from kit.service import Handler, Server, Store
from tests.e2e import BUY, YES
from tests.test_event_isolation import EventFixture


class ApprovalOrder(EventFixture, unittest.TestCase):
    def ask(self, message):
        return self.api.process(self.hp.turn(self.sid, message))

    def adjust(self, **changes):
        account = self.hp.inspect(self.sid)["state"]
        with self.hp.tx() as db:
            db.execute("UPDATE sessions SET state=? WHERE sid=?",
                       (json.dumps(dict(account, **changes)), self.sid))

    def no_charge(self):
        report = self.hp.inspect(self.sid)
        self.assertEqual(report["purchases"], 0)
        self.assertIsNone(report["state"]["last_receipt"])
        self.assertFalse(any(e["event"] not in ("start", "turn") for e in report["events"]))

    def test_refusals_and_spending_caps(self):
        for fixture, messages in (
            ("weekly", ["Həftəlik 2 GB paketimdən imtina etmək istəyirəm"]),
            ("split", ["3 GB paket al, pulqabımdan maksimum 2 manat çıx."]),
            ("split", ["3 GB al, mobil balansımdan maksimum 5 manat çıx."]),
            ("split", [BUY, "Bəli, amma hələ aktivləşdirmə."]),
            ("split", [BUY, "Fikrimi dəyişdim, alma."]),
            ("split", [BUY, "Bəli, pulqabımdan ancaq iki manat çıxsın."]),
        ):
            with self.subTest(messages=messages):
                self.sid = self.hp.start("test", fixture)
                before = self.hp.inspect(self.sid)["state"]
                for message in messages + ["Bəli.", YES]:
                    self.ask(message)
                self.no_charge()
                self.assertEqual(before, self.hp.inspect(self.sid)["state"])

    def test_minimum_usage_and_exact_wallet_limit(self):
        for fixture, count in (("used94", 0), ("used95", 1), ("split", 1)):
            with self.subTest(fixture=fixture):
                self.sid = self.hp.start("test", fixture)
                self.ask("3 GB al, pulqabımdan maksimum 3 manat çıx.")
                self.no_charge()
                self.ask(YES)
                report = self.hp.inspect(self.sid)
                self.assertEqual(report["purchases"], count)
                if count:
                    self.assertLessEqual(report["state"]["last_receipt"]["paid_wallet_q"], 300)

    def test_newer_refusal_invalidates_an_already_admitted_yes(self):
        self.quote()
        yes = self.hp.turn(self.sid, YES)
        admission = self.api._admission(yes)
        self.ask("Fikrimi dəyişdim, alma.")
        self.api.process(yes, admission=admission)
        self.ask("Bəli.")
        self.no_charge()

    def test_source_limits_survive_balance_changes_and_requotation(self):
        for rule, change in (
            ("Mobil balansımdan maksimum 6 manat çıx.", {"mobile_q": 900}),
            ("Pulqabımda 2 manat qalsın.", {"wallet_q": 300}),
        ):
            with self.subTest(rule=rule):
                self.sid = self.hp.start("test", "split")
                self.ask(rule)
                self.quote()
                self.adjust(**change)  # even without a version increment
                self.ask(YES)
                self.no_charge()
                self.ask(BUY)
                self.ask(YES)
                self.no_charge()

    def test_admission_binds_catalogue_split_id_and_limits(self):
        for change in (
            {"quote_request_id": "another"}, {"wallet": 299, "mobile": 601},
            {"price": 899}, {"id": "NET-09", "price": 400, "days": 7, "gb": 2,
                             "mobile": 400, "wallet": 0}, {"personal_only": True},
        ):
            with self.subTest(change=change):
                self.quote()
                approval = self.hp.turn(self.sid, YES)
                admission = self.api._admission(approval)
                with self.api.db.update("chat", self.sid) as state:
                    state["pending"].update(change)
                self.api.process(approval, admission=admission)
                self.no_charge()
        self.quote()
        with self.api.db.update("chat", self.sid) as state:
            state["wallet_limit"] = 400  # still affordable, different authority
        self.ask(YES)
        self.no_charge()

    def test_payment_request_id_cannot_be_rebound_after_cache_eviction(self):
        self.sid = self.hp.start("test", "standard")
        self.ask("2 GB al.")
        paid = self.hp.turn(self.sid, YES)
        self.assertIn("HP-07", self.api.process(paid)["source_ids"])
        with self.api.db.update("chat", self.sid) as state:
            state["cache"].clear()
            state["accepted_tokens"].clear()
        self.ask("2 GB al.")
        replacement = dict(self.hp.turn(self.sid, YES), request_id=paid["request_id"])
        self.calls.reset_mock()
        self.assertEqual(self.api.process(replacement)["source_ids"], ["HP-03"])
        self.calls.assert_not_called()
        self.assertEqual(self.hp.inspect(self.sid)["purchases"], 1)

    def test_definite_rejections_and_ambiguous_results_never_resubmit(self):
        for code, reason in (
            (401, "invalid_turn"), (403, "forbidden"), (409, "activation_rejected"),
            (422, "wrong_split"), (409, "conflict"), (503, "outcome_unknown"),
            (0, "timeout"), (0, "disconnect"),
        ):
            with self.subTest(reason=reason):
                self.sid = self.hp.start("test", "split")
                attempts = []

                def send(path, body=None, token=""):
                    if path == "/account":
                        return self.hp.account(token)
                    attempts.append(path)
                    if reason == "timeout":
                        raise TimeoutError
                    if reason == "disconnect":
                        raise ConnectionResetError
                    return code, {"error": reason}

                self.calls.side_effect = send
                self.quote()
                yes = self.hp.turn(self.sid, YES)
                answer = self.api.process(yes)
                self.assertEqual(self.api.process(yes), answer)
                self.assertNotIn("aktivləşdirildi", answer["reply"])
                self.ask(YES)
                if reason in ("conflict", "outcome_unknown", "timeout", "disconnect"):
                    self.ask(BUY)
                    self.assertIn("təkrar etməyin", self.ask(YES)["reply"])
                self.assertEqual(attempts, ["/activate"])
                self.no_charge()


class LostReply(unittest.TestCase):
    def test_real_socket_closes_after_simulator_commit(self):
        # Close the actual HTTP connection before writing a status line.
        paths = []

        class Disconnect(Handler):
            def handle_request(self):
                paths.append(self.path)
                if self.path == "/activate":
                    self.dispatch()
                    self.close_connection = True
                else:
                    super().handle_request()

            do_POST = handle_request
            do_GET = handle_request

        with tempfile.TemporaryDirectory() as tmp:
            hp = Store(Path(tmp) / "event.db")
            sid = hp.start("test", "split")
            quote = hp.turn(sid, BUY)
            _, pending = payments.quote(quote, hp.inspect(sid)["state"], payments.PACKS[1])
            with Server(hp, 0) as server:
                server.RequestHandlerClass = Disconnect
                worker = threading.Thread(target=server.serve_forever, args=(0.02,))
                worker.start()
                try:
                    url = transport._endpoint(f"http://127.0.0.1:{server.server_port}")
                    with patch.object(transport, "URL", url):
                        answer = payments.confirm(hp.turn(sid, YES), pending)
                finally:
                    server.shutdown()
                    worker.join()
            self.assertEqual(answer["kind"], "success")
            self.assertEqual(paths, ["/account", "/activate", "/account"])
            self.assertEqual(hp.inspect(sid)["purchases"], 1)
            self.assertEqual(answer["account"]["wallet_q"], 200)
