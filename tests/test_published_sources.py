import unittest

from stages.published_sources import (
    normalize_arbeitnow, normalize_jobicy, normalize_remotive, normalize_remote_rss,
    parse_google_careers,
)


class PublishedSourcesTests(unittest.TestCase):
    def test_google_careers_parser_reads_official_india_card(self):
        jobs = parse_google_careers('''
          <div class="sMn82b">
            <h3 class="QJPWVe">Software Development Engineer II</h3>
            <span class="r0wTof">Bengaluru, Karnataka, India</span>
            <div class="Xsxa1e">Minimum qualifications: 4 years of experience.</div>
            <a href="jobs/results/123-sde-ii?location=India"></a>
          </div>
        ''')

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["company"], "Google")
        self.assertEqual(jobs[0]["location"], "Bengaluru, Karnataka, India")
        self.assertIn("/jobs/results/123-sde-ii", jobs[0]["url"])

    def test_remote_json_and_rss_feeds_preserve_location_date_and_source(self):
        remotive = normalize_remotive({"jobs": [{
            "title": "Go Engineer", "company_name": "A", "url": "https://a/job",
            "description": "<p>Backend</p>", "publication_date": "2026-07-10T00:00:00Z",
            "candidate_required_location": "Worldwide", "salary": "$100k",
        }]})[0]
        jobicy = normalize_jobicy({"jobs": [{
            "jobTitle": "Node Engineer", "companyName": "B", "url": "https://b/job",
            "jobDescription": "APIs", "pubDate": "2026-07-09", "jobGeo": "APAC",
        }]})[0]
        arbeitnow = normalize_arbeitnow({"data": [{
            "title": "Rust Engineer", "company_name": "C", "url": "https://c/job",
            "description": "Systems", "created_at": 1783641600,
            "location": "Remote", "remote": True,
        }]})[0]
        wwr = normalize_remote_rss([{
            "title": "D: Python Backend Engineer", "link": "https://d/job",
            "summary": "<p>Python APIs</p>", "published": "2026-07-08",
        }], "weworkremotely")[0]

        self.assertEqual(remotive["location"], "Worldwide")
        self.assertIn("$100k", remotive["description"])
        self.assertEqual(jobicy["source"], "jobicy")
        self.assertTrue(arbeitnow["is_remote"])
        self.assertEqual(wwr["company"], "D")
        self.assertEqual(wwr["title"], "Python Backend Engineer")


if __name__ == "__main__":
    unittest.main()
