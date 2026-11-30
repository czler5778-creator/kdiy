# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import derivative_unpriced_ledger


class DerivativeUnpricedLedgerTests(unittest.TestCase):
    def test_all_unpriced_have_explicit_disposition(self):
        data = derivative_unpriced_ledger.build()
        self.assertEqual(data["counts"]["unpriced"], 93)
        self.assertEqual(data["counts"]["legacy_prior"], 54)
        self.assertEqual(data["counts"]["event_unpriced"], 39)
        self.assertEqual(data["counts"]["applied_combined"], 123)
        self.assertTrue(all(row["reason"] for row in data["items"]))
        self.assertTrue(all(row["action"] != "manual_review"
                            for row in data["items"]))
        self.assertTrue(all(not row["applied"] for row in data["items"]))


if __name__ == "__main__":
    unittest.main()
