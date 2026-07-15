import unittest
from datetime import datetime, timedelta, timezone

from stages.discovery_runner import SourceAdapter, run_sources


class DiscoveryRunnerTests(unittest.TestCase):
    def test_runner_owns_freshness_health_and_summary(self):
        today = str(datetime.now(timezone.utc).date())
        old = str((datetime.now(timezone.utc) - timedelta(days=10)).date())
        adapter = SourceAdapter(
            name="fixture",
            fetch=lambda: ([
                {"title": "Fresh", "date_posted": today, "_date_known": True},
                {"title": "Old", "date_posted": old, "_date_known": True},
            ], 0),
            max_age_hours=48,
            minimum_dated_ratio=0.5,
        )

        result = run_sources([adapter])

        self.assertEqual([job["title"] for job in result.jobs], ["Fresh"])
        self.assertEqual(result.summary["fixture"]["fetched"], 2)
        self.assertEqual(result.summary["fixture"]["kept_after_age"], 1)
        self.assertTrue(result.summary["fixture"]["healthy"])

    def test_runner_contains_unhandled_adapter_failure(self):
        def fail():
            raise RuntimeError("boom")

        result = run_sources([
            SourceAdapter(name="broken", fetch=fail, max_age_hours=48)
        ])

        self.assertEqual(result.jobs, [])
        self.assertEqual(result.summary["broken"]["errors"], 1)
        self.assertFalse(result.summary["broken"]["healthy"])


if __name__ == "__main__":
    unittest.main()
