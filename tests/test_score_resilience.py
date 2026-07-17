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

    @patch("stages.score._generate_cover_letter")
    @patch("stages.score._chat", return_value='{"score":5,"reason":"Excellent fit"}')
    def test_unknown_facts_are_p3_review_and_do_not_generate_cover_letter(
        self, _chat, cover_letter
    ):
        scored = score_jobs([{
            "title": "Backend Engineer", "company": "Example",
            "description": "Build TypeScript APIs.", "location": "Remote Worldwide",
            "source": "fixture", "date_posted": "2026-07-15",
        }], self.profile, api_key="test", use_llm=True)

        self.assertEqual(scored[0]["ai_score"], 5)
        self.assertEqual(scored[0]["priority"], "P3")
        self.assertEqual(scored[0]["lane"], "Review")
        cover_letter.assert_not_called()

    @patch("stages.score._chat", return_value='{"score":5,"reason":"Excellent fit"}')
    def test_generic_language_flexible_role_cannot_be_p1_without_direct_evidence(self, _chat):
        scored = score_jobs([{
            "title": "Senior Software Engineer", "company": "Example",
            "description": "5+ years building large-scale products.",
            "location": "Bengaluru, India", "source": "fixture",
            "date_posted": "2026-07-15",
        }], self.profile, api_key="test", use_llm=True)

        self.assertEqual(scored[0]["priority"], "P2")
        self.assertEqual(scored[0]["lane"], "Apply now")


if __name__ == "__main__":
    unittest.main()
