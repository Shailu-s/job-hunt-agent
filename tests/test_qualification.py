import unittest

from stages.qualification import qualify_job


class QualificationTests(unittest.TestCase):
    def test_hard_policy_rejects_role_and_salary_before_ranking(self):
        java = qualify_job({
            "title": "Senior Java Backend Developer", "location": "Hyderabad, India",
            "description": "6+ years. INR 60 LPA.",
        })
        underpaid = qualify_job({
            "title": "Senior Python Backend Engineer", "location": "Pune, India",
            "description": "6+ years. INR 25 LPA.",
        })

        self.assertFalse(java.qualified)
        self.assertEqual(java.reason, "role:excluded_language_specialist")
        self.assertFalse(underpaid.qualified)
        self.assertEqual(underpaid.reason, "eligibility:india_salary_below_30_lpa")

    def test_unknown_salary_and_experience_is_rankable_only_in_review(self):
        decision = qualify_job({
            "title": "Backend Engineer", "location": "Remote Worldwide",
            "description": "Build TypeScript APIs.",
        })

        self.assertTrue(decision.qualified)
        self.assertEqual(decision.lane, "Review")

    def test_junior_role_requires_disclosed_compensation(self):
        undisclosed = qualify_job({
            "title": "Software Engineer I", "location": "Bengaluru, India",
            "description": "Build backend services in Python.",
        })
        disclosed = qualify_job({
            "title": "Software Engineer I", "location": "Bengaluru, India",
            "description": "Build backend services in Python. INR 35 LPA.",
        })

        self.assertFalse(undisclosed.qualified)
        self.assertEqual(undisclosed.reason, "eligibility:junior_requires_disclosed_compensation")
        self.assertTrue(disclosed.qualified)


if __name__ == "__main__":
    unittest.main()
