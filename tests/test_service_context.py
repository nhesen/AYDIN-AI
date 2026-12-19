"""Public service calculations, context transitions and model containment."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from digicell.knowledge import Knowledge, normalize
from digicell.service_context import fibre_context, resolve_service
from tests.test_payments import account, pack


class ServiceContextTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = Knowledge()

    def setUp(self):
        self.a = account()
        self.prior = []
        self.anchor = None

    def ask(self, text, *sources, hints=()):
        s = normalize(text)
        plan = {"intent": "faq", "refs": list(hints), "_fibre": self.anchor}
        inputs = self.a, self.prior, plan
        original = deepcopy(inputs)
        result = resolve_service(s, *inputs, self.kb)
        self.assertEqual(inputs, original)
        self.assertIsNotNone(result, text)
        self.assertEqual(set(result), {"reply", "source_ids"})
        self.assertEqual(set(result["source_ids"]), set(sources), result)
        self.prior = result["source_ids"]
        self.anchor = fibre_context(s, self.anchor, self.prior, self.kb)
        return result["reply"]

    def test_device_installation_and_recovery(self):
        reply = self.ask("iPhone eSIM dəstəkləyir? Nəyi yoxlayım?", "ESIM-01")
        for fact in ("*#06#", "EID", "IMEI"):
            self.assertIn(fact, reply)
        reply = self.ask("QR hazırdır, xaricdə hansı menyudan oxudum?", "ESIM-03")
        self.assertIn("Mobil rabitə", reply)
        self.assertIn("silinmiş", self.ask("Profili silmişəm, bərpa mümkündür?", "ESIM-07"))
        reply = self.ask("Plastik SIM-ə geri dönəndə hara gedim?", "ESIM-08")
        self.assertIn("5 AZN", reply)

    def test_separate_physical_replacement_and_migration(self):
        reply = self.ask("Əcnəbiyəm, SIM dublikatına nə lazımdır?", "SIM-01", "SIM-02")
        self.assertIn("pasport", reply)
        reply = self.ask("Fakturasıza keçiddə borc və kontaktlar necə olur?", "MIG-01")
        self.assertIn("köçürülmür", reply)
        reply = self.ask(
            "Nümayəndə mənim yerimə getsə hansı sənədlər lazımdır?", "MIG-02", "MIG-03"
        )
        self.assertIn("etibarnamə", reply)
        self.assertIn("Eksklüziv", reply)

    def test_certificate_lifetime_separate_from_line(self):
        self.ask("Asan İmza üçün ilk dəfə hansı vəsiqə ilə hara gedim?", "ID-01", "ID-03")
        self.ask("Sahibkar üçün aylıq ödəniş nədir?", "ID-02")
        reply = self.ask("SMS-lə uzadım? İmza haqqı xəttin vaxtını artırır?", "ID-04", "PAY-07")
        self.assertIn("uzatmır", reply)
        reply = self.ask("Asan İmzanı eSIM-ə keçirsəm necə?", "ESIM-09", hints=["ESIM-06"])
        self.assertIn("sertifikat", reply)
        self.assertIn("1847", self.ask("PUK olur?", "ESIM-10"))

    def test_bundle_arithmetic_and_reversible_changes(self):
        reply = self.ask("Aztelekom internet və telefon üçün büdcəm qırx bir manatdır.", "FIB-05")
        self.assertEqual(self.anchor, {"budget_q": 4100, "speed": 500})
        self.assertIn("500 Mbit", reply)
        reply = self.ask("Həmin sürətə TV də əlavə olsa?", "FIB-07")
        self.assertIn("6 AZN aşır", reply)
        self.assertIn("150 Mbit", reply)
        self.assertIn("38 AZN", reply)
        reply = self.ask("Telefonu çıxarsaq eyni sürət neçə manat ucuzdur?", "FIB-06", "FIB-07")
        self.assertIn("1 AZN ucuz", reply)
        self.assertIn("46 AZN", reply)
        self.assertIsNone(fibre_context("", self.anchor, ["DM-03"], self.kb))

    def test_minimum_and_maximum_fibre_tiers(self):
        reply = self.ask("Aztelekom internet və TV üçün 30 AZN büdcəm var", "FIB-06")
        self.assertIn("uyğun sürət yoxdur", reply)
        reply = self.ask("Büdcəmi 55 manata çatdırsam hansı sürəti alaram?", "FIB-06")
        self.assertIn("1000 Mbit", reply)

    def test_fibre_documents_and_connection_charges(self):
        reply = self.ask("Aztelekom standart müqavilə və modem cəmi neçə manat edir?", "FIB-02")
        self.assertIn("80 AZN", reply)
        self.ask("Pulsuz modem üçün öhdəlik nədir?", "FIB-01")
        reply = self.ask(
            "Mənzildə qeydiyyatım yoxdur, nə lazımdır və neçə iş günü çəkir?", "FIB-03", "FIB-04"
        )
        self.assertIn("mülkiyyət", reply)
        self.assertIn("3–7", reply)

    def test_compare_published_periods_without_rounding(self):
        self.a["tariff"] = "DM-02"
        reply = self.ask(
            "4,99 AZN yükləsəm tarifim də yenilənsə neçə gün açıq qalar?",
            "PAY-01",
            "DM-02",
            "LINE-02",
        )
        self.assertIn("3 gün", reply)
        self.assertIn("7 gün", reply)
        reply = self.ask(
            "Yenilənəndə 49,99 manatla 50 manat neçə gün verir?", "PAY-02", "DM-02", "LINE-02"
        )
        self.assertIn("49,99 AZN üçün 25 gün", reply)
        self.assertIn("50 AZN üçün 50 gün", reply)
        reply = self.ask("İyirmi üç manatın müddəti neçə gündür?", "PAY-02")
        self.assertNotIn("25 gün", reply)
        self.assertIn("dəstək", reply)

    def test_missing_tariff_period_never_invented(self):
        self.a["tariff"] = "unknown"
        reply = self.ask("30 manat yükləsəm tarifim yenilənsə neçə gün verər?", "PAY-02", "LINE-02")
        self.assertNotIn("28 gün", reply)
        self.assertIn("25 gün", reply)

    def test_roaming_status_comes_from_account(self):
        self.a.update(line_status="outgoing_blocked", roaming_active=False)
        reply = self.ask("Rominq açıqdır, niyə SMS gəlmir?", "ROAM-04")
        self.assertIn("rominq aktiv deyil", reply)
        self.assertIn("birtərəfli bağlıdır", reply)
        reply = self.ask("70 qəpik yükləsəm açılar? Statusa necə baxım?", "LINE-04", "LINE-06")
        self.assertIn("kifayət etmir", reply)
        self.assertIn("SIM ayarları", reply)
        reply = self.ask("Xaricdə danışıq kartı ilə balansı artıra bilərəm?", "PAY-04", "PAY-05")
        self.assertIn("13 rəqəmli", reply)
        self.assertIn("təsdiq SMS", reply)

    def test_support_channels_and_portability(self):
        self.ask("051 prefiksi *1111 zənginin qiymətini təyin edirmi?", "GEN-04", "SUP-02")
        self.ask("Digər operatordan zəng etsəm?", "SUP-02")
        reply = self.ask("Stasionar telefon və e-poçt da verin.", "SUP-04", "SUP-05")
        self.assertIn("490 52 52", reply)
        self.assertIn("@azercell.com", reply)

    def test_model_cannot_invent_actions_or_costs(self):
        plan = {"intent": "faq", "refs": ["HP-01", "NET-01", "fabricated"], "reply": "free"}
        for text in ["Bunu al", "3 GB təklif et", "Bəs bunun qiyməti?", "Hava necədir?"]:
            self.assertIsNone(resolve_service(normalize(text), self.a, ["SIM-01"], plan, self.kb))
        reply = self.ask("Asan İmzamı eSIM-ə keçirəndə nə ödəyirəm?", "ESIM-09", hints=["ESIM-06"])
        self.assertIn("5 AZN", reply)
        self.assertNotIn("pulsuz", reply)

    def test_missing_optional_knowledge(self):
        with patch.object(self.kb, "docs", {}):
            for text in ("Aztelekom modem qiyməti", "Asan imza haqqı", "SIM dublikatı və pasport"):
                self.assertIsNone(resolve_service(normalize(text), self.a, [], None, self.kb))

    def test_tariff_topup_never_mutates_balance(self):
        self.a.update(tariff="DM-04", mobile_q=700)
        answer = self.ask("4,99 manat yükləsəm tarifim yenilənər?", "DM-04", "TAR-05")
        self.assertIn("11,99 AZN", answer)
        self.assertIn("0,01 AZN çatmır", answer)
        answer = self.ask("5 manat vursam tarif yenilənir?", "DM-04", "TAR-05")
        self.assertIn("12 AZN", answer)
        self.assertIn("avtomatik", answer)
        self.assertIn(
            "Operator", self.ask("Tarif yenilənmir, kimə yazım?", "DM-04", "TAR-10", "SUP-01")
        )

    def test_combined_fees_do_not_establish_schedule(self):
        self.a.update(packs=[pack(65, "NET-01")])
        result = self.ask(
            "Tarif və paket yenilənəndə cəmi nə lazımdır?", "DM-05", "NET-01", "GEN-01"
        )
        self.assertIn("27 AZN", result)
        self.assertIn("21 AZN çatmır", result)
        self.assertIn("görünmür", self.ask("Tarixlər eyni günə düşür?", "GEN-01"))
        self.assertIn(
            "zəmanət", self.ask("Hansının əvvəl tutulacağını bilirsən?", "SUP-01", "HP-08")
        )

    def test_usage_and_cancellation_are_separate(self):
        self.a["packs"] = [pack(37, "NET-09", False)]
        answer = self.ask("İnterneti tam bağlasam neçə faiz itirərəm?", "NET-09", "NET-11")
        self.assertIn("63%", answer)
        self.ask("2525-ə 2000- yazanda dərhal silir?", "NET-10", "NET-11")
        self.assertIn("söndürülüb", self.ask("SMS-i yerimə göndər", "NET-09", "HP-01"))
        answer = self.ask("Tarif və internet qalığını ayrı görürsən?", "NET-09", "DM-05")
        self.assertIn("göstərilmir", answer)

    def test_qr_lifetime_and_replacement_fee(self):
        self.assertIn(
            "3 skan", self.ask("QR kodumu iki dəfə oxutmuşam, neçə skan qalıb?", "ESIM-04")
        )
        self.ask("Köhnəni silim? Menyuda hara girim?", "ESIM-04", "ESIM-03")
        self.ask("QR ilə 5 dəfə skan etmişəm", "ESIM-04", "ESIM-05")
        text = normalize("Bəs dublikat pulsuzdur?")
        self.assertIsNone(
            resolve_service(
                text, self.a, self.prior, {"intent": "faq", "refs": ["ESIM-06"]}, self.kb
            )
        )

    def test_roaming_and_certificate_calculations(self):
        answer = self.ask("Rominqdə balans üçün üç sorğu nə qədər edir?", "BAL-04", "BAL-02")
        self.assertIn("0,45 AZN", answer)
        self.ask("Rominqdə SMS gözləyirəm, data roaming lazımdır?", "ROAM-04", "ROAM-05")
        self.assertIn(
            "33 AZN", self.ask("Sahibkar Asan İmza üçün ilk 6 ayda cəmi nə ödəyir?", "ID-02")
        )


if __name__ == "__main__":
    unittest.main()
