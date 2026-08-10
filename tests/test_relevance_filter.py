import unittest

from stages.discover import _passes_relevance
from stages.roles import classify_role


class RelevanceFilterTests(unittest.TestCase):
    def test_role_taxonomy_distinguishes_software_roles_from_known_noise(self):
        cases = [
            ("Software Development Engineer II", "Programming language is flexible; build backend services.", "software_engineering"),
            ("Senior Python Backend Engineer", "Build Python APIs and PostgreSQL services.", "backend"),
            ("Smart Contract Security Engineer", "Build Solidity tooling and audit EVM protocols.", "software_security"),
            ("Site Reliability Engineer - Go", "Develop distributed database control-plane software in Go.", "software_sre"),
            ("DLP / Zscaler Engineer (L2/L3)", "Network support, firewall tickets and routing.", "excluded"),
            ("Site Reliability Engineer", "Operate Kubernetes, Terraform, CI/CD and cloud incidents.", "excluded"),
            ("Senior Java Backend Developer", "Spring Boot and Java specialist.", "excluded"),
            ("Experienced SMA Trader", "Trade portfolios and manage risk.", "excluded"),
            ("Lead Technical Recruiter", "Hire protocol engineers for a blockchain team.", "excluded"),
            ("Controller, Investment Operations", "Tokenized real-world asset platform.", "excluded"),
            ("Platform Support Specialist", "Support on-chain users and DeFi integrations.", "excluded"),
            ("Product Lead", "Lead a blockchain product roadmap.", "excluded"),
            ("Growth Lead", "Grow a DeFi protocol ecosystem.", "excluded"),
            ("Software Engineer, AI Agents", "Build agent systems in Python.", "excluded"),
            ("AI Infrastructure Engineer - Golang", "Build AI infrastructure in Go.", "excluded"),
            ("SDE 1 - Data", "Build data pipelines.", "excluded"),
            ("Software Development Engineer in Test", "Own test automation.", "excluded"),
            ("Software Engineer, Firmware", "Embedded firmware development.", "excluded"),
            ("Solutions Architect", "Design blockchain customer solutions.", "excluded"),
            ("Get hired in web3 - JOB GUARANTEED", "Training program for blockchain jobs.", "excluded"),
            ("Account Executive, Enterprise", "Sell blockchain infrastructure.", "excluded"),
            ("Architect - Cloud Technologies", "Blockchain customer platform.", "excluded"),
            ("Senior Software Engineer, ML Compiler", "Build compiler frameworks.", "excluded"),
            ("Service Delivery Engineer, SRE", "Go services and operational delivery.", "excluded"),
            ("Staff Software Engineer, Front End", "Build React experiences.", "excluded"),
            ("MTS 1, Software Engineer(FE)", "Develop browser interfaces.", "excluded"),
            ("Javascript Developer", "Build browser experiences.", "excluded"),
            ("Javascript Developer", "Build Node.js backend APIs.", "backend"),
            ("Platform Engineer - Openshift / Kubernetes + Golang", "Operate clusters.", "excluded"),
            ("Senior Software Engineer", "Build EVM smart contracts and Solidity protocol tooling.", "blockchain"),
            ("Smart Contract Engineer", "Build Solidity contracts for DeFi vaults.", "blockchain"),
        ]

        for title, description, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(
                    classify_role({"title": title, "description": description}).family,
                    expected,
                )

    def test_adjacent_senior_titles_are_evaluated_not_blanket_blocked(self):
        titles = [
            "Staff Protocol Engineer",
            "Blockchain Infrastructure Engineer",
            "Full Stack Blockchain Engineer",
            "Smart Contract Security Engineer",
            "Technical Lead - Golang Backend",
        ]

        for title in titles:
            with self.subTest(title=title):
                keep, reason = _passes_relevance({
                    "title": title,
                    "description": "Build Golang, EVM, Solidity and blockchain infrastructure.",
                })
                self.assertTrue(keep, reason)


if __name__ == "__main__":
    unittest.main()
