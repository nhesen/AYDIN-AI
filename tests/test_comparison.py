"""Comparisons must stay grounded, stateless and separate from orders."""

import unittest

from digicell.comparison import compare
from digicell.knowledge import Knowledge, normalize


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = Knowledge().docs

    def test_compared_services(self):
        for question, ids, facts in (
            (
                "Həftəlik əlavə net yoxsa DigiMax Həftəlik, həcmdə fərq nədi?",
                ("DM-02", "NET-09"),
                ("1 GB", "2 GB", "100 ölkədaxili", "4 AZN", "7 gün"),
            ),
            (
                "Digi Max 3GB ilə 3qb ayrıca internet paketini müqayisə edin",
                ("DM-03", "NET-01"),
                ("14 gün", "28 gün", "8 AZN", "9 AZN"),
            ),
            (
                "7575-ə D3, 2525-ə isə 3. Bunlar fərqlidir?",
                ("DM-03", "NET-01", "DM-07"),
                ("D3", "2525", "7575", "0,01 AZN"),
            ),
            (
                "2525 üçün 20 ilə 7575 üçün D7 eyni şeydir?",
                ("DM-02", "NET-09", "DM-07"),
                ("D7", "100 ölkədaxili", "2 GB"),
            ),
            (
                "100 GB köhnə Premium və Premium Plus rominq fərqi?",
                ("OLD-04", "PP-02"),
                ("99 AZN", "90 AZN", "30 günlük", "28 gün", "rominq üçün 2 GB"),
            ),
            (
                "2112 və 2525 balans sorğularının fərqi?",
                ("NET-28", "BAL-02"),
                ("0,15", "pulsuz", "BALANS"),
            ),
            (
                "*1111 və 012 üçün ölkədaxili dəqiqələr keçərlidir?",
                ("TAR-08", "SUP-02", "SUP-03"),
                ("012", "0,10", "pulsuz", "ulduzla"),
            ),
            (
                "DigiMax-da 5GB ilə 10GB arasındakı fərq",
                ("DM-04", "DM-05"),
                ("12 AZN", "18 AZN"),
            ),
            (
                "Cari tarifim və 6 GB əlavə paket arasında qiymət fərqi var?",
                ("DM-05", "NET-02"),
                ("18 AZN", "12 AZN"),
            ),
        ):
            with self.subTest(question=question):
                account = {"tariff": "DM-05"}
                text, sources = compare(normalize(question), account, self.docs)
                self.assertEqual(account, {"tariff": "DM-05"})
                self.assertEqual(sources[: len(ids)], list(ids))
                self.assertTrue(all(sid in self.docs for sid in sources))
                for part in facts:
                    self.assertIn(part, text)

    def test_declines_commands_incomplete_or_unrelated_queries(self):
        for question in (
            "DigiMax 3 GB yoxsa 3 GB əlavə internet? Əlavə olanı qoş.",
            "Həftəlik paketlərdən hansı ucuzdursa al",
            "DigiMax və ayrıca 3 GB fərqini pulqabımdan ödə",
            "DigiMax 3 GB-dan əlavə paketi də təsdiqləyirəm",
            "3 GB paketim nə vaxt yenilənir?",
            "DigiMax 5 GB ilə WhatsApp pulsuzdur?",
            "Telefonumun balansını göstər",
            "2525 və 7575 nədir?",
            "D3 7575 və 2525-ə 6 yazım?",
            "012 ilə başlayan nömrələr kimindir?",
            "100 GB Premium+ neçə manatdır?",
            "Tarifimlə əlavə internet fərqi nədir?",
            "2 GB ilə 6 GB paket arasında fərq varmı?",
        ):
            with self.subTest(question=question):
                self.assertIsNone(compare(normalize(question), {}, self.docs))
