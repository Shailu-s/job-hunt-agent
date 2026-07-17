import unittest
from unittest.mock import Mock, patch

from stages.sheets import HEADER, refresh_sheet_inventory


class SheetInventoryTests(unittest.TestCase):
    @patch("stages.sheets._sheet_numeric_id", return_value=7)
    @patch("stages.sheets._ensure_archive_sheet", return_value=9)
    @patch("stages.sheets._ensure_header")
    @patch("stages.sheets._service")
    def test_closed_unapplied_row_moves_to_archive(
        self, service_factory, _ensure_header, _ensure_archive, _numeric_id
    ):
        service = Mock()
        service_factory.return_value = service
        values = service.spreadsheets.return_value.values.return_value
        values.get.return_value.execute.return_value = {
            "values": [
                HEADER,
                ["P2", "Backend Engineer", "Example", "Remote", "linkedin",
                 "https://example/job", "4★", "match", "", "2026-07-10",
                 "2026-07-11", "Review"],
            ]
        }

        result = refresh_sheet_inventory(
            "sheet-id", checker=lambda job: False, limit=25
        )

        self.assertEqual(result, {"checked": 1, "archived": 1})
        values.append.assert_called_once()
        delete_body = service.spreadsheets.return_value.batchUpdate.call_args.kwargs["body"]
        self.assertEqual(delete_body["requests"][0]["deleteDimension"]["range"]["startIndex"], 1)


if __name__ == "__main__":
    unittest.main()
