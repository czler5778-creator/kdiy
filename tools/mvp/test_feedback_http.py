"""The local product page and feedback API are wired without model calls."""
import json
import pathlib
import sys
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/mvp"))
import server  # noqa: E402


class FeedbackHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.LocalServer(("127.0.0.1", 0), server.Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%d" % cls.httpd.server_port

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)

    def test_page_and_feedback_script_are_served(self):
        with urlopen(self.base + "/", timeout=5) as response:
            self.assertIn('id="feedback-section"', response.read().decode("utf-8"))
        with urlopen(self.base + "/feedback.js", timeout=5) as response:
            self.assertIn("feedback-save", response.read().decode("utf-8"))

    def test_invalid_case_is_rejected_without_writing(self):
        payload = {"case_id": "missing", "expected_revision": 1,
                   "played_at": "2026-11-25", "outcome": "win"}
        request = Request(self.base + "/api/feedback/record",
                          data=json.dumps(payload).encode("utf-8"),
                          headers={"Content-Type": "application/json"}, method="POST")
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=5)
        self.assertEqual(raised.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
