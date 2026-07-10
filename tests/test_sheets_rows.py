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

        self.assertEqual(len(row), 12)
        self.assertEqual(row[3], "Remote")
        self.assertEqual(row[5], "https://example.com/job")


if __name__ == "__main__":
    unittest.main()
