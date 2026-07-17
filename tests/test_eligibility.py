import unittest

from stages.eligibility import CandidateEligibilityPolicy


class CandidateEligibilityPolicyTests(unittest.TestCase):
    def test_profile_can_disable_india_hybrid(self):
        policy = CandidateEligibilityPolicy.from_profile({
            "job_preferences": {"allow_india_hybrid": False},
        })

        decision = policy.evaluate({
            "title": "Senior Go Engineer",
            "location": "Bengaluru, India",
            "description": "Hybrid role with two office days per week.",
        })

        self.assertFalse(decision.eligible)
        self.assertEqual(decision.reason, "india_hybrid_disabled")

    def test_prompt_rules_match_india_hybrid_policy(self):
        rules = CandidateEligibilityPolicy().prompt_rules()

        self.assertIn("Hybrid roles within India are eligible", rules)
        self.assertIn("Onsite and office roles in Bengaluru, Hyderabad, and Pune are eligible", rules)


if __name__ == "__main__":
    unittest.main()
