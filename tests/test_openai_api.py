"""Responses API contract tests. Every network connection is replaced in memory."""

import json
import os
import threading
import time
import unittest
from unittest.mock import patch

from digicell.openai_api import (
    CHAT_LIMIT,
    MODEL,
    OpenAISelector,
    observe_selection,
    smoke_test,
)


def response(choice):
    return {
        "status": "completed",
        "output": [
            {"type": "reasoning", "summary": []},
            {
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": json.dumps({"choice": choice})}],
            },
        ],
    }


class OpenAIClientTests(unittest.TestCase):
    def setUp(self):
        self.options = {"A": "Rominq", "B": "Balans"}
        env = patch.dict(
            os.environ,
            DIGICELL_OPENAI_MODE="",
            DIGICELL_OPENAI_PROFILE="",
            OPENAI_API_KEY="fake-local-value",
            OPENAI_BASE_URL="http://invalid.example",
        )
        env.start()
        self.addCleanup(env.stop)
        transport = patch("digicell.openai_api.http.client.HTTPSConnection")
        self.https = transport.start()
        self.addCleanup(transport.stop)
        self.conn = self.https.return_value
        self.reply = self.conn.getresponse.return_value
        self.reply.status = 200
        self.reply.read.return_value = json.dumps(response(2)).encode()

    def test_fast_defaults_to_luna(self):
        with patch.dict(os.environ, DIGICELL_OPENAI_MODE="fast"):
            selector = OpenAISelector()
            self.assertEqual(selector.choose("balans", self.options), "B")
            data = json.loads(self.conn.request.call_args.args[2])
            self.assertEqual((data["model"], data["service_tier"]), ("gpt-6-luna", "fast"))
            self.assertEqual(data["reasoning"], {"effort": "low"})

    def test_wire_format_and_endpoint(self):
        self.assertEqual(OpenAISelector().choose("balans", self.options), "B")
        self.https.assert_called_once()
        self.assertEqual(self.https.call_args.args, ("api.openai.com",))
        self.assertGreater(self.https.call_args.kwargs["timeout"], 0)
        self.assertLessEqual(self.https.call_args.kwargs["timeout"], CHAT_LIMIT)
        self.conn.connect.assert_called_once()
        self.assertFalse(self.conn.auto_open)
        method, path, data, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/responses"))
        self.assertEqual(headers["Authorization"], "Bearer fake-local-value")
        self.assertNotIn(b"fake-local-value", data)
        payload = json.loads(data)
        self.assertFalse(payload["store"])
        self.assertNotIn("tools", payload)
        self.assertEqual(payload["model"], "gpt-6-luna")
        self.assertEqual(payload["service_tier"], "fast")
        self.assertEqual(payload["reasoning"], {"effort": "low"})
        self.assertGreaterEqual(payload["max_output_tokens"], 512)
        output = payload["text"]["format"]
        self.assertTrue(output["strict"])
        self.assertEqual(output["type"], "json_schema")
        self.assertEqual(output["schema"]["properties"]["choice"]["enum"], [0, 1, 2])
        self.assertFalse(output["schema"]["additionalProperties"])
        self.conn.close.assert_called_once()

    def test_invalid_results_cannot_pick_available_items(self):
        bad = [response(x) for x in (3, -1, True, 1.0, None, "2", [2])]
        for broken in ({"type": "refusal"}, {"type": "output_text", "text": '{"choice":1,"other":2}'}):
            v = response(2)
            v["output"][1]["content"] = [broken]
            bad.append(v)
        v = response(2)
        v["output"].append(v["output"][1])
        bad.append(v)
        bad.extend([dict(response(2), status="incomplete"), dict(response(2), error={"code": "x"}), []])
        for item in [b"{", b"{" * 65537, *(json.dumps(x).encode() for x in bad)]:
            self.reply.read.return_value = item
            with observe_selection() as trace:
                self.assertIsNone(OpenAISelector().choose("balance", self.options))
                self.assertEqual(trace["status"], "invalid")

    def test_one_attempt_per_turn_and_abstention(self):
        ai = OpenAISelector()
        self.reply.read.return_value = json.dumps(response(0)).encode()
        with observe_selection() as trace:
            self.assertIsNone(ai.choose("A", self.options))
            self.assertIsNone(ai.choose("A", self.options))
            self.assertEqual(trace["status"], "unclear")
            self.conn.request.assert_called_once()
        self.reply.read.return_value = json.dumps(response(2)).encode()
        with observe_selection() as trace:
            self.assertFalse(trace)
            self.assertEqual(ai.choose("B", self.options), "B")
            self.assertEqual(ai.choose("B", self.options), "B")
            self.assertEqual(trace["status"], "selected")
        self.assertEqual(self.conn.request.call_count, 2)

    def test_no_request_with_invalid_input_or_missing_key(self):
        ai = OpenAISelector()
        for query, options in [
            ("", self.options),
            ("abc", {}),
            ("abc", {"HP-01": "policy"}),
            ("abc", {str(k): "text" for k in range(5)}),
        ]:
            self.assertIsNone(ai.choose(query, options))
        for key in ("", "bad\nheader", "two words"):
            with patch.dict(os.environ, OPENAI_API_KEY=key):
                self.assertFalse(smoke_test()[0])
        self.https.assert_not_called()

    def test_network_errors_are_bounded_and_sanitized(self):
        for status, category in [
            (301, "unavailable"),
            (401, "key"),
            (403, "access"),
            (429, "limit"),
            (503, "unavailable"),
        ]:
            self.reply.status = status
            with observe_selection() as trace:
                self.assertIsNone(OpenAISelector().choose("balans", self.options))
                self.assertEqual(trace["status"], category)
        self.reply.read.assert_not_called()
        self.assertEqual(self.conn.request.call_count, 5)
        self.conn.request.side_effect = TimeoutError("fake-local-value")
        ai = OpenAISelector()
        for _ in range(2):
            self.assertIsNone(ai.choose("balans", self.options))
        self.assertEqual(self.conn.request.call_count, 6)
        ok, note = smoke_test()
        self.assertFalse(ok)
        self.assertNotIn("fake-local-value", note)

    def test_ultrafast_uses_compatible_astra_and_reports_actual_tier(self):
        self.reply.read.return_value = json.dumps(dict(response(2), service_tier="default")).encode()
        with patch.dict(os.environ, DIGICELL_OPENAI_MODE="ultrafast"):
            ai = OpenAISelector()
            with observe_selection() as trace:
                self.assertEqual(ai.choose("balans", self.options), "B")
                self.assertEqual(trace["tier"], "default")
                self.assertIsInstance(trace["elapsed_ms"], int)
            payload = json.loads(self.conn.request.call_args.args[2])
            self.assertEqual(payload["model"], "gpt-6.2-astra")
            self.assertEqual(payload["service_tier"], "ultrafast")
            self.assertEqual(payload["reasoning"]["effort"], "medium")
            ok, note = smoke_test()
            self.assertTrue(ok)
            self.assertIn("ultrafast", note)
            self.assertIn("default", note)
            self.assertIn("gpt-6.2-astra", note)
            self.assertIn("medium", note)

    def test_unknown_mode_does_not_charge(self):
        with patch.dict(os.environ, DIGICELL_OPENAI_MODE="unexpected"):
            with self.assertRaises(ValueError):
                OpenAISelector()
        self.https.assert_not_called()

    def test_cache_is_limited_to_matching_projected_evidence_and_expires(self):
        ai = OpenAISelector()
        self.assertEqual(ai.choose("balans", self.options), "B")
        with observe_selection() as trace:
            self.assertEqual(ai.choose("balans", self.options), "B")
            self.assertEqual(trace["status"], "cached")
            self.assertNotIn("tier", trace)
        self.conn.request.assert_called_once()
        self.assertEqual(ai.choose("balans", dict(self.options, B="Other")), "B")
        self.assertEqual(ai.choose("balans", dict(reversed(list(self.options.items())))), "A")
        with patch("digicell.openai_api.time.monotonic", return_value=time.monotonic() + 301):
            self.assertEqual(ai.choose("balans", self.options), "B")
        self.assertEqual(self.conn.request.call_count, 4)

    def test_late_reply_does_not_block_or_populate_cache(self):
        gate, finished = threading.Event(), threading.Event()

        def wait_for_reply(count):
            try:
                gate.wait(2)
                return json.dumps(response(2)).encode()
            finally:
                finished.set()

        self.reply.read.side_effect = wait_for_reply
        ai = OpenAISelector()
        start = time.perf_counter()
        try:
            with patch("digicell.openai_api.CHAT_LIMIT", 0.055), observe_selection() as trace:
                self.assertIsNone(ai.choose("balans", self.options))
                self.assertEqual(trace["status"], "slow")
                self.assertLess(time.perf_counter() - start, 0.65)
        finally:
            gate.set()
            self.assertTrue(finished.wait(2))
        self.assertFalse(ai._cache)
        self.assertIsNone(ai.choose("balans", self.options))
        self.conn.request.assert_called_once()

    def test_controlled_smoke_test(self):
        ok, note = smoke_test()
        self.assertTrue(ok)
        self.assertIn(MODEL, note)
        self.conn.request.assert_called_once()
        self.reply.read.return_value = json.dumps(response(1)).encode()
        self.assertFalse(smoke_test()[0])
