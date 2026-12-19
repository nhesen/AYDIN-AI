"""A hidden monetary ceiling can invalidate a suggested comparison."""

import os
import unittest
from unittest.mock import patch

from digicell import dialogue, dialogue_ai, openai_api
from digicell.knowledge import Knowledge
from tests.test_payments import account, turn


class BudgetPlanConflictTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, DIGICELL_PROVIDER="openai", OPENAI_API_KEY="test-only"):
            kb = Knowledge()
        kb_patch = patch.object(dialogue, "KB", kb)
        kb_patch.start()
        self.addCleanup(kb_patch.stop)
        self.state = {}
        self.user = account(mobile_q=1500, wallet_q=0)
        self.confirm = self.start_patch("digicell.dialogue.confirm")
        self.confirm.return_value = dialogue.say("OK", "HP-07", kind="success")
        self.plan = self.start_patch("digicell.dialogue_ai.plan")

    def start_patch(self, target):
        p = patch(target)
        self.addCleanup(p.stop)
        return p.start()

    def ask(self, message, target="NET-02"):
        self.plan.return_value = {"intent": "offer", "refs": [target]}
        request = dict(turn(str(self.plan.call_count)), message=message)
        with openai_api.observe_selection() as trace:
            return dialogue_ai.respond(request, self.user, self.state, trace)

    def test_previous_recommendation_with_hard_cap_still_requires_consent(self):
        self.ask("28 günlük paketlərdən 11 manat 99 qəpiyə ən çox internet istəyirəm.")
        self.assertEqual(self.state["budget"], 1199)
        self.assertNotIn("pending", self.state)
        quote = self.ask("Onda məsləhət gördüyün paketi mənə qoş.")
        self.assertEqual(quote["kind"], "quote")
        self.assertEqual(quote["offer"]["id"], "NET-01")
        self.assertEqual(quote["offer"]["mobile"], 900)
        self.assertIn("təsdiq", quote["reply"])
        pending = self.state["pending"]
        self.confirm.assert_not_called()
        self.ask("Hə, həmin təklifi təsdiqləyirəm.")
        self.confirm.assert_called_once()
        self.assertIs(self.confirm.call_args.args[1], pending)
        self.assertEqual(self.plan.call_count, 2)

    def test_conflicting_affordable_option_still_requires_a_choice(self):
        self.ask("28 günlük paketlərdən 12 manata ən çox internet istəyirəm.")
        self.assertEqual(self.state["choice"], "NET-02")
        result = self.ask("Məsləhət gördüyün paketi qoş.", target="NET-01")
        self.assertIn("Hansı", result["reply"])
        self.assertNotIn("pending", self.state)
        self.ask("Bəli.")
        self.confirm.assert_not_called()

    def test_explicit_over_budget_order_cannot_be_replaced(self):
        self.ask("28 günlük paketlərdən 11 manat 99 qəpiyə ən çox internet istəyirəm.")
        self.ask("6 GB paketi qoş.")
        self.assertNotIn("pending", self.state)
        self.ask("Bəli.")
        self.confirm.assert_not_called()
