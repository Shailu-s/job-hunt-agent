import unittest

from stages.discovery_run import DiscoveryRun


class DiscoveryRunTests(unittest.TestCase):
    def test_metrics_preserve_sources_and_funnel(self):
        run = DiscoveryRun(
            raw=({}, {}, {}),
            deduped=({}, {}),
            eligible=({},),
            filtered=({},),
            source_summary={"fixture": {"fetched": 4, "healthy": True}},
        )

        metrics = run.metrics()

        self.assertEqual(metrics["sources"]["fixture"]["fetched"], 4)
        self.assertEqual(metrics["funnel"], {
            "fresh_from_sources": 3,
            "deduped": 2,
            "eligible": 1,
            "relevant": 1,
        })


if __name__ == "__main__":
    unittest.main()
