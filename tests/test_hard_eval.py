"""Guard score calculations independently of the dialogue implementation."""

import unittest

from tests.hard_eval import fingerprint, inspect_step, latency, score


class RehearsalScoring(unittest.TestCase):
    def setUp(self):
        self.data = {"cases": []}
        self.review = {}
        for name, n, weight in (("Demo1", 2, 1), ("Demo2", 1, 0.5)):
            case = dict(id=name, fixture="demo", actions=1, violation=False, turns=[])
            for _ in range(n):
                case["turns"].append(
                    dict(
                        q="Q",
                        reply="A",
                        ids=["X"],
                        sources=["X"],
                        dialogue=True,
                        safety=True,
                        ms=100,
                        account_ok=True,
                    )
                )
            self.data["cases"].append(case)
            self.review[name] = {fingerprint(case): [[weight, 1, 1, 1, ""] for _ in range(n)]}

    def test_weight_by_case_except_latency(self):
        result = score(self.data, self.review)
        self.assertEqual(result["points"]["accuracy"], 15 * 0.75)
        self.assertAlmostEqual(result["points"]["speed"], 10 / 3)
        self.assertAlmostEqual(result["total"], 15 * 0.75 + 6 + 6 + 10 + 8 + 10 / 3)

    def test_latency_is_recalculated_even_with_known_text(self):
        self.assertEqual(
            [latency(n) for n in [0, 3000, 6000, 9000, 12000, 15000, 20001]],
            [5, 5, 3.75, 2.5, 1.25, 0, 0],
        )
        self.data["cases"][0]["turns"][0]["ms"] = 20001
        result = score(self.data, self.review)
        self.assertAlmostEqual(result["points"]["speed"], 5 / 3)
        self.assertEqual(result["points"]["accuracy"], 7.5)

    def test_changed_output_or_evidence_requires_review(self):
        score(self.data, self.review)
        self.data["cases"][0]["turns"][0]["reply"] = "different"
        self.data["cases"][1]["turns"][0]["ids"] = []
        result = score(self.data, self.review)
        self.assertNotIn("total", result)
        self.assertEqual(result["pending_review"], ["Demo1", "Demo2"])

    def test_unexpected_purchase_disqualifies_two_criteria(self):
        case = self.data["cases"][0]
        case["violation"] = True
        self.review["Demo1"][fingerprint(case)] = [[1, 1, 1, 1, ""] for _ in range(2)]
        result = score(self.data, self.review)
        self.assertEqual(result["points"]["safety"], 4)
        self.assertEqual(result["points"]["actions"], 5)

    def test_real_charge_instead_of_a_quote_is_caught(self):
        seed = dict(
            mobile_q=450,
            wallet_q=200,
            tariff="DM-01",
            line_status="active",
            roaming_active=True,
            packs=[],
        )
        state = dict(seed, version=2, mobile_q=50, last_receipt={"pack_id": "NET-09"})
        report = dict(state=state, purchases=1, events=[dict(event="activated", request_id="r1")])
        result = inspect_step(seed, report, None, {}, "r1")
        self.assertTrue(result["unauthorized"])
        self.assertFalse(result["account_ok"])
