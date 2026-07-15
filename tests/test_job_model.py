import unittest

from stages.job import normalize_job, snapshot_jobs


class JobModelTests(unittest.TestCase):
    def test_unknown_date_is_explicit_and_not_faked_as_today(self):
        job = normalize_job(
            title="Backend Engineer", company="Example", url="https://example/job",
            description="Go", source="fixture", date_posted=None,
        )

        self.assertEqual(job["date_posted"], "")
        self.assertEqual(job["date_provenance"], "unknown")
        self.assertFalse(job["_date_known"])

    def test_snapshots_do_not_share_mutation(self):
        original = [{"title": "Before", "description": "raw", "_date_known": True}]
        snapshot = snapshot_jobs(original, strip_internal=True)

        original[0]["description"] = "enriched"

        self.assertEqual(snapshot[0]["description"], "raw")
        self.assertNotIn("_date_known", snapshot[0])


if __name__ == "__main__":
    unittest.main()
