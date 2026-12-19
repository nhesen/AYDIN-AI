"""Wallet Guard contract checks using synthetic accounts and a mocked transport."""

import json
import unittest
from copy import deepcopy
from unittest.mock import call, patch

from digicell import payments as pay


def turn(rid):
    return {"session_id": "example", "request_id": rid, "account_token": "sample-bearer-" + rid}


def account(**overrides):
    base = {
        "account_id": "alice",
        "version": 1,
        "tariff": "DM-05",
        "line_status": "active",
        "mobile_q": 600,
        "wallet_q": 500,
        "roaming_active": True,
        "packs": [],
        "last_receipt": None,
    }
    return {**base, **overrides}


def pack(used, key="NET-02", auto=True):
    return {"pack_id": key, "used_pct": used, "auto_renew": auto}


def activation():
    receipt = {
        "receipt_id": "purchase",
        "request_id": "accept",
        "quote_request_id": "offer",
        "pack_id": "NET-01",
        "paid_mobile_q": 600,
        "paid_wallet_q": 300,
        "days": 28,
        "price_q": 900,
        "version": 2,
    }
    after = account(
        mobile_q=0, wallet_q=200, version=2, packs=[pack(0, "NET-01")], last_receipt=receipt.copy()
    )
    return {"status": "activated", "account": after, "receipt": receipt}


