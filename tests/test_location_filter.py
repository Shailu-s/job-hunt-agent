import unittest

from stages.eligibility import CandidateEligibilityPolicy


class LocationFilterTests(unittest.TestCase):
    def setUp(self):
        self.policy = CandidateEligibilityPolicy()

    def evaluate(self, job):
        decision = self.policy.evaluate(job)
        return decision.eligible, decision.reason

    def test_us_only_remote_is_dropped(self):
        ok, reason = self.evaluate({
            "title": "Senior Golang Engineer",
            "location": "Remote",
            "description": "Fully remote role. US only, must be authorized to work in the US.",
        })
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("restricted_remote"))

    def test_region_locked_remote_location_is_dropped(self):
        ok, reason = self.evaluate({
            "title": "Backend Engineer",
            "location": "Remote - USA",
            "description": "Work on distributed systems.",
        })
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("restricted_remote"))

    def test_foreign_onsite_is_dropped(self):
        ok, reason = self.evaluate({
            "title": "Blockchain Engineer",
            "location": "Dubai, UAE",
            "description": "Onsite role at our Dubai office.",
        })
        self.assertFalse(ok)
        self.assertEqual(reason, "onsite_only")

    def test_india_hybrid_is_kept(self):
        ok, reason = self.evaluate({
            "title": "Senior Backend Engineer",
            "location": "Bangalore, India",
            "description": "Hybrid: 3 days a week in our Bangalore office.",
        })
        self.assertTrue(ok)
        self.assertEqual(reason, "india_hybrid")

    def test_foreign_hybrid_is_dropped(self):
        ok, reason = self.evaluate({
            "title": "Senior Backend Engineer",
            "location": "London, UK",
            "description": "Hybrid: 3 days a week in our London office.",
        })
        self.assertFalse(ok)
        self.assertEqual(reason, "hybrid_outside_india")

    def test_india_office_without_remote_is_dropped(self):
        ok, reason = self.evaluate({
            "title": "Golang Developer",
            "location": "Mumbai, India",
            "description": "Join our Mumbai engineering team.",
        })
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("no_remote_signal"))

    def test_fully_remote_anywhere_is_kept(self):
        ok, reason = self.evaluate({
            "title": "Protocol Engineer",
            "location": "",
            "description": "Fully remote, work from anywhere in the world.",
        })
        self.assertTrue(ok)

    def test_remote_flag_is_kept(self):
        ok, reason = self.evaluate({
            "title": "Solidity Engineer",
            "location": "Remote - APAC",
            "description": "Build smart contracts.",
            "is_remote": True,
        })
        self.assertTrue(ok)

    def test_unknown_location_niche_board_is_kept(self):
        ok, reason = self.evaluate({
            "title": "DeFi Engineer",
            "location": "",
            "description": "Tags: solidity, defi.",
        })
        self.assertTrue(ok)
        self.assertEqual(reason, "location_unknown")


if __name__ == "__main__":
    unittest.main()
