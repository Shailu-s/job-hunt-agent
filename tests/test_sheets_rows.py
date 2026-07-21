import unittest

from stages.sheets import _job_to_row


class SheetsRowTests(unittest.TestCase):
    def test_job_to_row_includes_location_and_url(self):
        row = _job_to_row(
            {
                "priority": "P1",
                "title": "Senior Golang Backend Engineer",
                "company": "Example Protocol",
                "location": "Remote",
                "source": "linkedin",
                "url": "https://example.com/job",
                "ai_score": 5,
                "match_reason": "Strong backend blockchain match.",
                "cover_letter": "Dear Hiring Manager,",
                "date_posted": "2026-07-10",
            },
            "2026-07-10",
        )

        self.assertEqual(len(row), 41)
        self.assertEqual(row[3], "Remote")
        self.assertEqual(row[4], "Web2 • linkedin")
        self.assertEqual(row[5], "https://example.com/job")
        self.assertEqual(row[11], "Apply now")
        self.assertEqual(row[12], "")
        self.assertEqual(row[15:18], ["", "", ""])

    def test_job_to_row_appends_auditable_search_and_policy_facts(self):
        row = _job_to_row({
            "title": "Backend Engineer", "priority": "P2", "ai_score": 4,
            "role_family": "backend", "query_family": "backend-language",
            "search_query": "python backend engineer", "city": "bengaluru",
            "country": "India", "work_arrangement": "office",
            "salary_currency": "INR", "salary_min_annual": 3_500_000,
            "experience_min_years": 5, "last_checked_at": "2026-07-17T00:00:00Z",
            "liveness": "active", "eligibility_reason": "preferred_india_city",
            "relevance_reason": "role:backend_engineering", "source_tier": "first_party",
            "model_version": "gpt-4o-mini",
        }, "2026-07-17")

        self.assertEqual(row[18], "backend")
        self.assertEqual(row[19], "backend-language")
        self.assertEqual(row[21], "bengaluru")
        self.assertEqual(row[30], 3_500_000)
        self.assertIn("preferred_india_city", row[37])
        self.assertEqual(row[39], "gpt-4o-mini")

    def test_p3_row_uses_review_lane(self):
        row = _job_to_row(
            {
                "priority": "P3",
                "title": "Rust Backend Engineer",
                "company": "Example",
                "url": "https://example.com/review",
                "ai_score": 3,
            },
            "2026-07-15",
        )

        self.assertEqual(row[11], "Review")


if __name__ == "__main__":
    unittest.main()
