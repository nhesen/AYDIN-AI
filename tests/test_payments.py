"""Wallet Guard contract checks using synthetic accounts and a mocked transport."""

import json
import unittest
from copy import deepcopy
from unittest.mock import call, patch

from ayla import payments as pay


def turn(rid):
    return {"session_id": "example", "request_id": rid, "account_token": "sample-bearer-" + rid}


def account(**overrides):
    base = dict(
        account_id="alice",
        version=1,
        tariff="DM-05",
        line_status="active",
        mobile_q=600,
        wallet_q=500,
        roaming_active=True,
        packs=[],
        last_receipt=None,
    )
    return {**base, **overrides}


def pack(used, key="NET-02", auto=True):
    return dict(pack_id=key, used_pct=used, auto_renew=auto)


def activation():
    receipt = dict(
        receipt_id="purchase",
        request_id="accept",
        quote_request_id="offer",
        pack_id="NET-01",
        paid_mobile_q=600,
        paid_wallet_q=300,
        days=28,
        price_q=900,
        version=2,
    )
    after = account(
        mobile_q=0, wallet_q=200, version=2, packs=[pack(0, "NET-01")], last_receipt=receipt.copy()
    )
    return dict(status="activated", account=after, receipt=receipt)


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
        body = dict(pack_id="NET-01", quote_request_id="offer", version=1, mobile_q=600, wallet_q=300)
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

    def test_recheck_all_conditions_at_confirmation(self):
        for changed in (
            dict(account_id="bob"),
            dict(version=2),
            dict(mobile_q=700),
            dict(wallet_q=350),
            dict(packs=[pack(94)]),
            dict(line_status="outgoing_blocked"),
            dict(tariff="DM-04"),
        ):
            self.request.reset_mock()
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

    def test_never_claim_success_for_inconsistent_or_missing_evidence(self):
        for key, bad in [
            ("last_receipt", None),
            ("account_id", "bob"),
            ("packs", []),
            ("mobile_q", 1),
            ("wallet_q", 0),
            ("version", 3),
            ("tariff", "DM-04"),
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

    def test_malformed_pack_fields_cannot_leak(self):
        hidden = dict(account_token="never-forward")
        view = pay.public_account(account(**hidden, packs=[dict(pack(80), **hidden)]))
        self.assertNotIn("never-forward", json.dumps(view))


if __name__ == "__main__":
    unittest.main()
