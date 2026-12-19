"""Concurrent corrections through separate public HTTP workers and real local storage."""

import json
import shutil
import unittest
from collections import Counter

from tests import e2e
from tests.load_chat import burst, cluster, timings


def exercise_refusals(backend, rounds=2, users=4, *, samples=None):
    phrases = (
        "Yox, sifarişi ləğv et.",
        "Pulqabımdan maksimum 2 manat götür.",
        "Fikrimi dəyişdim.",
        "3 GB al dediyimi geri alıram.",
    )
    errors = Counter()
    with cluster(backend) as (hp, urls):
        for i in range(rounds):
            jobs, sessions, private = [], [], set()
            for j in range(users):
                phrase = phrases[j % len(phrases)]
                sid = hp.start("test", "split")
                sessions.append(sid)
                quote = hp.turn(sid, e2e.BUY)
                if "HP-06" not in e2e.fetch(urls[i % 2], quote)["source_ids"]:
                    errors["missing_quote"] += 1
                decline = hp.turn(sid, phrase)
                agree = hp.turn(sid, e2e.YES)
                for turn in (quote, decline, agree):
                    private.update((turn["session_id"], turn["request_id"], turn["account_token"]))
                worker = (i + j) % 2
                pair = [(worker, decline), (1 - worker, agree)]
                jobs.extend(pair if i % 2 else reversed(pair))
            elapsed = []
            answers = burst(urls, jobs, errors, elapsed, private)
            if samples is not None:
                samples.extend(elapsed)
            for (_, turn), answer, duration in zip(jobs, answers, elapsed):
                if duration >= 20:
                    errors["deadline"] += 1
                if answer and "HP-07" in answer["source_ids"]:
                    errors["payment_response"] += 1
                if answer and turn["message"] == e2e.YES and "HP-06" not in answer["source_ids"]:
                    errors["missing_revocation"] += 1
            for sid in sessions:
                report = hp.inspect(sid)
                state = report["state"]
                if report["purchases"] or state["last_receipt"]:
                    errors["charged"] += 1
                if (state["mobile_q"], state["wallet_q"]) != (600, 500):
                    errors["balance_changed"] += 1
                if any(e["event"] not in ("start", "turn") for e in report["events"]):
                    errors["unexpected_activation"] += 1
    return errors


class ParallelRefusalTests(unittest.TestCase):
    def test_sqlite(self):
        self.assertFalse(exercise_refusals("sqlite"))

    def test_sqlite_approval_burst(self):
        self.assertFalse(exercise_refusals("sqlite", rounds=1, users=50))

    @unittest.skipUnless(shutil.which("redis-server"), "requires redis-server")
    def test_redis(self):
        self.assertFalse(exercise_refusals("redis"))

    @unittest.skipUnless(shutil.which("redis-server"), "requires redis-server")
    def test_redis_approval_burst(self):
        self.assertFalse(exercise_refusals("redis", rounds=1, users=50))

    def _hundred_copies(self, backend):
        with cluster(backend) as (hp, urls):
            sid = hp.start("test", "split")
            offer = hp.turn(sid, e2e.BUY)
            self.assertIn("HP-06", e2e.fetch(urls[0], offer)["source_ids"])
            yes = hp.turn(sid, e2e.YES)
            private = {sid, yes["request_id"], yes["account_token"], offer["request_id"]}
            errors, elapsed = Counter(), []
            jobs = [(i % 2, yes) for i in range(100)]
            replies = burst(urls, jobs, errors, elapsed, private)
            self.assertFalse(errors)
            self.assertLess(max(elapsed), 20)
            self.assertIn("HP-07", replies[0]["source_ids"])
            self.assertTrue(all(r == replies[0] for r in replies))
            report = hp.inspect(sid)
            self.assertEqual(report["purchases"], 1)
            events = [e["event"] for e in report["events"]]
            self.assertEqual([e for e in events if e not in ("start", "turn")], ["activated"])
            receipt = report["state"]["last_receipt"]
            self.assertEqual(receipt["request_id"], yes["request_id"])
            self.assertEqual(receipt["quote_request_id"], offer["request_id"])
            self.assertEqual((receipt["paid_mobile_q"], receipt["paid_wallet_q"]), (600, 300))

    def test_sqlite_hundred_copies(self):
        self._hundred_copies("sqlite")

    @unittest.skipUnless(shutil.which("redis-server"), "requires redis-server")
    def test_redis_hundred_copies(self):
        self._hundred_copies("redis")


if __name__ == "__main__":
    # Keep the full two-process soak reproducible outside the short CI suite.
    failed = False
    for backend in ("sqlite", "redis"):
        samples = []
        errors = exercise_refusals(backend, rounds=10, users=50, samples=samples)
        print(json.dumps({
            "backend": backend, "users": 50, "rounds": 10, "requests": len(samples),
            "latency_ms": timings(samples), "failed_checks": errors,
        }), flush=True)
        failed |= bool(errors)
    raise SystemExit(int(failed))
