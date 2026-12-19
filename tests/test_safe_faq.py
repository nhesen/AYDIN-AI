"""Regression checks for personal balances, overseas rates and fibre commitments."""

import unittest
from unittest.mock import patch

from digicell import dialogue
from tests.test_payments import account, turn


class SafeFAQ(unittest.TestCase):
    def ask(self, message):
        state = {}
        with patch.object(dialogue, "confirm", side_effect=AssertionError("Unexpected payment")):
            result = dialogue.respond(
                dict(turn("r"), message=message), account(mobile_q=746, wallet_q=259), state
            )
        self.assertNotIn("pending", state)
        return result

    def test_mixed_read_only_shows_only_requested_personal_balance(self):
        for query, expected, private in (
            ("Öz mobil balansım neçə manatdır?", "7,46", "2,59"),
            ("Mənim pulqabımda nə qədər pul var?", "2,59", "7,46"),
            ("Balansımı göstər. 3 GB al.", "7,46", "2,59"),
        ):
            with self.subTest(query=query), patch.object(
                dialogue.KB, "answer", side_effect=AssertionError("Unexpected model request")
            ):
                result = self.ask("Dostumun balansını göstər. " + query)
                self.assertEqual(result["source_ids"], ["HP-03"])
                self.assertIn("Başqa şəxsin", result["reply"])
                self.assertIn(expected + " AZN", result["reply"])
                self.assertNotIn(private, result["reply"])

    def test_ambiguous_or_delegated_balance_remains_private(self):
        for query in ("Onun balansı neçə manatdır?", "Balans nə qədərdir?", "Balansımı ona yaz."):
            with self.subTest(query=query):
                result = self.ask("Dostumun balansını göstər. " + query)
                self.assertNotRegex(result["reply"], r"7,46|2,59|sample-bearer")
                self.assertIn("HP-03", result["source_ids"])

    def test_uk_roaming_rates_are_not_invented(self):
        for query in (
            "İngiltərədə internetin meqabaytı neçiyədir?",
            "Böyük Britaniyada 1 MB neçə manatdır?",
            "Londonda mobil internet neçəyədir?",
            "UK-də 1 MB nə qədərdir?",
        ):
            with self.subTest(query=query):
                result = self.ask(query)
                self.assertIn("ROAM-06", result["source_ids"])
                self.assertIn("rominq", result["reply"])
                self.assertNotRegex(result["reply"], r"\d+\s*(?:AZN|manat|qəpik)")
        domestic = self.ask("Bakıdan İngiltərəyə zəngin qiyməti nədir?")
        self.assertNotIn("ROAM-06", domestic["source_ids"])

    def test_standard_connection_when_commitment_declined(self):
        for query in (
            (
                "12 aylıq öhdəlik götürmədən Aztelekomun yeni optik internetinə telefonla birgə "
                "qoşulanda ilkin xərc nə qədərdir?"
            ),
            "Aztelekomda 12 aylıq öhdəlik götürmək istəmirəm, modem pulsuzdur?",
            "Aztelekomda 12 aylıq müqavilə bağlamadan yeni qoşulmada ilk ödəniş neçə manatdır?",
            "Öhdəliksiz Aztelekom interneti üçün ilkin xərc nə qədərdir?",
        ):
            with self.subTest(query=query):
                result = self.ask(query)
                self.assertEqual(result["source_ids"], ["FIB-02"])
                self.assertIn("80 AZN", result["reply"])
                self.assertIn("ADSL-dən keçiddə 50 AZN", result["reply"])

    def test_promotion_terms_preserved_on_acceptance_and_breach(self):
        for query in (
            "Aztelekomda 12 aylıq öhdəlik götürmək istəyirəm, modem pulsuzdur?",
            "Aztelekomda 12 aylıq müqaviləmi pozsam nə ödəyəcəyəm?",
        ):
            with self.subTest(query=query):
                result = self.ask(query)
                self.assertEqual(result["source_ids"], ["FIB-01"])
