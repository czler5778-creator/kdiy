"""W-17 衍生关系图谱回归（轮 352）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import derived_relations as dr  # noqa: E402
import machine_turn_support as mts  # noqa: E402
import promotion  # noqa: E402
from facts import CardFacts  # noqa: E402

ARTIFACT = ROOT / "data" / "mechanics" / "derived-relations-v219.json"


class DerivedRelationsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.facts = CardFacts()
        cls.by_kind = cls.payload["by_kind"]

    def test_counts_pinned(self):
        self.assertEqual(len(self.payload["relations"]), 769)
        self.assertEqual(self.by_kind["BecomesVeteran"], 88)
        self.assertEqual(self.by_kind["VeteranOf"], 88)
        self.assertEqual(self.by_kind["can_create"], 303)
        self.assertEqual(self.by_kind["generates"], 163)
        self.assertEqual(self.by_kind["transforms"], 15)
        self.assertEqual(self.by_kind["copies"], 1)
        self.assertEqual(self.payload["unresolved"], [], "衍生引用不得悬空")

    def test_veteran_pairs_are_symmetric(self):
        pairs = [(r["source"], r["target"]) for r in self.payload["relations"]
                 if r["kind"] == "BecomesVeteran"]
        reverse = {(r["source"], r["target"]) for r in self.payload["relations"]
                   if r["kind"] == "VeteranOf"}
        for src, tgt in pairs:
            with self.subTest(src=src):
                self.assertIn(tgt, self.facts.catalog.cards)
                self.assertIn((tgt, src), reverse, "BecomesVeteran 必须有对称 VeteranOf")

    def test_can_create_targets_exist(self):
        for row in self.payload["relations"]:
            if row["kind"] == "can_create":
                with self.subTest(src=row["source"]):
                    self.assertIn(row["target"], self.facts.catalog.cards)

    def test_generated_and_transformed_targets_readable(self):
        for row in self.payload["relations"]:
            if row["kind"] in ("generates", "transforms", "copies", "promotes"):
                with self.subTest(src=row["source"], name=row["target_name"]):
                    self.assertIn(row["status"],
                                  ("resolved", "resolved_multi", "alias"))
                    self.facts.get(row["target"])          # 可读，否则抛错

    def test_duplicate_name_prefers_base_version(self):
        multi = [r for r in self.payload["relations"] if r["status"] == "resolved_multi"]
        self.assertEqual(len(multi), 16)
        for row in multi:
            attrs = self.facts.raw_attributes.get(row["target"], []) or []
            self.assertFalse(any(isinstance(a, str) and a.startswith("VeteranOf:")
                                 for a in attrs),
                             "同名多版本时应优先基础版：%s" % row["target"])
            self.assertGreaterEqual(len(row["candidates"]), 2)

    def test_aliases_resolve(self):
        aliases = {(r["target_name"], r["target"]) for r in self.payload["relations"]
                   if r["status"] == "alias"}
        self.assertIn(("主动声纳", "active_sonar"), aliases)
        self.assertIn(("D3A 九九舰爆", "aichi_d3a2"), aliases)

    def test_consumers_use_the_same_relations(self):
        from state import GameState
        gs = GameState(self.facts)
        vec = gs.new_instance("102_grenadier", "self")
        self.assertEqual(promotion.veteran_target(self.facts, vec), "102_grenadier_vet")
        vet = gs.new_instance("102_grenadier_vet", "self")
        self.assertEqual(promotion.veteran_of(self.facts, vet), "102_grenadier")
        self.assertEqual(mts._card_id_by_name(self.facts, "IS-2"), "iosef_stalin_ii")

    def test_build_is_deterministic(self):
        again = dr.build(self.facts)
        self.assertEqual(again, self.payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
