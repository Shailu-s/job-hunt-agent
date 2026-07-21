import unittest
from unittest.mock import Mock, patch

from stages.sheets import _configure_simple_view


class SheetViewTests(unittest.TestCase):
    @patch("stages.sheets._sheet_numeric_id", return_value=7)
    def test_simple_view_hides_audit_columns_and_freezes_header(self, _sheet_id):
        service = Mock()

        _configure_simple_view(service, "sheet-id")

        requests = service.spreadsheets.return_value.batchUpdate.call_args.kwargs["body"]["requests"]
        self.assertEqual(requests[0]["updateSheetProperties"]["properties"]["gridProperties"]["frozenRowCount"], 1)
        hidden_ranges = [
            (request["updateDimensionProperties"]["range"]["startIndex"],
             request["updateDimensionProperties"]["range"]["endIndex"])
            for request in requests[1:]
            if request["updateDimensionProperties"]["properties"]["hiddenByUser"]
        ]
        self.assertEqual(hidden_ranges, [(7, 10), (12, 14), (15, 17), (18, 41)])
        visible_ranges = [
            (request["updateDimensionProperties"]["range"]["startIndex"],
             request["updateDimensionProperties"]["range"]["endIndex"])
            for request in requests[1:]
            if not request["updateDimensionProperties"]["properties"]["hiddenByUser"]
        ]
        self.assertIn((10, 11), visible_ranges)


if __name__ == "__main__":
    unittest.main()
