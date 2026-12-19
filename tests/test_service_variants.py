"""Spoken follow-ups should preserve the preceding public service only when relevant."""

import unittest
from unittest.mock import patch

from digicell.dialogue import KB, respond
from tests.test_payments import account


class ServiceVariants(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.user = account()
        for guard in (
            patch.object(KB.ai, "enabled", False),
            patch("digicell.dialogue.confirm", side_effect=AssertionError("unexpected charge")),
            patch("digicell.dialogue.quote", side_effect=AssertionError("unexpected quote")),
        ):
            guard.start()
            self.addCleanup(guard.stop)

    def ask(self, text, *codes):
        answer = respond({"message": text}, self.user, self.state)
        self.assertTrue(set(codes).issubset(answer["source_ids"]), answer)
        self.assertNotIn("pending", self.state)
        return answer["reply"]

    def test_support_hours_and_flat_rate_after_comparison(self):
        self.ask("012 ilə *1111 ölkədaxili dəqiqələrə daxildi?", "TAR-08", "SUP-02")
        result = self.ask("İkinciyə gecə zəng etsəm? Premium deyiləm, 20 dəqiqə danışsam?", "SUP-02")
        for text in ("24 saat", "müddətindən asılı olmayaraq", "0,10 AZN"):
            self.assertIn(text, result)
        self.assertNotIn("pulsuz", result)
        self.ask("Ev telefonundan müştəri xidmətinə necə zəng edim?", "SUP-04")

    def test_revised_qr_usage_and_new_subject(self):
        self.ask("eSIM QR-ı yeni cihazda neçə dəfə oxuda bilərəm?", "ESIM-04")
        result = self.ask("Səhv dedim, artıq beşinci skandı. Profili silim?", "ESIM-04", "ESIM-05")
        for text in ("5 dəfə", "silməyin", "aktiv qalmalıdır", "azercellim.com/az/duplicate"):
            self.assertIn(text, result)
        self.ask("Kartın yükləmə kodunu üç dəfə səhv yığdım. Necə açım?", "PAY-06")

    def test_teams_scope_duration_and_new_plan(self):
        result = self.ask("Günlük Təhsil paketində brauzer və PDF də daxildi?", "NET-19", "NET-20")
        self.assertIn("Fayl göndərilməsi paketə daxil deyil", result)
        result = self.ask("Bəs aylıqda neçə giqa verilir, sürəti nədi?", "NET-19", "NET-21")
        for text in ("100 GB", "9,90 AZN", "2 Mbit/s"):
            self.assertIn(text, result)
        self.ask("350 MB günlük əlavə internet neçəyədir?", "NET-12")

    def test_restore_top_up_and_switch_to_another_number(self):
        self.ask("13 rəqəmli kodu üç dəfə səhv yazdım, neçə saat blok olur?", "PAY-06")
        result = self.ask("İndi açdırmaq üçün hara yazım?", "PAY-06")
        self.assertIn("1001", result)
        self.assertIn("0,02 AZN", result)
        self.ask("2112-yə boş SMS neçəyədi?", "BAL-02")
