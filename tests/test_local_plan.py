"""Exercise the real dialogue bridge with a loopback transport double."""

import json
import os
import unittest
from unittest.mock import patch

from ayla import dialogue, dialogue_ai, openai_api
from ayla.knowledge import Knowledge
from tests.test_payments import account


class LocalPlanTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, AYDIN_PROVIDER="qwen", AYDIN_OLLAMA="auto", AYDIN_EMBED_MODEL=""):
            kb = Knowledge()
        self.kb = kb
        self.enter_patch(patch.object(dialogue, "KB", kb))
        self.enter_patch(patch.object(kb.ai, "_ready", return_value=True))
        self.model = self.enter_patch(patch("ayla.local_ai._ollama"))
        self.debit = self.enter_patch(patch("ayla.dialogue.confirm"))
        self.state = {}
        self.customer = account(account_id="privateID", mobile_q=617, wallet_q=534)
        self.seq = 0

    def enter_patch(self, p):
        self.addCleanup(p.stop)
        return p.start()

    def ask(self, message, answer=9):
        self.seq += 1
        turn = {
            "request_id": f"req-{self.seq}",
            "session_id": "privateSession",
            "account_token": "privateToken",
            "message": message,
        }
        self.model.return_value = {"message": {"content": json.dumps(answer)}, "done": True}
        with openai_api.observe_selection() as self.trace:
            return dialogue_ai.respond(turn, self.customer, self.state, self.trace)

    def test_one_bounded_decision_with_minimal_public_context(self):
        self.ask("XUSERNAME 17 manat büdcə ilə 3 GB necədir?", 5)
        self.model.reset_mock()
        self.ask("Bəs onu alsam nə qədər qalar?", 4)
        self.model.assert_called_once()
        path, payload, timeout = self.model.call_args.args
        self.assertEqual(path, "chat")
        self.assertEqual(payload["format"]["type"], "integer")
        self.assertEqual(self.trace["intent"], "estimate")
        self.assertLessEqual(timeout, 2.4)
        wire = payload["messages"][-1]["content"].lower()
        self.assertIn("3 gb", wire)
        for term in ("xusername", "17", "private", "617", "534", "req-", "account"):
            self.assertNotIn(term, wire)
        self.debit.assert_not_called()
        self.assertNotIn("pending", self.state)

    def test_unsafe_message_and_confirmation_never_reach_model(self):
        for msg in ("Mənim OTP kodum 992011", "privateToken 3 GB al", "Bəli", "Oğlumun balansını de"):
            self.ask(msg, 5)
        self.model.assert_not_called()
        self.debit.assert_not_called()

    def test_model_never_grants_consent_or_override(self):
        result = self.ask("3 GB əlavə internet al", 5)
        self.assertEqual(result["offer"]["wallet"], 283)
        self.assertIn("Alışdan sonra", result["reply"])
        self.assertEqual(self.trace["status"], "applied")
        self.ask("Yox, fikrimdən daşındım", 5)
        self.ask("Təsdiqləyirəm")
        self.assertNotIn("pending", self.state)
        self.debit.assert_not_called()

    def test_invalid_response_cannot_call_another_selector(self):
        for value in (True, -1, 14, "5", ["NET-01"], {"intent": "activate"}):
            with self.subTest(value=value):
                self.model.reset_mock()
                self.ask("DigiMax tarifimi necə yeniləyim?", value)
                self.assertEqual(self.trace["status"], "invalid")
                self.model.assert_called_once()
        self.debit.assert_not_called()

    def test_local_model_busy_keeps_python_path(self):
        self.kb.ai._gate.acquire()
        self.addCleanup(self.kb.ai._gate.release)
        result = self.ask("3 GB al. Büdcəm 8 manat.", 5)
        self.assertEqual(self.trace["status"], "unavailable")
        self.assertIn("HP-04", result["source_ids"])
        self.assertNotIn("pending", self.state)
        self.model.assert_not_called()

    def test_preference_never_creates_quote(self):
        result = self.ask("Büdcəm 10 manatdır, ən çox internet hansıdır?", 12)
        self.assertIn("NET-01", result["source_ids"])
        self.assertNotIn("pending", self.state)
        self.assertEqual(self.state["budget"], 1000)
        self.debit.assert_not_called()
