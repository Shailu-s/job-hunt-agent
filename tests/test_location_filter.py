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
        self.assertEqual(reason, "preferred_india_city")

    def test_foreign_hybrid_is_dropped(self):
        ok, reason = self.evaluate({
            "title": "Senior Backend Engineer",
            "location": "London, UK",
            "description": "Hybrid: 3 days a week in our London office.",
        })
        self.assertFalse(ok)
        self.assertEqual(reason, "hybrid_outside_india")

    def test_preferred_india_office_with_senior_experience_is_kept(self):
        ok, reason = self.evaluate({
            "title": "Golang Developer",
            "location": "Bengaluru, India",
            "description": "Join our Bengaluru engineering team. Requires 5+ years experience.",
        })
        self.assertTrue(ok)
        self.assertEqual(reason, "preferred_india_city")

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

    def test_remote_flag_cannot_override_concrete_foreign_location(self):
        ok, reason = self.evaluate({
            "title": "Backend Engineer", "location": "Bucharest, Romania",
            "description": "Build Go APIs for a remote-first company. 5+ years.",
            "is_remote": True,
        })
        self.assertFalse(ok)
        self.assertEqual(reason, "foreign_location:bucharest, romania")

    def test_worldwide_customers_do_not_mean_worldwide_remote(self):
        ok, reason = self.evaluate({
            "title": "Backend Engineer", "location": "Netherlands",
            "description": (
                "We serve publishers worldwide and have a globally dispersed team. "
                "This role requires 5+ years."
            ),
            "is_remote": True,
        })
        self.assertFalse(ok)
        self.assertEqual(reason, "foreign_location:netherlands")

    def test_indiana_is_not_mistaken_for_india(self):
        ok, reason = self.evaluate({
            "title": "Backend Engineer", "location": "Remote, Indiana, United States",
            "description": "5+ years building Go services.", "is_remote": True,
        })
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("foreign_location"))

    def test_unknown_location_niche_board_is_kept(self):
        ok, reason = self.evaluate({
            "title": "DeFi Engineer",
            "location": "",
            "description": "Tags: solidity, defi.",
        })
        self.assertTrue(ok)
        self.assertEqual(reason, "location_unknown_facts_unknown")

    def test_unknown_linkedin_location_is_not_assumed_worldwide(self):
        ok, reason = self.evaluate({
            "title": "Backend Engineer", "company": "Example",
            "source": "linkedin", "location": "", "description": "",
            "is_remote": True,
        })
        self.assertFalse(ok)
        self.assertEqual(reason, "unverified_location:linkedin")

    def test_preferred_city_disclosed_salary_below_30_lpa_is_dropped(self):
        ok, reason = self.evaluate({
            "title": "Senior Python Backend Engineer",
            "location": "Pune, India",
            "description": "5+ years experience. Compensation INR 25 LPA.",
        })
        self.assertFalse(ok)
        self.assertEqual(reason, "india_salary_below_30_lpa")

    def test_other_india_city_requires_explicit_50_lpa(self):
        rejected, reason = self.evaluate({
            "title": "Senior Go Engineer",
            "location": "Mumbai, India",
            "description": "6+ years building backend systems.",
        })
        accepted, accepted_reason = self.evaluate({
            "title": "Senior Go Engineer",
            "location": "Mumbai, India",
            "description": "6+ years. INR 55 LPA.",
        })
        self.assertFalse(rejected)
        self.assertEqual(reason, "other_india_city_requires_50_lpa")
        self.assertTrue(accepted)
        self.assertEqual(accepted_reason, "other_india_city_50_lpa")

    def test_foreign_remote_disclosed_salary_floor_is_50k_usd(self):
        low, low_reason = self.evaluate({
            "title": "Backend Engineer", "location": "Remote Worldwide",
            "description": "5+ years. USD 45k annual.",
        })
        high, high_reason = self.evaluate({
            "title": "Backend Engineer", "location": "Remote Worldwide",
            "description": "5+ years. USD 70k annual.",
        })
        self.assertFalse(low)
        self.assertEqual(low_reason, "foreign_salary_below_50k_usd")
        self.assertTrue(high)
        self.assertEqual(high_reason, "foreign_remote_compensation")


if __name__ == "__main__":
    unittest.main()
