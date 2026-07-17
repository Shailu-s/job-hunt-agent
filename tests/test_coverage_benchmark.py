import json
from pathlib import Path
import unittest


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


if __name__ == "__main__":
    unittest.main()
