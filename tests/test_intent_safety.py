"""Exercise quote-bound attestations and refusal-safe read-only follow-ups."""

import unittest
from unittest.mock import patch

from digicell.dialogue import KB, respond


class OfferIntentSafety(unittest.TestCase):
    def setUp(self):
        self.account = dict(
            account_id="demo",
            tariff="DM-01",
            line_status="active",
            roaming_active=False,
            mobile_q=0,
            wallet_q=1200,
            version=3,
            packs=[],
        )
        self.state = {}
        self.n = 0
        guard = patch.object(KB.ai, "enabled", False)
        guard.start()
        self.addCleanup(guard.stop)

    def ask(self, text):
        self.n += 1
        return respond(
            dict(session_id="local", request_id=str(self.n), message=text), self.account, self.state
        )

    @patch("digicell.dialogue.confirm", return_value=dict(source_ids=[], kind="success"))
    def test_exact_amount_and_source_are_bound_to_offer(self, activate):
        for text in (
            "9,00 manatı pulqabımdan tutub qoş.",
            "Hə, 9 manatın hamısını pulqabımdan tutmağa razıyam, aktiv edin!",
        ):
            self.ask("3 GB internet al")
            self.ask(text)
            activate.assert_called_once()
            activate.reset_mock()

    @patch("digicell.dialogue.confirm")
    def test_changes_or_uncertainty_cannot_take_money(self, activate):
        for text in (
            "Hə, 9 manatın hamısını balansımdan tutmağa razıyam, aktiv edin!",
            "Hə, 9.1 manatı pulqabımdan tutub aktiv et.",
            ".9 manatı pulqabımdan tutub aktiv et.",
            "9 manatı pulqabımdan tutub qoş?",
            "9 manatı pulqabımdan tutub qoş, sonra 2 GB al.",
            "“9 manatı pulqabımdan tutub qoş.”",
            "Hə, son həftəlik paketi təsdiqləyirəm.",
            "İkinci paketi aktiv et.",
            "Təkcə mobil balansla olan ödənişi təsdiqləyirəm.",
        ):
            with self.subTest(text=text):
                self.state.clear()
                self.ask("3 GB internet al")
                self.assertIn("pending", self.state)
                self.ask(text)
                activate.assert_not_called()

    @patch("digicell.dialogue.confirm")
    def test_restate_one_funding_component_does_not_authorize_a_split(self, activate):
        self.account["mobile_q"] = 600
        self.ask("3 GB internet al")
        self.ask("3 manatı pulqabımdan tutub qoş")
        self.ask("Bəli")
        self.assertNotIn("pending", self.state)
        activate.assert_not_called()

    def test_same_volume_at_low_usage_and_ambiguous_repeat(self):
        self.account["packs"] = [dict(pack_id="NET-01", used_pct=30, auto_renew=True)]
        self.assertIn("30%", self.ask("Eyni həcmdə almaq üçün 95 faiz lazımdır?")["reply"])
        self.assertEqual(self.ask("Eyni həcmdə əlavə birini al")["offer"]["id"], "NET-01")
        self.account["packs"].append(dict(pack_id="NET-02", used_pct=40, auto_renew=True))
        self.state.clear()
        self.ask("Eyni həcmdə əlavə birini al")
        self.assertNotIn("pending", self.state)

    def test_hypothetical_for_active_package_never_creates_offer(self):
        self.account["packs"] = [dict(pack_id="NET-01", used_pct=30, auto_renew=True)]
        reply = self.ask("Eyni həcmdə alsam nə qədər qalar? Alma.")
        self.assertIn("3,00 AZN", reply["reply"])
        self.assertNotIn("pending", self.state)
