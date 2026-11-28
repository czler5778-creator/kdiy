# -*- coding: utf-8 -*-
"""LAYER 生成池口径回归（轮 390）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

from facts import CardFacts  # noqa: E402
import generation_pool  # noqa: E402


class GenerationPoolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_policy_is_explicit(self):
        policy = generation_pool.load_policy()
        self.assertEqual(policy["policy"], "collectible_only")
        self.assertFalse(policy["include_noncollectible"])
        self.assertTrue(policy["rationale"])

    def test_pool_has_no_noncollectible(self):
        pooled = generation_pool.pool(self.facts)
        self.assertTrue(pooled)
        for card_id in pooled:
            self.assertTrue(self.facts.catalog.cards[card_id].get("collectible"), card_id)

    def test_noncollectible_are_explicitly_listed(self):
        excluded = generation_pool.excluded_noncollectible(self.facts)
        self.assertTrue(excluded)
        self.assertEqual(len(excluded), len(set(excluded)))
        for card_id in excluded:
            self.assertFalse(self.facts.catalog.cards[card_id].get("collectible"))

    def test_filtered_pool(self):
        pooled = generation_pool.pool(self.facts, types=("bomber",), factions=("USA",))
        self.assertTrue(pooled)
        for card_id in pooled:
            row = self.facts.get(card_id)
            self.assertEqual(row["type"], "bomber")
            self.assertEqual(row["faction"], "USA")


if __name__ == "__main__":
    unittest.main(verbosity=2)
