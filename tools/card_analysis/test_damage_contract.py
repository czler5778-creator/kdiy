# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import unittest

from tools.card_analysis import context_value, damage_model

ROOT = damage_model.ROOT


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

    def test_54_preview_has_no_pending_damage_dependency_except_yank(self):
        preview = json.loads((ROOT / "artifacts/card-analysis/derivative-three-value-preview-20261201.json").read_text(encoding="utf-8"))
        model = damage_model.build()
        pending = {row["card_id"] for row in model["items"]
                   if row["status"] in ("conditional_pending", "random_pending")}
        records, _ = context_value.load()
        deps = {}
        for item in preview["items"]:
            found = set()
            for event in ((records.get(item["card_id"], {}).get("derivatives") or {}).get("events") or []):
                for candidate in event.get("candidate_ids") or []:
                    if candidate in pending:
                        found.add(candidate)
                    for nested in ((records.get(candidate, {}) or {}).get("derivatives") or {}).get("events") or []:
                        for leaf in nested.get("candidate_ids") or []:
                            if leaf in pending:
                                found.add(leaf)
            if found:
                deps[item["card_id"]] = sorted(found)
        self.assertEqual(set(deps), {"yank"})


if __name__ == "__main__":
    unittest.main()
