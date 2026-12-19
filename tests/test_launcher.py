"""Check startup policy without touching a user's browser, Redis, or listening services."""

import os
import socket
import unittest
from argparse import ArgumentTypeError, Namespace
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import run


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.args = Namespace(port=8080, service_port=8765, no_browser=False)
        self.enter(patch.dict(os.environ, {}, clear=True))
        self.browser = self.enter(patch.object(run.webbrowser, "open"))
        self.enter(patch("builtins.print"))
        child = SimpleNamespace(poll=lambda: 0, returncode=0)
        self.launch = self.enter(patch.object(run, "process", return_value=nullcontext(child)))
        self.check = self.enter(patch.object(run, "check_port"))

    def enter(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_isolated_practice_and_browser(self):
        run.start(self.args)
        kit, api = self.launch.call_args_list
        command = kit.args[0]
        self.assertEqual(command[0], "kit/service.py")
        database = Path(command[command.index("--db") + 1])
        env = api.args[1]
        self.assertEqual(env["HP_URL"], "http://127.0.0.1:8765")
        self.assertEqual(env["AYDIN_PRACTICE"], "1")
        self.assertEqual(Path(env["AYDIN_STATE_DIR"]), database.parent)
        self.assertFalse(database.parent.exists())
        self.browser.assert_called_once_with("http://127.0.0.1:8080/")

    def test_external_service_never_launches_the_kit(self):
        for host, flag, expected in [
            ("127.0.0.1", None, "0"),
            ("localhost", "1", "1"),
            ("example.org", "1", "0"),
        ]:
            with self.subTest(host=host):
                self.launch.reset_mock()
                self.browser.reset_mock()
                os.environ["HP_URL"] = f"http://{host}:8765"
                if flag is not None:
                    os.environ["AYDIN_PRACTICE"] = flag
                run.start(self.args)
                self.assertEqual(self.launch.call_count, 1)
                self.assertEqual(self.launch.call_args.args[1]["AYDIN_PRACTICE"], expected)
                self.assertEqual(self.browser.called, expected == "1")

    def test_no_browser(self):
        self.args.no_browser = True
        run.start(self.args)
        self.browser.assert_not_called()

    def test_bad_ports_fail_before_spawning_any_process(self):
        for raw in ("0", "65536"):
            with self.assertRaises(ArgumentTypeError):
                run.port_number(raw)
        self.args.service_port = self.args.port
        with self.assertRaises(RuntimeError):
            run.start(self.args)
        self.args.service_port = 8765
        self.check.side_effect = RuntimeError("in use")
        with self.assertRaises(RuntimeError):
            run.start(self.args)
        self.launch.assert_not_called()

    def test_points_to_itself(self):
        os.environ["HP_URL"] = "http://127.0.0.1:8080"
        with self.assertRaisesRegex(RuntimeError, "HP_URL"):
            run.start(self.args)
        self.launch.assert_not_called()

    def test_invalid_service_port_is_not_echoed(self):
        os.environ["HP_URL"] = "http://localhost:private-value"
        with self.assertRaisesRegex(RuntimeError, "HP_URL") as exc:
            run.start(self.args)
        self.assertNotIn("private-value", str(exc.exception))
        self.launch.assert_not_called()


class SocketTests(unittest.TestCase):
    def test_occupied_port(self):
        with socket.socket() as listener:
            listener.bind((run.HOST, 0))
            listener.listen()
            port = listener.getsockname()[1]
            with self.assertRaisesRegex(RuntimeError, str(port)):
                run.check_port(port)
        run.check_port(port)
