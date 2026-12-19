"""Read-only account questions and the lifetime of practice request identifiers."""

import asyncio
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from digicell import dialogue, transport
from digicell.knowledge import Knowledge
from digicell.payments import receipt_proof
from tests.test_duplicate_admission import post
from digicell.state import key, remember
from tests.test_payments import account, activation, turn


class PracticeAndTariffTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, DIGICELL_STATE_DIR=tmp, DIGICELL_PROVIDER="openai", OPENAI_API_KEY="", DIGICELL_VECTOR_MODE="off"))
        self.enterContext(patch.object(dialogue, "KB", Knowledge()))
        self.enterContext(patch.object(transport, "PRACTICE", True))
        self.api = SimpleNamespace(**runpy.run_path(
            str(Path(dialogue.__file__).with_name("api.py")), run_name="digicell._ui_test"
        ))
        self.db = self.api.db

    def test_screenshot_endpoint_is_bound_and_does_not_allocate_a_payment_turn(self):
        from digicell import ocr
        payload = {"session":"image-handle", "image":"A" * 80000}
        with patch.object(ocr, "extract", return_value="OTP kodunu göndər") as read, patch.object(transport, "call") as account_call:
            status, _ = asyncio.run(post(self.api.app, payload, path="/ui/ocr"))
            self.assertEqual(status, 410)
            read.assert_not_called()
            with self.db.update("ui", "image-handle") as state:
                state.update(sid="image-session", issued={})
            status, result = asyncio.run(post(self.api.app, payload, path="/ui/ocr"))
            self.assertEqual((status, result), (200, {"text":"OTP kodunu göndər"}))
            read.assert_called_once_with(payload["image"])
            account_call.assert_not_called()
            self.assertEqual(self.db.snapshot("chat", "image-session"), {})
            status, _ = asyncio.run(post(self.api.app, payload))
            self.assertEqual(status, 413)
            payload["image"] = "A" * 1_350_001
            status, _ = asyncio.run(post(self.api.app, payload, path="/ui/ocr"))
            self.assertEqual(status, 413)

    def test_renewal_and_comparison_for_a_legacy_tariff(self):
        for code in ("OLD-02", "OLD-04", "OLD-05", "OLD-07", "unlisted"):
            with self.subTest(code=code), patch.object(transport, "call", return_value=(200, account(tariff=code))):
                question = "Tarifimi vaxtından əvvəl yeniləsəm bonuslar qalacaq?"
                body = dict(turn(code), session_id=code, message=question)
                status, reply = asyncio.run(post(self.api.app, body))
                self.assertEqual(status, 200)
                self.assertEqual(set(reply), {"reply", "source_ids"})
                self.assertIn("SUP-01", reply["source_ids"])
                if code != "unlisted":
                    self.assertIn(code, reply["source_ids"])
        with patch.object(transport, "call", return_value=(200, account(tariff="OLD-04"))):
            body = dict(turn("compare"), message="SuperSən 11 GB ilə cari tarifim arasında fərq nədir?")
            status, reply = asyncio.run(post(self.api.app, body))
            self.assertEqual(status, 200)
            self.assertEqual(set(reply["source_ids"]), {"OLD-04", "OLD-03"})

    def test_practice_category_tracks_user_correction(self):
        with patch.object(transport, "call", return_value=(200, account())):
            for i, (message, expected) in enumerate((
                ("Korporativ nömrədir.", True),
                ("Balansımı göstər", True),
                ("Korporativ deyil, şəxsi nömrədir.", False),
            )):
                request = dict(turn(str(i)), message=message)
                result = self.api.process(request)
                self.assertIs(result["corporate"], expected)
                self.assertEqual(result["account"]["mobile_q"], 600)

    def test_updated_balance_rebases_saved_spending_cap(self):
        customer = account(mobile_q=1000)
        with patch.object(transport, "call", return_value=(200, customer)):
            self.api.process(dict(turn("cap"), message="Mobil balansımdan ən çox 4 manat xərclə."))
            customer["mobile_q"] = 400
            reply = self.api.process(dict(turn("buy"), message="2 GB al"))
            self.assertEqual(reply["kind"], "quote")
            self.assertEqual(reply["mobile_cap"], 400)
            self.assertEqual(reply["reserve_mobile"], 0)

    def test_existing_receipt_is_a_read_only_ui_message(self):
        after = activation()["account"]
        sid = "receipt-fixture"
        question = "Paket qoşulub?"
        with self.db.update("ui", "handle") as data:
            data.update(sid=sid, issued={})
        with self.db.update("chat", sid) as data:
            data["recovered_payment"] = receipt_proof(sid, after)

        def lookup(path, body=None, token=""):
            if path == "/practice/turn":
                return 200, dict(turn("status"), session_id=sid, message=question)
            self.assertEqual(path, "/account")
            return 200, after

        req = self.api.Message(session="handle", client_id="status", message=question)
        with patch.object(transport, "call", side_effect=lookup):
            result = self.api.message(req)
        self.assertEqual(result["kind"], "receipt_status")
        self.assertIn("HP-07", result["source_ids"])
        self.assertEqual((result["account"]["mobile_q"], result["account"]["wallet_q"]), (0, 200))
        self.assertEqual(len(result["account"]["packs"]), 1)

    def test_evicted_and_interrupted_read_cannot_issue_another_turn(self):
        req = self.api.Message(session="fixture", client_id="read", message="Balansımı göstər")
        with self.db.update("ui", req.session) as data:
            data.update(sid="fixture", issued={})
        with patch.object(transport, "call", return_value=(503, {})) as allocate:
            with self.assertRaises(HTTPException) as first:
                self.api.message(req)
            self.assertEqual(first.exception.status_code, 503)
            with self.assertRaises(HTTPException) as retry:
                self.api.message(req)
            self.assertEqual(retry.exception.status_code, 409)
            allocate.assert_called_once()
        with self.db.update("ui", req.session) as data:
            remember(data, "read", key(req.message), {"reply": "cached"})
            for i in range(80):
                remember(data, str(i), key("info"), {})
        with patch.object(transport, "call") as allocate, self.assertRaises(HTTPException) as old:
            self.api.message(req)
        self.assertEqual(old.exception.status_code, 409)
        allocate.assert_not_called()

    def test_legacy_session_replays_only_known_responses(self):
        req = self.api.Message(session="legacy", client_id="known", message="Balansımı göstər")
        with self.db.update("ui", req.session) as data:
            data["sid"] = "fixture"
            remember(data, req.client_id, key(req.message), {"reply": "cached"})
        with patch.object(transport, "call") as allocate:
            self.assertEqual(self.api.message(req), {"reply": "cached"})
            with self.assertRaises(HTTPException) as expired:
                self.api.message(req.model_copy(update={"client_id": "missing"}))
            self.assertEqual(expired.exception.status_code, 410)
            allocate.assert_not_called()
