"""Only report a hybrid result for reviewed turns with real, verified plans."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import dialogue_benchmark as bench


class DialogueBenchmarkTests(unittest.TestCase):
    def check_run(self, statuses, *, tier="fast", pending=False):
        turns = [
            dict(routed=True, model_called=True, ai_tier=tier, ai_status=s)
            for s in statuses
        ]
        turns.extend(dict(routed=False, model_called=False) for _ in range(99 - len(turns)))
        result = dict(
            suite="challenge",
            mode="openai",
            model="gpt-6-luna",
            effort="low",
            tier="fast",
            calls=len(statuses),
            p95_ms=1450,
            max_ms=2430,
            total=48.0,
            points={"accuracy": 14},
            pending_review=["H01"] if pending else [],
            cases=[{"turns": turns[i::40]} for i in range(40)],
        )
        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "OUTPUT", Path(tmp)):
            with redirect_stdout(io.StringIO()):
                _, verified = bench.summarize("challenge", result)
            return verified, json.loads((Path(tmp) / "H_openai.json").read_text("utf-8"))

    def test_live_benchmark_uses_luna_by_default(self):
        self.assertEqual(bench.PROFILE, ("gpt-6-luna", "fast", "low"))

    def test_timeout_only_reports_hybrid_result(self):
        verified, saved = self.check_run(["applied", "slow"])
        self.assertFalse(verified)
        self.assertEqual(saved["hybrid_total"], 48)
        self.assertEqual(saved["hybrid_points"], {"accuracy": 14})
        self.assertNotIn("total", saved)
        self.assertNotIn("points", saved)

    def test_no_score_for_unverified_or_unreviewed_results(self):
        for statuses, options in [
            (["slow"], {}),
            (["planned", "slow"], {"tier": "ultrafast"}),
            (["planned", "slow"], {"pending": True}),
            (["planned"], {"pending": True}),
        ]:
            with self.subTest(statuses=statuses, options=options):
                _, saved = self.check_run(statuses, **options)
                for k in ("hybrid_total", "hybrid_points", "total", "points"):
                    self.assertNotIn(k, saved)

    def test_all_plans_confirmed(self):
        verified, saved = self.check_run(["applied", "planned"])
        self.assertTrue(verified)
        self.assertEqual(saved["total"], 48)
        self.assertNotIn("hybrid_total", saved)
