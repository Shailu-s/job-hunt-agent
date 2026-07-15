import logging
import unittest

from agent import _assert_scoring_health
from stages.discover import _quarantine_if_missing_dates


class SourceHealthTests(unittest.TestCase):
    def test_dated_source_is_quarantined_when_parser_loses_all_dates(self):
        jobs = [{"_date_known": False} for _ in range(20)]

        healthy_jobs, healthy = _quarantine_if_missing_dates(
            "web3career", jobs, minimum_dated_ratio=0.5
        )

        self.assertEqual(healthy_jobs, [])
        self.assertFalse(healthy)

    def test_source_with_enough_dates_is_kept(self):
        jobs = [{"_date_known": True}, {"_date_known": False}]

        healthy_jobs, healthy = _quarantine_if_missing_dates(
            "web3career", jobs, minimum_dated_ratio=0.5
        )

        self.assertEqual(healthy_jobs, jobs)
        self.assertTrue(healthy)


class ScoringHealthTests(unittest.TestCase):
    def test_many_all_skip_results_raise_anomaly(self):
        scored = [{"priority": "skip"} for _ in range(10)]

        with self.assertRaises(RuntimeError):
            _assert_scoring_health(scored, logging.getLogger("test"))

    def test_small_all_skip_batch_is_allowed(self):
        scored = [{"priority": "skip"} for _ in range(5)]

        _assert_scoring_health(scored, logging.getLogger("test"))


if __name__ == "__main__":
    unittest.main()
