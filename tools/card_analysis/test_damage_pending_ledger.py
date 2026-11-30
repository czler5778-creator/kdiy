# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import damage_pending_ledger


class DamagePendingLedgerTests(unittest.TestCase):
    def test_pending_ledger_is_explicit(self):
        data = damage_pending_ledger.build()
        self.assertEqual(data["count"], 96)
        self.assertEqual(sum(data["categories"].values()), 96)
        self.assertFalse(data["writeback"])
        self.assertTrue(all(row["action"] for row in data["items"]))
        self.assertTrue(all(row["category"] != "other" or row["action"] == "manual_review"
                            for row in data["items"]))


if __name__ == "__main__":
    unittest.main()
