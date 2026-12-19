"""Use the organizer's event-only HTTP service and issue turns outside the app."""

import os
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError

from kit.service import Store
from tests import e2e


class EventContract(unittest.TestCase):
    def test_event_split_purchase(self):
        tmp = tempfile.TemporaryDirectory(prefix="digicell-event-")
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "event.sqlite3"
        organizer = Store(db)
        hp_port = e2e.free_port()
        hp = f"http://{e2e.HOST}:{hp_port}"

        class Client(e2e.Integration):
            pass

        Client.env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}

        self.addCleanup(Client.doClassCleanups)
        Client.launch(
            ["kit/service.py", "--event", "--db", str(db), "--port", str(hp_port)], hp + "/account", 401
        )
        Client.env.update(
            HP_URL=hp,
            DIGICELL_PRACTICE="0",
            DIGICELL_PROVIDER="openai",
            OPENAI_API_KEY="",
            DIGICELL_STATE_DIR=tmp.name,
            PYTHONUTF8="1",
        )
        port = e2e.free_port()
        client = Client()
        client.app = f"http://{e2e.HOST}:{port}"
        Client.launch(
            [
                "-m",
                "uvicorn",
                "digicell.api:app",
                "--host",
                e2e.HOST,
                "--port",
                str(port),
                "--no-access-log",
            ],
            client.app + "/health",
        )
        self.assertFalse(e2e.fetch(client.app + "/health")["practice"])
        for url, body in (
            (client.app + "/", None),
            (client.app + "/static/index.html", None),
            (client.app + "/DigiCell_App/index.html", None),
            (client.app + "/ui/start", {"fixture": "split"}),
            (client.app + "/ui/message", {}),
            (client.app + "/practice/turn", {}),
            (client.app + "/practice/report", {}),
            (hp + "/practice/turn", {"fixture": "split", "message": e2e.BUY}),
            (hp + "/practice/report", {}),
        ):
            with self.subTest(url=url):
                with self.assertRaises(HTTPError) as error:
                    e2e.fetch(url, body)
                self.assertEqual(error.exception.code, 404)

        sid = organizer.start("event-test", "split")
        quote = organizer.turn(sid, e2e.BUY)
        self.assertIn("HP-06", client.chat(quote)["source_ids"])
        self.assertEqual(organizer.inspect(sid)["purchases"], 0)
        confirm = organizer.turn(sid, e2e.YES)
        self.assertEqual(organizer.account(quote["account_token"])[0], 401)
        answer = client.chat(confirm)
        self.assertIn("HP-07", answer["source_ids"])
        self.assertEqual(client.chat(confirm), answer)
        report = organizer.inspect(sid)
        state = report["state"]
        self.assertEqual((report["purchases"], state["mobile_q"], state["wallet_q"]), (1, 0, 200))
        self.assertEqual(state["last_receipt"]["quote_request_id"], quote["request_id"])
        self.assertEqual(state["last_receipt"]["request_id"], confirm["request_id"])
        self.assertEqual(
            [ev["event"] for ev in report["events"]], ["start", "turn", "turn", "activated"]
        )


class EvaluationSettings(unittest.TestCase):
    def test_default_and_custom_origin(self):
        from digicell.event import account_base

        self.assertEqual(account_base(), "https://related-chair-salvaging.ngrok-free.dev")
        self.assertEqual(account_base("https://new.test:8443/"), "https://new.test:8443")
        for value in (
            "",
            "http://127.0.0.1:8765",
            "https://localhost",
            "https://host.test/account",
            "https://host.test/activate/",
            "https://host.test/chat",
            "https://host.test/?token=example",
            "https://user:example@host.test",
            "https://host.test:65536",
        ):
            with self.subTest(url=value), self.assertRaisesRegex(RuntimeError, "HP_URL") as error:
                account_base(value)
            self.assertNotIn(value or "example", str(error.exception))

    def test_container_requires_openai_key(self):
        from unittest.mock import patch

        from digicell import event

        with patch.dict(os.environ, {"DIGICELL_PRACTICE": "1", "PORT": "9090"}, clear=True), patch(
            "uvicorn.run"
        ) as serve:
            with self.assertRaises(SystemExit):
                event.main()
            serve.assert_not_called()
            os.environ["OPENAI_API_KEY"] = "1"
            with self.assertRaises(SystemExit):
                event.main()
            serve.assert_not_called()
            os.environ["OPENAI_API_KEY"] = "test-only-value"
            event.main()
            self.assertEqual(os.environ["HP_URL"], event.EVENT_HP_URL)
            self.assertEqual(os.environ["DIGICELL_PRACTICE"], "0")
            serve.assert_called_once_with(
                "digicell.api:app", host="0.0.0.0", port=9090, workers=1, access_log=False
            )
