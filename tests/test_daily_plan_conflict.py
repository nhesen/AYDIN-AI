"""Daily auto-renewal and immediate cancellation have distinct effects."""

import unittest
from unittest.mock import patch

from digicell import dialogue, dialogue_ai
from tests.test_payments import account


class DailyPlanTests(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.account = account()

    def ask(self, question, ref):
        previous = self.state.get("references", [])
        with patch.object(dialogue.KB.ai, "enabled", False):
            local = dialogue.respond({"message": question}, self.account, self.state)
        return dialogue_ai.apply_plan(
            {"intent": "faq", "refs": [ref]}, question, self.account, self.state, previous, local
        )

    def test_keep_daily_data_after_asking_about_deletion(self):
        self.ask("350 MB ilə 1,5 GB var. STOP100 göndərsəm nə silinir?", "NET-15")
        reply = self.ask(
            "O biri qalsın, trafikini bu gün işlədim, sabah bir də pul çıxmasın. "
            "SMS-lə nə yollayım və qalığı nə vaxt bitir?",
            "NET-15",
        )
        self.assertIn("MINUS", reply["reply"])
        self.assertIn("24 saat", reply["reply"])
        self.assertNotIn("STOP", reply["reply"])
        self.assertTrue({"NET-14", "NET-13"}.issubset(reply["source_ids"]))

    def test_immediate_stop_cannot_be_changed_to_renewal(self):
        answer = self.ask("350 MB üçün STOP350 yazsam nə silinir?", "NET-14")
        self.assertIn("STOP350", answer["reply"])
        self.assertNotIn("MINUS", answer["reply"])

    def test_unresolved_followup_can_use_the_plan(self):
        fallback = dialogue.say("Dəqiqləşdirin.", "HP-03", suggestions=dialogue.CHOICES)
        answer = dialogue_ai.apply_plan(
            {"intent": "faq", "refs": ["NET-14"]},
            "Trafiki saxlayım, hansı SMS gedir?",
            self.account,
            self.state,
            ["NET-13"],
            fallback,
        )
        self.assertIn("MINUS", answer["reply"])
