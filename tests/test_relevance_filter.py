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
