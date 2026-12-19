"""Exact monetary constraints from subscriber text, independent of a model."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from digicell.amounts import currency_values, resolve_amounts, wallet_refusal
from digicell.dialogue import KB, respond
from digicell.knowledge import normalize


class AmountTests(unittest.TestCase):
    def check(self, cases, **state):
        account = {"mobile_q": 1301, "wallet_q": 501}
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(resolve_amounts(normalize(text), account, state), expected)

    def test_spoken_and_numeric_money(self):
        self.check(
            [
                ("Ümumi büdcəm on iki manat əlli beş qəpikdir.", {"budget": 1255}),
                ("Cəmi bir manat və beş qəpik ayırmışam.", {"budget": 105}),
                ("Yüz iyirmi beş qəpikdən çox olmasın.", {"budget": 125}),
                ("Maksimum 8,99₼.", {"budget": 899}),
                ("Büdcəm 8 manat 7 qəpik.", {"budget": 807}),
                ("Üç yarım manatı keçməsin.", {"budget": 350}),
                ("İki manat yarım ayırıram.", {"budget": 250}),
                ("Qiyməti doqquz manatı aşmasın.", {"budget": 900}),
                ("8 manat doxsan qəpiyə ən çox internet", {"budget": 890}),
                ("Büdcəm indi 0.", {"budget": 0}),
                ("Büdcəm 1,999 AZN.", {"ambiguous": True}),
                ("Limitim 2 manat 103 qəpik.", {"ambiguous": True}),
            ]
        )

    def test_literals_include_prices_but_exclude_bare_numbers(self):
        self.assertEqual(
            currency_values(normalize("25 manatlıq kart, iki manat beş qəpik, 6 GB, 9")),
            [2500, 205],
        )
        self.assertEqual(currency_values(normalize("2,35 AZN, 3,456 manat")), [])

    def test_independent_limits(self):
        self.check(
            [
                ("Ən çox on manat, pulqabımdan isə 90 qəpiyə kimi.", {"budget": 1000, "wallet_limit": 90}),
                ("Wallet-dən 2,99₼-ə qədər istifadə et.", {"wallet_limit": 299}),
                ("Üç manata qədər pulqabımdan götür.", {"wallet_limit": 300}),
                ("Pulqabımdan maksimum 1 AZN, büdcəm 9 AZN.", {"budget": 900, "wallet_limit": 100}),
                ("Pulqabı limiti 0.", {"wallet_limit": 0}),
                (
                    "9 manat büdcəm var, 50 qəpiyə kimi pulqabımdan tut.",
                    {"budget": 900, "wallet_limit": 50},
                ),
                ("Maksimum 12 AZN, pulqabımdan istifadə et.", {"budget": 1200}),
                ("Büdcəm 8 manat, pulqabına toxunma.", {"budget": 800}),
                ("Ən çox 8 manat, pulqabıma dəymə.", {"budget": 800}),
                ("Pulqabımdan on iki manatdan çox çıxma.", {"wallet_limit": 1200}),
            ]
        )

    def test_fraction_without_integer_part(self):
        self.check([
            ("Büdcəm ,30 AZN.", {"budget": 30}),
            ("Pulqabımdan maksimum .30 manat tut.", {"wallet_limit": 30}),
            ("Balansımda ,30 AZN qalsın.", {"reserve_mobile": 30}),
            ("Büdcəm 1,30 AZN.", {"budget": 130}),
        ])

    def test_remainders(self):
        self.check(
            [
                ("Balansımda azı iki manat qalsın.", {"reserve_mobile": 200}),
                ("Üç manatı da nömrəmdə saxla.", {"reserve_mobile": 300}),
                ("Dörd manat konturumu saxla, pulqabıma toxunma.", {"reserve_mobile": 400}),
                ("Pulqabımda ən azı 3 manat 4 qəpik qalsın.", {"wallet_limit": 197}),
                ("Pulqabımda 2 AZN-dən az qalmasın.", {"wallet_limit": 301}),
                ("Pulqabımdan yarısından çoxu getməsin.", {"wallet_limit": 250}),
                ("Pulqabımdakı pulun ən çox yarısını xərclə.", {"wallet_limit": 250}),
                ("Mobil balansın yarısını saxla.", {"reserve_mobile": 651}),
                ("Pulqabımdan ən çox 1 AZN tut, pulqabımda 4 manat qalsın.", {"wallet_limit": 100}),
                ("Pulqabımda altı manat saxla.", {"ambiguous": True}),
                ("İki manat qalsın.", {"ambiguous": True}),
            ]
        )

    def test_delta_uses_an_expressed_budget_only(self):
        self.check(
            [
                ("Üstünə beş manat da qoyuram, 28 günlük internet al.", {"budget": 900}),
                ("Büdcəmi 1 manat 10 qəpik azaldıram.", {"budget": 290}),
                ("Büdcəni iki manata endir.", {"budget": 200}),
                ("Büdcəni 4 manatdan 9 manata qaldır.", {"budget": 900}),
                ("Büdcəni bir manat aşağı sal.", {"budget": 300}),
                ("Büdcəni 3 manat artırma.", {"ambiguous": True}),
                ("Üstünə 1 manat qoysam, nə olar?", {"ambiguous": True}),
                ("Büdcəni 5 manat azalt.", {"ambiguous": True}),
                ("Büdcəni bir az azalt.", {"ambiguous": True}),
                ("Bir manat azalt.", {"ambiguous": True}),
                ("Pulqabı limitini 50 qəpik artır.", {"wallet_limit": 200}),
            ],
            budget=400,
            wallet_limit=150,
        )
        self.check(
            [
                ("Üstünə iki manat qoyuram.", {"ambiguous": True}),
                ("Büdcəmi 50 qəpik artır.", {"ambiguous": True}),
                ("Büdcəni 2 manata qaldır.", {"budget": 200}),
            ]
        )

    def test_incidental_numbers_are_not_conditions(self):
        self.check(
            [
                (text, {})
                for text in (
                    "Maksimum 6 GB, ən çox 28 gün.",
                    "Mobil balansımda 6 manat, pulqabımda beş manat var.",
                    "Pulqabımda cəmi 2 manat var?",
                    "Bu paket cəmi doqquz manatdır?",
                    "Üç manatdan artıq qalıb?",
                    "Bir ay üçün tarif 12 manatdır?",
                    "Altı giqalıq on iki manata başa gəlir?",
                    "Həmin 4 manatlıq paketi qoş.",
                    "Bəli, 4 manatı pulqabımdan tut, aktiv et.",
                    "Hə, pulqabımdan 4 manat xərclə, paketi aktiv et.",
                    "Hə, 6 manat nömrədən, 3 manat pulqabından.",
                    "Təsdiqləyirəm, doqquz manata qoş.",
                    "Kartımdan 2 manat yüklə.",
                    "Pulqabıma toxunma.",
                    "Tarifin yarısı qalıb?",
                )
            ],
            budget=250,
        )

    def test_no_mutation(self):
        state = {"budget": 499, "pending": {"price": 900}}
        account = {"mobile_q": 350, "wallet_q": 750}
        result = resolve_amounts(normalize("Üstünə 25 qəpik qoyuram"), account, state)
        self.assertEqual(result, {"budget": 524})
        self.assertEqual(state, {"budget": 499, "pending": {"price": 900}})
        self.assertEqual(account, {"mobile_q": 350, "wallet_q": 750})

    def test_wallet_denial_is_separate_from_a_ceiling(self):
        for text in (
            "Pulqabımdan 3 manatdan çox tutma.",
            "Pulqabımdan yarısından çoxu getməsin.",
            "Pulqabımdan iki manatdan artıq istifadə etmə.",
            "Pulqabımdan 2 manatdan çox çıxılmasın.",
            "Pulqabımda 2 AZN-dən az olmasın.",
        ):
            with self.subTest(text=text):
                self.assertFalse(wallet_refusal(normalize(text)))
        for text in (
            "Pulqabımdan çıxma.",
            "Pulqabımdan yarısından çoxu getməsin, yox, pulqabıma dəymə.",
            "Pulqabını sayma.",
            "Pulqabımdakı pulu yola saxlayıram.",
            "Yalnız mobil balansdan tut.",
        ):
            with self.subTest(text=text):
                self.assertTrue(wallet_refusal(normalize(text)))


class AmountDialogueTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "kit/accounts.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.account = dict(data["split"], account_id="unit", version=1)
        self.state = {}
        self.turn = 0
        guard = patch.object(KB.ai, "enabled", False)
        guard.start()
        self.addCleanup(guard.stop)
        debit = patch("digicell.dialogue.confirm")
        self.charge = debit.start()
        self.addCleanup(debit.stop)

    def ask(self, text):
        self.turn += 1
        turn = dict(message=text, session_id="budget", request_id=str(self.turn))
        return respond(turn, self.account, self.state)

    def test_wallet_remainder_is_inclusive_but_never_authorizes(self):
        result = self.ask("3 GB al, pulqabımda azı iki manat qalsın.")
        self.assertEqual(result["offer"]["wallet"], 300)
        self.ask("Pulqabımda azı iki manat bir qəpik qalsın.")
        self.assertEqual(self.state["wallet_limit"], 299)
        self.assertNotIn("pending", self.state)
        self.ask("Bəli.")
        self.charge.assert_not_called()

    def test_data_bound_with_price_does_not_raise_budget(self):
        self.ask("Büdcəm səkkiz manatdır.")
        self.ask("Ən çox 3 GB istəyirəm. Bu paket 9 AZN başa gəlir?")
        self.assertEqual(self.state["budget"], 800)
        self.assertNotIn("offer", self.ask("3 GB al."))
        self.charge.assert_not_called()

    def test_new_terms_require_a_new_quote(self):
        self.assertEqual(self.ask("2 GB al, dörd manat ayırmışam.")["offer"]["price"], 400)
        result = self.ask("Üstünə beş manat qoyuram, 3 GB al.")
        self.assertEqual(result["offer"]["price"], 900)
        self.assertEqual(self.state["budget"], 900)
        self.charge.assert_not_called()
