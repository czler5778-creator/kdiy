# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import damage_merge_scenarios


class DamageMergeTests(unittest.TestCase):
    def test_merge_reduces_pending_to_14(self):
        data = damage_merge_scenarios.build()
        self.assertFalse(data["writeback"])
        self.assertEqual(data["counts"]["variable_scenario"], 31)
        self.assertEqual(data["counts"]["conditional_pending"], 14)
        self.assertEqual(data["counts"]["random_pending"], 5)
        self.assertEqual(sum(data["counts"].values()), 306)


if __name__ == "__main__":
    unittest.main()
