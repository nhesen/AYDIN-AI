"""Keep mixed and conditional questions accurate without provider capacity."""

import unittest
from unittest.mock import patch

from digicell import dialogue
from tests.test_payments import account


class FallbackContextTests(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.a = account(line_status="outgoing_blocked", mobile_q=1573)
        self.n = 0
        for guard in (
            patch.object(dialogue.KB.ai, "enabled", False),
            patch.object(dialogue, "quote", side_effect=AssertionError("unexpected quote")),
            patch.object(dialogue, "confirm", side_effect=AssertionError("unexpected payment")),
        ):
            guard.start()
            self.addCleanup(guard.stop)

    def ask(self, message):
        self.n += 1
        result = dialogue.respond(
            {"message": message, "request_id": str(self.n), "session_id": "context"},
            self.a,
            self.state,
        )
        self.assertNotIn("pending", self.state)
        return result["reply"], set(result["source_ids"])

    def test_lapsed_plan_uses_topup_without_adding_old_balance(self):
        for question, days, code in (
            ("3 manat yüklədim, tarif təzələnməyib. Xətt neçə gün açıq qalar?", 3, "PAY-01"),
            ("6 manat yükləsəm və tarif haqqı ödənilməsə, neçə gün açıq qalacaq?", 5, "PAY-01"),
            ("25 AZN yüklədim, tarif yenilənmədi. Əvvəlki balans neçə gün verir?", 25, "PAY-02"),
        ):
            with self.subTest(question):
                self.state.clear()
                reply, refs = self.ask(question)
                self.assertEqual(refs, {"LINE-01", "LINE-03", code})
                for detail in (
                    "birtərəfli bağlıdır",
                    "15,73 AZN",
                    f"{days} gün",
                    "əlavə gün vermir",
                ):
                    self.assertIn(detail, reply)
                self.assertNotIn("28 gün", reply)

    def test_active_line_no_block_or_balance_claim(self):
        self.a["line_status"] = "active"
        reply, refs = self.ask("2,75 AZN yüklədim, tarif yenilənmədi. Neçə gün aktiv qalır?")
        self.assertEqual(refs, {"LINE-01", "PAY-01"})
        self.assertIn("2 gün", reply)
        self.assertNotIn("15,73", reply)

    def test_positive_renewal_and_unpublished_band(self):
        reply, refs = self.ask("4,99 AZN yükləsəm, tarif yenilənsə, neçə gün açıq qalar?")
        self.assertIn("LINE-02", refs)
        self.assertIn("28 gün", reply)
        reply, refs = self.ask("23 AZN yükləsəm, tarif yenilənməsə, neçə gün açıq qalar?")
        self.assertEqual(refs, {"PAY-02"})
        self.assertIn("göstərilmir", reply)

    def test_roaming_context_retains_warning_and_public_advice(self):
        self.state["references"] = ["ROAM-04"]
        for question in (
            "Təsdiq kodunu bura yazım? Arxa planda xərc olmasın deyə nəyi söndürüm?",
            "OTP 753121 kodunu bura yazım? Xaricdə fon trafikinə görə xərcdən necə qorunum?",
        ):
            with self.subTest(question):
                reply, refs = self.ask(question)
                self.assertEqual(refs, {"HP-03", "ROAM-05"})
                self.assertIn("göndərməyin", reply)
                self.assertIn("Data Roaming", reply)
                self.assertNotIn("753121", reply + repr(self.state))

    def test_private_code_only_does_not_infer_roaming(self):
        reply, refs = self.ask("Banka gələn təsdiq kodunu sənə göndərim?")
        self.assertEqual(refs, {"HP-03"})
        self.assertNotIn("Data Roaming", reply)

    def test_checking_a_card_does_not_instruct_recharging(self):
        reply, refs = self.ask("Danışıq kartım yüklənibmi? Uzun kodu bura yazım?")
        self.assertIn("BAL-05", refs)
        self.assertNotIn("PAY-04", refs)
        for detail in ("10 rəqəmli", "13 rəqəmli", "1003", "göndərməyin"):
            self.assertIn(detail, reply)
        self.assertNotIn("*101*", reply)
