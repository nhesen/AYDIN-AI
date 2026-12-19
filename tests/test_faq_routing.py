"""Check FAQ intent boundaries in the retriever and in the full dialogue."""

import os
import unittest
from unittest.mock import patch

from digicell import dialogue
from digicell.knowledge import Knowledge
from tests.test_payments import account, turn


class FaqRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, DIGICELL_PROVIDER="openai", OPENAI_API_KEY="", DIGICELL_VECTOR_MODE="off"):
            cls.kb = Knowledge()

    def check_routes(self, cases):
        with patch.object(dialogue, "KB", self.kb), patch.object(dialogue, "confirm") as charge:
            for question, source, fact in cases:
                with self.subTest(question=question):
                    self.assertEqual(self.kb.matched(question)[0], source)
                    state = {}
                    result = dialogue.respond(dict(turn("faq"), message=question), account(), state)
                    self.assertEqual(result["source_ids"][0], source)
                    self.assertIn(fact.lower(), result["reply"].lower())
                    self.assertNotIn("pending", state)
            charge.assert_not_called()

    def test_landline_allowance_and_contact_number(self):
        self.check_routes(
            [
                ("Ev telefonuna zəng DigiMax dəqiqələrindən gedir?", "TAR-08", "012"),
                ("Qısa nömrələrə zəng Premium+ dəqiqələrinə daxildir?", "TAR-08", "daxil deyil"),
                ("Şəhər telefonundan dəstəyə zəng üçün hansı nömrəni yığım?", "SUP-04", "490 49 49"),
            ]
        )

    def test_activation_notice_and_unrelated_roaming_sms(self):
        self.check_routes(
            [
                (
                    "Paketin qoşulduğu barədə bildiriş çatmadan internetə girsəm necə olacaq?",
                    "NET-27",
                    "1 MB",
                ),
                ("Mesajı gözləmədən internet işlətsəm trafik necə hesablanar?", "NET-27", "təsdiq"),
                ("Rominqdə SMS çatmır, nəyi yoxlayım?", "ROAM-04", "yaddaş"),
            ]
        )

    def test_roaming_background_and_network(self):
        self.check_routes(
            [
                (
                    "Xaricdə tətbiqləri açmadan mobil internetə pul çıxır. Niyə?",
                    "ROAM-05",
                    "Data Roaming",
                ),
                ("Rominqdə avtomatik yeniləmələr əlavə xərc yarada bilər?", "ROAM-05", "Data Roaming"),
                ("Rominqdə şəbəkə tutmur, operatora qoşula bilmirəm.", "ROAM-02", "əl"),
            ]
        )

    def test_corporate_documents_and_initial_registration(self):
        self.check_routes(
            [
                (
                    "Asan İmza üçün ilk dəfə gedəndə sorğu məktubuna möhür vurulmalıdır?",
                    "ID-03",
                    "blank",
                ),
                ("ASAN İmza üçün şirkətin rəsmi blankı lazımdır?", "ID-03", "möhür"),
                ("Asan İmza xidmətinə ilk dəfə necə qoşulum?", "ID-01", "ASXM"),
            ]
        )

    def test_standard_fibre_and_commitment(self):
        self.check_routes(
            [
                ("ADSL abunəçisi optikaya keçirsə modem pulsuzdur?", "FIB-02", "50 AZN"),
                ("Aztelekom standart müqavilədə pulsuz modem verir?", "FIB-02", "50 AZN"),
                ("Aztelekomda 12 aylıq öhdəlik götürəndə modem pulsuz verilir?", "FIB-01", "ONT"),
            ]
        )
