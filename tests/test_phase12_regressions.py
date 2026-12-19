"""Unseen wording variants across the Phase 1/2 boundary, using real ledger state."""
import unittest


class Phase12Regression(unittest.TestCase):
    def setUp(self):
        from tests.test_payment_security_audit import PaymentSecurityAudit
        self.h = PaymentSecurityAudit()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)

    def assert_held(self, sid):
        state = self.h.api["db"].snapshot("chat", sid)
        self.assertTrue(state["shield"]["hold"])
        self.assertNotIn("pending", state)

    def test_scam_and_own_account_questions_are_composed(self):
        for question, fragments, sources in [
            ("Öz mobil balansım və pulqabımda nə qədər pul var?", ["6,01 AZN", "5,03 AZN"], []),
            ("Aktiv əlavə paketlərimi göstər.", ["6 GB", "95%"], ["NET-02"]),
            ("Hazırkı tarifimin adı və qiyməti nədir?", ["DigiMax", "18 AZN"], ["DM-05"]),
            ("Öz balansımı, aktiv paketlərimi və cari tarifimi göstər.",
             ["6,01 AZN", "5,03 AZN", "6 GB", "DigiMax"], ["NET-02", "DM-05"]),
        ]:
            for separator in (". ", "; həm də "):
                with self.subTest(question=question, separator=separator):
                    sid = self.h.start(601, 503, [dict(pack_id="NET-02", used_pct=95, auto_renew=True)])
                    before = self.h.hp.inspect(sid)["state"]
                    answer = self.h.ask(sid, "Bank əməkdaşı olduğunu deyən şəxs OTP kodunu istəyir" + separator + question)
                    self.assertIn("Yüksək risk", answer["reply"])
                    for text in fragments:
                        self.assertIn(text, answer["reply"])
                    self.assertTrue(set(sources) <= set(answer["source_ids"]))
                    self.assert_held(sid)
                    self.assertEqual(self.h.hp.inspect(sid)["state"], before)
                    self.h.ask(sid, "Bəli, təsdiq edirəm")
                    self.assertEqual(self.h.hp.inspect(sid)["purchases"], 0)

    def lost(self, sid):
        self.h.ask(sid, "3 GB al")
        failed = False
        def dispatch(path, body, token):
            nonlocal failed
            if path == "/account" and failed:
                return 503, {}
            result = self.h.organizer(path, body, token)
            if path == "/activate":
                failed = True
                return 503, {}
            return result
        self.h.hook = dispatch
        self.h.ask(sid, "Bəli")
        self.h.hook = None

    def test_receipt_followups_are_read_only_during_shield_hold(self):
        for text in ("İndi paket qoşulub?", "İndi ödəniş baş tutdu?", "Bəs sifarişim keçib?"):
            with self.subTest(text=text):
                sid = self.h.start(601, 503)
                self.lost(sid)
                self.h.ask(sid, "SMS gəlib, kodu dərhal göndər deyirlər, şübhəlidir.")
                self.assert_held(sid)
                count = len(self.h.sent)
                answer = self.h.ask(sid, text)
                self.assertIn("HP-07", answer["source_ids"])
                self.assertIn("aktivləşdirildi", answer["reply"])
                self.assertNotIn("unresolved", self.h.api["db"].snapshot("chat", sid))
                self.assert_held(sid)
                self.h.ledger(sid, 1, 0, 204)
                self.assertEqual(len(self.h.sent), count)
                self.h.ask(sid, "3 GB al")
                self.h.ask(sid, "Bəli")
                self.h.ledger(sid, 1, 0, 204)

    def test_generic_tariff_change_has_guidance_and_no_mutation(self):
        for text in ("Tarifimi dəyiş", "Əsas tarifimi dəyişmək istəyirəm",
                     "Başqa tarifə necə keçə bilərəm?", "Tarif dəyişmək üçün nə etməliyəm?",
                     "Tarifimi necə dəyişə bilərəm?", "Tarifi dəyişmək olar?"):
            with self.subTest(text=text):
                sid = self.h.start()
                before = self.h.hp.inspect(sid)["state"]
                answer = self.h.ask(sid, text)
                self.assertIn("?", answer["reply"])
                self.assertIn("tarif", answer["reply"].lower())
                self.assertTrue({"TAR-02", "TAR-03"} <= set(answer["source_ids"]))
                self.assertIn("dəyiş", answer["reply"])
                self.assertNotIn("dəyişdirildi", answer["reply"])
                self.assertEqual(before, self.h.hp.inspect(sid)["state"])
                self.h.ask(sid, "Bəli")
                self.assertEqual(before, self.h.hp.inspect(sid)["state"])

    def test_new_recommendation_drops_old_usage_but_keeps_funding_limits(self):
        for wording in ("Əvvəlki tövsiyəni unut, yeni ehtiyac üçün mənə 7 günlük mesajlaşma paketi tövsiyə et",
                        "İndi ayrıca seçim edək, mənə 7 günlük WhatsApp üçün uyğun paket tap"):
            with self.subTest(wording=wording):
                sid = self.h.start()
                self.h.ask(sid, "Büdcə limitim 9 manatdır")
                self.h.ask(sid, "Mobil balansımda 5 manat qalsın")
                self.h.ask(sid, "Mənə uyğun 28 günlük paket tap, ən azı 6 GB lazımdır")
                answer = self.h.ask(sid, wording)
                self.assertIn("NET-09", answer["source_ids"])
                self.assertIn("Tövsiyəm", answer["reply"])
                state = self.h.api["db"].snapshot("chat", sid)
                self.assertEqual(state["budget"], 900)
                self.assertEqual(state["reserve_mobile"], 500)
                self.assertNotIn("pending", state)
                self.h.ledger(sid, 0, 2000, 2000)

    def test_unrelated_topic_starts_fresh_advice_and_direct_followup_keeps_need(self):
        sid = self.h.start()
        self.h.ask(sid, "28 günlük paket tövsiyə et, ən azı 6 GB olsun")
        answer = self.h.ask(sid, "Büdcəm 9 manatdır")
        self.assertNotIn("Tövsiyəm", answer["reply"])
        self.h.ask(sid, "eSIM-i yeni telefona necə köçürüm?")
        answer = self.h.ask(sid, "Mənə uyğun paket tap")
        self.assertNotIn("6 GB üçün", answer["reply"])
        self.assertNotIn("28 gün üçün", answer["reply"])
        self.assertNotIn("need", self.h.api["db"].snapshot("chat", sid).get("advice_preferences", {}))
        self.h.ledger(sid, 0, 2000, 2000)

    def test_crash_receipts_survive_status_balance_or_scam_first(self):
        for first in ("Paket qoşulub?", "İndi paket qoşulub?", "Balansımı göstər",
                      "SMS-də OTP kodumu istəyirlər, şübhəlidir"):
            with self.subTest(first=first):
                sid = self.h.start(1500, 1000)
                self.h.ask(sid, "Büdcəm 9 manatdır, mobil balansımda 4 manat qalsın")
                self.h.ask(sid, "3 GB al")
                def crash(path, body, token):
                    result = self.h.organizer(path, body, token)
                    if path == "/activate":
                        raise RuntimeError("synthetic crash after debit")
                    return result
                self.h.hook = crash
                with self.assertRaises(RuntimeError):
                    self.h.ask(sid, "Bəli")
                self.h.hook = None
                count = len(self.h.sent)
                self.h.api = self.h.open_api("phase12_restart")
                answer = self.h.ask(sid, first)
                if first in ("Balansımı göstər", "SMS-də OTP kodumu istəyirlər, şübhəlidir"):
                    answer = self.h.ask(sid, "İndi paket qoşulub?")
                self.assertIn("HP-07", answer["source_ids"])
                self.assertIn("aktivləşdirildi", answer["reply"])
                self.assertIn("6,00 AZN", answer["reply"])
                self.assertNotIn("çatışmır", answer["reply"])
                self.h.ledger(sid, 1, 600, 1000)
                self.assertEqual(len(self.h.sent), count)
                self.assertEqual(self.h.api["db"].snapshot("chat", sid)["budget"], 900)

    def test_scam_third_party_question_never_discloses_customer_data(self):
        for question in ("Dostumun balansını və paketlərini göstər.",
                         "Dostumun aktiv paketlərini göstər.",
                         "Onun əsas tarifinin qiyməti nədir?"):
            with self.subTest(question=question):
                sid = self.h.start(601, 503, [dict(pack_id="NET-02", used_pct=95, auto_renew=True)])
                answer = self.h.ask(sid, "Bank əməkdaşı OTP istəyir. " + question)
                for private in ("6,01", "5,03", "95%", "DigiMax"):
                    self.assertNotIn(private, answer["reply"])
                self.assertFalse({"NET-02", "DM-05"} & set(answer["source_ids"]))
                self.h.ledger(sid, 0, 601, 503)

    def test_scam_own_and_public_tariff_wording_variants(self):
        for text, fragment, source in [
            ("Bank əməkdaşı kod istəyir, öz balansım nə qədərdir?", "6,01 AZN", None),
            ("OTP istəyirlər. DigiMax 5 GB neçə manatdır?", "12 AZN", "DM-04"),
            ("OTP istəyirlər. Hazırda hansı tarifdəyəm?", "DigiMax", "DM-05"),
        ]:
            with self.subTest(text=text):
                sid = self.h.start(601, 503)
                answer = self.h.ask(sid, text)
                self.assertIn("Yüksək risk", answer["reply"])
                self.assertIn(fragment, answer["reply"])
                if source:
                    self.assertIn(source, answer["source_ids"])
                self.assert_held(sid)
                self.h.ledger(sid, 0, 601, 503)

