import json
import unittest

from stages.score import _candidate_context, _resume_variant


class ScoreContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open("config/profile.json") as f:
            cls.profile = json.load(f)

    def test_backend_job_gets_backend_skills_beyond_old_truncation(self):
        context = _candidate_context(self.profile, {
            "title": "Senior Backend Engineer",
            "description": "Build Go services using gRPC, PostgreSQL, AWS, and Kubernetes.",
        })

        self.assertIn("gRPC", context["skills"])
        self.assertIn("PostgreSQL", context["skills"])
        self.assertIn("AWS", context["skills"])

    def test_vault_job_gets_current_qiro_evidence(self):
        context = _candidate_context(self.profile, {
            "title": "Senior Solidity Engineer - Yield Vaults",
            "description": "Design ERC-4626 vault accounting and withdrawal strategies.",
        })

        self.assertIn("ERC-4626", context["evidence"])

    def test_resume_variant_matches_job_family(self):
        self.assertEqual(_resume_variant({
            "title": "Senior Solidity Protocol Engineer",
            "description": "Build EVM smart contracts for DeFi",
        }), "Blockchain / Solidity")
        self.assertEqual(_resume_variant({
            "title": "Senior Golang Backend Engineer",
            "description": "Build gRPC APIs and PostgreSQL services",
        }), "Backend / Go")


if __name__ == "__main__":
    unittest.main()
