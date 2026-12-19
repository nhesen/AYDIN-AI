"""New authored dialogues, checked against the release facts, not its example answers."""
import unittest
from unittest.mock import patch
from digicell import dialogue as d, shield
from tests.test_payments import account, turn, pack


class AccuracyDialogues(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.user = account(mobile_q=1500, wallet_q=2000, packs=[pack(95)])
        self.enterContext(patch.object(d.KB.ai, "enabled", False))
        self.enterContext(patch.object(d, "confirm", side_effect=AssertionError("unexpected payment")))
        self.number = 0

    def ask(self, text):
        self.number += 1
        r = d.respond(dict(turn(str(self.number)), message=text), self.user, self.state)
        self.assertTrue(set(r["source_ids"]) <= set(d.DOC))
        return r

    def test_rate_has_units(self):
        for text, expected in [
            ("28 gün üçün, gündə 1 GB işlədirəm", "28 GB"),
            ("Həftədə 3 GB istifadə edirəm, 28 günlük olsun", "12 GB"),
        ]:
            with self.subTest(text=text):
                self.state = {}
                self.ask("Mənə uyğun paket tap")
                r = self.ask(text)
                self.assertNotIn("Tövsiyəm", r["reply"])
                self.assertIn(expected, r["reply"])
                self.assertNotIn("pending", self.state)

    def test_advice_remembers_requirements_not_last_choice(self):
        self.ask("Mənə 28 günlük paket tövsiyə et")
        self.ask("Əsasən WhatsApp yazışmaları, büdcəm 10 manatdır")
        r = self.ask("İndi büdcəmi 13 manata qaldırdım, çox video izləyirəm")
        self.assertIn("NET-02", r["source_ids"])
        self.assertIn("28 gün", r["reply"])
        self.assertNotIn("pending", self.state)

    def test_contradictory_dates_and_historical_volume(self):
        r = self.ask("Mənə uyğun 7 günlük paket tap, amma müddəti 28 gün olsun")
        self.assertNotIn("Tövsiyəm", r["reply"])
        self.assertIn("?", r["reply"])
        self.state = {}
        self.ask("Mənə uyğun paket tap")
        r = self.ask("Son ay 3 GB işlətmişəm, indi 6 GB istəyirəm")
        self.assertIn("NET-02", r["source_ids"])
        self.assertNotIn("orta 4", r["reply"])

    def test_renewal_refusal_is_a_requirement(self):
        r = self.ask("Mənə 28 günlük, avtomatik yenilənməyən paket tövsiyə et")
        self.assertNotIn("Tövsiyəm", r["reply"])
        self.assertIn("GEN-02", r["source_ids"])
        self.assertIn("NET-07", r["source_ids"])
        self.assertNotIn("pending", self.state)

    def test_care_preserves_budget_and_answers_other_question(self):
        r = self.ask("İnternetim işləmir, balansımda nə qədər pul var?")
        self.assertIn("15,00 AZN", r["reply"])
        self.assertIn("şəbəkə", r["reply"])
        self.state = {}
        r = self.ask("wifi ilə işləyirəm, mobil internetim azalır. 3 GB əlavə paket neçə manatdır?")
        self.assertIn("NET-01", r["source_ids"])
        self.assertIn("9,00 AZN", r["reply"])
        self.state = {}
        self.ask("İnternetim işləmir, büdcəmi 4 manatla məhdudlaşdır")
        self.assertEqual(self.state.get("budget"), 400)
        r = self.ask("28 günlük 3 GB al")
        self.assertNotIn("pending", self.state)
        self.assertIn("aşır", r["reply"])

    def test_shield_keeps_service_questions_available(self):
        self.ask("SMS gəlib, şübhəlidir, OTP istəyirlər")
        r = self.ask("İndi DigiMax 3 GB tarifinin müddəti nə qədərdir?")
        self.assertIn("DM-03", r["source_ids"])
        self.assertIn("14 gün", r["reply"])
        self.assertTrue(self.state["shield"]["hold"])
        r = self.ask("Operatorun nömrəsi neçədir?")
        self.assertIn("*1111", r["reply"])
        r = self.ask("3 GB al")
        self.assertNotIn("pending", self.state)

    def test_tariff_change_and_addon_are_distinct(self):
        r = self.ask("DigiMax 5 GB-yə necə keçim və əvvəlki bonuslarım qalacaq?")
        self.assertTrue({"DM-04", "DM-07", "TAR-02"} <= set(r["source_ids"]))
        self.assertIn("7575", r["reply"])
        self.assertIn("silinir", r["reply"])
        self.ask("Bəs əlavə 3 GB?")
        r = self.ask("Tarifimi dəyişməyəcək də?")
        self.assertIn("GEN-01", r["source_ids"])
        self.assertIn("tələb olunmur", r["reply"])

    def test_cancellation_correction_keeps_intent(self):
        self.ask("Əlavə 3 GB paketimin yenilənməsini dayandırım, qalığı işlədim")
        r = self.ask("Həftəlikdən danışıram")
        self.assertIn("NET-10", r["source_ids"])
        self.assertIn("2000-", r["reply"])
        self.assertNotIn("pending", self.state)


    def test_mixed_fraud_report_does_not_hide_public_price(self):
        r = self.ask("OTP istəyən SMS şübhəlidir. 6 GB əlavə internet paketi neçə manatdır?")
        self.assertIn("Yüksək risk", r["reply"])
        self.assertIn("12,00 AZN", r["reply"])
        self.assertIn("NET-02", r["source_ids"])
        self.assertTrue(self.state["shield"]["hold"])

    def test_budget_reduction_does_not_erase_usage_requirement(self):
        self.ask("Mənə uyğun 28 günlük paket tap, ən azı 6 GB lazımdır")
        r = self.ask("Büdcəmi 9 manat et")
        self.assertNotIn("Tövsiyəm", r["reply"])
        self.assertIn("aşır", r["reply"])
        r = self.ask("Həcm tələbi 3 GB olsun")
        self.assertIn("NET-01", r["source_ids"])


    def test_small_spelling_errors_and_activation_issue(self):
        r = self.ask("İntenetim işləmr")
        self.assertIn("şəbəkə", r["reply"])
        self.state = {}
        self.ask("3 GB əlavə internet al")
        r = self.ask("Paketin kodu qəbul olunmur, nə edim?")
        self.assertIn("xəta", r["reply"])
        self.assertIn("SUP-01", r["source_ids"])
        self.assertNotIn("pending", self.state)

    def test_social_call_scope_is_not_invented(self):
        self.ask("DigiMax 10 GB-də Instagram pulsuzdur?")
        r = self.ask("WhatsApp videozəngləri necə?")
        self.assertIn("göstərilmir", r["reply"])
        self.assertIn("DM-05", r["source_ids"])
        self.assertIn("SUP-01", r["source_ids"])

    def test_renewal_requirement_survives_budget_change(self):
        self.ask("Mənə 28 günlük, avtomatik yenilənməyən paket tövsiyə et")
        r = self.ask("Büdcəm 13 manatdır")
        self.assertIn("GEN-02", r["source_ids"])
        self.ask("3 GB al")
        self.assertNotIn("pending", self.state)
        self.ask("Avtomatik yenilənməyə razıyam, 3 GB al")
        self.assertIn("pending", self.state)

