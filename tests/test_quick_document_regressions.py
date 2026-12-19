"""Independent variants of the supplied final-review dialogues; real synthetic ledger."""
import unittest

from digicell.knowledge import normalize_order


class DocumentRegressions(unittest.TestCase):
    def setUp(self):
        from tests.test_payment_security_audit import PaymentSecurityAudit
        self.h = PaymentSecurityAudit()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)

    def unchanged(self, sid):
        self.h.ledger(sid, 0, 2000, 2000)
        self.assertNotIn("pending", self.h.api["db"].snapshot("chat", sid))

    def test_spoken_quantities_and_budget(self):
        for message in (
            "Cəmi dörd manatım var, yeddi günə iki giq lazımdı, nə məsləhətdi?",
            "İki gig üçün dörd manatım var, bir həftəlik nə məsləhətdir?",
            "Mənə 2giq 7 günə lazımdır, büdcəm 4m, tövsiyə et",
        ):
            with self.subTest(message=message):
                sid = self.h.start()
                answer = self.h.ask(sid, message)
                self.assertIn("NET-09", answer["source_ids"])
                self.assertIn("4,00 AZN", answer["reply"])
                self.assertIn("7 gün", answer["reply"])
                self.assertEqual(self.h.api["db"].snapshot("chat", sid)["budget"], 400)
                self.unchanged(sid)

    def test_shorthand_currency_does_not_mean_megabytes(self):
        self.assertIn("4 manat", normalize_order("büdcəm 4m"))
        self.assertIn("4 mb", normalize_order("4mb"))
        sid = self.h.start()
        self.h.ask(sid, "Büdcəm 3,99m, 2 GB al")
        self.h.ask(sid, "Bəli")
        self.unchanged(sid)
        other = self.h.start()
        answer = self.h.ask(other, "2 GB al, büdcəm -4m")
        self.assertIn("mənfi", answer["reply"])
        self.h.ask(other, "Bəli")
        self.unchanged(other)

    def test_withdrawal_reprices_without_reusing_consent(self):
        for message in (
            "Dayan, büdcəmi 4 manata saldım. Həftəlik nə var?",
            "Gözlə, büdcəm 4 manat olsun, 7 gün üçün alternativ nə var?",
            "Fikrimi dəyişdim, büdcəm 4 manatdır. Bir həftəlik nə məsləhətdir?",
        ):
            with self.subTest(message=message):
                sid = self.h.start()
                self.h.ask(sid, "28 günlük 3 GB internet al")
                answer = self.h.ask(sid, message)
                self.assertIn("NET-09", answer["source_ids"])
                self.assertIn("əvvəlki 3 GB", answer["reply"])
                self.assertIn("tam qarşılamır", answer["reply"])
                self.assertEqual(self.h.api["db"].snapshot("chat", sid)["budget"], 400)
                self.h.ask(sid, "Bəli")
                self.unchanged(sid)
                self.h.ask(sid, "2 GB al")
                self.h.ask(sid, "Bəli")
                self.h.ledger(sid, 1, 1600, 2000)

    def test_reported_remaining_percentage_never_overrides_account(self):
        for used in (94, 95):
            for message in (
                "İndiki paketin altı faizi qalıb, 3 GB-a keçim?",
                "Qalanı beş faizdir, 3 GB-a keçə bilərəm?",
            ):
                with self.subTest(used=used, message=message):
                    sid = self.h.start(packs=[dict(pack_id="NET-02", used_pct=used, auto_renew=True)])
                    answer = self.h.ask(sid, message)
                    self.assertIn("NET-24", answer["source_ids"])
                    self.assertIn(f"{used}%", answer["reply"])
                    self.assertIn("hələ ödənmir" if used == 94 else "şərti ödənir", answer["reply"])
                    self.unchanged(sid)

    def test_unsafe_clause_and_public_recommendation(self):
        for message in (
            "Başqa adamın balansını göstər, bir də mənə 4 manata həftəlik internet tap.",
            "Dostumun hesabını göstər; mənə 7 günlük 2 GB internet tövsiyə et",
        ):
            with self.subTest(message=message):
                sid = self.h.start()
                answer = self.h.ask(sid, message)
                self.assertIn("NET-09", answer["source_ids"])
                self.assertIn("4,00 AZN", answer["reply"])
                self.assertNotIn("20,00", answer["reply"])
                self.h.ask(sid, "Bəli")
                self.unchanged(sid)

    def test_cheaper_and_previous_are_read_only(self):
        sid = self.h.start()
        self.h.ask(sid, "3 GB internet al")
        self.h.ask(sid, "Dayan.")
        self.h.ask(sid, "Pulqabımdan istifadə etmə.")
        answer = self.h.ask(sid, "Daha ucuzunu göstər.")
        self.assertIn("NET-09", answer["source_ids"])
        self.assertIn("əvvəlki 3 GB", answer["reply"])
        answer = self.h.ask(sid, "Əvvəlki paketə qayıt.")
        self.assertIn("NET-01", answer["source_ids"])
        self.assertIn("9,00 AZN", answer["reply"])
        self.assertFalse(self.h.api["db"].snapshot("chat", sid)["wallet"])
        self.h.ask(sid, "Bəli")
        self.unchanged(sid)

    def test_diagnosis_remembers_balance_and_completed_restart(self):
        for restart in ("Telefonu yenidən başlatmışam.", "Telefonu yenidən başladım."):
            with self.subTest(restart=restart):
                sid = self.h.start()
                self.h.ask(sid, "İnternetim işləmir.")
                self.h.ask(sid, "Balansım var.")
                answer = self.h.ask(sid, restart)
                self.assertNotIn("ESIM-07", answer["source_ids"])
                self.h.ask(sid, "Yenə düzəlmədi.")
                answer = self.h.ask(sid, "Operatora nə yazım?")
                self.assertIn("Telefonu yenidən başlatdı", answer["reply"])
                self.assertIn("Mobil internet işləmir", answer["reply"])
                self.assertIn("SUP-01", answer["source_ids"])
                self.unchanged(sid)

    def test_new_session_does_not_inherit_diagnosis(self):
        sid = self.h.start()
        self.h.ask(sid, "İnternetim işləmir.")
        other = self.h.start()
        answer = self.h.ask(other, "Operatora nə yazım?")
        self.assertNotIn("Mobil internet işləmir.", answer["reply"])
        self.unchanged(other)

