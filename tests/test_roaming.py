"""Operator summaries should reflect only facts from this user's roaming case."""

import unittest

from digicell.knowledge import normalize
from digicell.roaming import roaming_issue


class RoamingHandoff(unittest.TestCase):
    def setUp(self):
        self.state = {}

    def report(self, message, *, active=True, pricing=False):
        return roaming_issue(self.state, normalize(message), {"roaming_active": active}, pricing=pricing)

    def test_status_is_verified_and_suggested_steps_are_not_claimed(self):
        summary = self.report(
            "Türkiyədəyəm. Rominq aktivdir, şəbəkə yoxdur. Əl ilə necə seçim? "
            "Başqa telefonda da yoxlayım? 0501234567 gizli",
            active=False,
        )
        self.assertIn("Türkiyədə", summary)
        self.assertIn("aktiv deyil", summary)
        self.assertNotIn("əl ilə", summary)
        self.assertNotIn("telefonda", summary)
        self.assertNotIn("0501234567", str(self.state))
        self.assertNotIn("gizli", str(self.state))

    def test_confirmed_attempts_carry_over_and_reset_on_new_destination(self):
        self.report("Gürcüstandayam, telefon heç bir şəbəkə tapmır.")
        self.report("Tərəfdaşı özüm seçdim, yenə xidmət yoxdur.")
        summary = self.report("Başqa telefonda da eynidi.")
        for part in ("Gürcüstanda", "aktivdir", "əl ilə", "Başqa telefonda"):
            self.assertIn(part, summary)
        price = self.report("Bəs Türkiyədə zəngin qiyməti?", pricing=True)
        self.assertIn("Türkiyədə", price)
        self.assertNotIn("Gürcüstanda", price)
        self.assertNotIn("əl ilə", self.report("Burada da şəbəkə yoxdur."))

    def test_manual_failure_survives_followup_without_claiming_another_phone(self):
        self.report("Türkiyədəyəm, şəbəkəyə qoşula bilmirəm.")
        self.report("Əl ilə seçim də kömək etmədi.")
        summary = self.state["issue"]
        self.assertIn("Türkiyədə", summary)
        self.assertIn("əl ilə", summary)
        self.assertNotIn("telefonda", summary)
