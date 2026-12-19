"""Exercise /chat on two loopback processes with shared session storage.

    python -m tests.load_chat
    python -m tests.load_chat --backend redis  # needs redis-server on PATH

Print one JSON document and exit nonzero on failed checks. The test owns all
servers and generates synthetic accounts using the official event simulator.
Latency covers each HTTP POST through to its response, including any internal
account calls. Neither model latency nor an external network is simulated.
"""

from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kit.service import FIXTURES, Store
from tests import e2e


def start_redis(server, directory):
    """Only use a new, private loopback instance. Never touch the host's data."""
    import redis

    executable = shutil.which("redis-server")
    if not executable:
        raise RuntimeError("Install redis-server or use --backend sqlite")
    port = e2e.free_port()
    proc = subprocess.Popen(
        [
            executable,
            "--bind",
            e2e.HOST,
            "--port",
            str(port),
            "--dir",
            directory,
            "--save",
            "",
            "--appendonly",
            "no",
            "--protected-mode",
            "yes",
        ],
        env=server.env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    server.addClassCleanup(e2e.stop, proc)
    url = f"redis://{e2e.HOST}:{port}/0"
    deadline = time.monotonic() + 8
    with redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1) as client:
        while proc.poll() is None and time.monotonic() < deadline:
            try:
                if client.info("server")["process_id"] == proc.pid:
                    return url
            except redis.ConnectionError:
                time.sleep(0.05)
    raise RuntimeError("Isolated Redis failed to start")


@contextmanager
def cluster(backend, *, live=False):
    class Server(e2e.Integration):
        pass

    with tempfile.TemporaryDirectory(prefix="digicell-load-") as tmp:
        try:
            env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TMP", "TEMP") if k in os.environ}
            port = e2e.free_port()
            hp = f"http://{e2e.HOST}:{port}"
            env.update(
                DIGICELL_STATE_DIR=tmp,
                HP_URL=hp,
                DIGICELL_PRACTICE="0",
                DIGICELL_PROVIDER="openai",
                OPENAI_API_KEY="",
                PYTHONUTF8="1",
                PYTHONDONTWRITEBYTECODE="1",
            )
            Server.env = env
            path = Path(tmp) / "event.db"
            organizer = Store(path)
            Server.launch(
                ["kit/service.py", "--event", "--port", str(port), "--db", str(path)],
                hp + "/account",
                401,
            )
            if backend == "redis":
                env["REDIS_URL"] = start_redis(Server, tmp)
            if live:
                env.update(
                    DIGICELL_PROVIDER="openai",
                    OPENAI_API_KEY=os.environ["OPENAI_API_KEY"],
                    DIGICELL_VECTOR_MODE="hybrid",
                    OMP_NUM_THREADS="1",
                    OPENBLAS_NUM_THREADS="1",
                )
            urls = []
            for _ in range(2):
                port = e2e.free_port()
                root = f"http://{e2e.HOST}:{port}"
                Server.launch(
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
                    root + "/health",
                )
                if e2e.fetch(root + "/health").get("practice") is not False:
                    raise RuntimeError("Expected event mode")
                assert e2e.fetch(root + "/ready")["status"] == "ready"
                if live and e2e.fetch(root + "/health")["provider"] != "openai":
                    raise RuntimeError("Expected OpenAI mode")
                urls.append(root + "/chat")
            yield organizer, urls
        finally:
            Server.doClassCleanups()


def timings(samples):
    ordered = sorted(samples)

    def percentile(p):
        return round(ordered[math.ceil(len(ordered) * p) - 1] * 1000, 2)

    return {"p50": percentile(0.50), "p95": percentile(0.95), "max": percentile(1)}


def burst(urls, jobs, errors, samples, private):
    """Synchronize client starts. Never serialize response bodies or turn tokens."""
    start = threading.Barrier(len(jobs), timeout=15)

    def send(job):
        worker, turn = job
        start.wait()
        then = time.monotonic()
        try:
            answer = e2e.fetch(urls[worker], turn)
            elapsed = time.monotonic() - then
        except HTTPError as exc:
            return None, time.monotonic() - then, f"http_{exc.code}"
        except (OSError, ValueError, http.client.HTTPException) as exc:
            return None, time.monotonic() - then, type(exc).__name__
        text = str(answer)
        if any(value in text for value in private) or re.search(r"\bp_[a-f0-9]{24}\b", text):
            return None, elapsed, "identifier_leak"
        if not (
            isinstance(answer, dict)
            and set(answer) == {"reply", "source_ids"}
            and isinstance(answer["reply"], str)
            and answer["reply"].strip()
            and isinstance(answer["source_ids"], list)
            and all(isinstance(x, str) and x in e2e.SOURCE_IDS for x in answer["source_ids"])
        ):
            return None, elapsed, "schema"
        return answer, elapsed, None

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        results = list(pool.map(send, jobs))
    for _, elapsed, error in results:
        samples.append(elapsed)
        if error:
            errors[error] += 1
    return [answer for answer, _, _ in results]


def amounts(answer):
    return [int(x.replace(",", "")) for x in re.findall(r"(\d+,\d{2}) AZN", answer["reply"])]


