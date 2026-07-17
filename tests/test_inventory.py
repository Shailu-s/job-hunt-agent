from datetime import datetime, timezone
import unittest

from stages.inventory import assess_inventory


NOW = datetime(2026, 7, 17, tzinfo=timezone.utc)


class InventoryTests(unittest.TestCase):
    def test_first_party_is_active_to_90_days_but_aggregator_expires_at_14(self):
        first_party = assess_inventory(
            {"source": "company-ats", "date_posted": "2026-05-20", "url": "https://company/job"},
            alive=True, now=NOW,
        )
        aggregator = assess_inventory(
            {"source": "linkedin", "date_posted": "2026-06-20", "url": "https://linkedin/job"},
            alive=True, now=NOW,
        )

        self.assertEqual(first_party.status, "active")
        self.assertEqual(aggregator.status, "expired")

    def test_closed_application_is_archived_regardless_of_age(self):
        decision = assess_inventory(
            {"source": "google-careers", "date_posted": "", "url": "https://google/job"},
            alive=False, now=NOW,
        )

        self.assertEqual(decision.status, "closed")
        self.assertEqual(decision.action, "archive")
        self.assertEqual(decision.last_checked_at, "2026-07-17T00:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
