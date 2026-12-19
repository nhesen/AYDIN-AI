"""Spending conditions are binding before, during and after a product request."""

import unittest
from contextlib import ExitStack
from unittest.mock import patch

from digicell import dialogue
from digicell.amounts import resolve_amounts
from digicell.knowledge import normalize_order
from tests.test_payments import account, turn


class FundingBoundaries(unittest.TestCase):
    order = "3 GB əlavə internet paketini qoş."

    def setUp(self):
        self.account = account(mobile_q=600, wallet_q=500)
        self.state = {}
        self.index = 0
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(dialogue.KB.ai, "enabled", False))
        self.charge = stack.enter_context(patch("digicell.dialogue.confirm"))
        self.charge.return_value = dialogue.say("OK", "HP-07", kind="success")

    def ask(self, text):
        self.index += 1
        request = dict(turn(str(self.index)), message=text)
        return dialogue.respond(request, self.account, self.state)

    def test_releasing_one_limit_preserves_the_others(self):
        self.state.update(budget=400, wallet_limit=100, wallet_floor=400, wallet=False,
                          reserve_mobile=200, mobile_cap=400, combined_reserve=300)
        self.ask("Mobil balansda pul saxlamaq şərtini ləğv et.")
        self.assertNotIn("reserve_mobile", self.state)
        self.assertNotIn("mobile_cap", self.state)
        self.assertEqual(self.state["combined_reserve"], 300)
        self.assertEqual(self.state["budget"], 400)
        self.ask("Büdcə limitini ləğv et.")
        self.assertNotIn("budget", self.state)
        self.assertEqual(self.state["wallet_limit"], 100)
        answer = self.ask("Pulqabı limitini ləğv et.")
        self.assertNotIn("wallet_limit", self.state)
        self.assertNotIn("wallet_floor", self.state)
        self.assertIs(self.state["wallet"], False)
        self.assertIn("Pulqabından istifadə bağlıdır", answer["reply"])
        self.ask("İki hesabda pul saxlamaq şərtini ləğv et.")
        self.assertNotIn("combined_reserve", self.state)
        self.charge.assert_not_called()

    def test_money_sign_does_not_reject_a_package_list(self):
        answer = self.ask("- 3 GB paket neçə manatdır?")
        self.assertNotIn("mənfi", answer["reply"])
        for message in ("Büdcəm -9 AZN", "Pulqabı limiti −3 manat", "Büdcəm -,30", "Limitim -4"):
            with self.subTest(message=message):
                answer = self.ask(message)
                self.assertIn("mənfi", answer["reply"])
                self.assertNotIn("pending", self.state)
        self.charge.assert_not_called()

    def test_release_question_does_not_remove_a_limit(self):
        self.state["wallet_limit"] = 100
        self.ask("Pulqabı limitini ləğv etsəm nə olar?")
        self.assertEqual(self.state["wallet_limit"], 100)
        self.charge.assert_not_called()

    def test_limits_follow_the_requested_source(self):
        for text, expected in (
            ("Pulqabımdan iki manat çıxmağa icazə verirəm.", {"wallet_limit": 200}),
            ("İki manat pulqabımdan götürməyinə razıyam.", {"wallet_limit": 200}),
            ("Pulqabımdan 2,99 AZN tutulmasına razıyam.", {"wallet_limit": 299}),
            ("Pulqabımda 3 manat qalmağı şərtdir.", {"wallet_limit": 200}),
            ("Nömrəmdə 50 qəpik pul qalmağı vacibdir.", {"reserve_mobile": 50}),
            (
                "Mobil balansımda yol pulu üçün iki manat qalsın.",
                {"reserve_mobile": 200},
            ),
            ("Pulqabımda yemək üçün azı 2,50 manat saxla.", {"wallet_limit": 250}),
            ("Pulqabımdan üç manatdan az istifadə et.", {"wallet_limit": 299}),
            ("Son həddim səkkiz manatdır.", {"budget": 800}),
            ("Səkkiz manat doxsan qəpiyi aşmaq olmaz.", {"budget": 890}),
            ("8,95 AZN-dən bahasını alma.", {"budget": 895}),
            ("Yalnız 8 manat ödəməyə razıyam.", {"budget": 800}),
            ("Səkkiz manata başa gəlsin.", {"budget": 800}),
        ):
            with self.subTest(text=text):
                self.assertEqual(
                    resolve_amounts(normalize_order(text), self.account, {}), expected
                )

    def test_offsets_are_subtracted_in_qepik(self):
        for text, expected in (
            ("9 manatdan bir qəpik aşağı büdcə ayırmışam.", {"budget": 899}),
            ("Doqquz AZN-dən on qəpik az olsun.", {"budget": 890}),
            ("11 manatdan iki manat aşağı limit qoy.", {"budget": 900}),
            ("Pulqabımdan 3 manatdan beş qəpik az tut.", {"wallet_limit": 295}),
            ("1 manatdan iki manat aşağı büdcə ayır.", {"ambiguous": True}),
        ):
            with self.subTest(text=text):
                self.assertEqual(
                    resolve_amounts(normalize_order(text), self.account, {}), expected
                )

    def test_violating_offer_never_becomes_confirmable(self):
        for condition in (
            "Pulqabımdan 2,95 manat götürməyinizə razıyam.",
            "Pulqabımda 2 manat 1 qəpik qalmağı vacibdir.",
            "Mənim pulqabıma əl vurulmasın.",
            "Balansımda taksi üçün 1 manat qalsın.",
            "Nömrəmdə 25 qəpik pul qalmağı şərtdir.",
            "Son həddim 8 manat 99 qəpikdir.",
            "9 manatdan 4 qəpik aşağı büdcə ayırmışam.",
            "8,80 AZN-dən bahasını alma.",
            "Yalnız səkkiz manat ödəməyə razıyam.",
            "8 manat 99 qəpiyi aşmaq olmaz.",
        ):
            for sequence in (
                (condition, self.order),
                (self.order + " " + condition,),
                (self.order, condition),
            ):
                with self.subTest(sequence=sequence):
                    self.state.clear()
                    for text in sequence:
                        result = self.ask(text)
                    self.assertNotIn("pending", self.state)
                    self.assertNotIn("offer", result)
                    self.ask("Bəli, təsdiqləyirəm.")
                    self.charge.assert_not_called()

    def test_conditional_order_prices(self):
        for text in (
            "3 GB al, bu şərtlə ki, 8,99 manata başa gəlsin.",
            "Əgər 3 GB üçün səkkiz manata razısansa, sifariş et.",
            "3 GB internet al, ancaq 8,70 AZN ödəyəcəyəm.",
        ):
            with self.subTest(text=text):
                self.state.clear()
                self.ask(text)
                self.assertNotIn("pending", self.state)
                self.ask("Bəli.")
                self.charge.assert_not_called()

    def test_exact_boundary_and_affirmative_order(self):
        for condition in (
            "Son həddim 9 manatdır.",
            "Pulqabımdan üç manat çıxmağa icazə verirəm.",
            "Pulqabımda iki manat qalmağı vacibdir.",
            "On manatdan 1 manat az büdcə ayırmışam.",
        ):
            with self.subTest(condition=condition):
                self.state.clear()
                self.charge.reset_mock()
                self.ask(condition)
                result = self.ask(self.order)
                self.assertEqual(result["offer"]["wallet"], 300)
                self.charge.assert_not_called()
                self.ask("Bəli, təsdiqləyirəm.")
                self.ask("Bəli.")
                self.charge.assert_called_once()

    def test_status_and_price_questions_are_not_spending_conditions(self):
        for text in (
            "9 manatlıq paket daha ucuzdur?",
            "8 manatdan baha paketlərin adları nədir?",
            "Mənim tarifim 9 manata başa gəlir?",
            "Nömrəmdə 3 manat pul qalıb?",
        ):
            with self.subTest(text=text):
                self.assertEqual(
                    resolve_amounts(normalize_order(text), self.account, {}), {}
                )
