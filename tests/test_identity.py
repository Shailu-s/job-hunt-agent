import unittest

from stages.identity import job_fingerprint


class JobIdentityTests(unittest.TestCase):
    def test_cross_source_variants_have_same_fingerprint(self):
        linkedin = {
            "title": "Sr. Backend Engineer (Remote)",
            "company": "Crypto.com, Inc.",
        }
        indeed = {
            "title": "Senior Backend Engineer",
            "company": "CRYPTO.COM",
        }

        self.assertEqual(job_fingerprint(linkedin), job_fingerprint(indeed))

    def test_unknown_company_does_not_create_unsafe_fingerprint(self):
        self.assertEqual(job_fingerprint({"title": "Backend Engineer", "company": "nan"}), "")


if __name__ == "__main__":
    unittest.main()
