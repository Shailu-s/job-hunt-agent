import unittest

from stages.industry import industry_track, source_label


class IndustryTrackTests(unittest.TestCase):
    def test_web3_company_and_protocol_roles_are_distinct_from_web2(self):
        self.assertEqual(industry_track({
            "title": "Backend Software Engineer", "company": "Alchemy",
            "description": "Build APIs for developers.", "role_family": "backend",
        }), "Web3")
        self.assertEqual(industry_track({
            "title": "Smart Contract Engineer", "company": "Protocol Labs",
            "description": "Solidity and EVM.", "role_family": "blockchain",
        }), "Web3")
        self.assertEqual(industry_track({
            "title": "Software Development Engineer II", "company": "Amazon",
            "description": "Build backend services.", "role_family": "software_engineering",
        }), "Web2")

    def test_source_label_is_readable_and_idempotent(self):
        job = {"source": "linkedin", "title": "Backend Engineer", "company": "Amazon"}
        self.assertEqual(source_label(job), "Web2 • linkedin")
        self.assertEqual(source_label({**job, "source": "Web2 • linkedin"}), "Web2 • linkedin")


if __name__ == "__main__":
    unittest.main()
