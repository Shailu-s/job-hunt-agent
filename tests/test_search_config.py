import unittest

import yaml

from stages.search_matrix import expand_searches


class SearchConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open("config/searches.yaml") as f:
            cls.config = yaml.safe_load(f)

    def test_high_value_search_terms_are_configured(self):
        searches = expand_searches(self.config)
        terms = {search["term"].lower() for search in searches}

        self.assertIn("distributed systems engineer golang", terms)
        self.assertIn("l2 rollup engineer", terms)
        self.assertIn("evm engineer", terms)
        self.assertIn("smart contract engineer", terms)
        self.assertIn("senior smart contract engineer", terms)
        self.assertIn("solidity protocol engineer", terms)
        self.assertIn("python backend engineer", terms)
        self.assertIn("node.js backend engineer", terms)
        self.assertIn("sde 2", terms)
        self.assertGreaterEqual(len(terms), 35)
        self.assertTrue(all(search.get("query_id") for search in searches))

    def test_india_searches_allow_hybrid_results_into_pipeline(self):
        india_locations = [
            location
            for search in expand_searches(self.config)
            for location in search["locations"]
            if location["location"] == "India"
        ]

        self.assertTrue(india_locations)
        self.assertTrue(all(location.get("is_remote") is False for location in india_locations))

    def test_india_first_party_boards_are_configured(self):
        greenhouse = {board["slug"] for board in self.config["greenhouse_boards"]}
        lever = {board["slug"] for board in self.config["lever_orgs"]}

        self.assertTrue({"phonepe", "postman"} <= greenhouse)
        self.assertIn("defuselabs", greenhouse)
        self.assertIn("cred", lever)

    def test_crypto_native_sources_include_remote_smart_contract_surfaces(self):
        paths = set(self.config["cryptocurrencyjobs_paths"])
        tags = set(self.config["web3career_tags"])

        self.assertIn("/remote/engineering/", paths)
        self.assertIn("remote+smart-contract-jobs", tags)
        self.assertIn("remote+solidity-jobs", tags)
        self.assertIn("remote+protocol-jobs", tags)
        self.assertNotIn("remote+backend-engineer-jobs", tags)
        self.assertNotIn("remote+web3-engineer-jobs", tags)


if __name__ == "__main__":
    unittest.main()
