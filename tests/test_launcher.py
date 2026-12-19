"""Check startup policy without touching a user's browser, Redis, or listening services."""

import os
import socket
import unittest
from argparse import ArgumentTypeError, Namespace
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import run


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.args = Namespace(port=8080, service_port=8765, no_browser=False)
        self.enter(patch.dict(os.environ, {}, clear=True))
        self.browser = self.enter(patch.object(run.webbrowser, "open"))
        self.output = self.enter(patch("builtins.print"))
        self.prompt = self.enter(patch.object(run.getpass, "getpass", return_value="test-only-input"))
        self.terminal = self.enter(patch.object(run.sys, "stdin"))
        self.terminal.isatty.return_value = False
        self.smoke = Mock(return_value=(True, "Connected"))
        self.enter(patch.dict(run.sys.modules, {"ayla.openai_api": SimpleNamespace(smoke_test=self.smoke)}))
        child = SimpleNamespace(poll=lambda: 0, returncode=0)
        self.launch = self.enter(patch.object(run, "process", return_value=nullcontext(child)))
        self.check = self.enter(patch.object(run, "check_port"))

    def enter(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def cli(self, *flags):
        with patch.object(run.sys, "argv", ["run.py", *flags]), patch.object(run.signal, "signal"):
            return run.main()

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

    def test_event_launches_only_the_api_and_is_scoped_to_its_child(self):
        os.environ.update(OPENAI_API_KEY="test-only-value", AYDIN_PRACTICE="1")
        self.assertEqual(self.cli("--event"), 0)
        self.launch.assert_called_once()
        command, env = self.launch.call_args.args[:2]
        self.assertIn("ayla.api:app", command)
        self.assertIn("--no-access-log", command)
        self.assertEqual(env["HP_URL"], "https://related-chair-salvaging.ngrok-free.dev")
        self.assertEqual(env["AYDIN_PRACTICE"], "0")
        self.assertEqual(env["AYDIN_PROVIDER"], "openai")
        self.assertNotIn("HP_URL", os.environ)
        self.assertEqual(os.environ["AYDIN_PRACTICE"], "1")
        self.browser.assert_not_called()
        self.assertNotIn("test-only-value", str(self.output.call_args_list))
        script = (run.ROOT / "EVENT.cmd").read_text(encoding="ascii")
        self.assertIn('call "%~dp0BASLA.cmd" --event --openai %*', script)
        self.assertNotIn("OPENAI_API_KEY", script)

    def test_event_rejects_practice_url_and_route_before_prompting(self):
        self.terminal.isatty.return_value = True
        for url in ("http://127.0.0.1:8765", "https://event.test/chat"):
            os.environ["HP_URL"] = url
            self.assertEqual(self.cli("--event"), 1)
        self.prompt.assert_not_called()
        self.launch.assert_not_called()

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

    def test_default_interactive_launch_prompts_for_openai(self):
        self.terminal.isatty.return_value = True
        self.assertEqual(self.cli(), 0)
        self.prompt.assert_called_once()
        api_env = self.launch.call_args.args[1]
        self.assertEqual(api_env["AYDIN_PROVIDER"], "openai")
        self.assertEqual(api_env["OPENAI_API_KEY"], "test-only-input")
        self.assertNotIn("OPENAI_API_KEY", os.environ)
        self.smoke.assert_not_called()

    def test_default_headless_launch_stays_local_unless_key_supplied(self):
        for terminal, key, expected in (
            (False, "", "qwen"),
            (True, "   ", "qwen"),
            (False, "test-only-value", "openai"),
        ):
            with self.subTest(terminal=terminal, provider=expected):
                self.terminal.isatty.return_value = terminal
                os.environ["OPENAI_API_KEY"] = key
                self.assertEqual(self.cli("--no-browser"), 0)
                api_env = self.launch.call_args.args[1]
                self.assertEqual(api_env["AYDIN_PROVIDER"], expected)
                self.assertEqual("OPENAI_API_KEY" in api_env, expected == "openai")
        self.prompt.assert_not_called()
        self.smoke.assert_not_called()

    def test_explicit_qwen_ignores_inherited_key(self):
        self.terminal.isatty.return_value = True
        os.environ.update(AYDIN_PROVIDER="qwen", OPENAI_API_KEY="unused-test-value")
        self.assertEqual(self.cli(), 0)
        for command in self.launch.call_args_list:
            self.assertNotIn("OPENAI_API_KEY", command.args[1])
        self.assertEqual(self.launch.call_args.args[1]["AYDIN_PROVIDER"], "qwen")
        self.smoke.assert_not_called()
        self.prompt.assert_not_called()

    def test_only_api_receives_inherited_key(self):
        os.environ.update(AYDIN_PROVIDER="openai", OPENAI_API_KEY="test-only-value")
        self.browser.side_effect = lambda url: self.assertNotIn("OPENAI_API_KEY", os.environ)
        self.assertEqual(self.cli(), 0)
        kit, api = self.launch.call_args_list
        self.assertNotIn("OPENAI_API_KEY", kit.args[1])
        self.assertEqual(api.args[1]["OPENAI_API_KEY"], "test-only-value")
        self.assertEqual(api.args[1]["AYDIN_PROVIDER"], "openai")
        self.assertEqual(os.environ["OPENAI_API_KEY"], "test-only-value")
        for cmd in (kit, api):
            self.assertNotIn("test-only-value", str(cmd.args[0]))
        self.assertNotIn("test-only-value", str(self.output.call_args_list))
        self.prompt.assert_not_called()
        self.smoke.assert_not_called()

    def test_openai_prompt_does_not_persist_or_probe(self):
        os.environ["AYDIN_PROVIDER"] = "qwen"
        self.terminal.isatty.return_value = True
        self.assertEqual(self.cli("--openai"), 0)
        self.prompt.assert_called_once()
        kit, api = self.launch.call_args_list
        self.assertNotIn("OPENAI_API_KEY", kit.args[1])
        self.assertEqual(api.args[1]["OPENAI_API_KEY"], "test-only-input")
        self.assertEqual(api.args[1]["AYDIN_PROVIDER"], "openai")
        self.assertNotIn("OPENAI_API_KEY", os.environ)
        self.assertNotIn("test-only-input", str(self.output.call_args_list))
        self.smoke.assert_not_called()

    def test_noninteractive_missing_key_never_starts(self):
        os.environ["AYDIN_PROVIDER"] = "openai"
        for flags in ((), ("--openai",), ("--check-openai",)):
            with self.subTest(flags=flags):
                self.assertEqual(self.cli(*flags), 1)
                self.assertIn("OPENAI_API_KEY", str(self.output.call_args))
        self.prompt.assert_not_called()
        self.launch.assert_not_called()
        self.smoke.assert_not_called()

    def test_hidden_input_failure_does_not_fall_back_to_echo(self):
        self.terminal.isatty.return_value = True
        self.prompt.side_effect = [run.getpass.GetPassWarning(), EOFError(), "   "]
        for _ in range(3):
            self.assertEqual(self.cli("--openai"), 1)
            self.assertIn("OPENAI_API_KEY", str(self.output.call_args))
        self.launch.assert_not_called()

    def test_single_smoke_check_without_services(self):
        self.terminal.isatty.return_value = True
        os.environ["AYDIN_PROVIDER"] = "qwen"

        def check():
            self.assertEqual(os.environ["AYDIN_PROVIDER"], "openai")
            self.assertEqual(os.environ["OPENAI_API_KEY"], "test-only-input")
            return True, "Connected"

        self.smoke.side_effect = check
        self.assertEqual(self.cli("--openai", "--check-openai"), 0)
        self.smoke.assert_called_once_with()
        self.prompt.assert_called_once()
        self.check.assert_not_called()
        self.launch.assert_not_called()
        self.browser.assert_not_called()
        self.assertNotIn("OPENAI_API_KEY", os.environ)
        self.assertEqual(os.environ["AYDIN_PROVIDER"], "qwen")
        self.assertIn("Connected", str(self.output.call_args))
        self.assertNotIn("test-only-input", str(self.output.call_args_list))

    def test_smoke_failure_returns_error_and_redacts(self):
        os.environ["OPENAI_API_KEY"] = "test-only-value"
        self.smoke.side_effect = [(False, "Rejected test-only-value"), OSError("test-only-value")]
        for _ in range(2):
            self.assertEqual(self.cli("--check-openai"), 1)
        self.assertEqual(self.smoke.call_count, 2)
        self.prompt.assert_not_called()
        self.launch.assert_not_called()
        self.assertNotIn("test-only-value", str(self.output.call_args_list))

    def test_windows_batch_scopes(self):
        def script(name):
            text = (run.ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("%OPENAI_API_KEY%", text)
            return text.splitlines()

        setup = script("BASLA.cmd")
        self.assertIn('if not defined AYDIN_PROVIDER set "AYDIN_PROVIDER=openai"', setup)
        self.assertIn('if not defined AYDIN_OPENAI_MODE set "AYDIN_OPENAI_MODE=fast"', setup)
        clear = setup.index('set "OPENAI_API_KEY="')
        self.assertEqual(setup[clear - 1], "setlocal")
        restore = setup.index("endlocal")
        for i, line in enumerate(setup):
            if "-m pip" in line or "-m ensurepip" in line or "-m venv" in line:
                self.assertTrue(clear < i < restore)
        self.assertEqual(setup[restore + 1], '"%VENV%" run.py %*')
        model = script("tools/windows/MODEL.cmd")
        self.assertIn('set "AYDIN_PROVIDER=qwen"', model)
        self.assertLess(model.index('set "OPENAI_API_KEY="'), model.index("ollama list >nul"))

    def test_dialogue_benchmark_refreshes_pinned_dependencies_in_existing_venv(self):
        launcher = (run.ROOT / "tools/windows/DIALOQ_TEST.cmd").read_text("utf-8")
        install = launcher.index("-m pip install --disable-pip-version-check -r requirements.txt")
        self.assertLess(launcher.index('set "OPENAI_API_KEY="'), install)
        self.assertLess(install, launcher.index("endlocal"))
        self.assertNotIn("goto run", launcher.lower())

    def test_local_launcher_never_pulls_models(self):
        script = (run.ROOT / "tools/windows/LOCAL.cmd").read_text(encoding="ascii")
        self.assertIn('set "AYDIN_PROVIDER=qwen"', script)
        self.assertIn('set "OPENAI_API_KEY="', script)
        self.assertNotIn("ollama pull", script.lower())
        self.assertIn(r'call "%~dp0..\..\BASLA.cmd" %*', script)
        self.assertIn("LOCAL.cmd", (run.ROOT / "tools/windows/MODEL.cmd").read_text(encoding="utf-8"))

    def test_windows_shortcuts_resolve_from_their_own_directory(self):
        from tools.package_event import FILES

        shortcuts = run.ROOT / "tools" / "windows"
        for name in ("OPENAI", "ULTRAFAST", "LOCAL", "MODEL", "MODEL_TEST", "DIALOQ_TEST"):
            with self.subTest(name=name):
                path = shortcuts / f"{name}.cmd"
                text = path.read_text("utf-8")
                bundled = path.relative_to(run.ROOT).as_posix() in FILES
                self.assertEqual(bundled, not name.endswith("_TEST"))
                if name.endswith("_TEST"):
                    self.assertIn(r'pushd "%~dp0..\.."', text)
                if name != "DIALOQ_TEST":
                    self.assertIn(r'call "%~dp0..\..\BASLA.cmd"', text)
                    self.assertTrue((path.parent / "../../BASLA.cmd").is_file())

    def test_windows_openai_modes(self):
        routes = (("OPENAI.cmd", "fast"), ("ULTRAFAST.cmd", "ultrafast"))
        for name, mode in routes:
            with self.subTest(script=name):
                script = (run.ROOT / "tools/windows" / name).read_text(encoding="ascii")
                self.assertNotIn("OPENAI_API_KEY", script)
                lines = script.splitlines()
                self.assertTrue(lines[1].startswith("setlocal "))
                self.assertEqual(lines[2], 'set "AYDIN_PROVIDER=openai"')
                self.assertEqual(lines[3], f'set "AYDIN_OPENAI_MODE={mode}"')
                self.assertEqual(lines[4:], [r'call "%~dp0..\..\BASLA.cmd" --openai %*', "exit /b %errorlevel%"])


class SocketTests(unittest.TestCase):
    def test_occupied_port(self):
        with socket.socket() as listener:
            listener.bind((run.HOST, 0))
            listener.listen()
            port = listener.getsockname()[1]
            with self.assertRaisesRegex(RuntimeError, str(port)):
                run.check_port(port)
        run.check_port(port)
