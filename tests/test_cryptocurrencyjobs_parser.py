import json
import unittest

from stages.discover import (
    _parse_cryptocurrencyjobs_detail,
    _parse_cryptocurrencyjobs_page,
)


class CryptocurrencyJobsParserTests(unittest.TestCase):
    def test_listing_card_preserves_datetime_from_time_tag(self):
        html = """
        <li>
          <h2><a href="/engineering/lifi-smart-contract-engineer/">Mid/Senior Smart Contract Engineer</a></h2>
          <h3>LI.FI</h3>
          <p>Remote Engineering Solidity Foundry</p>
          <time datetime="2026-08-09T08:00:00"></time>
          <span>1d</span>
        </li>
        """

        jobs = _parse_cryptocurrencyjobs_page(html)

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["title"], "Mid/Senior Smart Contract Engineer")
        self.assertEqual(jobs[0]["company"], "LI.FI")
        self.assertEqual(jobs[0]["date_posted"], "2026-08-09")
        self.assertTrue(jobs[0]["_date_known"])
        self.assertTrue(jobs[0]["is_remote"])

    def test_detail_jsonld_preserves_remote_scope_salary_and_body(self):
        posting = {
            "@context": "https://schema.org/",
            "@type": "JobPosting",
            "datePosted": "2026-08-10",
            "validThrough": "2027-01-01",
            "title": "Smart Contract Engineer",
            "description": "<p>Build Solidity vault contracts with Foundry.</p>",
            "jobLocationType": "TELECOMMUTE",
            "applicantLocationRequirements": {"@type": "Country", "name": "Worldwide"},
            "baseSalary": {
                "@type": "MonetaryAmount",
                "currency": "USD",
                "value": {
                    "@type": "QuantitativeValue",
                    "minValue": 100000,
                    "maxValue": 200000,
                    "unitText": "YEAR",
                },
            },
        }
        html = (
            '<script type="application/ld+json">'
            + json.dumps(posting)
            + "</script>"
        )

        detail = _parse_cryptocurrencyjobs_detail(html)

        self.assertEqual(detail["date_posted"], "2026-08-10")
        self.assertFalse(detail["expired"])
        self.assertEqual(detail["location"], "Worldwide")
        self.assertTrue(detail["is_remote"])
        self.assertIn("Build Solidity vault contracts", detail["description"])
        self.assertEqual(detail["salary"], "USD 100000-200000 YEAR")

    def test_detail_jsonld_marks_expired_postings(self):
        posting = {
            "@context": "https://schema.org/",
            "@type": "JobPosting",
            "datePosted": "2025-09-10",
            "validThrough": "2025-09-15",
            "title": "Smart Contract Engineer",
            "description": "<p>Build Solidity contracts.</p>",
            "jobLocationType": "TELECOMMUTE",
        }
        html = (
            '<script type="application/ld+json">'
            + json.dumps(posting)
            + "</script>"
        )

        detail = _parse_cryptocurrencyjobs_detail(html)

        self.assertTrue(detail["expired"])
        self.assertEqual(detail["valid_through"], "2025-09-15")


if __name__ == "__main__":
    unittest.main()
