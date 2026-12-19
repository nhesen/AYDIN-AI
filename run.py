"""One-command loopback launcher. Evaluation containers use python -m digicell.event."""

from __future__ import annotations

import argparse
import getpass
import http.client
import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
import warnings
import webbrowser
from contextlib import ExitStack, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from digicell import config

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"


def port_number(raw: str) -> int:
    port = int(raw)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port 1–65535 aralığında olmalıdır.")
    return port


def check_port(port: int, option: str = "--port") -> None:
    with socket.socket() as sock:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((HOST, port))
        except OSError as exc:
            raise RuntimeError(f"{port} portu açılmır. {option} ilə başqa port seçin.") from exc


def wait_ready(proc, port, path, expected):
    deadline = time.monotonic() + 30
    while proc.poll() is None and time.monotonic() < deadline:
        conn = http.client.HTTPConnection(HOST, port, timeout=0.5)
        try:
            conn.request("GET", path)
            if conn.getresponse().status == expected:
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(0.12)
    raise RuntimeError(f"{port} portunda xidmət başlamadı. Yuxarıdakı xəta mesajını yoxlayın.")


@contextmanager
def process(args, env, port, path, status):
    proc = subprocess.Popen([sys.executable, "-u", *args], cwd=ROOT, env=env)
    try:
        wait_ready(proc, port, path, status)
        yield proc
    finally:
        if proc.poll() is None:
            if os.name == "nt":
                # Ctrl+C already reached the subprocesses sharing this console.
                try:
                    proc.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    proc.terminate()
            else:
                proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def openai_key() -> str:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key and sys.stdin is not None and sys.stdin.isatty():
        try:
            # A console without hidden input must never fall back to echoing the key.
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass("OpenAI API açarı (gizli, yalnız bu sessiya üçün): ").strip()
        except (EOFError, OSError, getpass.GetPassWarning):
            pass
    if not key or any(c in key for c in ("\r", "\n", "\x00")):
        raise RuntimeError("OPENAI_API_KEY təyin edin və ya BASLA.cmd faylını terminalda açın.")
    return key


@contextmanager
def temporary_environment(**values):
    previous = {name: os.environ.get(name) for name in values}
    try:
        for name, value in values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def check_openai() -> int:
    key = openai_key()
    with temporary_environment(DIGICELL_PROVIDER="openai", OPENAI_API_KEY=key):
        try:
            from digicell.openai_api import smoke_test

            ok, message = smoke_test()
            print(message.replace(key, "[gizli]"), flush=True)
        except Exception:
            # Third-party exceptions may contain request details.
            raise RuntimeError("OpenAI bağlantısını yoxlamaq alınmadı.") from None
    return 0 if ok else 1


