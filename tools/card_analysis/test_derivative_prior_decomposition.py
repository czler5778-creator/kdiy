# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import derivative_prior_decomposition


class PriorDecompositionPreviewTests(unittest.TestCase):
    def test_preview_is_not_writeback_safe(self):
        data = derivative_prior_decomposition.build()
        self.assertEqual(data["cards"], 54)
        self.assertEqual(data["balanced"], 51)
        self.assertEqual(data["negative_effect"], 3)
        self.assertFalse(data["writeback"])
        outliers = [row for row in data["items"]
                    if row["new_total_points"] is not None
                    and row["new_total_points"] > max(10, 3 * max(1, row["total_points"]))]
        self.assertGreaterEqual(len(outliers), 15)


if __name__ == "__main__":
    unittest.main()
