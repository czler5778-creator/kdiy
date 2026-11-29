import unittest

from tools.ai_review import eval


class ToolEvalTest(unittest.TestCase):
    def test_30_tool_cases_pass(self):
        report = eval.run()
        self.assertEqual(report["total"], 30)
        self.assertEqual(report["passed"], 30, report["failed"])
        self.assertGreater(report["p95_ms"], 0)


if __name__ == "__main__":
    unittest.main()
