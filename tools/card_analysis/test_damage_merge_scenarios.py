# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import damage_merge_scenarios


class DamageMergeTests(unittest.TestCase):
    def test_merge_reduces_pending_to_zero(self):
        data = damage_merge_scenarios.build()
        self.assertFalse(data["writeback"])
        self.assertEqual(data["counts"]["variable_scenario"], 31)
        self.assertEqual(data["counts"]["random_scenario"], 5)
        self.assertEqual(data["counts"].get("conditional_pending", 0), 0)
        self.assertEqual(data["counts"].get("random_pending", 0), 0)
        self.assertEqual(sum(data["counts"].values()), 306)


if __name__ == "__main__":
    unittest.main()
