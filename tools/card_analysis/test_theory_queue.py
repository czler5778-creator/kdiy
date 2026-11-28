import unittest

from .theory_queue import build_queue


class TheoryQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.queue = build_queue()

    def test_queue_groups_are_present(self):
        self.assertGreater(self.queue["partial_templates"], 0)
        self.assertGreater(self.queue["assumed_templates"], 0)
        for row in self.queue["partial"][:5]:
            self.assertTrue(row["template"])
            self.assertTrue(row["cards"])
        for row in self.queue["assumed"][:5]:
            self.assertTrue(row["template"])
            self.assertTrue(row["cards"])

    def test_queue_sorting(self):
        partial = [len(row["cards"]) for row in self.queue["partial"]]
        self.assertEqual(partial, sorted(partial, reverse=True))
        assumed = [len(row["cards"]) for row in self.queue["assumed"]]
        self.assertEqual(assumed, sorted(assumed, reverse=True))


if __name__ == "__main__":
    unittest.main()
