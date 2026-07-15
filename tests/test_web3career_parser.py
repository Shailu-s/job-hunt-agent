import unittest
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from stages.discover import _parse_web3career_page


class Web3CareerParserTests(unittest.TestCase):
    def test_2026_layout_preserves_company_date_location_and_remote_flag(self):
        with open("tests/fixtures/web3career_2026_07.html") as f:
            soup = BeautifulSoup(f.read(), "html.parser")

        jobs = _parse_web3career_page(soup, "remote+solidity-jobs")

        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job["title"], "Smart Contract Engineer")
        self.assertEqual(job["company"], "Lista Protocol")
        self.assertEqual(job["location"], "Remote")
        self.assertTrue(job["is_remote"])
        self.assertTrue(job["_date_known"])
        self.assertEqual(job["date_posted"], str(datetime.now(timezone.utc).date()))
        self.assertEqual(
            job["url"],
            "https://web3.career/smart-contract-engineer-lista-protocol/151336",
        )


if __name__ == "__main__":
    unittest.main()
