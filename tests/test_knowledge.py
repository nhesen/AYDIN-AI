"""Regression tests for lexical grounding, local-only selection and safe degradation."""

import json
import os
import unittest
from unittest.mock import patch

from ayla.knowledge import Knowledge
from ayla.local_ai import LocalAI, _unit


class KnowledgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, AYDIN_OLLAMA="off", AYDIN_EMBED_MODEL=""):
            cls.kb = Knowledge()

    def test_full_index(self):
        self.assertEqual(len(self.kb.docs), 161)
        self.assertEqual(sum(row["scope"] == "core" for row in self.kb.docs.values()), 95)
        ranked = self.kb.search("yükləmə", limit=6)
        self.assertEqual(len(ranked), 6)
        self.assertEqual(ranked, sorted(ranked, key=lambda x: -x[1]))
        self.assertTrue(all(sid in self.kb.docs for sid, _ in ranked))
        self.assertEqual(self.kb.search(""), [])
        self.assertEqual(self.kb.search("yükləmə", limit=-1), [])

    def test_topic_disambiguation(self):
        questions = {
            "DigiMax 5gb-da neçə dəqiqə var?": "DM-04",
            "Prefiks 010-dursa operatoru bilə bilərəm?": "GEN-04",
            "Tarifdaxili dəqiqə nədir?": "GEN-03",
            "Tarifimi əvvəlcədən necə yeniləyim?": "TAR-06",
            "Əlavə paketi saxlayıb tarifə keçsəm?": "TAR-03",
            "Gündəlik 350 MB haqqı": "NET-12",
            "1,5GB aylıq paket hələ də satılır?": "NET-06",
            "Hefte sonu limitsiz var?": "NET-23",
            "3 saatlıq limitsiz bağlantı": "NET-17",
            "Teams-dən fayl ötürmək olarmı?": "NET-19",
            "İki paket alsam, hansının müddəti uzanacaq?": "NET-25",
            "1 GB internetim niyə belə tez bitir?": "NET-30",
            "Pulsuz balans sorğusu necə edilir?": "BAL-01",
            "Balans sorğusunun dilini dəyişmək istəyirəm": "BAL-06",
            "Rominq vaxtı SMS gəlmir": "ROAM-04",
            "Türkiyədə hansı tərəfdaş operatorlar var?": "ROAM-06",
            "Elektron ödənişim gecikir": "PAY-03",
            "Kartı 3 dəfə səhv yazdım": "PAY-06",
            "23 ₼ yükləsəm xətt neçə gün aktiv qalacaq?": "PAY-02",
            "Birtərəfli bağlı xəttimi necə bərpa edim?": "LINE-04",
            "Şəhər telefonundan müştəri xidmətinə zəng": "SUP-04",
            "Premium abunəçi üçün *1111 ödənişlidir?": "SUP-03",
            "Azercell-in e-poçt ünvanı": "SUP-05",
            "esim-i androidde necə qurum?": "ESIM-03",
            "QR kodu nece defe istifade edim?": "ESIM-04",
            "Asan İmza pin kodu eSIM-də bloklanıb": "ESIM-10",
            "Fiziki sim kartın dublikatını necə alım?": "SIM-01",
            "Yandex Plus sınağı pulsuzdur?": "YAN-02",
            "Kinon proqramını silsəm abunəlik bitir?": "KIN-04",
            "Balans Oyunu ləğv etmək": "VAS-04",
            "Krossvord": "VAS-03",
            "Aztelekom optik telefon və TV qiymətləri": "FIB-07",
        }
        for question, expected in questions.items():
            with self.subTest(question=question):
                result = self.kb.answer(question)
                self.assertIsNotNone(result)
                self.assertIn(expected, result["source_ids"])
                self.assertTrue(result["reply"])
                self.assertTrue(all(i in self.kb.docs for i in result["source_ids"]))

    def test_uncertainty(self):
        for question in (
            "Bəli",
            "Pulqabımdan istifadə etmə",
            "Sabah yağış yağacaq?",
            "Dünya ilə Ay arasında məsafə",
            "37 GB internet neçəyədir?",
            "Günəş nə qədər istidir?",
            "Yekun qiymət nədir?",
        ):
            with self.subTest(question=question):
                self.assertIsNone(self.kb.answer(question))
        self.assertNotIn("AZN", self.kb.answer("Rominqdə 1 MB neçəyədir?")["reply"])

    def test_size_and_cycle_disambiguation(self):
        for question, first in [
            ("12 GB paketimin yenilənməsini dayandır", "NET-07"),
            ("2 GB paketimin yenilənməsini dayandır", "NET-10"),
            ("1,5 GB günlük qiyməti", "NET-13"),
            ("1500 MB qiyməti", "NET-13"),
            ("1,5 GB aylıq paket barədə", "NET-06"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(self.kb.answer(question)["source_ids"][0], first)

    def test_projection_omits_identifiers(self):
        _, _, query = self.kb._rank("Azercell nömrə şəbəkə 0502341278 account_token=FAKE_TEST_ID")
        self.assertIn("Azercell", query)
        self.assertNotRegex(query.lower(), "050|234|1278|account|token|fake|test|id=")

    def test_loopback_fallback(self):
        with patch.dict(os.environ, AYDIN_OLLAMA="off"):
            ai = LocalAI()
        with patch("ayla.local_ai._ollama") as call:
            self.assertIsNone(ai.choose("operator", {"SUP-01": "Dəstək"}))
            call.assert_not_called()

    def test_reranker_cannot_return_new_id_or_generated_text(self):
        with patch.dict(os.environ, AYDIN_OLLAMA="auto", OLLAMA_MODEL="qwen3:4b-instruct"):
            ai = LocalAI()
        candidates = {"SUP-01": "Dəstək", "SUP-05": "Yazılı müraciət"}
        with patch("ayla.local_ai._ollama") as call:
            call.side_effect = [
                {"models": [{"name": ai.model}]},
                {"message": {"content": json.dumps({"source_id": "UNKNOWN"})}},
                {"message": {"content": "Paket aktivdir."}},
                {"message": {"content": json.dumps({"source_id": "SUP-05"})}},
            ]
            self.assertIsNone(ai.choose("dəstək", candidates))
            self.assertIsNone(ai.choose("dəstək", candidates))
            self.assertEqual(ai.choose("dəstək", candidates), "SUP-05")

    def test_local_vectors(self):
        with patch.dict(os.environ, AYDIN_OLLAMA="auto", AYDIN_EMBED_MODEL="test-embed"):
            ai = LocalAI()
        docs = [("A", "SIM"), ("B", "Balans")]
        with patch("ayla.local_ai._ollama") as call:
            call.side_effect = [
                {"embeddings": [[3, 0], [0, 2]]},
                {"models": [{"name": ai.embed_model}]},
                {"embeddings": [[1, 0]]},
            ]
            ai._build(docs)
            self.assertEqual(ai.similarities("SIM", docs), {"A": 1.0, "B": 0.0})
            self.assertFalse(_unit([0, 0]))
            self.assertFalse(_unit([float("nan")]))
            self.assertFalse(_unit(["invalid"]))


if __name__ == "__main__":
    unittest.main()
