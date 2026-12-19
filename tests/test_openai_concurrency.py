"""Concurrent production planner tests with no provider network traffic."""

import json
import os
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from digicell import dialogue, dialogue_ai
from digicell import openai_api as api
from digicell.knowledge import Knowledge
from tests.test_payments import account


class OpenAIConcurrencyTests(unittest.TestCase):
    def enable(self, change):
        self.addCleanup(change.stop)
        return change.start()

    def setUp(self):
        self.enable(patch.dict(os.environ, DIGICELL_PROVIDER="openai", DIGICELL_OPENAI_MAX_INFLIGHT=""))
        self.enable(patch.object(api, "_POOL", None))
        self.enable(patch("http.client.HTTPSConnection", side_effect=AssertionError("unexpected HTTP")))
        self.send = self.enable(patch.object(api, "_send"))
        self.kb = Knowledge()
        self.enable(patch.object(dialogue, "KB", self.kb))
        self.addCleanup(self.kb.ai._calls._executor.shutdown)

    def plan(self, session, text="balans"):
        with api.observe_selection() as trace:
            decision = dialogue_ai.plan(
                self.kb, {"now": text, "previous": []}, trace, session_id=session
            )
            return decision, trace

    def test_config_bounds(self):
        self.assertEqual(api.configured_capacity(), 8)
        for raw in ("1", "12", "32"):
            with patch.dict(os.environ, DIGICELL_OPENAI_MAX_INFLIGHT=raw):
                self.assertEqual(api.configured_capacity(), int(raw))
        for raw in ("0", "-1", "33", "many", "2.5"):
            with patch.dict(os.environ, DIGICELL_OPENAI_MAX_INFLIGHT=raw):
                with self.assertRaises(ValueError):
                    api.configured_capacity()

    def test_eight_simultaneous_plans_preserve_each_source_and_trace(self):
        texts = ["tarif", "balans", "internet", "paket", "rominq", "sms", "xaric", "nomre"]
        refs = dict(zip(texts, list(self.kb.docs)[:8]))
        started = threading.Barrier(len(texts), timeout=2)

        def send(body, timeout, parse):
            self.assertNotIn("private-session", str(body))
            self.assertFalse(body["store"])
            query = json.loads(body["input"])["now"]
            started.wait()
            plan = {"intent": "faq", "refs": [refs[query]]}
            content = [{"type": "output_text", "text": json.dumps(plan)}]
            msg = dict(type="message", role="assistant", status="completed", content=content)
            return parse(dict(status="completed", output=[msg])), "selected", "fast"

        self.send.side_effect = send
        with ThreadPoolExecutor(len(texts)) as clients:
            jobs = [clients.submit(self.plan, "private-session-" + word, word) for word in texts]
            results = [job.result() for job in jobs]
        self.assertEqual(len({id(trace) for _, trace in results}), len(texts))
        for word, (decision, trace) in zip(texts, results):
            self.assertEqual(decision["refs"], [refs[word]])
            self.assertEqual((trace["status"], trace["tier"]), ("planned", "fast"))
        self.assertEqual(self.send.call_count, len(texts))

    def test_overload_falls_back_without_queueing_or_mixing_modes(self):
        pool = self.enable(patch.object(api, "_POOL", api._CallPool(2)))
        self.addCleanup(pool._executor.shutdown)
        self.kb.ai = api.OpenAISelector()
        faq = api.OpenAISelector()
        ready = threading.Barrier(3, timeout=2)
        release = threading.Event()

        def hold(body, timeout, parse):
            ready.wait()
            release.wait(timeout=2)
            is_faq = body["text"]["format"]["name"] == "faq_selection"
            answer = 1 if is_faq else {"intent": "faq", "refs": []}
            return answer, "selected", "fast"

        self.send.side_effect = hold
        with ThreadPoolExecutor(2) as clients:
            task = clients.submit(self.plan, "original")
            other = clients.submit(faq.choose, "tarif", {"A": "Tarif"})
            try:
                ready.wait()
                start = time.perf_counter()
                for i in range(50):
                    value, trace = self.plan(f"session-{i}")
                    self.assertIsNone(value)
                    self.assertEqual(trace["reason"], "capacity")
                with api.observe_selection() as trace:
                    state = {}
                    result = dialogue_ai.respond(
                        dict(session_id="buy", request_id="r", message="3 GB əlavə internet al"),
                        account(),
                        state,
                        trace,
                    )
                    self.assertEqual(result["kind"], "quote")
                    self.assertEqual(state["pending"]["id"], "NET-01")
                    self.assertEqual(trace["reason"], "capacity")
                    self.assertEqual(trace["status"], "unavailable")
                self.assertLess(time.perf_counter() - start, 0.6)
                self.assertEqual(self.send.call_count, 2)
            finally:
                release.set()
            self.assertEqual(other.result(), "A")
            self.assertEqual(task.result()[1]["status"], "planned")
        self.send.side_effect = None
        self.send.return_value = {"intent": "balance", "refs": []}, "selected", "fast"
        self.assertEqual(self.plan("session-0")[1]["status"], "planned")
        self.assertEqual(self.send.call_count, 3)

    def test_late_call_keeps_capacity_until_the_worker_exits(self):
        pool = api._CallPool(1)
        self.addCleanup(pool._executor.shutdown)
        self.kb.ai._calls = pool
        release = threading.Event()
        entered = threading.Event()

        def wait(body, timeout, parse):
            entered.set()
            release.wait(timeout=2)
            return {"intent": "offer", "refs": ["NET-02"]}, "selected", "fast"

        self.send.side_effect = wait
        try:
            with patch.object(api, "CHAT_LIMIT", 0.08):
                start = time.perf_counter()
                _, trace = self.plan("A")
                self.assertTrue(entered.is_set())
                self.assertLess(time.perf_counter() - start, 0.6)
                self.assertEqual(trace["status"], "slow")
                self.assertEqual(self.plan("B")[1]["reason"], "capacity")
                self.assertEqual(self.send.call_count, 1)
        finally:
            release.set()
        self.assertTrue(pool._slots.acquire(timeout=1))
        pool._slots.release()
        self.assertEqual(self.plan("B")[1]["status"], "planned")
        self.assertEqual(trace["status"], "slow")

    def test_transient_errors_are_isolated_and_quota_backoff_is_shared(self):
        self.send.side_effect = [
            (None, "unavailable", None),
            ({"intent": "balance", "refs": []}, "selected", "fast"),
            (None, "invalid", None),
            (None, "limit", None),
        ]
        self.assertEqual(self.plan("A")[1]["status"], "unavailable")
        self.assertEqual(self.plan("A")[1]["reason"], "cooldown")
        self.assertEqual(self.plan("B")[1]["status"], "planned")
        self.assertEqual(self.plan("C")[1]["status"], "invalid")
        self.assertEqual(self.plan("D")[1]["status"], "limit")
        self.assertEqual(self.plan("E")[1]["reason"], "cooldown")
        self.assertEqual(self.send.call_count, 4)

    def test_failing_sessions_do_not_accumulate_indefinitely(self):
        self.send.return_value = None, "unavailable", None
        for number in range(300):
            self.plan(f"private-session-{number}")
        self.assertLessEqual(len(self.kb.ai._cooldowns), 256)
        self.assertNotIn("private-session", str(self.kb.ai._cooldowns))
