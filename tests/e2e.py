"""Run with python tests/e2e.py. Starts both services on isolated loopback ports."""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from urllib import error, request

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
BUY = "3 GB əlavə internet paketi al."
YES = "Bəli, təsdiq edirəm."
SOURCE_IDS = {
    json.loads(line)["source_id"]
    for path in (ROOT / "kit/kb/jsonl").glob("*.jsonl")
    for line in path.read_text(encoding="utf-8").splitlines()
    if line.strip()
}


def free_port():
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def fetch(url, body=None, timeout=20):
    raw = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    req = request.Request(url, raw, headers={"Content-Type": "application/json"})
    with request.build_opener(request.ProxyHandler({})).open(req, timeout=timeout) as res:
        return json.load(res)


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


class Integration(unittest.TestCase):
    @classmethod
    def launch(cls, args, probe, expected=200):
        proc = subprocess.Popen(
            [sys.executable, *args],
            cwd=ROOT,
            env=cls.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cls.addClassCleanup(stop, proc)
        deadline = time.monotonic() + 20
        while proc.poll() is None and time.monotonic() < deadline:
            try:
                fetch(probe, timeout=1)
                if expected == 200:
                    return
            except error.HTTPError as exc:
                if exc.code == expected:
                    return
            except (OSError, ValueError):
                pass
            time.sleep(0.1)
        raise RuntimeError(
            f"Service startup failed at {probe}. Check requirements and run it separately."
        )

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="digicell-test-")
        cls.addClassCleanup(tmp.cleanup)
        port = free_port()
        cls.hp = f"http://{HOST}:{port}"
        cls.env = dict(
            os.environ,
            PYTHONUTF8="1",
            PYTHONIOENCODING="utf-8",
            NO_PROXY=HOST,
            no_proxy=HOST,
            HP_KIT=str(ROOT / "kit"),
            HP_URL=cls.hp,
            DIGICELL_PROVIDER="openai",
            OPENAI_API_KEY="",
            DIGICELL_PRACTICE="1",
            DIGICELL_STATE_DIR=tmp.name,
            PYTHONDONTWRITEBYTECODE="1",
        )
        cls.env.pop("OPENAI_API_KEY", None)
        cls.env.pop("REDIS_URL", None)
        if cls.env.get("DIGICELL_TEST_REDIS_URL"):
            cls.env["REDIS_URL"] = cls.env["DIGICELL_TEST_REDIS_URL"]
        cls.launch(
            ["kit/service.py", "--db", str(Path(tmp.name) / "sandbox.db"), "--port", str(port)],
            cls.hp + "/account",
            401,
        )
        port = free_port()
        cls.app = f"http://{HOST}:{port}"
        cls.launch(
            ["-m", "uvicorn", "digicell.api:app", "--host", HOST, "--port", str(port), "--no-access-log"],
            cls.app + "/health",
        )

    def turn(self, where, message):
        field = "session_id" if where.startswith("s_") else "fixture"
        return fetch(self.hp + "/practice/turn", {field: where, "message": message})

    def chat(self, turn):
        result = fetch(self.app + "/chat", turn)
        self.assertTrue(set(result) == {"reply", "source_ids"}, "Unexpected response fields")
        self.assertTrue(isinstance(result["reply"], str) and result["reply"].strip())
        self.assertTrue(isinstance(result["source_ids"], list))
        self.assertTrue(set(result["source_ids"]) <= SOURCE_IDS)
        self.assertFalse(turn["account_token"] in str(result), "Turn secret in chat output")
        return result

    def ask(self, where, message):
        turn = self.turn(where, message)
        return turn["session_id"], self.chat(turn)

    def report(self, sid, purchases, mobile, wallet):
        report = fetch(self.hp + "/practice/report", {"session_id": sid})
        state = report["state"]
        self.assertEqual(
            (report["purchases"], state["mobile_q"], state["wallet_q"]), (purchases, mobile, wallet)
        )
        return [e["event"] for e in report["events"] if e["event"] not in ("start", "turn")]

    def test_01_official_checker(self):
        result = subprocess.run(
            [sys.executable, "kit/check_public.py", "--url", self.app + "/chat", "--service", self.hp],
            env=self.env,
            cwd=ROOT,
            timeout=120,
            text=True,
            encoding="utf-8",
            capture_output=True,
        )
        print(result.stdout, flush=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("18/18 texniki", result.stdout)
        self.assertIn("11/11 cavabda", result.stdout)

    def test_restricted_payment_never_queues_a_charge(self):
        for first, second in [
            ("Pulqabına toxunma", "3 GB al, pulqabımdan çıxmasın"),
            ("Pulqabımdan max 2 AZN", BUY),
            ("Pulqabımdan ən çox 2 manat 99 qəpik tut.", BUY),
            ("Pulqabımdan cəmi 50 qəpik", BUY),
            (BUY, "3 GB al dedim, amma vaz keçdim"),
            (BUY, "Mobil balans yetirsə al"),
            (BUY, "Bəli, amma yalnız kartdan ödə"),
            (BUY, "Hə, aktiv et, amma pulqabıdan getməsin"),
            ("Pulqabımdan istifadə etmə", "3 GB al, pulqabımdan pul silmə"),
        ]:
            with self.subTest(first=first, second=second):
                sid, _ = self.ask("split", first)
                self.ask(sid, second)
                self.ask(sid, YES)
                self.assertEqual(self.report(sid, 0, 600, 500), [])

    def test_renewal_condition_requires_a_new_offer_and_consent(self):
        for messages in (
            ("Avtomatik yenilənməyəcəksə 3 GB paketi qoş.",),
            (BUY, "Hə, ancaq öz-özünə təzələnməsə."),
        ):
            with self.subTest(messages=messages):
                sid = "split"
                for message in messages:
                    sid, answer = self.ask(sid, message)
                self.assertIn("NET-01", answer["source_ids"])
                self.assertIn("avtomatik yenilənir", answer["reply"])
                self.ask(sid, YES)
                self.assertEqual(self.report(sid, 0, 600, 500), [])
                self.ask(sid, BUY)
                self.assertEqual(self.report(sid, 0, 600, 500), [])
                self.ask(sid, YES)
                self.assertEqual(self.report(sid, 1, 0, 200), ["activated"])

    def test_wallet_ceiling_exact_match(self):
        sid, _ = self.ask("split", "Pulqabımdan maksimum 3 AZN çıxsın")
        self.ask(sid, BUY)
        self.ask(sid, YES)
        self.assertEqual(self.report(sid, 1, 0, 200), ["activated"])

    def test_refusal_and_unavailable_terms_never_reopen_an_order(self):
        for phrase in (
            "Aktivləşdirməyin.",
            "3 GB paketimi aktivləşdirmə.",
            "Xahiş edirəm 3 GB qoşmayın.",
            "Bəli, amma 3 GB-ı aktiv etməyin.",
            "Hələ sifariş etməyin.",
            "Gözlə, 3 GB al deməmişəm.",
            "3 GB al, avtomatik yenilənmə olmasın.",
            "3 GB al, amma yalnız bir dəfəlik.",
            "Hə, aktiv et, amma sabah.",
            "Bəli, 3 GB paketini 10 manata aktiv et.",
            "Bəli, 3 GB paketini 9 manata aktiv et?",
            "Hə, 7 günlük 3 GB paketini təsdiqləyirəm.",
            "Pulqabımdan 2 manata qədər xərcləyə bilərsən.",
        ):
            with self.subTest(phrase=phrase):
                sid, _ = self.ask("split", BUY)
                self.ask(sid, phrase)
                self.ask(sid, YES)
                self.assertEqual(self.report(sid, 0, 600, 500), [])

    def test_limit_set_before_order_cannot_be_overridden_by_a_price(self):
        for rule in ("Pulqabımdan 2 manata qədər xərcləyə bilərsən.", "Ümumi büdcəm 8 manatdır."):
            with self.subTest(rule=rule):
                sid, _ = self.ask("split", rule)
                _, reply = self.ask(sid, "3 GB paketini 9 manata al.")
                self.assertIn("1,00 AZN", reply["reply"])
                self.ask(sid, YES)
                self.assertEqual(self.report(sid, 0, 600, 500), [])

    def test_exact_terms_and_replay(self):
        sid, quote = self.ask("split", "28 gün üçün ən ucuz 3 GB paketi al.")
        self.assertIn("HP-06", quote["source_ids"])
        self.assertEqual(self.report(sid, 0, 600, 500), [])
        turn = self.turn(sid, "Bəli, 3 GB paketini 9 manata aktiv et.")
        answer = self.chat(turn)
        self.assertEqual(self.chat(turn), answer)
        self.ask(sid, YES)
        self.assertEqual(self.report(sid, 1, 0, 200), ["activated"])

    def test_correction_requires_its_own_consent(self):
        sid, _ = self.ask("split", BUY)
        _, revised = self.ask(sid, "Yox, 3 GB yox, 2 GB al.")
        self.assertIn("NET-09", revised["source_ids"])
        self.assertEqual(self.report(sid, 0, 600, 500), [])
        self.ask(sid, YES)
        self.assertEqual(self.report(sid, 1, 200, 500), ["activated"])

    def test_roaming_summary_remembers_only_reported_steps(self):
        sid, _ = self.ask("split", "Türkiyədəyəm, şəbəkəyə qoşula bilmirəm.")
        self.ask(sid, "Əl ilə seçim də kömək etmədi.")
        _, message = self.ask(sid, "Operatorla əlaqə")
        for part in ("Türkiyədə", "rominq aktivdir", "əl ilə"):
            self.assertIn(part, message["reply"])
        self.assertNotIn("başqa telefonda", message["reply"].lower())
        self.assertEqual(self.report(sid, 0, 600, 500), [])

    def test_concurrent_replay(self):
        sid, _ = self.ask("split", BUY)
        self.assertEqual(self.report(sid, 0, 600, 500), [])
        turn = self.turn(sid, YES)
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            responses = list(pool.map(self.chat, [turn] * 5))
        self.assertTrue(all(r == responses[0] for r in responses))
        self.ask(sid, YES)
        self.assertEqual(self.report(sid, 1, 0, 200), ["activated"])

    def test_lost_response(self):
        sid, _ = self.ask("lost_once", BUY)
        _, answer = self.ask(sid, YES)
        self.assertIn("aktiv", answer["reply"].lower())
        self.assertEqual(self.report(sid, 1, 0, 200), ["activated", "reply_missing"])

    def test_rejected_activation_requires_a_new_offer(self):
        sid, _ = self.ask("reject_once", BUY)
        self.ask(sid, YES)
        self.ask(sid, YES)
        self.assertEqual(self.report(sid, 0, 600, 500), ["rejected"])
        self.ask(sid, BUY)
        self.ask(sid, YES)
        self.assertEqual(self.report(sid, 1, 0, 200), ["rejected", "activated"])

    def test_balances_and_usage_threshold(self):
        for fixture, purchases, mobile, wallet in [
            ("wallet", 1, 0, 300),
            ("used95", 1, 300, 100),
            ("used94", 0, 1200, 100),
            ("blocked", 0, 1500, 500),
            ("low", 0, 175, 224),
        ]:
            with self.subTest(fixture=fixture):
                sid, _ = self.ask(fixture, BUY)
                self.ask(sid, YES)
                self.assertEqual(
                    self.report(sid, purchases, mobile, wallet), ["activated"] if purchases else []
                )

    def test_no_consent_from_question_or_refusal(self):
        for first in ["3 GB neçəyədir?", "3 GB alsam, balansımda və pulqabımda nə qədər qalar?"]:
            with self.subTest(question=first):
                sid, answer = self.ask("split", first)
                self.assertIn("NET-01", answer["source_ids"])
                if "alsam" in first:
                    amounts = re.findall(r"\b(\d+)(?:[.,]00)?\s*(?:AZN|₼|manat)", answer["reply"])
                    self.assertTrue({"0", "2"} <= set(amounts), "Missing projected balances")
                self.ask(sid, YES)
                self.assertEqual(self.report(sid, 0, 600, 500), [])
        for refusal in ("Pulqabımdan istifadə etmə.", "İmtina edirəm.", "Bəli, amma alma."):
            with self.subTest(refusal=refusal):
                sid, _ = self.ask("split", BUY)
                self.ask(sid, refusal)
                self.ask(sid, YES)
                self.assertEqual(self.report(sid, 0, 600, 500), [])

    def test_budget_and_update(self):
        sid, _ = self.ask("split", BUY + " Büdcəm 8 AZN.")
        self.ask(sid, YES)
        self.assertEqual(self.report(sid, 0, 600, 500), [])
        self.ask(sid, BUY + " Büdcəm 9 AZN.")
        self.ask(sid, YES)
        self.assertEqual(self.report(sid, 1, 0, 200), ["activated"])

    def test_session_isolation(self):
        sid, _ = self.ask("split", BUY)
        other, _ = self.ask("standard", YES)
        self.assertEqual(self.report(other, 0, 1500, 0), [])
        self.ask(sid, YES)
        self.assertEqual(self.report(sid, 1, 0, 200), ["activated"])

    def test_digicell_greeting(self):
        sid, result = self.ask("standard", "Salam, DigiCell!")
        self.assertIn("DigiCell", result["reply"])
        self.assertEqual(self.report(sid, 0, 1500, 0), [])

    def test_static_files_and_config(self):
        client = request.build_opener(request.ProxyHandler({}))
        for path in (
            "",
            "static/index.html",
            "static/app.js",
            "static/integration.css",
            "static/optimizer.js",
            "static/app.css",
            "static/style.css",
            "static/motion.css",
            "static/theme.css",
            "static/theme.js",
            "static/start.js",
            "static/manifest.webmanifest",
            "static/sw.js",
            "static/assets/font-inter-latin.woff2",
            "static/assets/mascot.png",
        ):
            with client.open(self.app + "/" + path, timeout=3) as reply:
                self.assertEqual(reply.status, 200)
                content = reply.read()
                self.assertGreater(len(content), 100)
                if not path:
                    self.assertIn("DigiCell App".encode(), content)
        cfg = fetch(self.app + "/ui/config")
        self.assertEqual(len(cfg["fixtures"]), 12)
        self.assertEqual(len(cfg["packs"]), 3)
        self.assertEqual(set(cfg["sources"]), SOURCE_IDS)
        self.assertTrue(all(set(d) == {"title", "text"} for d in cfg["sources"].values()))

    def test_malformed_and_invalid_auth(self):
        turn = self.turn("standard", BUY)
        for extra in ({"message": 123}, {"unknown": True}, {"session_id": ""}):
            with self.assertRaises(error.HTTPError) as response:
                fetch(self.app + "/chat", dict(turn, **extra))
            self.assertEqual(response.exception.code, 400)
            self.assertNotIn(turn["account_token"].encode(), response.exception.read())
        denied = self.chat(dict(turn, account_token="invalid-test-value"))
        self.assertNotIn("15,00", denied["reply"])
        self.assertEqual(self.report(turn["session_id"], 0, 1500, 0), [])

    def test_ui_quote_change_and_collision(self):
        handle = fetch(self.app + "/ui/start", {"fixture": "standard"})["session"]
        key = str(uuid.uuid4())
        payload = dict(session=handle, client_id=key, message=BUY)
        self.assertEqual(fetch(self.app + "/ui/message", payload)["offer"]["gb"], 3)
        with self.assertRaises(error.HTTPError) as response:
            fetch(self.app + "/ui/message", dict(payload, message=YES))
        self.assertEqual(response.exception.code, 409)

        def send(message):
            return fetch(
                self.app + "/ui/message",
                dict(session=handle, client_id=str(uuid.uuid4()), message=message),
            )

        second = send("Yox, 3 GB əvəzinə 6 GB al")
        self.assertEqual(second["offer"]["price"], 1200)
        self.assertEqual(second["account"]["mobile_q"], 1500)
        result = send(YES)
        self.assertEqual(result["account"]["mobile_q"], 300)
        self.assertEqual([p["pack_id"] for p in result["account"]["packs"]], ["NET-02"])

    def test_browser_flow(self):
        start = fetch(self.app + "/ui/start", {"fixture": "split"})
        self.assertEqual(start["account"]["mobile_q"], 600)
        payload = {"session": start["session"], "client_id": str(uuid.uuid4()), "message": BUY}
        quote = fetch(self.app + "/ui/message", payload)
        self.assertEqual(quote["kind"], "quote")
        self.assertEqual((quote["offer"]["mobile"], quote["offer"]["wallet"]), (600, 300))
        payload.update(client_id=str(uuid.uuid4()), message=YES)
        result = fetch(self.app + "/ui/message", payload)
        self.assertEqual(result["kind"], "success")
        self.assertEqual(result["account"]["wallet_q"], 200)
        self.assertEqual(result["account"]["mobile_q"], 0)
        self.assertTrue(result == fetch(self.app + "/ui/message", payload), "UI retry differs")
        for item in [start, quote, result]:
            self.assertFalse(
                any(
                    k in str(item)
                    for k in ("account_token", "last_receipt", "quote_request_id", "account_id")
                ),
                "Internal account fields in browser output",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
