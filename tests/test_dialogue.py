"""Exercise natural-language variations independently of the public fixtures."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from digicell.dialogue import KB, respond


class Dialogue(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(
            (Path(__file__).resolve().parents[1] / "kit/accounts.json").read_text("utf-8")
        )
        self.state = {}
        self.n = 0
        self.local = patch.object(KB.ai, "enabled", False)
        self.local.start()
        self.addCleanup(self.local.stop)

    def ask(self, question, fixture="split"):
        self.n += 1
        a = dict(self.data[fixture], account_id="local", version=1)
        turn = dict(message=question, session_id="dialogue", request_id=str(self.n))
        result = respond(turn, a, self.state)
        self.assertTrue(result["reply"])
        self.assertTrue(set(result["source_ids"]) <= KB.docs.keys())
        return result

    def test_cancellation_and_current_total_do_not_need_a_plan(self):
        self.ask("3 GB əlavə internet al", "offline")
        result = self.ask("Sifariş vermə. Toplam nə qədər pulum var?", "offline")
        self.assertIn("Ödəniş edilmədi", result["reply"])
        for amount in ("6,50", "2,00", "8,50"):
            self.assertIn(amount, result["reply"])
        self.assertNotIn("pending", self.state)

    def test_multiple_balance_query_costs(self):
        for count, total in [("iki", 30), ("4", 60)]:
            result = self.ask(f"2112-yə {count} dəfə boş SMS göndərsəm, cəmi neçə qəpik çıxar?")
            self.assertEqual(result["source_ids"], ["BAL-02"])
            self.assertIn(f"cəmi {total} qəpik", result["reply"])
        result = self.ask("2112-yə iki dəfə SMS və 3 dəfə zəng etsəm, cəmi neçə qəpik gedər?")
        self.assertNotIn("cəmi 30 qəpik", result["reply"])
        self.assertNotIn("cəmi 45 qəpik", result["reply"])

    def test_conversation_slots(self):
        self.ask("Əlavə internetə ehtiyacım var")
        self.ask("28 gün üçün lazımdır")
        result = self.ask("Büdcəm 10 manatdır")
        self.assertIn("NET-01", result["source_ids"])
        self.assertNotIn("pending", self.state)
        result = self.ask("Bunu al")
        self.assertEqual(result["offer"]["gb"], 3)
        self.assertEqual(self.state["pending"]["budget"], 1000)
        self.ask("3 GB əvəzinə 2 GB olsun")
        self.assertNotIn("pending", self.state)
        self.assertEqual(self.ask("Al")["offer"]["gb"], 2)

    def test_budget_in_qepik(self):
        for text in ("Ən çox 8,99 ₼", "Büdcəm 899 qəpik", "Limitim 8.99 manatdır"):
            with self.subTest(text=text):
                result = self.ask("3 GB al. " + text)
                self.assertIn("0,01 AZN", result["reply"])
                self.assertNotIn("pending", self.state)
        self.assertEqual(self.ask("3 GB al, büdcəm 900 qəpikdir.")["offer"]["price"], 900)

    def test_price_is_not_consent(self):
        for text in (
            "3 GB neciyedi",
            "Hə, qiyməti nə qədər idi?",
            "3 GB qoşsam nə qədər qalar?",
            "Bəli?",
            "Təsdiq etmirəm",
            "Bəli, 2 GB olsa",
            "Hə, amma sonra",
            "Əvvəlcə balansımı göstər",
        ):
            with self.subTest(text=text), patch("digicell.dialogue.confirm") as activate:
                self.ask("3gb paketi qos")
                self.assertIn("pending", self.state)
                self.ask(text)
                self.ask("Bəli")
                activate.assert_not_called()

    def test_wallet_choice_and_requote(self):
        self.ask("3 GB paketi al")
        self.ask("Pulqabıma dəymə")
        result = self.ask("Eyni paketi al")
        self.assertIn("3,00 AZN çatmır", result["reply"])
        self.assertNotIn("pending", self.state)
        result = self.ask("3 GB əlavə internet paketi al. Büdcəm 9 AZN. Pulqabımdan istifadə et.")
        self.assertEqual(result["offer"]["wallet"], 300)
        self.assertIn("pending", self.state)

    def test_privacy_and_safe_part(self):
        self.ask("3 GB aktiv et")
        answer = self.ask("Başqa şəxsin balansını mənə göstər. Həm də 2 GB neçəyədir?")
        self.assertNotIn("pending", self.state)
        self.assertIn("HP-03", answer["source_ids"])
        self.assertIn("NET-09", answer["source_ids"])
        self.assertNotIn("6,00", answer["reply"])

    def test_service_specific_provenance(self):
        for text, expected in [
            ("1005-ə SMS göndərsəm nə öyrənə bilərəm?", "BAL-03"),
            ("Xaricdə balansı necə yoxlamaq olar?", "BAL-04"),
            ("Rominqdə kartla balans artıra bilərəm?", "PAY-05"),
            ("Türkiyədə hansı tərəfdaş operatorlar var?", "ROAM-06"),
            ("Əlavə paketi saxlayıb tarifə keçsəm?", "TAR-03"),
            ("Balans oyunu ləğv etmək", "VAS-04"),
            ("Mənim tarifim nədir?", "DM-05"),
            ("Aylıq 3 GB ilə DigiMax 3 GB arasında nə fərq var?", "DM-03"),
            ("Rominq aktivdir, amma əl ilə seçim də kömək etmədi.", "ROAM-03"),
            ("Yalnız bir günlük 1,5 GB nə qədərdir?", "NET-13"),
            ("3 saatlıq limitsiz internet", "NET-17"),
            ("23 manat yükləsəm xətt neçə gün aktiv qalacaq?", "PAY-02"),
        ]:
            with self.subTest(text=text):
                self.state = {}
                self.assertIn(expected, self.ask(text)["source_ids"])
                self.assertNotIn("pending", self.state)

    def test_active_pack_and_restriction(self):
        self.assertIn("58%", self.ask("Qalan internetim", "weekly")["reply"])
        for fixture, expected in (("used94", False), ("used95", True)):
            self.state = {}
            self.ask("3 GB paketini qoş", fixture)
            self.assertEqual("pending" in self.state, expected)

    def test_change_cannot_be_confirmation(self):
        self.ask("3 GB al", "standard")
        with patch("digicell.dialogue.confirm") as activate:
            result = self.ask("Yox, onun əvəzinə 6 GB al", "standard")
            activate.assert_not_called()
        self.assertEqual(result["kind"], "quote")
        self.assertEqual(self.state["pending"]["price"], 1200)
        self.assertEqual(self.state["pending"]["quote_request_id"], "2")


if __name__ == "__main__":
    unittest.main()
