"""Roaming conversations keep their topic when the next message omits the country."""

import unittest
from unittest.mock import patch

from digicell import dialogue
from digicell.knowledge import normalize
from digicell.roaming import roaming_help
from tests.test_payments import account


class RoamingVariants(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.user = account(roaming_active=True)
        self.turn = 0
        local = patch.object(dialogue.KB.ai, "enabled", False)
        local.start()
        self.addCleanup(local.stop)

    def ask(self, text):
        self.turn += 1
        turn = dict(message=text, request_id=str(self.turn), session_id="roaming-variants")
        return dialogue.respond(turn, self.user, self.state)

    def test_autoconnect_and_failed_manual_selection(self):
        result = self.ask("Tbilisidəyəm, telefon özü şəbəkəyə girmir. Rominq aktivdi?")
        self.assertEqual(result["source_ids"], ["ROAM-02"])
        self.assertIn("aktivdir", result["reply"])
        self.assertIn("əl ilə", result["reply"])
        followup = self.ask("Əllə də seçdim, yenə tutmur. Başqa telefon var, yoxlayım?")
        self.assertIn("ROAM-03", followup["source_ids"])
        self.assertIn("Operator", followup["reply"])
        self.assertIn("başqa telefonda", followup["reply"])
        self.assertIn("Tbilisidə", followup["summary"])
        self.assertIn("əl ilə", followup["summary"])
        self.assertNotIn("Başqa telefonda", followup["summary"])

    def test_inactive_account_uses_verified_status(self):
        self.user["roaming_active"] = False
        first = self.ask("Rominq aktivdir deyəsən, xaricdəyəm, şəbəkə tutmur.")
        self.assertIn("aktiv deyil", first["reply"])
        self.assertIn("ROAM-01", first["source_ids"])
        self.assertIn("ROAM-02", first["source_ids"])

    def test_roaming_balance_price_is_not_a_destination_tariff(self):
        first = self.ask("Gürcüstanda rominq üçün 1 MB qiyməti nə qədərdir?")
        self.assertIn("ROAM-06", first["source_ids"])
        result = self.ask("Oradan 2112-yə boş SMS göndərsəm, qiymət necə olur?")
        self.assertEqual(result["source_ids"], ["BAL-04", "BAL-02"])
        self.assertIn("0,15 AZN", result["reply"])
        self.assertIn("Azərbaycan daxilindəki", result["reply"])

    def test_unrelated_topic_or_domestic_query(self):
        self.state["topic"] = "roam"
        for text in [
            "Bakıda 2112-yə SMS neçəyədir?",
            "Orada Wi-Fi şəbəkəsi yoxdur",
            "Orada sosial şəbəkəyə girmir",
            "Orada balansı kartla yükləsəm?",
        ]:
            with self.subTest(text=text):
                self.assertIsNone(roaming_help(self.state, normalize(text), self.user))
