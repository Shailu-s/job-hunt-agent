import json
from pathlib import Path
import unittest

from stages.roles import classify_role
from stages.qualification import qualify_job


FIXTURE = Path(__file__).parent / "fixtures" / "coverage_benchmark.json"


class CoverageBenchmarkTests(unittest.TestCase):
    def test_benchmark_covers_policy_boundaries_with_unique_cases(self):
        cases = json.loads(FIXTURE.read_text())

        self.assertEqual(len({case["id"] for case in cases}), len(cases))
        self.assertGreaterEqual(len(cases), 15)
        self.assertTrue({True, False} <= {case["expected_eligible"] for case in cases})
        self.assertTrue(
            {"backend", "software_engineering", "blockchain", "software_sre",
             "software_security", "excluded"}
            <= {case["expected_role"] for case in cases}
        )

    def test_role_taxonomy_matches_every_benchmark_label(self):
        for case in json.loads(FIXTURE.read_text()):
            with self.subTest(case=case["id"]):
                self.assertEqual(classify_role(case).family, case["expected_role"])

    def test_complete_hard_policy_matches_every_benchmark_decision(self):
        for case in json.loads(FIXTURE.read_text()):
            with self.subTest(case=case["id"]):
                decision = qualify_job(case)
                self.assertEqual(decision.qualified, case["expected_eligible"], decision.reason)
                if case.get("expected_lane"):
                    self.assertEqual(decision.lane, case["expected_lane"])


if __name__ == "__main__":
    unittest.main()
