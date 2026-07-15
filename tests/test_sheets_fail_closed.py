import unittest
from unittest.mock import Mock

from stages.sheets import SheetAccessError, _existing_jobs, _existing_urls


class SheetsFailClosedTests(unittest.TestCase):
    def test_existing_url_read_failure_is_not_treated_as_empty_sheet(self):
        service = Mock()
        service.spreadsheets.return_value.values.return_value.get.return_value.execute.side_effect = (
            RuntimeError("auth failed")
        )

        with self.assertRaises(SheetAccessError):
            _existing_urls(service, "sheet-id")

    def test_existing_jobs_include_url_and_fingerprint(self):
        service = Mock()
        service.spreadsheets.return_value.values.return_value.get.return_value.execute.return_value = {
            "values": [
                ["Priority", "Job Title", "Company", "Location", "Source", "Job URL"],
                ["P1", "Senior Backend Engineer", "Crypto.com", "Remote", "Indeed", "https://indeed/job/1"],
            ]
        }

        existing = _existing_jobs(service, "sheet-id")

        self.assertEqual(existing.urls, {"https://indeed/job/1"})
        self.assertIn("cryptocom::seniorbackendengineer", existing.fingerprints)


if __name__ == "__main__":
    unittest.main()
