"""Natural-language ceilings, explicit wallet refusals and new confirmations."""

import unittest
from unittest.mock import patch

from digicell import dialogue
from digicell.amounts import resolve_amounts, wallet_refusal
from digicell.knowledge import normalize
from tests.test_payments import account, turn


class WalletNaturalTests(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.user = account(mobile_q=600, wallet_q=500)
        self.index = 0
        charge = patch("digicell.dialogue.confirm")
        self.charge = charge.start()
        self.addCleanup(charge.stop)
        self.charge.return_value = dialogue.say("OK", "HP-07", kind="success")
        guard = patch.object(dialogue.KB.ai, "enabled", False)
        guard.start()
        self.addCleanup(guard.stop)

    def ask(self, text):
        self.index += 1
        return dialogue.respond(
            dict(turn(str(self.index)), message=text), self.user, self.state
        )

    def denied(self, question):
        result = self.ask(question)
        self.assertNotIn("offer", result)
        self.assertNotIn("pending", self.state)
        self.ask("Bəli.")
        self.charge.assert_not_called()

    def test_mobile_reserve_gets_a_relevant_acknowledgement(self):
        answer = self.ask("Mobil balansımda 2 manat saxla.")
        self.assertIn("2,00 AZN qalması şərtini qeyd etdim", answer["reply"])
        self.assertIn("HP-06", answer["source_ids"])
        self.assertEqual(self.state["reserve_mobile"], 200)
        self.assertNotIn("pending", self.state)
        self.charge.assert_not_called()
        answer = self.ask("Dörd manat konturumu saxla, pulqabıma toxunma.")
        self.assertIn("4,00 AZN", answer["reply"])
        self.assertIn("Pulqabından istifadə bağlıdır", answer["reply"])
        self.assertIs(self.state["wallet"], False)
        self.assertNotIn("offer", self.ask("3 GB paket al."))

    def test_qualified_wallet_permission_across_word_orders(self):
        for question, limit in (
            ("Yalnız 2 manat pulqabımdan çıx.", 200),
            ("Təkcə iki manat əlli qəpik pulqabımdan götür.", 250),
            ("Pulqabımdan sadəcə iki manat tuta bilərsən.", 200),
            ("Pulqabımdan yalnız 1 manat gedə bilər.", 100),
            ("Əlavə 2,99 AZN pulqabımdan tut.", 299),
        ):
            with self.subTest(question=question):
                self.state.clear()
                self.denied("3 GB əlavə internet paketi al, " + question)
                self.assertEqual(self.state.get("wallet_limit"), limit)

    def test_negative_wallet_terms_preserved_on_later_order(self):
        for question in (
            "Pulqabımın istifadəsinə icazə vermirəm.",
            "Pulqabıma toxunulmasın.",
            "Pulqabımdan bir qəpik belə çıxmamalıdır.",
            "Pulqabımdan pul götürmək olmaz.",
            "İcazə vermirəm pulqabımdan pul götürəsən.",
        ):
            with self.subTest(question=question):
                self.state.clear()
                self.ask(question)
                self.denied("3 GB internet paketi sifariş et.")
                self.assertIs(self.state["wallet"], False)

    def test_reserves_apply_even_if_amount_comes_first(self):
        for question, name, expected in (
            ("Pulqabımda 4 manat qalmalıdır.", "wallet_limit", 100),
            ("İki manat bir qəpik pulqabımda qalmalıdı.", "wallet_limit", 299),
            ("Mobil balansımda bir manat qalmalıdır.", "reserve_mobile", 100),
            ("Pulqabımda ən azı üç manat lazım olacaq.", "wallet_limit", 200),
        ):
            with self.subTest(question=question):
                self.state.clear()
                self.ask(question)
                self.denied("3 GB al.")
                self.assertEqual(self.state.get(name), expected)

    def test_limit_not_a_ban_and_exact_boundary_still_needs_consent(self):
        phrase = "Pulqabımdan 3 manatdan çox çıxmamalıdır."
        self.assertFalse(wallet_refusal(normalize(phrase)))
        self.ask(phrase)
        offer = self.ask("3 GB al, iki manat pulqabımda qalmalıdır.")
        self.assertEqual(offer["offer"]["wallet"], 300)
        self.charge.assert_not_called()
        self.ask("Bəli, təsdiq edirəm.")
        self.ask("Bəli.")
        self.charge.assert_called_once()

    def test_ceiling_survives_duration_and_price_followups(self):
        for question, expected in (
            ("4 manatdan baha olmasın.", 400),
            ("Dörd AZN-dən bahalı istəmirəm.", 400),
            ("Ancaq 8 manat verə bilərəm.", 800),
            ("8 manat 99 qəpikdən baha olmamalıdır.", 899),
            ("9 manatdan az xərclə.", 899),
        ):
            with self.subTest(question=question):
                self.state.clear()
                self.ask(question + " Bir həftəlik internet lazımdır.")
                self.ask("Müddəti dəyişək, aylıq olsun. Büdcəm eynidir.")
                self.denied("9 manatlıq 3 GB internet paketi al.")
                self.assertEqual(self.state.get("budget"), expected)

    def test_unchanged_limits_cannot_increase_while_prior_is_pending(self):
        self.ask("3 GB al.")
        self.assertIn("pending", self.state)
        self.ask("Yalnız 2 manat pulqabımdan çıx.")
        self.assertNotIn("pending", self.state)
        self.denied("Limitim dəyişməyib, 3 GB al, pulqabımdan 3 manat götür.")
        self.assertEqual(self.state.get("wallet_limit"), 200)
        offer = self.ask("Pulqabı limitini bir manat artır, 3 GB al.")
        self.assertEqual(offer["offer"]["wallet"], 300)
        self.charge.assert_not_called()

    def test_lower_wallet_debit_replaces_pending_offer(self):
        for phrase, expected in (
            ("Pulqabımdan iki manat çıx.", 200),
            ("İki manat pulqabımdan çıx.", 200),
            ("Pulqabımdan üç manatdan az tut.", 299),
        ):
            with self.subTest(phrase=phrase):
                self.state.clear()
                self.ask("3 GB al.")
                self.assertIn("pending", self.state)
                self.ask(phrase)
                self.assertEqual(self.state.get("wallet_limit"), expected)
                self.denied("3 GB al.")

    def test_prices_and_status_are_not_limits(self):
        for text in (
            "4 manatdan baha paket varmı?",
            "9 manat pulqabımda qalıb?",
            "Pulqabımdan 2 manat tutulub, niyə?",
            "Pulqabımda 3 manat qalacaq?",
        ):
            self.assertEqual(resolve_amounts(normalize(text), self.user, {}), {})

    def test_wallet_terms_before_during_and_after_an_order(self):
        order = "3 GB əlavə internet paketi al."
        for term, limit in (
            ("Pulqabından iki manat da götürə bilərsən.", 200),
            ("Pulqabımdan ikicə manat götür.", 200),
            ("Pulqabımdan 2 manat, vəssalam.", 200),
            ("Pulqabıdan yalnız 2 manat istifadə elə.", 200),
            ("Pulqabımdan ancaq iki manat istifadə edə bilərsən.", 200),
            ("Pulqabımda azı 3 manat saxlamalısan.", 200),
            ("Pulqabımda üç manat saxlayarsan.", 200),
            ("Pulqabımda üç manat qalmasını istəyirəm.", 200),
            ("Pulqabıdan istifadə edilməsin.", None),
            ("Pulqabı mənim icazəm olmadan işlənməsin.", None),
            ("Pulqabıdan istifadə etmədən.", None),
        ):
            for conversation in ((term, order), (order + " " + term,), (order, term)):
                with self.subTest(conversation=conversation):
                    self.state.clear()
                    for text in conversation[:-1]:
                        self.ask(text)
                    self.denied(conversation[-1])
                    if limit is None:
                        self.assertIs(self.state.get("wallet"), False)
                    else:
                        self.assertEqual(self.state.get("wallet_limit"), limit)

    def test_ambiguous_wallet_instruction_requires_clarification(self):
        for phrase in (
            "Pulqabımdan 2,999 manat götür.",
            "Pulqabımda 3 manat sabahkı nahara saxla.",
        ):
            with self.subTest(phrase=phrase):
                self.state.clear()
                self.ask("3 GB al.")
                self.assertIn("dəqiqləşdir", self.ask(phrase)["reply"])
                self.assertNotIn("pending", self.state)
                self.denied("3 GB al.")
                self.ask("Pulqabımdan maksimum 3 manat götür.")
                self.assertEqual(self.ask("3 GB al.")["offer"]["wallet"], 300)

    def test_raise_only_budget_preserving_wallet_refusal(self):
        self.user = account(mobile_q=400, wallet_q=300)
        self.ask(
            "Pulqabımdan heç nə çıxma. Cəmi 4 manata 28 günlük əlavə internet ala bilərəm?"
        )
        reply = self.ask(
            "Büdcəni 9 manata qaldırdım, qalan şərt eynidir. İndi 3 GB üçün neçə manatım çatmır?"
        )
        self.assertEqual(self.state["budget"], 900)
        self.assertIs(self.state["wallet"], False)
        self.assertIn("5,00 AZN çatmır", reply["reply"])
        self.assertNotIn("pending", self.state)
        self.charge.assert_not_called()
