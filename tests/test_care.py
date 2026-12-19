"""Subscriber care over the same service and dialogue entry points as the UI."""
import asyncio
import os
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from digicell import care, dialogue, operations, tariffs, transport
from digicell.knowledge import Knowledge
from tests.test_duplicate_admission import post
from tests.test_payments import account, pack, turn


class CareTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, DIGICELL_STATE_DIR=tmp, DIGICELL_PROVIDER="openai",
                                    DIGICELL_ADMIN_TOKEN="a" * 40, OPENAI_API_KEY="", DIGICELL_VECTOR_MODE="off"))
        self.enterContext(patch.object(transport, "PRACTICE", True))
        self.enterContext(patch.object(dialogue, "KB", Knowledge()))
        self.api = SimpleNamespace(**runpy.run_path(
            str(Path(dialogue.__file__).with_name("api.py")), run_name="digicell._care_test"))
        self.db = self.api.db
        self.calls = self.enterContext(patch.object(transport, "call", return_value=(200, account(mobile_q=1500))))
        self.step = 0

    def ask(self, msg, sid="first", rid=None):
        self.step += 1
        payload = dict(turn(rid or str(self.step)), message=msg, session_id=sid)
        result = self.api.process(payload)
        self.assertFalse(any(k.startswith("_") for k in result))
        return result

    def view(self):
        return {g["code"]: g for g in operations.overview(self.db)["groups"]}

    def test_voice_failures_count_unique_attempts_and_sessions(self):
        from tests.test_audio import recording
        encoded = recording()
        for session, client in [("one","a"),("one","a"),("one","b"),("two","a")]:
            with self.db.update("ui", session) as ui:
                ui["sid"] = session
            status, _ = asyncio.run(post(self.api.app, dict(session=session,client_id=client,audio=encoded),path="/ui/transcribe"))
            self.assertEqual(status,503)
        voice = self.view()["voice"]
        self.assertEqual((voice["reports"],voice["count"],voice["level"]),(3,2,"normal"))
        with patch("digicell.operations.time.time", return_value=operations.time.time()+901):
            self.assertEqual(self.view()["voice"]["reports"],0)

    def test_diagnostics(self):
        examples = [
            ("dunen 6gb almisdim bu gun bitdi", "Yüksək keyfiyyətli video"),
            ("internetim var amma islemir", "şəbəkə"),
            ("instagram pulsuz deyil idi?", "Instagram"),
            ("wifi isledirem mb niye gedir?", "Wi-Fi"),
            ("telefonu isletmirem internetim azalir", "avtomatik yenilənmə"),
            ("hotspot işlədirəm internetim tez bitir", "Hotspot"),
            ("internet paketimin müddəti bitibmi", "Müddəti bitən"),
            ("İnternet paketimin vaxtı bitib?", "Müddəti bitən"),
        ]
        for i, (question, expected) in enumerate(examples):
            with self.subTest(question=question):
                r = self.ask(question, str(i))
                self.assertIn(expected, r["reply"])
                self.assertFalse(r["pending"])
        self.calls.return_value = 200, account(line_status="outgoing_blocked")
        self.assertIn("birtərəfli", self.ask("internetim işləmir", "blocked")["reply"])
        self.assertEqual(self.view()["connection"]["count"], 1)

    def test_summary_only_with_consent(self):
        self.calls.return_value = 200, account(packs=[pack(42)])
        self.ask("internetim işləmir, xususiad")
        result = self.ask("telefonu yenidən başladım, hələ də işləmir")
        self.assertIn("yenidən başlatdı", result["summary"])
        self.assertIn("42%", result["summary"])
        self.assertNotIn("Təyyarə", result["summary"])
        self.assertIn(care.FORWARD, result["suggestions"])
        self.assertEqual(operations.overview(self.db)["tickets"], [])
        self.ask(care.FORWARD, sid="other")
        self.assertEqual(operations.overview(self.db)["tickets"], [])
        self.ask(care.FORWARD, rid="send")
        self.ask(care.FORWARD, rid="send")
        self.ask(care.FORWARD)
        tickets = operations.overview(self.db)["tickets"]
        self.assertEqual(len(tickets), 1)
        self.assertEqual(tickets[0]["text"], result["summary"])
        for forbidden in ["xususiad", "alice", "sample-bearer", "first", "yenidən başladım"]:
            self.assertNotIn(forbidden, str(tickets))

    def test_no_stale_forwarding(self):
        self.ask("pul köçürə bilmirəm")
        self.ask("problem davam edir")
        self.assertIn(care.FORWARD, self.ask("problem davam edir")["suggestions"])
        self.ask("Balansımı göstər")
        self.ask(care.FORWARD)
        self.assertFalse(operations.overview(self.db)["tickets"])
        self.ask("xjskajsk", "unknown")
        self.assertIn("summary", self.ask("asdxyzxx", "unknown"))

    def test_reports_are_not_incidents(self):
        for i, text in enumerate(["pul köçürə bilmirəm", "pul göndərə bilmirəm", "pul transferi alınmır"]):
            self.assertNotIn("təsdiqləyib", self.ask(text, str(i))["reply"])
        self.ask("pul göndərə bilmirəm", "0")
        self.ask("Kartdan pul ata bilmirəm")
        groups = self.view()
        self.assertEqual((groups["transfer"]["count"], groups["transfer"]["level"]), (3, "rising"))
        self.assertEqual(groups["transfer"]["reports"], 4)
        self.assertEqual(groups["topup"]["count"], 1)
        self.assertEqual(groups["transfer"]["parent"], groups["topup"]["parent"])
        self.ask("kartdan pul ata bilmirəm", "0")
        payments = next(c for c in operations.overview(self.db)["categories"] if c["name"] == "Ödənişlər")
        self.assertEqual(payments["count"], 4)
        self.assertEqual(self.view()["topup"]["count"], 2)
        with patch.object(operations.time, "time", return_value=operations.time.time() + 901):
            self.assertEqual(self.view()["transfer"]["count"], 0)

    def test_consent_and_support_are_distinct(self):
        self.assertTrue(self.ask("3 GB al")["pending"])
        self.assertFalse(self.ask("internetim işləmir")["pending"])
        self.ask("Bəli")
        self.assertFalse(any(c.args[0].endswith("activate") for c in self.calls.call_args_list))

    def test_advice(self):
        self.assertIn("tarixçəniz", self.ask("Mənə uyğun internet paketi tap.")["reply"])
        r = self.ask("Ayda 4,8 GB istifadə edirəm")
        self.assertIn("NET-02", r["source_ids"])
        self.assertFalse(r["pending"])
        self.assertFalse(self.ask("Bəli")["pending"])
        r = self.ask("Son 3 ayda 3 GB, 4 GB, 5 GB istifadə etmişəm. Mənə uyğun paket təklif et.")
        self.assertIn("orta 4 GB", r["reply"])
        r = self.ask("10 manatım var, 28 günə video üçün mənə uyğun paket tap")
        self.assertIn("NET-02", r["source_ids"])
        self.assertIn("Bütün şərtlərə uyğun paket tapmadım", r["reply"])
        self.assertEqual(r["budget"], 1000)
        r = self.ask("Balansda 5 manat qalsın, 28 günlük video üçün mənə uyğun paket tap", "reserve")
        self.assertIn("NET-01", r["source_ids"])
        self.assertEqual(r["reserve_mobile"], 500)
        self.assertTrue(self.ask(r["suggestions"][0], "reserve")["pending"])

    def test_no_invented_or_ineligible_plan(self):
        for used in [94, 95]:
            self.calls.return_value = 200, account(packs=[pack(used)], mobile_q=1500)
            result = self.ask("7 günlük mənə uyğun paket tap", str(used))
            self.assertIn("Tövsiyəm" if used == 95 else "95%", result["reply"])
        self.assertNotIn("Tövsiyəm", self.ask("Ayda 8 GB üçün mənə uyğun paket tap", "8")["reply"])
        self.calls.return_value = 200, account(line_status="outgoing_blocked")
        self.assertIn("birtərəfli", self.ask("Mənə uyğun paket tap", "blocked")["reply"])

    def admin(self, path, body, auth=True):
        async def authorized(scope, receive, send):
            if auth:
                scope["headers"].append((b"authorization", b"Bearer " + b"a" * 40))
            await self.api.app(scope, receive, send)
        return asyncio.run(post(authorized, body, path="/admin/" + path))[0]

    def test_auth_report_confirmation_and_resolution(self):
        cmd = dict(code="transfer", action="open", revision=0)
        self.assertEqual(self.admin("status", cmd, auth=False), 401)
        self.assertEqual(self.admin("status", cmd), 409)
        self.ask("Pul köçürə bilmirəm")
        self.ask("Kartdan pul ata bilmirəm", "card")
        self.assertEqual(self.admin("status", cmd), 200)
        self.assertEqual(self.admin("status", cmd), 409)
        self.assertIn("təsdiqləyib", self.ask("pul göndərə bilmirəm", "another")["reply"])
        self.assertNotIn("təsdiqlənib", self.ask("Salam", "card")["reply"])
        with self.db.update("ui", "handle") as ui:
            ui["sid"] = "first"
        status, r = asyncio.run(post(self.api.app, {"session":"handle"}, path="/ui/alerts"))
        self.assertEqual(status, 200)
        self.assertIn("təsdiqlənib", r["notices"][0])
        self.assertIn("təsdiqlənib", self.ask("Salam")["reply"])
        self.assertNotIn("təsdiqlənib", self.ask("Salam")["reply"])
        self.assertEqual(self.admin("status", dict(cmd, action="resolved", revision=1)), 200)
        self.assertIn("aradan qaldırılıb", self.ask("Salam")["reply"])
        self.assertNotIn("aradan qaldırılıb", self.ask("Salam", "card")["reply"])
        self.assertNotIn("aradan qaldırılıb", self.ask("Salam")["reply"])

    def test_tariff_deltas_and_dates(self):
        body = dict(code="DM-05", price=2000, mb=12000, date="2027-02-01", revision=0)
        with patch.object(tariffs, "today", return_value="2027-01-30"):
            self.assertIn("məlumat yoxdur", self.ask("Tarifimin qiyməti dəyişib?")["reply"])
            self.assertEqual(self.admin("tariff", body, auth=False), 401)
            self.assertEqual(self.admin("tariff", dict(body, date="2027-01-01")), 400)
            self.assertEqual(self.admin("tariff", body), 200)
            self.assertEqual(self.admin("tariff", body), 409)
            self.assertIn("Planlaşdırılıb", self.ask("Salam")["reply"])
            self.assertNotIn("Planlaşdırılıb", self.ask("Salam")["reply"])
            msg = self.ask("Tarifimin qiyməti dəyişib?")["reply"]
            for term in ["18,00 AZN", "20,00 AZN", "12 GB", "2,00 AZN artım", "daha ucuz", "2027-02-01"]:
                self.assertIn(term, msg)
            self.assertIsNone(tariffs.notification(self.db, account(tariff="DM-04"), {}, False))
        with patch.object(tariffs, "today", return_value="2027-02-01"):
            self.assertIn("Qüvvəyə minib", self.ask("Salam")["reply"])
            self.assertIn("20,00 AZN", self.ask("Tarifimin qiyməti nədir?")["reply"])
            self.assertEqual(self.admin("tariff", dict(body, revision=1, date="2027-03-01", price=2200)), 200)
            self.assertEqual(self.admin("tariff", dict(code="DM-05", revision=2, cancel=True)), 200)
            self.assertIn("ləğv edilib", self.ask("Salam")["reply"])
            self.assertEqual(tariffs.overview(self.db)["plans"][4]["price"], 2000)

    def test_event_contract_with_panel(self):
        with patch.object(transport, "PRACTICE", False):
            status, result = asyncio.run(post(self.api.app, dict(turn("event"), message="internetim işləmir")))
        self.assertEqual(status, 200)
        self.assertEqual(set(result), {"reply", "source_ids"})
        self.assertEqual(self.view()["connection"]["count"], 1)

    def test_container_login_and_private_data(self):
        from fastapi import FastAPI, HTTPException
        config = dict(os.environ)
        config.pop("DIGICELL_ADMIN_TOKEN", None)
        with patch.dict(os.environ, config, clear=True):
            app = FastAPI()
            operations.install(app, self.db)
            self.assertNotIn("/admin", {r.path for r in app.routes})
            token = "x" * 64
            os.environ["DIGICELL_ADMIN_TOKEN"] = token
            operations.install(app, self.db)
            self.assertIn("/admin", {r.path for r in app.routes})
            with self.assertRaises(HTTPException):
                operations.authorize("Bearer incorrect")
            operations.authorize("Bearer " + token)
            self.assertNotIn(token, str(operations.overview(self.db)))

    def test_operator_notice_does_not_rewrite_official_prices(self):
        with patch.object(tariffs, "today", return_value="2027-01-31"):
            self.assertEqual(self.admin("tariff", dict(code="DM-05", price=2100, mb=11000,
                                                       date="2027-01-31", revision=0)), 200)
            result = self.ask("Tarifimin qiyməti dəyişib?")
            lead = result["reply"].split("\n")[0]
            self.assertIn("18,00 AZN", lead)
            self.assertNotIn("21,00 AZN", lead)
            self.assertIn("rəsmi bilik bazasında təsdiqlənməyib", result["reply"])
            self.assertIn("21,00 AZN", result["reply"])
            self.assertIn("DM-05", result["source_ids"])