class WalletGuardTests(unittest.TestCase):
    def setUp(self):
        fake = patch.object(pay.transport, "call")
        self.request = fake.start()
        self.addCleanup(fake.stop)
        self.p2, self.p3, self.p6 = pay.PACKS
        self.offer = turn("offer")
        self.accept = turn("accept")
        self.result, self.pending = pay.quote(self.offer, account(), self.p3)

    def test_quote_not_purchase(self):
        self.request.assert_not_called()
        self.assertEqual(self.result["kind"], "quote")
        self.assertIn("NET-01", self.result["source_ids"])
        self.assertIn("Avtomatik yenilənir", self.result["reply"])
        self.assertIn("6,00 AZN", self.result["reply"])
        self.assertIn("3,00 AZN", self.result["reply"])
        self.assertEqual(self.result["offer"], dict(self.p3, mobile=600, wallet=300))
        self.assertNotIn("account_id", self.result["account"])
        self.assertNotIn("sample-bearer", json.dumps([self.result, self.pending]))
        self.result["account"]["mobile_q"] = 0
        self.assertEqual(self.pending["snapshot"]["mobile_q"], 600)

    def test_mobile_first_and_exact(self):
        for mobile, wallet, charged in [(400, 400, 0), (800, 400, 0), (0, 400, 400), (399, 1, 1)]:
            with self.subTest(mobile=mobile):
                a = account(mobile_q=mobile, wallet_q=wallet)
                _, q = pay.quote(self.offer, a, self.p2, budget=400)
                self.assertEqual((q["mobile"], q["wallet"]), (400 - charged, charged))
        self.request.assert_not_called()

    def test_shortfall_and_budget(self):
        for a, p, kwargs, reason in [
            (account(), self.p6, {}, "1,00 AZN çatmır"),
            (account(mobile_q=175, wallet_q=224), self.p2, {}, "0,01 AZN çatmır"),
            (account(), self.p3, {"budget": 899}, "büdcənizi"),
            (account(), self.p3, {"allow_wallet": False}, "3,00 AZN çatmır"),
            (account(line_status="outgoing_blocked"), self.p2, {}, "birtərəfli bağlıdır"),
        ]:
            with self.subTest(reason=reason):
                result, pending = pay.quote(self.offer, a, p, **kwargs)
                self.assertIsNone(pending)
                self.assertIn(reason, result["reply"])
        self.request.assert_not_called()

    def test_last_pack_threshold(self):
        problem = pay.restriction(account(packs=[pack(95), pack(94)]), self.p3)
        self.assertIn("NET-24", problem["source_ids"])
        for pct in (94, 95):
            self.assertIn(f"{pct}%", problem["reply"])
        self.assertIsNone(pay.restriction(account(packs=[pack(94), pack(95)]), self.p3))
        self.assertIsNone(pay.restriction(account(packs=[pack(0, "NET-09")]), self.p3))
        self.assertIsNone(pay.restriction(account(packs=[pack(0, "NET-01")]), self.p3))

    def test_unknown_data_fails_closed(self):
        for a in (
            None,
            {},
            account(packs=[pack(101)]),
            account(mobile_q=True),
            account(wallet_q=-1),
            account(packs=[pack(50, "other")]),
        ):
            self.assertIsNone(pay.quote(self.offer, a, self.p3)[1])
        self.assertIsNone(pay.quote(self.offer, account(), dict(self.p3, price=1))[1])
        self.assertIsNone(pay.quote(self.offer, account(), dict(self.p3, days=14))[1])
        self.request.assert_not_called()

    def test_confirm_exact_contract_and_secret_isolation(self):
        self.request.side_effect = [(200, account()), (200, activation())]
        result = pay.confirm(self.accept, self.pending)
        self.assertEqual(result["kind"], "success")
        self.assertEqual(result["account"]["mobile_q"], 0)
        self.assertEqual(result["account"]["wallet_q"], 200)
        self.assertEqual(result["account"]["tariff"], "DM-05")
        self.assertNotIn("sample-bearer", json.dumps(result))
        self.assertNotIn("last_receipt", result["account"])
        token = self.accept["account_token"]
        body = {
            "pack_id": "NET-01",
            "quote_request_id": "offer",
            "version": 1,
            "mobile_q": 600,
            "wallet_q": 300,
        }
        self.assertEqual(
            self.request.call_args_list,
            [call("/account", token=token), call("/activate", body=body, token=token)],
        )

    def test_no_old_quote_or_different_session(self):
        for data, changes in (
            (self.offer, {}),
            (self.accept, {"session_id": "other"}),
            (self.accept, {"version": 2}),
            (self.accept, {"price": 4}),
            (self.accept, {"wallet": 0, "mobile": 900}),
        ):
            pending = {**self.pending, **changes}
            self.assertNotEqual(pay.confirm(data, pending)["kind"], "success")
        self.request.assert_not_called()

    def test_fresh_account_from_current_turn_avoids_second_read(self):
        self.request.return_value = (200, activation())
        result = pay.confirm(self.accept, self.pending, current_account=account())
        self.assertEqual(result["kind"], "success")
        self.assertEqual([c.args[0] for c in self.request.call_args_list], ["/activate"])
        self.assertEqual(self.request.call_args.kwargs["token"], self.accept["account_token"])

    def test_fresh_account_cannot_override_refusal_or_missing_token(self):
        for changes in ({"allow_wallet": False}, {"budget": 899}, {"budget": -10}):
            pending = dict(self.pending, **changes)
            result = pay.confirm(self.accept, pending, current_account=account())
            self.assertNotEqual(result["kind"], "success")
        for token in (None, "", " "):
            accept = dict(self.accept, account_token=token)
            result = pay.confirm(accept, self.pending, current_account=account())
            self.assertEqual(result["kind"], "support")
        self.request.assert_not_called()

    def test_failed_or_malformed_fresh_snapshot_is_final(self):
        for bad in (
            None,
            {},
            account(wallet_q=-1),
            account(mobile_q=-1),
            account(version=True),
            account(last_receipt="indeterminate"),
            account(packs=[pack(-1)]),
        ):
            result = pay.confirm(self.accept, self.pending, current_account=bad)
            self.assertEqual(result["kind"], "support")
        self.request.assert_not_called()

    def test_ambiguous_existing_receipt_prevents_another_attempt(self):
        for prior in ({"request_id": "accept"}, {"quote_request_id": "offer"}, activation()["receipt"]):
            a = account(last_receipt=prior)
            result = pay.confirm(self.accept, self.pending, current_account=a)
            self.assertEqual(result["kind"], "support")
            self.assertNotIn("account", result)
        self.request.assert_not_called()

    def test_recheck_all_conditions_at_confirmation(self):
        for changed in (
            {"account_id": "bob"},
            {"version": 2},
            {"mobile_q": 700},
            {"wallet_q": 350},
            {"packs": [pack(94)]},
            {"line_status": "outgoing_blocked"},
            {"tariff": "DM-04"},
            {"roaming_active": False},
        ):
            self.request.reset_mock()
            result = pay.confirm(self.accept, self.pending, current_account=account(**changed))
            self.assertNotEqual(result["kind"], "success")
            self.request.assert_not_called()
            self.request.return_value = (200, account(**changed))
            self.assertNotEqual(pay.confirm(self.accept, self.pending)["kind"], "success")
            self.request.assert_called_once_with("/account", token=self.accept["account_token"])

    def test_rejected_no_retry(self):
        self.request.side_effect = [(200, account()), (409, {"error": "activation_rejected"})]
        result = pay.confirm(self.accept, self.pending)
        self.assertIn("rədd edildi", result["reply"])
        self.assertEqual(self.request.call_count, 2)

    def test_outcome_unknown_requires_readback_never_retries_post(self):
        for fault in ((503, {"error": "outcome_unknown"}), TimeoutError(), (200, {})):
            self.request.reset_mock()
            self.request.side_effect = [(200, account()), fault, (200, activation()["account"])]
            result = pay.confirm(self.accept, self.pending)
            self.assertEqual(result["kind"], "success")
            self.assertEqual(
                [c.args[0] for c in self.request.call_args_list], ["/account", "/activate", "/account"]
            )

    def test_replay_already_active(self):
        self.request.return_value = (200, activation()["account"])
        self.assertEqual(pay.confirm(turn("repeat"), self.pending)["kind"], "success")
        self.assertEqual(self.request.call_count, 1)

    def test_service_replay_may_have_an_older_confirmation_id(self):
        self.request.return_value = (200, dict(activation(), status="replayed"))
        result = pay.confirm(turn("repeat"), self.pending, current_account=account())
        self.assertEqual(result["kind"], "success")
        self.assertEqual(self.request.call_count, 1)

    def test_failure_during_commit_rechecks_latest_account_without_post_retry(self):
        for status, error, after, source in [
            (409, "stale_quote", account(version=2), "HP-06"),
            (422, "insufficient_funds", account(wallet_q=0), "HP-05"),
            (422, "usage_below_95", account(packs=[pack(94)]), "NET-24"),
        ]:
            self.request.reset_mock()
            self.request.side_effect = [(status, {"error": error}), (200, after)]
            result = pay.confirm(self.accept, self.pending, current_account=account())
            self.assertEqual(result["kind"], "info")
            self.assertIn(source, result["source_ids"])
            self.assertEqual(result["account"], pay.public_account(after))
            self.assertEqual([c.args[0] for c in self.request.call_args_list], ["/activate", "/account"])

    def test_wrong_confirmation_or_missing_evidence_after_connection_loss(self):
        for response in [(0, {}), (503, {"error": "outcome_unknown"}), (409, {"error": "conflict"})]:
            after = activation()["account"]
            after["last_receipt"]["request_id"] = "unrelated"
            self.request.reset_mock()
            self.request.side_effect = [response, (200, after)]
            result = pay.confirm(self.accept, self.pending, current_account=account())
            self.assertEqual(result["kind"], "support")
            self.assertNotIn("account", result)
            self.assertEqual([c.args[0] for c in self.request.call_args_list], ["/activate", "/account"])

    def test_never_claim_success_for_inconsistent_or_missing_evidence(self):
        for key, bad in [
            ("last_receipt", None),
            ("account_id", "bob"),
            ("packs", []),
            ("mobile_q", 1),
            ("wallet_q", 0),
            ("version", 3),
            ("tariff", "DM-04"),
            ("roaming_active", False),
            ("line_status", "outgoing_blocked"),
            ("last_receipt", dict(activation()["receipt"], version=2.0)),
            ("last_receipt", dict(activation()["receipt"], request_id="wrong")),
            ("last_receipt", dict(activation()["receipt"], quote_request_id="other")),
            ("last_receipt", dict(activation()["receipt"], paid_mobile_q=0)),
        ]:
            with self.subTest(key=key):
                data = deepcopy(activation())
                data["account"][key] = bad
                self.request.side_effect = [(200, account()), (200, data), (200, data["account"])]
                result = pay.confirm(self.accept, self.pending)
                self.assertEqual(result["kind"], "support")
                self.assertIn("HP-08", result["source_ids"])
                self.assertTrue(result["summary"])
                self.assertNotIn("account", result)

    def test_invalid_turn_is_not_retried(self):
        self.request.return_value = (401, {"error": "invalid_turn"})
        self.assertEqual(pay.confirm(self.accept, self.pending)["kind"], "support")
        self.assertEqual(self.request.call_count, 1)

    def test_only_fast_transient_reads_are_retried(self):
        for fault in (TimeoutError(), (0, {}), (502, {}), (503, {}), (504, {})):
            self.request.reset_mock()
            self.request.side_effect = [fault, (200, account())]
            with patch.object(pay, "monotonic", side_effect=[0, 0.01]):
                self.assertEqual(pay.get_account(self.accept), account())
            self.assertEqual(self.request.call_count, 2)
        self.request.reset_mock()
        self.request.side_effect = [TimeoutError()]
        with patch.object(pay, "monotonic", side_effect=[0, 2.4]):
            self.assertIsNone(pay.get_account(self.accept))
        self.request.assert_called_once_with("/account", token=self.accept["account_token"])

    def test_malformed_pack_fields_cannot_leak(self):
        hidden = {"account_token": "never-forward"}
        view = pay.public_account(account(**hidden, packs=[dict(pack(80), **hidden)]))
        self.assertNotIn("never-forward", json.dumps(view))


if __name__ == "__main__":
    unittest.main()
