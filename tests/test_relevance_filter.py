import unittest

from stages.discover import _passes_relevance


class RelevanceFilterTests(unittest.TestCase):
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
