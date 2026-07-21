import unittest

from stages.job_facts import extract_job_facts


class JobFactsTests(unittest.TestCase):
    def test_extracts_experience_and_lpa_range_with_provenance(self):
        facts = extract_job_facts({
            "title": "Senior Backend Engineer",
            "location": "Bangalore, India (Hybrid)",
            "description": "Requires 5-7 years. Compensation INR 35-45 LPA. Full-time.",
        })

        self.assertEqual(facts.city, "bangalore")
        self.assertEqual(facts.country, "India")
        self.assertEqual(facts.work_arrangement, "hybrid")
        self.assertEqual(facts.experience_min_years, 5)
        self.assertEqual(facts.experience_max_years, 7)
        self.assertEqual(facts.salary_currency, "INR")
        self.assertEqual(facts.salary_min_annual, 3_500_000)
        self.assertTrue(facts.evidence)

    def test_annualizes_usd_hourly_contract_compensation(self):
        facts = extract_job_facts({
            "title": "Go Contractor",
            "location": "Remote Worldwide",
            "description": "Contract role paying $40-60/hour. Requires 4+ years.",
        })

        self.assertEqual(facts.employment_type, "contract")
        self.assertEqual(facts.salary_period, "hour")
        self.assertEqual(facts.salary_min_annual, 83_200)
        self.assertEqual(facts.experience_min_years, 4)

    def test_ignores_malformed_salary_punctuation(self):
        facts = extract_job_facts({
            "title": "Backend Engineer",
            "location": "Remote",
            "description": "Compensation may be stated in USD. Price shown as $ .",
        })

        self.assertEqual(facts.salary_currency, "")
        self.assertIsNone(facts.salary_min_annual)


if __name__ == "__main__":
    unittest.main()
