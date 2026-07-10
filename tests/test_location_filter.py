import unittest

from stages.discover import _passes_location


class LocationFilterTests(unittest.TestCase):
    def test_us_only_remote_is_dropped(self):
        ok, reason = _passes_location({
            "title": "Senior Golang Engineer",
            "location": "Remote",
            "description": "Fully remote role. US only, must be authorized to work in the US.",
        })
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("restricted_remote"))

    def test_region_locked_remote_location_is_dropped(self):
        ok, reason = _passes_location({
            "title": "Backend Engineer",
            "location": "Remote - USA",
            "description": "Work on distributed systems.",
        })
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("restricted_remote"))

    def test_foreign_onsite_is_dropped(self):
        ok, reason = _passes_location({
            "title": "Blockchain Engineer",
            "location": "Dubai, UAE",
            "description": "Onsite role at our Dubai office.",
        })
        self.assertFalse(ok)
        self.assertEqual(reason, "onsite_or_hybrid")

    def test_india_hybrid_is_dropped(self):
        ok, reason = _passes_location({
            "title": "Senior Backend Engineer",
            "location": "Bangalore, India",
            "description": "Hybrid: 3 days a week in our Bangalore office.",
        })
        self.assertFalse(ok)
        self.assertEqual(reason, "onsite_or_hybrid")

    def test_india_office_without_remote_is_dropped(self):
        ok, reason = _passes_location({
            "title": "Golang Developer",
            "location": "Mumbai, India",
            "description": "Join our Mumbai engineering team.",
        })
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("no_remote_signal"))

    def test_fully_remote_anywhere_is_kept(self):
        ok, reason = _passes_location({
            "title": "Protocol Engineer",
            "location": "",
            "description": "Fully remote, work from anywhere in the world.",
        })
        self.assertTrue(ok)

    def test_remote_flag_is_kept(self):
        ok, reason = _passes_location({
            "title": "Solidity Engineer",
            "location": "Remote - APAC",
            "description": "Build smart contracts.",
            "is_remote": True,
        })
        self.assertTrue(ok)

    def test_unknown_location_niche_board_is_kept(self):
        ok, reason = _passes_location({
            "title": "DeFi Engineer",
            "location": "",
            "description": "Tags: solidity, defi.",
        })
        self.assertTrue(ok)
        self.assertEqual(reason, "location_unknown")


if __name__ == "__main__":
    unittest.main()
