import json
from pathlib import Path
import unittest

from stages.roles import classify_role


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


if __name__ == "__main__":
    unittest.main()
