"""Package reference resolution and eligibility are independent of inference."""

import unittest
from unittest.mock import patch

from digicell import dialogue
from tests.test_payments import account, pack


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.user = account(mobile_q=1500)
        self.seq = 0
        mocked = patch.object(dialogue, "confirm")
        self.confirm = mocked.start()
        self.addCleanup(mocked.stop)

    def ask(self, message):
        self.seq += 1
        turn = {"request_id": str(self.seq), "session_id": "test", "message": message}
        return dialogue.respond(turn, self.user, self.state)

    def test_half_of_quoted_volume_changes_quote_request_id(self):
        self.ask("6 GB sifariş ver")
        reply = self.ask("Müddət eyni qalsın. Həcm yarısı olsun, sifarişi belə dəyiş.")
        self.assertEqual(reply["offer"]["gb"], 3)
        self.assertEqual(self.state["pending"]["quote_request_id"], "2")
        self.confirm.assert_not_called()

    def test_explicit_relative_volume_and_unsupported_size(self):
        self.user["packs"] = [pack(53, "NET-09")]
        reply = self.ask("İndiki paketdən 1 GB böyük paket al")
        self.assertEqual(reply["offer"]["gb"], 3)
        self.ask("İndiki paketdən 2 GB böyük paket al")
        self.assertNotIn("pending", self.state)
        self.confirm.assert_not_called()

    def test_corporate_weekly_cannot_be_confirmed(self):
        reply = self.ask("Korporativ nömrəmə həftəlik 2 GB al")
        self.assertIn("NET-09", reply["source_ids"])
        self.assertNotIn("pending", self.state)
        self.ask("Bəli")
        self.confirm.assert_not_called()

    def test_new_total_reserve_vetoes_quote(self):
        self.ask("6 GB al")
        reply = self.ask("Yalnız iki hesabda birlikdə 10 manat qalsın, onda al")
        self.assertIn("2,00 AZN", reply["reply"])
        self.assertNotIn("pending", self.state)
        self.ask("Bəli")
        self.ask("6 GB sifariş ver")
        self.assertNotIn("pending", self.state)
        self.confirm.assert_not_called()

    def test_equal_shares_cannot_override_mobile_first(self):
        self.user = account()
        reply = self.ask("3 GB al, yarısını nömrədən yarısını pulqabımdan götür.")
        self.assertIn("HP-05", reply["source_ids"])
        self.assertNotIn("pending", self.state)
        self.ask("Bəli")
        self.confirm.assert_not_called()

    def test_cost_comparison_without_payment(self):
        reply = self.ask("İki dəfə 3 GB ilə bir dəfə 6 GB arasında qiymət fərqi nədir?")
        self.assertIn("6,00 AZN", reply["reply"])
        self.assertNotIn("pending", self.state)
        self.confirm.assert_not_called()

    def test_side_question_is_not_consent(self):
        self.ask("28 günlük 6 GB əlavə internet qoşmaq istəyirəm. Tarifimi saxlayıram?")
        self.assertEqual(self.state["pending"]["gb"], 6)
        self.ask("Bəlkə sonra alım?")
        self.assertNotIn("pending", self.state)
        self.confirm.assert_not_called()

    def test_no_quote_from_conditional_or_negative(self):
        for text in ("Üç giqa alım?", "6 GB qoşmayın", "3 GB alım, amma yalnız endirim olsa"):
            self.ask(text)
            self.assertNotIn("pending", self.state)
        self.confirm.assert_not_called()
