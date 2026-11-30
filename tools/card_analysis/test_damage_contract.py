# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import damage_model


class DamageContractTests(unittest.TestCase):
    def test_all_damage_text_cards_are_explicitly_accounted(self):
        data = damage_model.build()
        self.assertEqual(len(data["items"]), 306)
        allowed = {"modeled", "random_pending", "conditional_pending",
                   "not_damage_instance", "per_trigger", "conditional_value"}
        for item in data["items"]:
            self.assertIn(item["status"], allowed, item["card_id"])
            if item["status"] in {"random_pending", "conditional_pending",
                                  "not_damage_instance"}:
                self.assertTrue(item.get("reason"), item["card_id"])
        total = sum(data["counts"].values())
        self.assertEqual(total, 306)

    def test_damage_model_never_writes_back(self):
        data = damage_model.build()
        self.assertFalse(data["writeback"])


if __name__ == "__main__":
    unittest.main()
