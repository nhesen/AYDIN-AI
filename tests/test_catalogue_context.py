"""Public questions may use recent sources but can never produce orders."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from digicell.catalogue_context import catalogue_memory, resolve_catalogue
from digicell.knowledge import Knowledge, normalize


class CatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = Knowledge()

    def setUp(self):
        self.account = {"tariff": "DM-04", "packs": [{"pack_id": "NET-02"}]}
        self.refs = []
        self.memory = None

    def ask(self, question, *ids, plan=None):
        before = deepcopy(self.account)
        plan = {**(plan or {}), "_catalogue": self.memory}
        result = resolve_catalogue(normalize(question), self.account, self.refs, plan, self.kb)
        self.assertEqual(self.account, before)
        self.assertIsNotNone(result, question)
        self.assertEqual(set(result), {"reply", "source_ids"})
        self.refs = result["source_ids"]
        self.memory = catalogue_memory(normalize(question), self.memory, self.refs)
        self.assertTrue(set(ids) <= set(self.refs) <= self.kb.docs.keys(), result)
        return result["reply"]

    def test_allowances_and_grounded_model_hints(self):
        answer = self.ask(
            "Premium+ 60 və 100-dən hansı 2500 dəqiqə, 2 min SMS üçün yetir?", "PP-02", "PP-01"
        )
        self.assertTrue(answer.startswith("Premium+ 100 GB tələbinizə çatır. Premium+ 60 GB çatmır."))
        self.assertIn(
            "10 GB",
            self.ask(
                "Həmin variantda TikTok necədir?",
                "PP-02",
                plan={"intent": "faq", "refs": ["PP-02", "HP-01"]},
            ),
        )
        self.assertEqual(self.refs, ["PP-02"])
        self.assertIn("6 dəqiqə", self.ask("012-yə üç dəfə hər biri 61 saniyə zəng etsəm?", "TAR-08"))

    def test_digimax_allowances_and_full_day_debt(self):
        answer = self.ask(
            "Hansı DigiMax kifayət edər, 10 GB yoxsa 25 GB? 650 dəqiqə lazımdır.", "DM-05", "DM-06"
        )
        self.assertTrue(answer.startswith("DigiMax 25 GB tələbinizə çatır."))
        self.assertIn(
            "9 AZN",
            self.ask(
                "DigiMax Günlük yenilənmə gözləyir, D3-ə keçmək neçəyədir?", "TAR-07", "DM-01", "DM-03"
            ),
        )
        self.ask("D7 seçsəm kampaniya qalacaq?", "DM-02", "TAR-04")

    def test_current_tariff_is_distinct_from_an_add_on(self):
        self.ask("Məndə tarif və əlavə paket var, hər biri neçə günlükdür?", "DM-04", "NET-02", "GEN-01")
        self.ask("WhatsApp videozənginə gedir? Dəqiqəni internetə çevirə bilərəm?", "DM-04", "TAR-01")
        self.ask("Əsas tarifi başqa tarif seçmədən dayandırmaq olar?", "GEN-02", "TAR-01")

    def test_legacy_rules_follow_comparison(self):
        self.ask("İstəsən və SuperSən 11 GB arasında nə fərq var?", "OLD-05", "OLD-03")
        self.assertIn("Messenger", self.ask("Yazışma üçün fərq nədir?", "OLD-03", "OLD-05"))
        self.ask("Həmin tarifə qayıtmaq olar?", "OLD-01")

    def test_special_internet_comparisons(self):
        self.ask("Həftəsonu limitsiz və üç saatlıq müqayisəsi", "NET-23", "NET-17")
        self.ask("Bəs 2525-ə Gun yazsam?", "NET-13", "NET-17")
        self.ask("Həftəsonu limitsiz olmasa bir saatlıq necə?", "NET-23", "NET-16")
        self.ask("2525-ə 350 yollamaq da eynidir?", "NET-12", "NET-16")
        self.ask("10 GB Teams günlük paketində Zoom işləyir?", "NET-20", "NET-19")
        self.ask("Dərs üçün olanı bağlamaq üçün STOP yazım?", "NET-22", "NET-29")

    def test_daily_vs_monthly_and_service_change(self):
        answer = self.ask("Yandex Plus iyirmi gün günlük və ya aylıq nə qədərdir?", "YAN-02")
        self.assertIn("1,01 AZN", answer)
        self.ask("SMS ilə necə qoşulum, hesab lazımdır?", "YAN-04", "YAN-05")
        self.ask("Ortada dayandırsam?", "YAN-06")
        self.ask("Kinon abunəsini necə ləğv edim?", "KIN-04")
        self.assertNotIn("YAN-06", self.refs)
        self.assertIsNone(
            resolve_catalogue(
                normalize("Nömrəmi bağlayım"),
                self.account,
                self.refs,
                {"intent": "faq", "refs": ["KIN-04"]},
                self.kb,
            )
        )

    def test_monthly_subsets_and_changed_release_price(self):
        row = self.kb.docs["KIN-05"]
        with patch.dict(row, text=row["text"].replace("3,99", "3,49")):
            answer = self.ask("Aylıq Viju və Premier ayrı, yoxsa Kinon Plus?", "KIN-01", "KIN-05")
            self.assertIn("6,48 AZN", answer)
            self.assertIn("Ayrı seçim 9,42 AZN", answer)
        self.assertNotIn("KIN-06", self.refs)
        self.ask("Hədiyyə 5 GB filmə gedir?", "KIN-02")
        cancel = self.ask("Tətbiqi sildim, abunə necə olsun?", "KIN-04")
        self.assertIn("Stop Kinon Plus", cancel)
        self.assertNotIn("*340#", cancel)

    def test_games_and_provider_scope(self):
        answer = self.ask("Krossvord qalsın, Balans Oyunu bitsin. Birlikdə neçəyədir?", "VAS-03", "VAS-04")
        self.assertIn("60 qəpik", answer)
        self.assertIn("4000", answer)
        self.assertNotIn("7117", answer)
        self.ask("Bütün oyunları necə bağlayım?", "VAS-02")
        self.ask("Şirkətə hansı nömrədən zəng vurum?", "VAS-02", "HP-01")
        self.ask("Təkcə Rusça Danış xidmətini necə saxlayım?", "VAS-12")
        self.ask("Hamısını bir SMS-lə dayandırmaq pulsuzdur?", "VAS-12")
        cancel = self.ask("IVR Radio üçün də həmin SMS keçərlidir?", "VAS-11", "VAS-01", "VAS-12")
        self.assertIn("5555", cancel)
        self.assertNotIn("4017", cancel)

    def test_no_unrelated_or_transactional_override(self):
        plan = {"intent": "compare", "refs": ["PP-02"]}
        for question in (
            "Premium+ 60 və 100 hansıdır? 3 GB al",
            "Həmin variantda TikTok necədir?",
            "Balansımı göstər",
            "Karta pul köçür",
            "DigiMax 5 GB və 10 GB arasındakı fərq",
        ):
            with self.subTest(question=question):
                self.assertIsNone(resolve_catalogue(normalize(question), self.account, [], plan, self.kb))

    def test_comparable_period_and_grants(self):
        self.account["tariff"] = "DM-02"
        reply = self.ask("Cari tarif və DigiMax 3 GB 42 gün üçün neçə manat edir?", "DM-02", "DM-03")
        self.assertIn("6 × 4 AZN = 24 AZN", reply)
        self.assertIn("3 × 8 AZN = 24 AZN", reply)
        reply = self.ask("İkisində cəmi nə qədər GB verilir?", "DM-02", "DM-03")
        self.assertIn("9 GB, 600 dəqiqə, 300 SMS", reply)
        self.assertEqual(self.memory, {"days": 42})
        self.ask("Gənc Ol ilə Azercellim nömrəsinə danışıq?", "GEN-03")
        self.assertIsNone(self.memory)

    def test_cross_family_and_channel_cost(self):
        self.ask("DigiMax 10 GB ilə Premium+ 60 GB fərqi?", "DM-05", "PP-01")
        answer = self.ask("Baha variantın SMS ilə qoşulma haqqı 60 manata sığır?", "PP-01", "PP-03")
        self.assertIn("60,01 AZN", answer)
        self.assertIn("1 qəpik", answer)
        self.assertIn("PP60", answer)
        self.assertNotIn("DM-05", self.refs)

    def test_legacy_and_add_on_deltas(self):
        reply = self.ask("SuperSən 11 və 32 GB fərqi nədir?", "OLD-03")
        self.assertIn("20 AZN və 200 dəqiqə", reply)
        reply = self.ask("12 və 56 GB paket fərqi?", "NET-03", "NET-05")
        self.assertIn("20 AZN", reply)
        self.assertIn("44 GB", reply)

    def test_daily_usage_carries_only_with_education_context(self):
        reply = self.ask("Teams hər gün 9 GB, 12 gün dərsə aylıq çatar?", "NET-20", "NET-21")
        self.assertIn("8 GB çatmır", reply)
        reply = self.ask("11 gün dərsə fərq nə qədərdir?", "NET-20", "NET-21")
        self.assertIn("99 GB", reply)
        self.assertIn("7,70 AZN", reply)
        self.assertEqual(self.memory, {"daily_gb": 9})
        self.ask("Smart TV üçün Kinon kodu nədir?", "KIN-03", "KIN-07")
        self.assertIsNone(self.memory)

    def test_once_daily_and_monthly(self):
        self.assertIn("1,02 AZN", self.ask("MobiClub və 8181 pəhriz mesajı neçəyədir?", "VAS-13"))
        reply = self.ask("Brandsbox qalsın, gündəliyi dayandırım?", "VAS-15", "VAS-13")
        self.assertIn("9858", reply)
        self.assertNotIn("2222", reply)
        self.assertIn("6077", self.ask("Aylıq üzrə dəstək?", "VAS-15"))
        reply = self.ask("ZuniGames və Foto Priz birlikdə günə neçədir?", "VAS-07")
        self.assertIn("0,36 AZN", reply)
