import unittest
from unittest.mock import patch

import requests

from stages.liveness import check_alive


class LivenessTests(unittest.TestCase):
    @patch("stages.liveness.requests.get")
    def test_404_is_dead(self, get):
        get.return_value.status_code = 404
        get.return_value.text = ""

        self.assertFalse(check_alive({"url": "https://example.com", "source": "linkedin"}))

    @patch("stages.liveness.requests.get")
    def test_timeout_assumes_alive(self, get):
        get.side_effect = requests.Timeout("slow")

        self.assertTrue(check_alive({"url": "https://example.com", "source": "indeed"}))


if __name__ == "__main__":
    unittest.main()
