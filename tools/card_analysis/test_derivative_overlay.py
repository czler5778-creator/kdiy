# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import json
import unittest

from tools.card_analysis import context_value, derivative_overlay


class DerivativeOverlayTests(unittest.TestCase):
    def test_preview_has_no_silent_null_and_no_writeback(self):
        before = hashlib.sha256(derivative_overlay.OCCUPANCY.read_bytes()).hexdigest()
        data = derivative_overlay.build()
        after = hashlib.sha256(derivative_overlay.OCCUPANCY.read_bytes()).hexdigest()
        self.assertEqual(before, after)
        self.assertFalse(data["writeback"])
        self.assertEqual(data["violations"], [])
        self.assertEqual(data["source_cards"], 216)
        self.assertEqual(data["events"], 248)
        self.assertTrue(all(not item["applied"] for item in data["items"]))
        self.assertTrue(all(
            event["value"] is not None or event["unpriced_reason"]
            for item in data["items"] for event in item["events"]
        ))

    def test_writeback_preview_is_diff_only(self):
        before = hashlib.sha256(derivative_overlay.OCCUPANCY.read_bytes()).hexdigest()
        diff = derivative_overlay.build_diff()
        after = hashlib.sha256(derivative_overlay.OCCUPANCY.read_bytes()).hexdigest()
        self.assertEqual(before, after)
        self.assertFalse(diff["writeback"])
        self.assertEqual(diff["changed_cards"], 54)
        self.assertEqual(diff["source_cards"], 216)
        self.assertTrue(all(not item["applied"] for item in diff["items"]))
        self.assertTrue(any(item["changed"] for item in diff["items"]))

    def test_written_combined_value_is_authoritative(self):
        records, generated = context_value.load()
        ledger = context_value.source_value("102nd_rifles_vet", records=records,
                                            generated=generated, theoretical=True)
        self.assertEqual(ledger["scope"], "written_derivative_overlay")
        self.assertEqual(ledger["combined_value"], 14.6)
        card = next(card for card in json.loads(
            derivative_overlay.OCCUPANCY.read_text(encoding="utf-8"))["cards"]
                    if card["id"] == "102nd_rifles_vet")
        self.assertEqual(card["total_points"], 13.1)
        self.assertEqual(card["combined_value"], 14.6)

    def test_safe_writeback_preview_excludes_null_combined(self):
        safe = derivative_overlay.build_diff(safe_only=True)
        self.assertEqual(safe["changed_cards"], 0)
        self.assertEqual(safe["source_cards"], 123)
        self.assertTrue(safe["safe_only"])
        self.assertTrue(all(item["after"]["combined_value"] is not None
                            for item in safe["items"]))


if __name__ == "__main__":
    unittest.main()
