# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import unittest

from tools.card_analysis import derivative_three_value_preview


class ThreeValuePreviewTests(unittest.TestCase):
    def test_all_54_have_three_values_and_no_writeback(self):
        before = hashlib.sha256(derivative_three_value_preview.OCCUPANCY.read_bytes()).hexdigest()
        data = derivative_three_value_preview.build()
        after = hashlib.sha256(derivative_three_value_preview.OCCUPANCY.read_bytes()).hexdigest()
        self.assertEqual(before, after)
        self.assertEqual(data["cards"], 54)
        self.assertEqual(data["ok"], 54)
        self.assertEqual(data["unpriced"], 0)
        self.assertFalse(data["writeback"])
        for item in data["items"]:
            self.assertLessEqual(item["floor"], item["expected"])
            self.assertLessEqual(item["expected"], item["ceiling"])

    def test_research_chain_is_not_additive_full_chain(self):
        data = derivative_three_value_preview.build()
        row = next(item for item in data["items"]
                   if item["card_id"] == "advanced_soviet_research")
        self.assertLess(row["expected"], 20)
        self.assertGreater(row["expected"], row["legacy_total"])

    def test_transform_does_not_go_negative(self):
        data = derivative_three_value_preview.build()
        row = next(item for item in data["items"]
                   if item["card_id"] == "108_panzergrenadier")
        self.assertEqual(row["floor"], 1.6)
        self.assertEqual(row["expected"], 1.6)
        self.assertEqual(row["ceiling"], 12.1)


if __name__ == "__main__":
    unittest.main()
