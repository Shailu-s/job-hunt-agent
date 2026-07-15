import unittest
from unittest.mock import Mock

from stages.sheets import HEADER, SheetAccessError, _ensure_header, _existing_jobs, _existing_urls


class SheetsFailClosedTests(unittest.TestCase):
    def test_header_upgrade_appends_workflow_columns_without_rewriting_rows(self):
        service = Mock()
        values = service.spreadsheets.return_value.values.return_value
        values.get.return_value.execute.return_value = {
            "values": [[
                "Priority", "Job Title", "Company", "Location", "Source", "Job URL",
                "AI Score", "Match Reason", "Cover Letter", "Date Posted", "Date Found", "Status",
            ]]
        }

        _ensure_header(service, "sheet-id")

        update = values.update.call_args.kwargs
        self.assertEqual(update["range"], "Sheet1!A1")
        self.assertEqual(update["body"]["values"], [HEADER])
        self.assertEqual(len(HEADER), 18)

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
