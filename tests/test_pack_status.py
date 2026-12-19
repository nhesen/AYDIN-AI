"""Compound status answers read the organizer's account without changing it."""

from copy import deepcopy
from unittest import TestCase

from digicell.knowledge import Knowledge, normalize
from digicell.pack_status import read_status
from tests.test_payments import account, pack


class PackStatusTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = Knowledge()

    def ask(self, raw, a, refs=()):
        before = deepcopy(a)
        result = read_status(normalize(raw), a, list(refs), self.kb)
        self.assertEqual(a, before)
        if result:
            self.assertEqual(set(result), {"reply", "source_ids"})
            self.assertTrue(set(result["source_ids"]) <= self.kb.docs.keys())
        return result

    def test_tariff_traffic_is_separate(self):
        r = self.ask("Tarifdəki internetin 95 faizini istifadə etməliyəm?", account(tariff="DM-04"))
        self.assertIn("DM-04", r["source_ids"])
        self.assertIn("NET-24", r["source_ids"])
        self.assertIn("tətbiq edilmir", r["reply"])

    def test_threshold_uses_last_usage_not_claim(self):
        for pct, expected in ((94, "hələ ödənmir"), (95, "şərti ödənir")):
            a = account(packs=[pack(99, "NET-01", False), pack(pct)])
            r = self.ask("98 faiz işlətmişəm. Kiçik paket olar?", a)
            self.assertIn(f"{100 - pct}%-i qalıb", r["reply"])
            self.assertIn(expected, r["reply"])

    def test_pack_count_renewal_and_balances(self):
        a = account(packs=[pack(30, "NET-01", False), pack(18)], mobile_q=107, wallet_q=223)
        text = self.ask("İki paketin hansında yenilənmə aktivdir? İki balansın cəmi nədir?", a)["reply"]
        for word in ("2 aktiv", "70%", "82%", "söndürülüb", "aktivdir", "1,07", "2,23", "3,30"):
            self.assertIn(word, text)

    def test_credit_does_not_imply_active_line(self):
        a = account(line_status="outgoing_blocked", mobile_q=1200)
        r = self.ask("Xəttim açıqdır və balansım nə qədərdir?", a)
        self.assertIn("birtərəfli bağlıdır", r["reply"])
        self.assertIn("12,00", r["reply"])

    def test_sms_and_codes_use_public_documents_only(self):
        msg = "Təsdiq SMS-i gəlmədən internet işlətsəm necə hesablanır?"
        self.assertIn("NET-27", self.ask(msg, account())["source_ids"])
        code = "Onu götürmək üçün kod nədir?"
        self.assertIsNone(self.ask(code, account(), ["NET-01", "NET-02"]))
        self.assertIn("*100*6#", self.ask(code, account(), ["NET-02", "HP-07"])["reply"])

    def test_defer_financial_and_action_questions(self):
        for msg in (
            "Büdcəm 6,95 manatdır. Paket varmı?",
            "Tarif üçün 95 manat ayırmışam.",
            "3 GB qoş, sonra balansı göstər",
            "Əlavə paketi alsam, iki balansımın cəmi nə qədər qalar?",
            "Pulqabımdan ödəmək olar? Heç nə alma.",
        ):
            self.assertIsNone(self.ask(msg, account()), msg)

    def test_lookup_code_is_distinct_from_order_code(self):
        text = self.ask("2525-ə 20 göndərsəm neçə manatdır?", account())
        self.assertIn("NET-09", text["source_ids"])
        answer = self.ask("Onu hansı kodla yoxlayım?", account(), ["NET-09", "HP-07"])
        self.assertIn("*100#", answer["reply"])
        self.assertNotIn("*100*2000#", answer["reply"])

    def test_gap_in_percentage_points_not_megabytes(self):
        a = account(packs=[pack(92)], mobile_q=208)
        r = self.ask("Daha kiçik paket üçün neçə faiz bəndi çatmır?", a)
        self.assertIn("3 faiz bəndi", r["reply"])
        video = self.ask("Videoya neçə MB getdi və konturda nə qalıb?", a)
        self.assertIn("göstərilmir", video["reply"])
        self.assertIn("2,08 AZN", video["reply"])

    def test_hypothetical_recharge_is_not_a_deposit(self):
        a = account(mobile_q=156, wallet_q=192)
        r = self.ask("Minimum yükləsəm, həftəlik üçün pulqabından nə qədər lazımdır?", a)
        self.assertIn("2,56 AZN", r["reply"])
        self.assertIn("1,44 AZN", r["reply"])
        self.assertIn("PAY-03", r["source_ids"])

    def test_last_renewal_and_usage_per_pack(self):
        a = account(packs=[pack(96, auto=False), pack(8)], mobile_q=1123)
        r = self.ask("İkisindən hansı avtomatik təzələnir, neçə faizi işlənib?", a)
        self.assertIn("NET-25", r["source_ids"])
        self.assertIn("96%", r["reply"])
        self.assertIn("8%", r["reply"])
        r = self.ask("Yenilənmə üçün mobil balansda neçə qəpik çatmır?", a)
        self.assertIn("77 qəpik", r["reply"])
        self.assertIn("HP-05", r["source_ids"])
        r = self.ask("Köhnə qalıq növbəti dövrdə qalacaq?", a)
        self.assertIn("NET-26", r["source_ids"])
        self.assertIn("NET-25", r["source_ids"])

    def test_new_pack_and_old_entitlement(self):
        a = account(packs=[pack(7, "NET-01")], mobile_q=18)
        r = self.ask("Saatlıqla əvvəlki paket birlikdə aktiv olur?", a)
        self.assertIn("NET-18", r["source_ids"])
        r = self.ask("Eyni paketi pulqabına dəymədən almağa neçə manat yükləməliyəm?", a)
        self.assertIn("8,82 AZN", r["reply"])
