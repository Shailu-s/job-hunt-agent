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

        self.assertEqual(len(row), 18)
        self.assertEqual(row[3], "Remote")
        self.assertEqual(row[5], "https://example.com/job")
        self.assertEqual(row[11], "Apply now")
        self.assertEqual(row[12], "")
        self.assertEqual(row[15:18], ["", "", ""])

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
