"""Check that model preferences preserve explicit user constraints."""

import os
import unittest
from unittest.mock import patch

from digicell import dialogue, dialogue_ai
from digicell.knowledge import Knowledge
from tests.test_payments import account, turn


class PlannerScopeTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, DIGICELL_PROVIDER="openai", DIGICELL_VECTOR_MODE="off"):
            kb = Knowledge()
        self.state = {}
        self.customer = account()
        self.seq = 0
        self.use(patch.object(dialogue, "KB", kb))
        self.model = self.use(patch("digicell.openai_api._send"))
        self.debit = self.use(patch("digicell.dialogue.confirm"))

    def use(self, stub):
        self.addCleanup(stub.stop)
        return stub.start()

    def ask(self, message, answer=9):
        self.seq += 1
        request = dict(turn(str(self.seq)), message=message)
        intent, refs = {
            5: ("offer", ["NET-01"]),
            9: ("faq", []),
            12: ("offer", []),
        }[answer]
        self.model.return_value = ({"intent": intent, "refs": refs}, "selected", None)
        return dialogue_ai.respond(request, self.customer, self.state, {})

    def test_maximum_requires_an_actual_comparison(self):
        answer = self.ask("Təhsil paketində çoxalan dərslər üçün aylıq qiymət və sürət nədir?", 12)
        self.assertIn("NET-21", answer["source_ids"])
        self.assertNotIn("NET-02", answer["source_ids"])
        answer = self.ask("Bir gün üçün həcmi nə qədərdir?", 12)
        self.assertIn("NET-20", answer["source_ids"])
        self.debit.assert_not_called()

    def test_no_code_disclosure_or_stale_offer(self):
        self.ask("3 GB əlavə internet al", 5)
        self.assertIn("pending", self.state)
        self.model.reset_mock()
        result = self.ask("SimSim balansını kartla artırmaq üçün kodu sənə deyim?")
        self.assertIn("göndərməyin", result["reply"])
        self.assertIn("PAY-04", result["source_ids"])
        self.model.assert_not_called()
        self.assertNotIn("pending", self.state)
        self.ask("Bəli")
        self.debit.assert_not_called()

    def test_past_consent_does_not_cover_future_debits(self):
        self.state["references"] = ["NET-01", "HP-07"]
        answer = self.ask("Gələn ay məndən icazə almadan pul tutulacaq?", 5)
        self.assertIn("HP-05", answer["source_ids"])
        self.debit.assert_not_called()

    def test_named_subscription_never_overrides_bulk_scope(self):
        result = {"reply": "Hamısı", "source_ids": ["VAS-02"]}
        self.assertEqual(
            dialogue_ai.answer_sources(
                dialogue, ["VAS-03"], ["VAS-03"], {}, result,
                "butun abunelikleri nece silim", False,
            ),
            result,
        )
