import json
import unittest
from unittest.mock import patch

from stages.score import score_jobs


class ScoreResilienceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open("config/profile.json") as f:
            cls.profile = json.load(f)

    @patch("stages.score._chat", side_effect=RuntimeError("network unavailable"))
    def test_llm_failure_becomes_capped_review_candidate(self, _chat):
        jobs = [{
            "title": "Senior Golang Backend Engineer",
            "company": "Example",
            "description": "Golang gRPC PostgreSQL blockchain backend services",
            "location": "Remote",
            "is_remote": True,
            "date_posted": "2026-07-15",
        }]

        scored = score_jobs(jobs, self.profile, api_key="test", use_llm=True)

        self.assertEqual(len(scored), 1)
        self.assertEqual(scored[0]["priority"], "P3")
        self.assertEqual(scored[0]["lane"], "Review")
        self.assertEqual(scored[0]["scoring_status"], "fallback")
        self.assertEqual(scored[0]["confidence"], "Low")
        self.assertIn("LLM unavailable", scored[0]["match_reason"])


if __name__ == "__main__":
    unittest.main()
