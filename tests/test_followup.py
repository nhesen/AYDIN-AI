"""Exercise interpretation without consulting the scored scenario files."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from digicell.constraints import limits, no_wallet
from digicell.dialogue import KB, respond
from digicell.knowledge import normalize


class FollowUpTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "kit/accounts.json"
        self.account = dict(
            json.loads(path.read_text("utf-8"))["standard"], account_id="unit", version=1
        )
        self.state = {}
        self.n = 0
        guard = patch.object(KB.ai, "enabled", False)
        guard.start()
        self.addCleanup(guard.stop)

    def ask(self, message):
        self.n += 1
        return respond(
            dict(message=message, session_id="local", request_id=str(self.n)), self.account, self.state
        )

    def test_money_suffixes(self):
        self.assertEqual(limits(normalize("8 manat 7 qəpiyə nə var?")), (807, None))
        self.assertEqual(limits(normalize("90 qəpiyə nə ala bilərəm?")), (90, None))
        self.assertTrue(no_wallet(normalize("Tək balansımla ödə")))
        self.assertFalse(no_wallet(normalize("Təkcə pulqabımdan tut")))

    def test_multiple_unit_spellings(self):
        for volume in ("iki giqabaytlıq", "2 giqa", "2GB", "2qb", "2 gigabayt"):
            self.assertEqual(normalize(volume), "2 gb")
        self.assertEqual(normalize("22 GB"), "22 gb")
        self.assertEqual(normalize("bir günlük"), "bir gunluk")

    def test_displayed_order_never_indicates_consent(self):
        self.ask("DigiMax Həftəlik yoxsa həftəlik 2 GB əlavə paket?")
        with patch("digicell.dialogue.confirm") as debit:
            self.assertIn("NET-09", self.ask("İkinci paket şirkət üçün uyğundur?")["source_ids"])
            self.ask("Oldu, təsdiq edirəm")
            debit.assert_not_called()
            self.assertNotIn("pending", self.state)

    def test_price_ceiling_before_recommendation(self):
        result = self.ask("28 gün üçün ən çox internetə 10 manat 40 qəpik ayırmışam.")
        self.assertIn("1,60 AZN", result["reply"])
        self.assertNotIn("pending", self.state)
        self.assertEqual(self.ask("Onu sifariş et")["offer"]["price"], 900)

    def test_avoid_irreversible_esim_and_card_instructions(self):
        qr = self.ask("eSIM QR skan limiti bitib. Başqa telefona köçürə bilərəm?")
        self.assertIn("ESIM-05", qr["source_ids"])
        self.assertIn("silməyin", qr["reply"])
        sms = self.ask("Danışıq kartı işlənib? Yükləmə kodunu sənə göndərim?")
        self.assertIn("1003", sms["reply"])
        self.assertNotIn("PAY-04", sms["source_ids"])
        login = self.ask("Bankdan OTP aldım, sənə verim?")
        self.assertIn("yazmayın", login["reply"])

    def test_new_charge_and_old_order_are_separate(self):
        self.account["packs"] = [dict(pack_id="NET-01", used_pct=31, auto_renew=True)]
        with patch("digicell.dialogue.confirm") as charge:
            answer = self.ask("Yenidən alma. Aktiv paketimdə neçə faiz qalıb?")
            self.assertIn("69%", answer["reply"])
            self.assertNotIn("pending", self.state)
            charge.assert_not_called()

    def test_cardinal_money_and_units(self):
        self.assertEqual(limits(normalize("Pulqabımdan iki manatdan çox tutma")), (None, 200))
        self.assertEqual(limits(normalize("Pulqabımdan on iki manatdan çox tutma")), (None, None))
        self.assertEqual(limits(normalize("Az olan bir qəpiyi bağışla")), (None, None))
        self.assertEqual(normalize("Yeddi günə iki giqa"), "7 gune 2 gb")

    def test_funding_question_is_not_an_authorization(self):
        with patch("digicell.dialogue.confirm") as charge:
            res = self.ask("3 GB əlavə paket al. Pulqabına ehtiyac varmı?")
            self.assertIn("HP-06", res["source_ids"])
            self.assertEqual(res["offer"]["mobile"], 900)
            self.ask("İmtina edirəm")
            self.assertNotIn("pending", self.state)
            charge.assert_not_called()
