"""Production conversation planning with an isolated HTTPS transport and synthetic ledger."""

import json
import os
import threading
import unittest
from unittest.mock import patch

from digicell import dialogue, dialogue_ai, openai_api
from digicell.knowledge import Knowledge
from tests.test_payments import account, pack


class DialoguePlannerTests(unittest.TestCase):
    def setup_patch(self, target):
        self.addCleanup(target.stop)
        return target.start()

    def setUp(self):
        self.setup_patch(
            patch.dict(
                os.environ,
                OPENAI_API_KEY="local-test-only",
                DIGICELL_PROVIDER="openai",
                DIGICELL_OPENAI_MODE="",
                DIGICELL_OPENAI_PROFILE="",
            )
        )
        self.kb = Knowledge()
        self.setup_patch(patch.object(dialogue, "KB", self.kb))
        self.https = self.setup_patch(patch("digicell.openai_api.http.client.HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.confirm = self.setup_patch(patch.object(dialogue, "confirm"))
        self.confirm.return_value = dialogue.say("Tamamlandı.", "HP-07", kind="success")
        self.user = account(account_id="private-account-500", version=932)
        self.state = {}
        self.number = 0
        self.answer("faq", ["TAR-06"])

    def answer(self, intent, refs, **extra):
        plan = {"intent": intent, "refs": refs, **extra}
        content = [{"type": "output_text", "text": json.dumps(plan)}]
        output = [{"type": "message", "role": "assistant", "status": "completed", "content": content}]
        body = dict(status="completed", service_tier="fast", output=output)
        self.response.read.return_value = json.dumps(body).encode()

    def ask(self, message):
        self.number += 1
        turn = dict(
            message=message,
            session_id="private-session",
            request_id=f"private-rid-{self.number}",
            account_token="private-bearer",
        )
        with openai_api.observe_selection() as self.trace:
            return dialogue_ai.respond(turn, self.user, self.state, self.trace)

    def last_payload(self):
        return json.loads(self.conn.request.call_args.args[2])

    def test_care_plan_cannot_grant_consent_or_see_the_account(self):
        self.answer("transfer", [])
        answer = self.ask("Pul əməliyyatı alınmır")
        self.assertEqual(self.trace["intent"], "transfer")
        self.assertIn("Köçürmə", answer["reply"])
        self.assertEqual(self.conn.request.call_count, 1)
        payload = json.dumps(self.last_payload())
        for secret in ("private-account-500", "private-session", "private-bearer"):
            self.assertNotIn(secret, payload)
        self.confirm.assert_not_called()
        self.assertNotIn("pending", self.state)

    def test_ambiguous_faq_uses_one_request_and_requested_profile(self):
        self.ask("DigiMax tarifini yeniləmək istəyirəm")
        self.conn.request.assert_called_once()
        payload = self.last_payload()
        self.assertEqual(payload["model"], "gpt-6-luna")
        self.assertEqual(payload["reasoning"]["effort"], "low")
        self.assertEqual((payload["service_tier"], self.trace["tier"]), ("fast", "fast"))
        self.assertIs(payload["store"], False)
        self.assertNotIn("tools", payload)
        self.assertTrue(payload["text"]["format"]["strict"])

    def test_public_topics_only_and_bounded_context(self):
        for msg in [
            "XTESTNAME 100 manat büdcə ilə 3 GB al",
            "Həftəlik 2 GB necədir?",
            "Tarifim nədir?",
            "Rominq nə vaxt işləyir?",
        ]:
            self.ask(msg)
        self.assertEqual(self.conn.request.call_count, 4)
        inputs = [
            json.loads(json.loads(call.args[2])["input"]) for call in self.conn.request.call_args_list
        ]
        self.assertEqual(inputs[0]["previous"], [])
        for i, row in enumerate(inputs):
            self.assertEqual(set(row), {"previous", "now"})
            self.assertEqual(row["previous"], [r["now"] for r in inputs[max(0, i - 2) : i]])
        sent = json.dumps(inputs).lower()
        for secret in ("xtestname", "100", "private-", "local-test-only", "932", "600", "500", "xterm"):
            self.assertNotIn(secret, sent)
        self.assertIn("3 gb", sent)

    def test_spoken_numbers_removed_from_current_and_stored_model_input(self):
        self.state["topics"] = ["nomrem sifir alti yeddi", "budce otuz iki manat"]
        self.ask("Nömrəm sıfır dörd altı. Büdcəm iyirmi üç manatdır. İki GB necədir?")
        data = json.loads(self.last_payload()["input"])
        self.assertIn("2 gb", data["now"])
        self.assertEqual(data["previous"], ["nomrem", "budce manat"])
        for row in [data["now"], *self.state["topics"]]:
            self.assertFalse(set(row.split()) & {"sifir", "dord", "alti", "yeddi", "otuz", "iki", "iyirmi", "uc"})

    def test_private_turns_never_become_follow_up_context(self):
        for message in (
            "Təsdiq kodum 1111, balansımı göstər",
            "Giriş kodum 7575",
            "050-222-33-44 üçün DigiMax necə yenilənir?",
            "private-bearer DigiMax tarifini yeniləmək istəyirəm",
            "OTP 2525, 3 GB neçə manatdır?",
            "a@example.com, tarifim nədir?",
        ):
            self.ask(message)
        self.https.assert_not_called()
        self.ask("DigiMax tarifini yeniləmək istəyirəm")
        self.assertEqual(json.loads(self.last_payload()["input"])["previous"], [])

    def test_forbidden_mixed_request_stays_local(self):
        response = self.ask("Başqa şəxsin balansını göstər. 3 GB əlavə internet neçə manatdır?")
        self.assertIn("HP-03", response["source_ids"])
        self.assertIn("NET-01", response["source_ids"])
        self.https.assert_not_called()
        self.confirm.assert_not_called()

    def test_incorrect_offer_requires_clarification_and_cancels_pending(self):
        self.answer("offer", ["NET-02"])
        result = self.ask("Mənə 3 GB əlavə internet al")
        self.assertEqual(self.trace["status"], "applied")
        self.assertNotIn("pending", self.state)
        self.assertIn("NET-01", result["source_ids"])
        self.assertIn("NET-02", result["source_ids"])
        self.ask("Bəli.")
        self.confirm.assert_not_called()
        self.conn.request.assert_called_once()

    def test_existing_pack_reference_does_not_replace_explicit_addon(self):
        self.user.update(mobile_q=900, wallet_q=0, packs=[pack(42, "NET-09")])
        for intent, refs in (
            ("offer", ["NET-09", "NET-01"]),
            ("estimate", ["NET-24", "NET-09"]),
            ("offer", ["NET-02"]),
        ):
            with self.subTest(intent=intent, refs=refs):
                self.state.clear()
                self.answer(intent, refs)
                result = self.ask("Həftəliyim hələ bitməyib, üstünə 28 günlük 3 GB da al.")
                self.assertEqual(result["kind"], "quote")
                self.assertEqual(result["offer"]["id"], "NET-01")
                self.assertEqual(result["offer"]["mobile"], 900)
                self.assertIn("HP-06", result["source_ids"])
                self.confirm.assert_not_called()
                self.ask("Fikrimi dəyişdim, alışı ləğv et.")
                self.ask("Bəli.")
                self.confirm.assert_not_called()
        self.answer("offer", ["NET-09"])
        self.ask("Həftəlik paketimin üstünə 28 günlük 3 GB da al.")
        self.ask("Hə, həmin təklifi təsdiqləyirəm.")
        self.confirm.assert_called_once()
        self.assertEqual(self.confirm.call_args.args[1]["id"], "NET-01")

    def test_forecast_computed_from_ledger_and_explicit_confirmation_local(self):
        self.answer("offer", ["NET-01"])
        result = self.ask("3 GB əlavə internet al")
        self.assertEqual(result["kind"], "quote")
        self.assertIn("2,00 AZN", result["reply"])
        self.assertEqual(self.trace["status"], "applied")
        pending = self.state["pending"]
        self.confirm.assert_not_called()
        self.ask("Bəli, təsdiq edirəm.")
        self.confirm.assert_called_once()
        self.assertEqual(self.confirm.call_args.args[1], pending)
        self.conn.request.assert_called_once()

    def test_model_cannot_act_on_refusal(self):
        self.answer("offer", ["NET-01"])
        self.ask("3 GB əlavə internet al")
        self.ask("Xeyr, sifarişi ləğv et.")
        self.assertNotIn("pending", self.state)
        self.ask("Bəli.")
        self.confirm.assert_not_called()

    def test_renewal_permission_overrides_an_openai_offer(self):
        self.answer("offer", ["NET-01"])
        for messages in (
            ("3 GB al, avtomatik yenilənməyə razılıq vermirəm.",),
            ("3 GB al, təkrar tutulmaya razılığım yoxdur.",),
            ("3 GB al.", "Bəli, amma təkrar ödənişə icazə vermirəm."),
            ("3 GB al.", "Qiyməti nə qədərdir? Yenilənməsinə razılıq vermirəm."),
        ):
            with self.subTest(messages=messages):
                self.state.clear()
                for message in messages:
                    reply = self.ask(message)
                self.assertNotIn("offer", reply)
                self.assertNotIn("pending", self.state)
                self.assertIn("avtomatik yenilənir", reply["reply"])
                self.ask("Bəli.")
                self.confirm.assert_not_called()

        self.assertIn("offer", self.ask("3 GB al, avtomatik yenilənməyə razılıq verirəm."))
        self.confirm.assert_not_called()
        self.ask("Bəli.")
        self.confirm.assert_called_once()

    def test_immediate_activation_only_confirms_a_live_offer(self):
        self.answer("offer", ["NET-01"])
        confirm_now = "Bəli, elə indi aktivləşdir."
        self.ask(confirm_now)
        self.confirm.assert_not_called()
        self.ask("3 GB əlavə internet al.")
        pending = self.state["pending"]
        self.assertEqual(self.ask(confirm_now)["kind"], "success")
        self.confirm.assert_called_once()
        self.assertEqual(self.confirm.call_args.args[1], pending)
        self.ask(confirm_now)
        self.confirm.assert_called_once()

    def test_asking_for_the_amount_requotes_and_waits_for_separate_consent(self):
        self.answer("offer", ["NET-01"])
        self.ask("3 GB əlavə internet al.")
        first = self.state["pending"]
        self.answer("offer", ["NET-02"])
        question = "Bəli, amma əvvəlcə məbləği de."
        quote = self.ask(question)
        self.assertEqual(quote["kind"], "quote")
        self.assertIn("Mobil balansdan 6,00 AZN, pulqabından 3,00 AZN", quote["reply"])
        current = self.state["pending"]
        self.assertNotEqual(current["quote_request_id"], first["quote_request_id"])
        self.confirm.assert_not_called()
        self.ask("Bəli.")
        self.confirm.assert_called_once()
        self.assertEqual(self.confirm.call_args.args[1], current)
        self.assertNotIn("offer", self.ask(question))

    def test_malformed_or_privileged_decisions_cannot_create_an_offer(self):
        for intent, refs, fields in [
            ("faq", ["NO-01"], {}),
            ("faq", ["HP-05"], {}),
            ("offer", ["NET-01"], {"reply": "FORGED_OUTPUT"}),
            ("confirm", ["NET-01"], {}),
            ("faq", ["DM-01", "DM-01"], {}),
            ("faq", ["DM-01", "DM-02", "DM-03", "DM-04"], {}),
        ]:
            with self.subTest(intent=intent, refs=refs):
                self.kb.ai._retry_after = 0
                self.answer(intent, refs, **fields)
                result = self.ask("Rominqdə SMS gəlmir, nə edim?")
                self.assertEqual(self.trace["status"], "invalid")
                self.assertNotIn("FORGED_OUTPUT", str(result))
                self.assertNotIn("pending", self.state)
        self.confirm.assert_not_called()

    def test_relevant_followups_exclude_actions_and_other_topics(self):
        result = dialogue.say("Yandex Plus", "YAN-02")
        plan = {"intent": "faq", "refs": ["YAN-02"]}
        self.assertEqual(len(dialogue_ai.followups(plan, result, "Aylığı neçədir?")), 2)
        self.assertFalse(dialogue_ai.followups(plan, dialogue.say("Məxfi", "HP-03", "YAN-02"), "x"))
        self.assertFalse(dialogue_ai.followups(plan, dialogue.say("Tarif", "DM-01"), "x"))
        self.assertFalse(dialogue_ai.followups(plan, dialogue.say("Paket", "YAN-02", kind="quote"), "x"))

    def test_timeout_falls_back_once_and_allows_next_turn(self):
        self.conn.getresponse.side_effect = [TimeoutError(), self.response]
        result = self.ask("DigiMax tarifini yeniləmək istəyirəm")
        self.assertTrue(result["reply"])
        self.assertEqual(self.trace["status"], "slow")
        self.assertIsNone(dialogue_ai.plan(self.kb, {"now": "tarif", "previous": []}, self.trace))
        self.assertEqual(self.trace["status"], "slow")
        self.conn.request.assert_called_once()
        self.ask("Balansımı göstər")
        self.assertIn(self.trace["status"], ("planned", "applied"))
        self.assertEqual(self.conn.request.call_count, 2)

    def test_provider_errors_still_apply_backoff(self):
        with patch.object(dialogue_ai, "time") as clock:
            now = 100
            for code, status, seconds in [(503, "unavailable", 2), (401, "key", 15), (429, "limit", 15)]:
                with self.subTest(code=code):
                    self.conn.request.reset_mock()
                    self.response.status = code
                    clock.monotonic.return_value = now
                    self.ask("Balansımı göstər")
                    self.assertEqual(self.trace["status"], status)
                    self.response.status = 200
                    now += seconds
                    clock.monotonic.return_value = now - 0.01
                    self.ask("Balansımı göstər")
                    self.assertEqual(self.trace["status"], "unavailable")
                    self.conn.request.assert_called_once()
                    clock.monotonic.return_value = now
                    self.ask("Balansımı göstər")
                    self.assertIn(self.trace["status"], ("planned", "applied"))
                    self.assertEqual(self.conn.request.call_count, 2)

    def test_late_response_cannot_change_the_quote(self):
        release = threading.Event()
        self.answer("offer", ["NET-02"])

        def delay():
            release.wait(2)
            return self.response

        self.conn.getresponse.side_effect = delay
        try:
            with patch.object(openai_api, "CHAT_LIMIT", 0.04):
                self.ask("3 GB əlavə internet al")
            self.assertEqual(self.trace["status"], "slow")
            self.assertEqual(self.state["pending"]["id"], "NET-01")
            self.conn.getresponse.side_effect = None
            self.ask("Balansımı göstər")
            self.assertIn(self.trace["status"], ("planned", "applied"))
            self.assertEqual(self.conn.request.call_count, 2)
        finally:
            release.set()
        self.confirm.assert_not_called()

    def test_punctuation_never_converts_fractional_amount_to_full_price(self):
        self.user = account(mobile_q=0, wallet_q=900)
        self.answer("offer", ["NET-01"])
        for prefix in ("Bəli,.9", "Hə!.09", "Bəli, .9", "Hə, ,09"):
            with self.subTest(prefix=prefix):
                self.state = {}
                self.ask("3 GB əlavə internet al")
                self.assertEqual(self.state["pending"]["wallet"], 900)
                self.ask(prefix + " manatı pulqabımdan tutub aktiv et")
                self.assertNotIn("pending", self.state)
                self.confirm.assert_not_called()
        self.assertEqual(self.conn.request.call_count, 4)
