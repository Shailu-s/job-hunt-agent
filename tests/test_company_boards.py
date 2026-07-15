import unittest
from unittest.mock import Mock, patch

from stages.discover import scrape_company_boards


class CompanyBoardTests(unittest.TestCase):
    @patch("stages.discover._SESSION.get")
    def test_greenhouse_lever_and_ashby_are_normalized(self, get):
        def response(url, **_kwargs):
            result = Mock()
            result.raise_for_status.return_value = None
            if "greenhouse" in url:
                result.json.return_value = {"jobs": [{
                    "title": "Smart Contract Engineer",
                    "absolute_url": "https://fireblocks/job/1",
                    "location": {"name": "Remote"},
                    "updated_at": "2026-07-15T09:00:00+00:00",
                    "content": "&lt;p&gt;Build Solidity contracts&lt;/p&gt;",
                }]}
            elif "lever" in url:
                result.json.return_value = [{
                    "text": "Senior Backend Engineer",
                    "hostedUrl": "https://lever/job/2",
                    "categories": {"location": "Remote"},
                    "createdAt": 1784106000000,
                    "descriptionPlain": "Build Golang rollup services",
                }]
            else:
                result.json.return_value = {"jobs": [{
                    "title": "Protocol Engineer",
                    "jobUrl": "https://ashby/job/3",
                    "location": "India",
                    "isRemote": True,
                    "publishedAt": "2026-07-15T09:00:00+00:00",
                    "descriptionPlain": "Build EVM infrastructure",
                }]}
            return result

        get.side_effect = response

        jobs, errors = scrape_company_boards(
            greenhouse_boards=[{"slug": "fireblocks", "company": "Fireblocks"}],
            lever_orgs=[{"slug": "offchainlabs", "company": "Offchain Labs"}],
            ashby_boards=[{"slug": "alchemy", "company": "Alchemy"}],
            return_errors=True,
        )

        self.assertEqual(errors, 0)
        self.assertEqual(len(jobs), 3)
        self.assertEqual({job["source"] for job in jobs}, {"greenhouse", "lever", "ashby"})
        self.assertTrue(all(job["_date_known"] for job in jobs))
        self.assertTrue(all(job["url"] for job in jobs))


if __name__ == "__main__":
    unittest.main()
