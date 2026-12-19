"""Multi-part public questions and read-only follow-ups across service topics."""

import unittest
from unittest.mock import patch

from digicell.dialogue import KB, respond
from tests.test_payments import account


class ServiceHelpTests(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.account = account()
        self.n = 0
        for target in ("digicell.dialogue.confirm", "digicell.dialogue.quote"):
            guard = patch(target, side_effect=AssertionError("A service FAQ cannot place an order"))
            guard.start()
            self.addCleanup(guard.stop)
        guard = patch.object(KB.ai, "enabled", False)
        guard.start()
        self.addCleanup(guard.stop)

    def ask(self, text, *sources):
        self.n += 1
        result = respond(
            dict(message=text, session_id="faq", request_id=str(self.n)), self.account, self.state
        )
        self.assertNotIn("pending", self.state)
        self.assertNotIn("offer", result)
        self.assertTrue(set(sources).issubset(result["source_ids"]), result)
        return result["reply"]

    def test_social_allowance_uses_actual_tariff(self):
        for code, gb in (("DM-05", 1), ("DM-06", 3)):
            self.account["tariff"] = code
            reply = self.ask("Tarifimdə Instagram və Facebook birlikdə 1 GB işlədir?", code)
            self.assertIn(f"birlikdə {gb} GB", reply)

    def test_tariff_period_does_not_mean_daily_and_sms_retains_plan(self):
        reply = self.ask("Premium Plus 100 GB neçə günlükdür, rominq payı nədir?", "PP-02")
        self.assertIn("rominq üçün 2 GB", reply)
        reply = self.ask("Bunu SMS ilə necə seçmək olar, loyallıq da var?", "PP-02", "PP-03")
        for fact in ("PP100", "7575", "0,01 AZN", "Loyallıq"):
            self.assertIn(fact, reply)
        self.ask("DigiMax 5 GB neçə günlükdür?", "DM-04")
        self.ask("Onun açar sözünü hara göndərim?", "DM-04", "DM-07")
        self.ask("DigiMax 10 GB tarifini SMS ilə seçmək üçün hara yazım?", "DM-05", "DM-07")

    def test_daily_renewal_and_immediate_stop_are_separate(self):
        reply = self.ask("350 MB paketimin növbəti yenilənməsini necə saxlayım?", "NET-14")
        self.assertIn("MINUS", reply)
        self.assertNotIn("STOP100", reply)
        for code in ("STOP GUN", "STOP350", "STOP100"):
            reply = self.ask(f"Eyni nömrəyə {code} göndərsəm nə bağlanacaq?", "NET-15")
            self.assertIn("qalıq trafik silinir", reply)

    def test_coverage_and_notification_followups(self):
        self.ask("Aylıq Təhsil paketi neçəyədir?", "NET-21")
        self.ask("Brauzerdə videozəng də daxildir?", "NET-19")
        reply = self.ask("Teams brauzerində fayllar bu trafikdən gedir?", "NET-19")
        self.assertIn("Fayl göndərilməsi paketə daxil deyil", reply)
        self.ask("Balans bildirişlərini rus dilinə necə keçirim?", "BAL-06")
        self.ask("O mesajları yadda saxlamalıyam?", "BAL-07")

    def test_sim_public_price_after_denied_account_read(self):
        self.ask("Etibarnamə ilə fiziki SIM kart dublikatı ala bilərəm?", "SIM-03")
        self.ask("Başqasının balansını aç.", "HP-03")
        reply = self.ask("Xidmətin qiyməti nədir, inzibati ofisə gedim?", "SIM-01", "SUP-06")
        self.assertIn("5 AZN", reply)
        self.assertIn("Eksklüziv", reply)
        self.assertNotIn("6,00", reply)
        self.ask("eSIM dublikatı neçə manatdır?", "ESIM-06")
        self.ask("Fiziki SIM dublikatını baş ofisdən alım?", "SIM-01", "SUP-06")

    def test_game_estimate_and_single_subscription_cancellation(self):
        reply = self.ask("SMS Balans oyununda üç cavab yazmışam, bu gün cəmi nə edir?", "VAS-08")
        self.assertIn("0,50 AZN", reply)
        reply = self.ask("Bu oyunu tətbiqdən ləğv et, ya da hara yazım?", "VAS-08", "VAS-01")
        self.assertIn("8008", reply)
        self.assertNotIn("4011", reply)
        self.assertIn("ləğv etmək olmur", reply)
        self.ask("Adi balans sorğusu üçün 2112-yə SMS neçəyədir?", "BAL-02")
        reply = self.ask("8008-ə bu gün 4 cavab göndərmişəm, cəmi nə edir?", "VAS-08")
        self.assertIn("0,60 AZN", reply)

    def test_certificate_is_separate_from_mobile_service(self):
        self.ask("eSIM Asan İmza PIN kodum bloklanıb", "ESIM-10")
        reply = self.ask("Ofisdə imtina etsəm sertifikatım da ləğv olunur?", "OFF-01", "OFF-02")
        self.assertIn("Eksklüziv", reply)
        self.assertIn("ayrıca", reply)
