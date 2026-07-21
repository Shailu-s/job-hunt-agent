import unittest

from stages.discover import _parse_linkedin_guest_detail


class LinkedInDetailTests(unittest.TestCase):
    def test_guest_detail_recovers_location_description_and_remote_signal(self):
        detail = _parse_linkedin_guest_detail('''
          <div class="topcard__flavor-row">
            <span class="topcard__flavor topcard__flavor--bullet">India</span>
          </div>
          <div class="show-more-less-html__markup">
            Remote - India. Requires 7+ years building Golang APIs.
          </div>
        ''')

        self.assertEqual(detail["location"], "India")
        self.assertIn("7+ years", detail["description"])
        self.assertTrue(detail["is_remote"])


if __name__ == "__main__":
    unittest.main()
