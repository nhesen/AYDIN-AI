"""Offline tests only. Neither real credentials nor an HTTP request are needed."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import compare_openai as bench


def response(choice, tier="ultrafast"):
    return json.dumps(
        {
            "status": "completed",
            "service_tier": tier,
            "output": [
                {
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": json.dumps({"choice": choice})}],
                }
            ],
        }
    ).encode()


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.key = self.mock(bench.run, "openai_key", return_value="private-test-value")
        self.https = self.mock(bench.http.client, "HTTPSConnection")
        self.conn = self.https.return_value
        self.reply = self.conn.getresponse.return_value
        self.reply.status = 200
        self.output = io.StringIO()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.mock(bench, "OUTPUT", new=self.folder)

    def mock(self, obj, name, **kwargs):
        p = patch.object(obj, name, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def cli(self, *args):
        with redirect_stdout(self.output), redirect_stderr(self.output):
            return bench.main(list(args))

    def test_offline_plans_and_explicit_live_switch(self):
        self.assertEqual(self.cli(), 0)
        self.assertIn("48 ", self.output.getvalue())
        self.assertEqual(self.cli("--full"), 0)
        self.assertIn("384 ", self.output.getvalue())
        with self.assertRaises(SystemExit):
            self.cli("--li")
        self.key.assert_not_called()
        self.https.assert_not_called()
        self.assertFalse(list(self.folder.iterdir()))

    def test_matrix_and_production_payload(self):
        cases = bench.questions(False)
        self.assertEqual([c["id"] for c in cases], [2, 13, 19, 27])
        self.assertEqual(len(bench.questions(True)), 32)
        self.assertEqual(len(set(bench.PROFILES)), 12)
        for model, tier, effort in bench.PROFILES:
            expected_tier = "fast" if model in ("gpt-6.3-astra", "gpt-6-luna") else "ultrafast"
            self.assertEqual(tier, expected_tier)
            if not model.endswith("astra"):
                self.assertEqual(effort, "low")
            self.reply.read.return_value = response(0, tier)
            out = bench.request("private-test-value", (model, tier, effort), cases[1])
            self.assertEqual(out, ("ok", 0, tier))
            self.assertEqual(self.https.call_args.args, ("api.openai.com",))
            method, path, raw, headers = self.conn.request.call_args.args
            self.assertEqual((method, path), ("POST", "/v1/responses"))
            self.assertEqual(headers["Authorization"], "Bearer private-test-value")
            self.assertNotIn(b"private-test-value", raw)
            body = json.loads(raw)
            self.assertEqual(
                (body["model"], body["service_tier"], body["reasoning"]["effort"]), (model, tier, effort)
            )
            self.assertFalse(body["store"])
            data = json.loads(body["input"])
            self.assertEqual(set(data), {"keywords", "options"})
            self.assertEqual(
                [x["excerpt"] for x in data["options"]], [v[:260] for v in cases[1]["excerpts"]]
            )

    def test_interleaving_and_timing(self):
        cases = bench.questions(False)
        markers = []
        clock = []
        for delay in (300, 800, 2400, 2401):
            for _ in bench.PROFILES:
                clock.extend([0, delay * 1_000_000])

        def simulate(key, profile, case):
            markers.append((case["id"], profile))
            return "ok", case["answer"], profile[1]

        self.mock(bench, "request", side_effect=simulate)
        self.mock(bench.time, "perf_counter_ns", side_effect=clock)
        with redirect_stdout(self.output):
            result = bench.compare(cases, "fake")
        self.assertEqual(len(markers), 48)
        self.assertNotEqual(markers[0][1], markers[12][1])
        for i, case in enumerate(cases):
            self.assertEqual(
                set(markers[i * 12 : i * 12 + 12]), {(case["id"], p) for p in bench.PROFILES}
            )
        row = result["profiles"][0]
        self.assertEqual((row["correct_pct"], row["on_time_pct"]), (100, 75))
        self.assertEqual((row["p50_ms"], row["p95_ms"]), (1600, 2401))
        self.assertEqual((row["late"], row["timeouts"]), (1, 0))

    def test_errors_and_fallbacks_cannot_win(self):
        self.reply.read.side_effect = [
            response(3, "default"),
            response(3, None),
            response(3, "fast"),
            b"not JSON",
            TimeoutError("private-test-value"),
            response(True),
            response(5),
            b"x" * 65537,
        ]
        cases = bench.questions(False)[:1]
        records = []
        for i, profile in enumerate(bench.PROFILES[:8]):
            status, choice, actual = bench.request("fake", profile, cases[0])
            records.append(
                dict(profile=i, status=status, actual_tier=actual, ms=10, correct=choice == 3)
            )
        self.assertEqual(
            [v["status"] for v in records[:5]],
            [
                "tier_mismatch",
                "tier_missing",
                "ok",
                "invalid",
                "timeout",
            ],
        )
        rows = bench.summarize(records, 1)
        self.assertEqual([v["profile"] for v in rows if v["rank"]], [2])
        self.assertTrue(all(v["p95_ms"] is None and v["correct"] == 0 for v in rows[1:]))
        self.assertEqual(sum(v["timeouts"] for v in rows), 1)

    def test_no_retry_no_credentials_in_reports(self):
        self.reply.status = 401
        self.reply.read.return_value = b"private-test-value"
        self.assertEqual(self.cli("--live", "--no-browser"), 1)
        self.reply.read.assert_not_called()
        self.conn.request.assert_called_once()
        self.assertEqual(len(list(self.folder.iterdir())), 2)
        for path in self.folder.iterdir():
            self.assertNotIn("private-test-value", path.read_text(encoding="utf-8"))
        self.assertNotIn("private-test-value", self.output.getvalue())
        data = json.loads((self.folder / "compare_openai.json").read_text(encoding="utf-8"))
        self.assertEqual((data["stop"], data["attempted"]), ("auth", 1))
        self.assertFalse(any(row["rank"] for row in data["profiles"]))

    def test_mocked_live_full_saves_both_formats(self):
        self.mock(bench, "request", side_effect=lambda _, p, q: ("ok", q["answer"], p[1]))
        self.assertEqual(self.cli("--live", "--full", "--no-browser"), 0)
        saved = json.loads((self.folder / "compare_openai_full.json").read_text(encoding="utf-8"))
        self.assertEqual(len(saved["samples"]), 384)
        page = (self.folder / "compare_openai_full.html").read_text(encoding="utf-8")
        self.assertIn("P95", page)
        self.assertIn("384/384", page)
        self.assertNotIn("private-test-value", page + str(saved))

    def test_recompute_winner_from_complete_confirmed_runs_only(self):
        with self.assertRaises(RuntimeError):
            bench.measured_winner()
        self.mock(
            bench,
            "request",
            side_effect=lambda _, p, q: (
                "ok",
                q["answer"] if p == bench.PROFILES[4] else (q["answer"] + 1) % 4,
                p[1],
            ),
        )
        self.assertEqual(self.cli("--live", "--no-browser"), 0)
        model, tier, effort = bench.measured_winner()
        self.assertEqual((model, tier, effort), ("gpt-6.2-astra", "ultrafast", "medium"))
        path = self.folder / "compare_openai.json"
        raw = json.loads(path.read_text("utf-8"))
        raw["profiles"][0]["model"] = "not-a-real-name"
        path.write_text(json.dumps(raw), encoding="utf-8")
        self.assertEqual(bench.measured_winner(), bench.PROFILES[4])
        for update in (
            dict(stop="auth"),
            dict(samples=raw["samples"][:10]),
            dict(samples=[raw["samples"][0]] * 48),
        ):
            path.write_text(json.dumps(dict(raw, **update)), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                bench.measured_winner()

    def test_every_available_profile_is_sent_by_the_real_selector(self):
        import os

        from digicell.openai_api import OpenAISelector, smoke_test

        for model, tier, effort in bench.PROFILES:
            with (
                self.subTest(model=model, effort=effort),
                patch.dict(
                    os.environ,
                    OPENAI_API_KEY="private-test-value",
                    DIGICELL_OPENAI_PROFILE=model + ":" + effort,
                ),
            ):
                self.reply.read.return_value = response(2, tier)
                selector = OpenAISelector()
                self.assertEqual(selector.choose("xett", {"A": "a", "B": "b"}), "B")
                body = json.loads(self.conn.request.call_args.args[2])
                self.assertEqual(
                    (body["model"], body["service_tier"], body["reasoning"]["effort"]),
                    (model, tier, effort),
                )
                self.assertTrue(smoke_test()[0])
                self.assertEqual(json.loads(self.conn.request.call_args.args[2])["model"], model)
        with patch.dict(os.environ, DIGICELL_OPENAI_PROFILE="invalid:low"), self.assertRaises(ValueError):
            OpenAISelector()

    def test_archived_agent_trials_are_consistent(self):
        data = json.loads((bench.ROOT / "tests/model_runs.json").read_text("utf-8"))
        self.assertEqual(len(data["rows"]), 12)
        self.assertEqual(len(data["answer_key"]), 80)
        self.assertEqual(
            data["answer_key"][:32], "".join(str(t["answer"]) for t in bench.questions(True))
        )
        for row in data["rows"]:
            self.assertEqual(len(row["seconds"]), 5)
            self.assertTrue(all(v > 0 for v in row["seconds"]))
            self.assertEqual(len(row["answers"]), 80)
            diff = [i for i, (a, b) in enumerate(zip(row["answers"], data["answer_key"]), 1) if a != b]
            self.assertEqual(diff, row["mistakes"])
            self.assertEqual(sum(row["correct"]), 80 - len(diff))

    def test_best_profile_cli_is_scoped_and_no_secret_should_be_requested_on_missing_run(self):
        import os
        import sys

        with (
            patch.object(sys, "argv", ["run.py", "--best-measured"]),
            patch.object(bench.run, "start") as start,
        ):
            with redirect_stderr(self.output):
                self.assertEqual(bench.run.main(), 1)
            self.key.assert_not_called()
            start.assert_not_called()
            with (
                patch.object(bench, "measured_winner", return_value=bench.PROFILES[4]),
                patch.dict(os.environ, DIGICELL_OPENAI_PROFILE=""),
            ):

                def run_once(args):
                    self.assertTrue(args.openai)
                    self.assertEqual(os.getenv("DIGICELL_OPENAI_PROFILE"), "gpt-6.2-astra:medium")

                start.side_effect = run_once
                with redirect_stdout(self.output):
                    self.assertEqual(bench.run.main(), 0)
                start.assert_called_once()
                self.assertEqual(os.getenv("DIGICELL_OPENAI_PROFILE"), "")
