"""One-command loopback launcher. Production deployments use ayla.api:app directly."""

from __future__ import annotations

import argparse
import http.client
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import webbrowser
from contextlib import ExitStack, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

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


def start(args):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    # Do not create a sandbox or start a process if the API cannot bind.
    check_port(args.port)
    with ExitStack() as stack:
        services = []
        if not env.get("HP_URL", "").strip():
            if args.service_port == args.port:
                raise RuntimeError("İki xidmət üçün fərqli port seçin.")
            check_port(args.service_port, "--service-port")
            tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="aydin-")))
            env["HP_URL"] = f"http://{HOST}:{args.service_port}"
            env.setdefault("AYDIN_STATE_DIR", str(tmp))
            env.setdefault("AYDIN_PRACTICE", "1")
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
            env.setdefault("AYDIN_PRACTICE", "0")

        try:
            endpoint = urlsplit(env["HP_URL"])
            hp_port = endpoint.port or (443 if endpoint.scheme == "https" else 80)
        except ValueError:
            raise RuntimeError("HP_URL ünvanı düzgün deyil.") from None
        if endpoint.hostname in {HOST, "localhost"} and hp_port == args.port:
            raise RuntimeError("HP_URL tətbiqin özünə yönəlir. --port ilə başqa port seçin.")
        practice = env["AYDIN_PRACTICE"].lower() in {"1", "yes", "true"} and endpoint.hostname in {
            HOST,
            "localhost",
            "::1",
        }
        if not practice:
            env["AYDIN_PRACTICE"] = "0"
        services.append(
            stack.enter_context(
                process(
                    [
                        "-m",
                        "uvicorn",
                        "ayla.api:app",
                        "--host",
                        HOST,
                        "--port",
                        str(args.port),
                        "--workers",
                        "1",
                        "--no-access-log",
                    ],
                    env,
                    args.port,
                    "/health",
                    200,
                )
            )
        )
        base = f"http://{HOST}:{args.port}"
        print("AYDIN AI", base + ("/" if practice else "/chat"), flush=True)
        print("Dayandırmaq üçün Ctrl+C basın.", flush=True)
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
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        start(args)
    except KeyboardInterrupt:
        return 0
    except (RuntimeError, OSError, ValueError) as exc:
        print("AYDIN AI:", exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
