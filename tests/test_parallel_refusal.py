"""Concurrent corrections through separate public HTTP workers and real local storage."""

import shutil
import unittest
from collections import Counter

from tests import e2e
from tests.load_chat import burst, cluster


def exercise_refusals(backend, rounds=2, users=4):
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
            burst(urls, jobs, errors, [], private)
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
