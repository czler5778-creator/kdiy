# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import hq_segmented_preview


class HqSegmentedPreviewTests(unittest.TestCase):
    def test_weights_and_segmented_damage(self):
        self.assertEqual(hq_segmented_preview.hq_weight(20), 0.7)
        self.assertEqual(hq_segmented_preview.hq_weight(10), 1.0)
        self.assertEqual(hq_segmented_preview.hq_weight(5), 2.5)
        self.assertEqual(hq_segmented_preview.segmented_damage_value(3, 20), 2.1)
        self.assertEqual(hq_segmented_preview.segmented_damage_value(6, 10), 9.0)
        self.assertEqual(hq_segmented_preview.segmented_damage_value(6, 5), 12.5)

    def test_preview_cards(self):
        data = hq_segmented_preview.build()
        self.assertFalse(data["writeback"])
        rows = {row["card_id"]: row for row in data["items"]}
        self.assertEqual(rows["air_blitz"]["expected"], 3.155)
        self.assertEqual(rows["km_bismarck"]["ceiling"], 17.0)
        self.assertEqual(rows["manhattan_project"]["expected"], 27.085295)
        self.assertEqual(rows["manhattan_project"]["ceiling"], 71.590047)
        self.assertEqual(rows["manhattan_project"]["expected_units"], 3.25)
        self.assertEqual(rows["manhattan_project"]["unit_component_per_unit"], 6.287783)
        self.assertEqual(rows["manhattan_project"]["unit_kill_probability"], 0.9592760180995475)


if __name__ == "__main__":
    unittest.main()