def start(args):
    event = getattr(args, "event", False)
    if event:
        from digicell.event import account_base

        event_url = account_base(os.environ.get("HP_URL"))
    provider = config.get("DIGICELL_PROVIDER", "").strip().lower()
    if getattr(args, "openai", False):
        provider = "openai"
    elif provider and provider != "openai":
        raise RuntimeError("Yalnız OpenAI dəstəklənir. DIGICELL_PROVIDER=openai seçin.")
    provider = "openai"
    # Do not create a sandbox or start a process if the API cannot bind.
    check_port(args.port)
    key = openai_key()
    # Keep the kit and any new browser process outside the credential scope.
    admin = config.get("DIGICELL_ADMIN_TOKEN")
    with temporary_environment(OPENAI_API_KEY=None, DIGICELL_ADMIN_TOKEN=None,
                               **{config.LEGACY_ADMIN_TOKEN: None}), ExitStack() as stack:
        env = dict(config.environment(os.environ), PYTHONUTF8="1", PYTHONUNBUFFERED="1", DIGICELL_PROVIDER=provider)
        services = []
        if event:
            env.update(HP_URL=event_url, DIGICELL_PRACTICE="0")
        elif not env.get("HP_URL", "").strip():
            if args.service_port == args.port:
                raise RuntimeError("İki xidmət üçün fərqli port seçin.")
            check_port(args.service_port, "--service-port")
            tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="digicell-")))
            env["HP_URL"] = f"http://{HOST}:{args.service_port}"
            env.setdefault("DIGICELL_STATE_DIR", str(tmp))
            env.setdefault("DIGICELL_PRACTICE", "1")
            services.append(
                stack.enter_context(
                    process(
                        [
                            "kit/service.py",
                            "--port",
                            str(args.service_port),
                            "--db",
                            str(tmp / "practice.db"),
                        ],
                        env,
                        args.service_port,
                        "/account",
                        401,
                    )
                )
            )
        else:
            env.setdefault("DIGICELL_PRACTICE", "0")

        try:
            endpoint = urlsplit(env["HP_URL"])
            hp_port = endpoint.port or (443 if endpoint.scheme == "https" else 80)
        except ValueError:
            raise RuntimeError("HP_URL ünvanı düzgün deyil.") from None
        if endpoint.hostname in {HOST, "localhost"} and hp_port == args.port:
            raise RuntimeError("HP_URL tətbiqin özünə yönəlir. --port ilə başqa port seçin.")
        practice = env["DIGICELL_PRACTICE"].lower() in {"1", "yes", "true"} and endpoint.hostname in {
            HOST,
            "localhost",
            "::1",
        }
        if not practice:
            env["DIGICELL_PRACTICE"] = "0"
        api_env = env.copy()
        if admin or practice:
            api_env["DIGICELL_ADMIN_TOKEN"] = admin or secrets.token_hex(24)
        if key:
            api_env["OPENAI_API_KEY"] = key
            api_env.setdefault("DIGICELL_VECTOR_MODE", "hybrid")
        services.append(
            stack.enter_context(
                process(
                    [
                        "-m",
                        "uvicorn",
                        "digicell.api:app",
                        "--host",
                        HOST,
                        "--port",
                        str(args.port),
                        "--workers",
                        "1",
                        "--no-access-log",
                    ],
                    api_env,
                    args.port,
                    "/health",
                    200,
                )
            )
        )
        base = f"http://{HOST}:{args.port}"
        print("DigiCell", base + ("/" if practice else "/chat"), flush=True)
        if event:
            print("Qiymətləndirmə rejimi aktivdir. Təhvil üçün ayrıca açıq HTTPS /chat ünvanı lazımdır.", flush=True)
        print("Dayandırmaq üçün Ctrl+C basın.", flush=True)
        if practice:
            print("DigiCell operator paneli", base + "/admin", flush=True)
            if not admin:
                print("Yalnız bu lokal sınağın giriş açarı", api_env["DIGICELL_ADMIN_TOKEN"], flush=True)
        if practice and not args.no_browser:
            try:
                webbrowser.open(base + "/")
            except (webbrowser.Error, OSError):
                print("Ünvanı brauzerdə açın.", base)
        while all(proc.poll() is None for proc in services):
            time.sleep(0.4)
        if any(proc.returncode not in (None, 0) for proc in services):
            raise RuntimeError("Xidmət gözlənilmədən dayandı.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=port_number, default=8080)
    parser.add_argument("--service-port", type=port_number, default=8765)
    parser.add_argument("--event", action="store_true", help="Təşkilatçıların hesab xidməti ilə işə sal")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--openai", action="store_true", help="OpenAI ilə başlat")
    parser.add_argument(
        "--check-openai", action="store_true", help="Bir OpenAI sorğusu ilə yoxla və çıx"
    )
    parser.add_argument(
        "--best-measured",
        action="store_true",
        help="Yerli canlı sınağın nəticəsinə görə OpenAI profilini seç",
    )
    args = parser.parse_args()
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        profile = config.get("DIGICELL_OPENAI_PROFILE")
        if args.best_measured:
            from tools.compare_openai import measured_winner

            model, tier, effort = measured_winner()
            profile = f"{model}:{effort}"
            args.openai = True
            print(f"Canlı sınaq üzrə seçim · {model} · {tier} · {effort}", flush=True)
        with temporary_environment(DIGICELL_OPENAI_PROFILE=profile):
            if args.check_openai:
                return check_openai()
            start(args)
    except KeyboardInterrupt:
        return 0
    except (RuntimeError, OSError, ValueError) as exc:
        print("DigiCell:", exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
