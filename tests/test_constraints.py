"""Wallet ceilings, total spend, intent changes and affirmative wording."""

import unittest

from digicell.constraints import consent, limits, no_wallet, wallet_permission
from digicell.knowledge import normalize


class ConstraintTests(unittest.TestCase):
    def test_money_scope(self):
        for text, total, wallet in (
            ("Maksimum 6 GB", None, None),
            ("Ən çox 7 gün", None, None),
            ("Mobil balansda 6 manat, pulqabımda 5 manat var", None, None),
            ("Pulqabımdan max 2 AZN", None, 200),
            ("Pulqabımdan ən çox 2 manat 99 qəpik tut", None, 299),
            ("9 manat büdcəm var, pulqabıdan 2,75 AZN-dən çox çıxma", 900, 275),
            ("Ümumi büdcəm 8 manat və 99 qəpik", 899, None),
            ("Pulqabı limiti 0", None, 0),
            ("Pulqabımdan cəmi 50 qəpik", None, 50),
            ("3 GB 9 manatdır?", None, None),
            ("Maksimum 10 manat, pulqabımdan maksimum 2 AZN", 1000, 200),
        ):
            with self.subTest(text=text):
                self.assertEqual(limits(normalize(text)), (total, wallet))

    def test_wallet_refusals(self):
        for raw in (
            "Pulqabıma əl vurma",
            "Pulqabımdan çıxmasın",
            "Pulqabıdan getməsin",
            "Pulqabımdan pul silmə",
            "Wallet-dən istifadə eləmə",
            "Pulqabımdan ödəmək istəmirəm",
            "Yalnız mobil balansdan",
            "Pulqabımdan pul çəkmə",
            "pul qabımdan tutulmasın",
        ):
            with self.subTest(raw=raw):
                self.assertTrue(no_wallet(normalize(raw)))
                self.assertFalse(wallet_permission(normalize(raw), raw))

    def test_conditions_are_not_consent(self):
        for raw in (
            "Bəli?",
            "Razıyam 🤔",
            "Hə, amma yalnız 2 AZN olsa",
            "Bəli, yox",
            "Davam et?",
            "Razıyam, amma gözlə",
            "Hə 3 GB",
            "Bəli, sabah",
            "Bəli？",
        ):
            with self.subTest(raw=raw):
                self.assertFalse(consent(normalize(raw), raw))
        for raw in ("Bəli!", "Hə, həmin bölgü ilə qoş", "Təsdiq edirəm", "Dediyiniz kimi ödə"):
            with self.subTest(raw=raw):
                self.assertTrue(consent(normalize(raw), raw))

    def test_limit_is_not_complete_opt_out(self):
        s = normalize("Pulqabımdan 3 AZN-dən çox çıxma")
        self.assertEqual(limits(s), (None, 300))
        self.assertFalse(no_wallet(s))

    def test_wallet_permission(self):
        for raw in ("Pulqabımdan istifadə et?", "Pulqabımdan istifadə etmək olar", "Pulqabımdan tutsan"):
            self.assertFalse(wallet_permission(normalize(raw), raw))
        raw = "Bu dəfə pulqabımdan istifadə et."
        self.assertTrue(wallet_permission(normalize(raw), raw))
