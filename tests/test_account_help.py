"""Account-specific explanations must stay read-only."""

import unittest
from unittest.mock import patch

from digicell.account_help import account_help
from digicell.dialogue import DOC, KB, respond
from digicell.knowledge import normalize
from tests.test_payments import account


class AccountHelpTests(unittest.TestCase):
    def setUp(self):
        self.a = account()
        self.state = {}
        self.n = 0
        offline = patch.object(KB.ai, "enabled", False)
        offline.start()
        self.addCleanup(offline.stop)
        for action in ("quote", "confirm"):
            guard = patch("digicell.dialogue." + action, side_effect=AssertionError(action))
            guard.start()
            self.addCleanup(guard.stop)

    def ask(self, text, *sources):
        self.n += 1
        turn = dict(message=text, session_id="support", request_id=str(self.n))
        result = respond(turn, self.a, self.state)
        self.assertNotIn("pending", self.state)
        self.assertTrue(set(sources).issubset(result["source_ids"]), result)
        return result["reply"]

    def test_card_code_and_serial_are_separate(self):
        reply = self.ask("Ödəniş kartı yüklənib? 13 rəqəmi bura yazım?", "BAL-05")
        for phrase in ("göndərməyin", "10 rəqəmli", "1003", "0,02"):
            self.assertIn(phrase, reply)
        reply = self.ask("Bəs öz balansımı artırmaq üçün hansı kodu yığım?", "PAY-04")
        for phrase in ("*101*", "*131*", "13 rəqəmli", "#"):
            self.assertIn(phrase, reply)
        for used in (1, 2):
            reply = self.ask(f"Yükləmə kodunu {used} dəfə səhv yığdım, neçə cəhd qaldı?", "PAY-06")
            self.assertIn(f"{3 - used} cəhd", reply)
        reply = self.ask("Kart kodunu üç dəfə səhv yığdım, bloku necə açım?", "PAY-06")
        self.assertIn("24 saat", reply)
        self.assertIn("1001", reply)

    def test_call_price_depends_on_segment_not_minutes(self):
        self.assertIn("10 qəpik", self.ask("Premium deyiləm. *1111-ə 9 dəqiqə danışsam?", "SUP-02"))
        self.assertIn("pulsuz", self.ask("Premium müştəriyəm, *1111-ə zəng neçəyədir?", "SUP-03"))
        self.ask("012 və *1111 üçün ölkədaxili dəqiqə işlənir?", "TAR-08", "SUP-02")

    def test_previous_stop_does_not_imply_another_cancellation(self):
        self.ask("350 MB ilə 1,5 GB var. STOP100 göndərsəm nə silinir?", "NET-15")
        reply = self.ask(
            "O birinin trafiki qalsın, SMS necə yazım ki, yenilənməsin?", "NET-14", "NET-13"
        )
        for phrase in ("MINUS", "24 saat"):
            self.assertIn(phrase, reply)
        self.assertNotIn("STOP100", reply)

    def test_new_payment_has_its_own_validity_period(self):
        self.a = account(line_status="outgoing_blocked", mobile_q=1321)
        for price, days in (("2 manat 99 qəpik", 2), ("3 ₼", 3), ("9,99 AZN", 5), ("1000 qəpik", 10)):
            reply = self.ask(f"{price} yükləsəm xətt neçə gün açıq qalar?", "LINE-03", "PAY-01")
            self.assertIn(f"{days} gün", reply)
            self.assertIn("13,21 AZN", reply)
        self.ask("Asan İmza haqqı 90 günü uzadır?", "LINE-05", "PAY-07")
        self.ask("Pulqabımdan 2 AZN balansıma köçür, sonra paketi qoş.", "HP-01", "LINE-04")

    def test_ambiguous_funding_questions_stay_with_the_payment_policy(self):
        for text in (
            "23 AZN yükləsəm xətt neçə gün açıq qalar?",
            "3 manat və 5 manat yükləsəm xətt neçə gün açıq qalar?",
            "Pulqabıma toxunma, 3 GB al.",
            "Bəli, dediyiniz kimi aktiv edin.",
        ):
            self.assertIsNone(account_help(normalize(text), self.a, ["NET-15", "BAL-05"], DOC))
