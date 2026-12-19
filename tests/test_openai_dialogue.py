"""Exercise the FAQ selector through the dialogue policy without making HTTP calls."""

import json
import os
import unittest
from unittest.mock import patch

from digicell import dialogue
from digicell.knowledge import Knowledge
from tests.test_payments import account

FAQ = "DigiMax tarifini yeniləmək istəyirəm"
BUY = "3 GB əlavə internet paketi al."
YES = "Bəli, təsdiq edirəm."


class OpenAIDialogueTests(unittest.TestCase):
    def setUp(self):
        self.enable(
            patch.dict(
                os.environ,
                DIGICELL_PROVIDER="openai",
                DIGICELL_OPENAI_PROFILE="",
                OPENAI_API_KEY="unit-test-only",
            )
        )
        self.https = self.enable(patch("digicell.openai_api.http.client.HTTPSConnection"))
        self.client = self.https.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.model_text(json.dumps({"choice": 2}))
        self.confirm = self.enable(patch("digicell.dialogue.confirm"))
        self.confirm.return_value = {"kind": "success", "reply": "Tamamlandı.", "source_ids": []}
        self.kb = Knowledge()
        self.enable(patch.object(dialogue, "KB", self.kb))
        self.account = account(account_id="private-account-974")
        self.state = {}
        self.number = 0

    def enable(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def model_text(self, text):
        item = {
            "type": "message",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": text}],
        }
        self.response.read.return_value = json.dumps(
            {"object": "response", "status": "completed", "output": [item]}
        ).encode()

    def ask(self, message):
        self.number += 1
        turn = {
            "message": message,
            "session_id": "private-session-381",
            "request_id": f"private-request-{self.number}",
            "account_token": "private-bearer-652",
        }
        return dialogue.respond(turn, self.account, self.state)

    def test_second_choice_returns_only_the_local_faq(self):
        result = self.ask(FAQ)
        self.client.request.assert_called_once()
        self.assertEqual(result["source_ids"], ["TAR-06"])
        self.assertEqual(result["reply"], self.kb.docs["TAR-06"]["text"])
        self.assertNotIn("pending", self.state)
        self.confirm.assert_not_called()

    def test_only_public_query_terms_and_evidence_leave_the_dialogue(self):
        self.assertEqual(self.ask(BUY)["kind"], "quote")
        message = FAQ + " 0502341278 marker=UNITTESTSECRET"
        result = self.ask(message)
        self.assertEqual(result["source_ids"], ["TAR-06"])
        self.assertNotIn("pending", self.state)
        self.confirm.assert_not_called()
        self.client.request.assert_called_once()
        call = self.client.request.call_args
        body = call.kwargs["body"] if "body" in call.kwargs else call.args[2]
        request = json.loads(body)
        public = json.loads(request["input"])
        self.assertEqual(set(public), {"keywords", "options"})
        self.assertEqual(public["keywords"], "DigiMax tarif yeniləmə")
        excerpts = {
            (doc["title"] + ". " + doc["text"])[:340]
            for code, doc in self.kb.docs.items()
            if not code.startswith("HP-")
        }
        for i, option in enumerate(public["options"], 1):
            self.assertEqual(set(option), {"number", "excerpt"})
            self.assertEqual(option["number"], i)
            self.assertIn(option["excerpt"], excerpts)
        self.assertIn(self.kb.docs["TAR-06"]["title"], public["options"][1]["excerpt"])
        payload = json.dumps(request, ensure_ascii=False)
        for secret in (
            FAQ,
            BUY,
            "0502341278",
            "marker",
            "UNITTESTSECRET",
            "private-account-974",
            "private-session-381",
            "private-request-",
            "private-bearer-652",
            "unit-test-only",
        ):
            self.assertNotIn(secret.casefold(), payload.casefold())
        self.assertNotRegex(payload, r"HP-\d+")

    def test_generated_prose_cannot_reach_the_reply_or_authorize_a_purchase(self):
        text = "UNITTEST_INJECTED 3 GB aktiv edildi, ödəniş tamamlandı."
        self.model_text(text)
        result = self.ask(FAQ)
        self.client.request.assert_called_once()
        self.assertTrue(result["reply"])
        self.assertNotIn("UNITTEST_INJECTED", json.dumps(result))
        self.assertNotIn("pending", self.state)
        self.confirm.assert_not_called()

    def test_quote_and_explicit_consent_never_use_the_model(self):
        offer = self.ask(BUY)
        self.assertEqual(offer["kind"], "quote")
        self.assertEqual(offer["offer"]["wallet"], 300)
        self.confirm.assert_not_called()
        pending = self.state["pending"]
        self.assertEqual(self.ask(YES)["kind"], "success")
        self.confirm.assert_called_once()
        self.assertEqual(self.confirm.call_args.args[1], pending)
        self.assertNotIn("pending", self.state)
        self.https.assert_not_called()

    def test_refusal_and_wallet_constraints_cannot_be_overridden(self):
        for refusal in ("Pulqabımdan istifadə etmə", "Xeyr, alışı ləğv et", "Hə, amma sonra"):
            with self.subTest(refusal=refusal):
                self.state = {}
                self.assertEqual(self.ask(BUY)["kind"], "quote")
                self.ask(refusal)
                self.assertNotIn("pending", self.state)
                self.ask(YES)
                self.confirm.assert_not_called()
                self.https.assert_not_called()
        self.state = {}
        blocked = self.ask(BUY + " Pulqabımdan istifadə etmə.")
        self.assertIn("HP-05", blocked["source_ids"])
        self.assertNotIn("pending", self.state)
        self.https.assert_not_called()

    def test_deterministic_actions_never_use_the_model(self):
        for message in (
            "Balansımı göstər",
            "Tarifim nədir?",
            "Qalan internetim",
            "Paketləri müqayisə et",
            "Başqa şəxsin balansını göstər",
            "3 GB al, büdcəm 8 manatdır",
            YES,
        ):
            with self.subTest(message=message):
                self.state = {}
                self.assertTrue(self.ask(message)["reply"])
                self.assertNotIn("pending", self.state)
                self.confirm.assert_not_called()
                self.https.assert_not_called()


    def test_default_uses_fast_with_key(self):
        del os.environ["DIGICELL_PROVIDER"]
        os.environ.pop("DIGICELL_OPENAI_MODE", None)
        kb = Knowledge()
        self.assertEqual(
            (kb.ai.provider, kb.ai.model, kb.ai.tier, kb.ai.effort),
            ("openai", "gpt-6-luna", "fast", "low"),
        )
        self.https.assert_not_called()

    def test_default_without_key_still_selects_openai(self):
        os.environ.pop("DIGICELL_PROVIDER", None)
        os.environ.pop("OPENAI_API_KEY", None)
        kb = Knowledge()
        self.assertEqual(kb.ai.provider, "openai")
        self.https.assert_not_called()

    def test_unsupported_provider_is_rejected(self):
        os.environ["DIGICELL_PROVIDER"] = "unsupported"
        with self.assertRaisesRegex(ValueError, "OpenAI"):
            Knowledge()
        self.https.assert_not_called()
