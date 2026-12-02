# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import unittest

from tools.card_analysis import derivative_three_value_preview
from tools.card_analysis import context_value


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
            if item["status"] != "ok":
                continue
            self.assertLessEqual(item["floor"], item["expected"])
            self.assertLessEqual(item["expected"], item["ceiling"])

    def test_research_chain_is_not_additive_full_chain(self):
        data = derivative_three_value_preview.build()
        row = next(item for item in data["items"]
                   if item["card_id"] == "advanced_soviet_research")
        self.assertLess(row["expected"], 60)
        self.assertIn(row["method"], ("choice_max", "written_combined", "written_metadata"))
        self.assertGreater(row["expected"], row["legacy_total"])

    def test_damage_lookup_is_shared(self):
        data = derivative_three_value_preview.build()
        lookup = data["damage_card_values"]
        self.assertGreater(len(lookup), 80)
        self.assertIn("strategic_focus", lookup)
        self.assertIn("carpet_bombing", lookup)

    def test_choice_cards_are_max_not_sum(self):
        data = derivative_three_value_preview.build()
        production = next(item for item in data["items"]
                          if item["card_id"] == "production_order")
        advanced_us = next(item for item in data["items"]
                           if item["card_id"] == "advanced_us_research")
        self.assertEqual(production["expected"], 19.5)
        self.assertEqual(advanced_us["expected"], 19.8)

    def test_derivative_prior_uses_decomposed_total(self):
        records, generated = context_value.load()
        source = context_value.source_value("reich_research", records=records,
                                            generated=generated, theoretical=True)
        self.assertEqual(source["combined_value"], 14.8)
        self.assertEqual(context_value.card_value(
            "reich_research", records=records, generated=generated,
            theoretical=True)["value"], 14.8)

    def test_repeatable_develop_uses_recurring_engine(self):
        data = derivative_three_value_preview.build()
        yank = next(item for item in data["items"] if item["card_id"] == "yank")
        self.assertEqual(yank["status"], "ok")
        self.assertIn(yank["method"], ("recurring_engine", "written_metadata"))
        self.assertEqual(yank["expected"], 7.42368)

    def test_transform_does_not_go_negative(self):
        data = derivative_three_value_preview.build()
        row = next(item for item in data["items"]
                   if item["card_id"] == "108_panzergrenadier")
        self.assertEqual(row["floor"], 1.6)
        self.assertEqual(row["expected"], 1.6)
        self.assertEqual(row["ceiling"], 12.1)


if __name__ == "__main__":
    unittest.main()