def exercise(organizer, urls, users):
    # Different splits and final balances expose swapped replies between sessions.
    mobile = [500 + i for i in range(users)]
    wallet = [700 + 2 * i for i in range(users)]
    left = [m + w - 900 for m, w in zip(mobile, wallet)]
    sids = [
        organizer.start("test", dict(FIXTURES["split"], mobile_q=m, wallet_q=w))
        for m, w in zip(mobile, wallet)
    ]
    private = set(sids)
    private.update(organizer.inspect(sid)["state"]["account_id"] for sid in sids)
    errors = Counter()
    samples = []
    phases = {}

    def turns(message):
        batch = [organizer.turn(sid, message) for sid in sids]
        for turn in batch:
            private.update((turn["account_token"], turn["request_id"]))
        return batch

    def wave(name, jobs):
        before = len(samples)
        answers = burst(urls, jobs, errors, samples, private)
        phases[name] = {"requests": len(jobs), "latency_ms": timings(samples[before:])}
        return answers

    quotes = turns(e2e.BUY)
    offers = wave("quote", [(i % 2, q) for i, q in enumerate(quotes)])
    for i, answer in enumerate(offers):
        if organizer.inspect(sids[i])["purchases"]:
            errors["premature_charge"] += 1
        if answer and (
            "HP-06" not in answer["source_ids"]
            or amounts(answer)
            not in (
                [900, mobile[i], 900 - mobile[i]],
                [900, mobile[i], 900 - mobile[i], 0, left[i]],
            )
        ):
            errors["wrong_offer_or_session"] += 1

    confirmations = turns(e2e.YES)
    answers = wave("confirm_twice", [(w, c) for c in confirmations for w in (0, 1)])
    for i in range(users):
        first, second = answers[2 * i : 2 * i + 2]
        if first and second and first != second:
            errors["inconsistent_replay"] += 1
        for answer in (first, second):
            if answer and ("HP-07" not in answer["source_ids"] or amounts(answer) != [0, left[i]]):
                errors["wrong_confirmation_or_session"] += 1

    # The old quote must be served from cache on the other worker without
    # restoring its consumed pending state. A new yes cannot debit again.
    repeated = wave("replay_quote", [(1 - i % 2, q) for i, q in enumerate(quotes)])
    for original, replay in zip(offers, repeated):
        if original and replay and replay != original:
            errors["quote_replay_changed"] += 1
    followups = turns(e2e.YES)
    replies = wave("fresh_yes", [(i % 2, t) for i, t in enumerate(followups)])
    for reply in replies:
        if reply and ("HP-06" not in reply["source_ids"] or "HP-07" in reply["source_ids"] or amounts(reply)):
            errors["stale_consent"] += 1

    charges = 0
    activations = 0
    for i, sid in enumerate(sids):
        report = organizer.inspect(sid)
        state = report["state"]
        receipt = state.get("last_receipt") or {}
        charges += report["purchases"]
        events = [x["event"] for x in report["events"] if x["event"] not in ("start", "turn")]
        activations += len(events)
        if report["purchases"] != 1:
            errors["double_charge" if report["purchases"] > 1 else "missing_charge"] += 1
        if events != ["activated"]:
            errors["unexpected_activation_events"] += 1
        if not (
            state["mobile_q"] == 0
            and state["wallet_q"] == left[i]
            and state["version"] == 2
            and receipt.get("quote_request_id") == quotes[i]["request_id"]
            and receipt.get("request_id") == confirmations[i]["request_id"]
            and receipt.get("pack_id") == "NET-01"
            and receipt.get("paid_mobile_q") == mobile[i]
            and receipt.get("paid_wallet_q") == 900 - mobile[i]
        ):
            errors["wrong_receipt_or_balance"] += 1
    return {
        "users": users,
        "requests": len(samples),
        "peak_clients": 2 * users,
        "latency_ms": timings(samples),
        "phases": phases,
        "purchases": charges,
        "activation_events": activations,
        "failed_checks": dict(errors),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("sqlite", "redis"), default="sqlite")
    parser.add_argument("--users", nargs="+", type=int, default=[2, 10, 50])
    parser.add_argument("--live", action="store_true", help="Explicit paid OpenAI test on synthetic accounts")
    args = parser.parse_args()
    if args.live and (sum(args.users) > 16 or not os.getenv("OPENAI_API_KEY")):
        parser.error("--live needs OPENAI_API_KEY and at most 16 total sessions")
    if not all(1 <= n <= 100 for n in args.users):
        parser.error("Use 1 to 100 users per group")
    with cluster(args.backend, live=args.live) as (organizer, urls):
        groups = [exercise(organizer, urls, n) for n in args.users]
    ok = not any(group["failed_checks"] for group in groups)
    print(
        json.dumps(
            {
                "ok": ok,
                "scope": "loopback /chat, official simulator, "
                + ("OpenAI enabled" if args.live else "AI disabled"),
                "backend": args.backend,
                "app_processes": 2,
                "requests": sum(group["requests"] for group in groups),
                "purchases": sum(group["purchases"] for group in groups),
                "activation_events": sum(group["activation_events"] for group in groups),
                "failed_checks": sum(sum(group["failed_checks"].values()) for group in groups),
                "groups": groups,
            },
            indent=2,
        )
    )
    return int(not ok)


if __name__ == "__main__":
    raise SystemExit(main())
