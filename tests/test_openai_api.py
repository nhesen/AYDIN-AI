"""Responses API contract tests. Every network connection is replaced in memory."""

import json
import os
import unittest
from unittest.mock import patch

from ayla.openai_api import MODEL, OpenAISelector, observe_selection, smoke_test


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
            os.environ, OPENAI_API_KEY="fake-local-value", OPENAI_BASE_URL="http://invalid.example"
        )
        env.start()
        self.addCleanup(env.stop)
        transport = patch("ayla.openai_api.http.client.HTTPSConnection")
        self.https = transport.start()
        self.addCleanup(transport.stop)
        self.conn = self.https.return_value
        self.reply = self.conn.getresponse.return_value
        self.reply.status = 200
        self.reply.read.return_value = json.dumps(response(2)).encode()

    def test_wire_format_and_endpoint(self):
        self.assertEqual(OpenAISelector().choose("balans", self.options), "B")
        self.https.assert_called_once_with("api.openai.com", timeout=2.5)
        method, path, data, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/responses"))
        self.assertEqual(headers["Authorization"], "Bearer fake-local-value")
        self.assertNotIn(b"fake-local-value", data)
        payload = json.loads(data)
        self.assertFalse(payload["store"])
        self.assertNotIn("tools", payload)
        self.assertEqual(payload["model"], MODEL)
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

    def test_controlled_smoke_test(self):
        ok, note = smoke_test()
        self.assertTrue(ok)
        self.assertIn(MODEL, note)
        self.conn.request.assert_called_once()
        self.reply.read.return_value = json.dumps(response(1)).encode()
        self.assertFalse(smoke_test()[0])
