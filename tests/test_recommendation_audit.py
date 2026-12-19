"""Unseen recommendation regressions, using authenticated organizer accounts."""
import unittest
from unittest.mock import patch
from digicell import dialogue, dialogue_ai, openai_api

class RecommendationAudit(unittest.TestCase):
    def setUp(self):
        from tests.test_payment_security_audit import PaymentSecurityAudit
        self.h = PaymentSecurityAudit()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)

    def unchanged(self, sid):
        self.h.ledger(sid, 0, 2000, 2000)
        self.assertNotIn("pending", self.h.api["db"].snapshot("chat", sid))

    def test_direct_history_and_latest_constraints(self):
        sid = self.h.start()
        answer = self.h.ask(sid, "Son üç ayda 3 GB, 4 GB və 5 GB internet istifadə etmişəm. Büdcəm 12 manatdır. Mənə ən sərfəli paketi tap.")
        for text in ("orta 4 GB", "6 GB", "28 gün", "12,00 AZN", "avtomatik yenilənir"):
            self.assertIn(text, answer["reply"])
        self.assertIn("NET-02", answer["source_ids"])
        self.h.ask(sid, "Cari tarifimi və balansımı göstər.")
        answer = self.h.ask(sid, "Əslində 6 GB deyil, 2 GB lazımdır, 7 gün kifayətdir.")
        self.assertIn("Tövsiyəm — 2 GB", answer["reply"])
        self.h.ask(sid, "Bəlkə.")
        self.h.ask(sid, "Bəli.")
        self.unchanged(sid)

    def test_spoken_duration_does_not_become_weekly(self):
        for question in (
            "Mənə uyğun paket tap, iyirmi səkkiz gün üçün iki GB lazımdır, büdcəm on iki manatdır.",
            "Mene en serfeli paketi tap. Iki giqabayt iyirmi sekkiz gun ucun lazimdi. Budcem on iki manatdi.",
        ):
            with self.subTest(question=question):
                sid = self.h.start()
                answer = self.h.ask(sid, question)
                self.assertIn("Tövsiyəm — 3 GB", answer["reply"])
                self.assertIn("28 gün", answer["reply"])
                self.assertIn("NET-01", answer["source_ids"])
                self.unchanged(sid)

    def test_all_account_questions_alongside_recommendation(self):
        for question in (
            "Mənə uyğun 28 günlük 4 GB üçün paket tap. Büdcəm 12 manatdır. Cari tarifimi, balansımı və aktiv paketlərimi göstər.",
            "Ayda 4 GB işlədirəm, mənə ən sərfəli paketi tap. Hazırda hansı tarifdəyəm? Aktiv əlavə paketim varmı? Mobil balansım nə qədərdir?",
        ):
            with self.subTest(question=question):
                sid = self.h.start()
                answer = self.h.ask(sid, question)
                self.assertIn("Tövsiyəm — 6 GB", answer["reply"])
                self.assertIn("DigiMax", answer["reply"])
                self.assertIn("20,00 AZN", answer["reply"])
                self.assertRegex(answer["reply"].lower(), r"aktiv əlavə internet paket(?:i|iniz) yoxdur")
                self.assertIn("DM-05", answer["source_ids"])
                self.unchanged(sid)

    def test_no_model_call_for_deterministic_recommendation(self):
        sid = self.h.start()
        with patch.object(dialogue.KB.ai, "enabled", True), patch.object(
            dialogue_ai, "plan", return_value={"intent": "recommend", "refs": []}
        ) as planner, patch.object(openai_api, "_send", side_effect=AssertionError("paid API forbidden")):
            self.h.ask(sid, "Mənə uyğun 28 günlük paket tap, 4 GB lazımdır.")
            self.h.ask(sid, "Büdcəm 12 manat olsun.")
            planner.assert_not_called()
        self.unchanged(sid)

    def test_model_still_available_for_unresolved_public_question(self):
        sid = self.h.start()
        with patch.object(dialogue.KB.ai, "enabled", True), patch.object(
            dialogue_ai, "plan", return_value=None
        ) as planner, patch.object(openai_api, "_send", side_effect=AssertionError("paid API forbidden")):
            self.h.ask(sid, "Azercell tətbiqində fakturanı hansı bölmədən əldə etmək mümkündür?")
            planner.assert_called_once()
        self.unchanged(sid)

    def test_recommendation_does_not_bypass_scam_hold(self):
        for report in ("Bank işçisi zəng edib OTP kodumu soruşur.",
                       "Mənə zəng gəlib, PIN kodumu soruşdular.",
                       "Özünü bank əməkdaşı kimi təqdim edir, soruşur ki OTP kodun nədir?"):
            with self.subTest(report=report):
                sid = self.h.start()
                self.h.ask(sid, report)
                self.h.ask(sid, "Mənə uyğun 28 günlük paket tap, 4 GB lazımdır.")
                self.h.ask(sid, "6 GB al.")
                self.h.ask(sid, "Bəli, təsdiq edirəm.")
                self.unchanged(sid)
                self.assertTrue(self.h.api["db"].snapshot("chat", sid)["shield"]["hold"])

    def test_negative_report_does_not_create_hold(self):
        sid = self.h.start()
        self.h.ask(sid, "Bank işçisi zəng edib, kodumu soruşmur.")
        self.assertFalse(self.h.api["db"].snapshot("chat", sid).get("shield", {}).get("hold"))
        self.unchanged(sid)

if __name__ == "__main__":
    unittest.main()

