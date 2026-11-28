"""W-27 模式差异回归（轮 364）：卡池／构筑／排位差异。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import deckbuilder  # noqa: E402
import mode_rules as mr  # noqa: E402
from match_session import SimulationSession  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "mode-rules-364.json"


class ModeRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.data = mr.load_data()

    def test_two_pools_official(self):
        pools = self.payload["pools"]
        self.assertEqual(pools, {"active": 1083, "reserve": 563, "total": 1646})
        self.assertIn("Reserve pool", self.payload["official_quote"])
        self.assertIn("ranked", self.payload["official_quote"])

    def test_mode_profiles(self):
        self.assertEqual(mr.MODES["standard"]["allowed_pools"], ["active"])
        self.assertFalse(mr.MODES["standard"]["requires_reserve_card"])
        self.assertTrue(mr.MODES["classic"]["requires_reserve_card"])
        self.assertFalse(mr.MODES["classic"]["ranked_allowed"])
        self.assertTrue(mr.MODES["standard"]["ranked_allowed"])

    def test_deckbuilder_pool_difference(self):
        std = deckbuilder.build_deck("Germany", ally=None, seed=21, mode="standard")
        cls = deckbuilder.build_deck("Germany", ally=None, seed=21, mode="classic")
        std_reserved = sum(1 for e in std["deck"]["cards"]
                           if mr.pool_of(self.data["cards"], e["card_id"]) == "reserve")
        cls_reserved = sum(1 for e in cls["deck"]["cards"]
                           if mr.pool_of(self.data["cards"], e["card_id"]) == "reserve")
        self.assertEqual(std_reserved, 0, "standard 卡组不得含 Reserve 卡")
        self.assertGreater(cls_reserved, 0, "classic 卡组必须含 Reserve 卡")
        self.assertTrue(mr.validate_deck_mode(std, "standard")["ok"])
        self.assertTrue(mr.validate_deck_mode(cls, "classic")["ok"])

    def test_cross_mode_decks_are_rejected(self):
        std = deckbuilder.build_deck("Germany", ally=None, seed=22, mode="standard")
        cls = deckbuilder.build_deck("Germany", ally=None, seed=23, mode="classic")
        bad_std = mr.validate_deck_mode(cls, "standard")
        bad_cls = mr.validate_deck_mode(std, "classic")
        self.assertFalse(bad_std["ok"])
        self.assertEqual(bad_std["issues"][0]["code"], "reserve_card_in_standard")
        self.assertFalse(bad_cls["ok"])
        self.assertEqual(bad_cls["issues"][0]["code"], "classic_requires_reserve_card")

    def test_from_deck_records_and_enforces_mode(self):
        for mode in ("standard", "classic"):
            with self.subTest(mode=mode):
                sim = SimulationSession.from_deck(mode=mode, seed=3)
                self.assertEqual(sim.export_replay()["mode"], mode)
                deck = [inst.card_id for inst in sim.gs.players["self"].deck]
                reserved = [cid for cid in deck
                            if mr.pool_of(self.data["cards"], cid) == "reserve"]
                if mode == "classic":
                    self.assertTrue(reserved)
                else:
                    self.assertEqual(reserved, [])

    def test_unknown_mode_rejected(self):
        with self.assertRaises(ValueError):
            mr.validate_deck_mode({"deck": {"cards": []}}, "draft")


if __name__ == "__main__":
    unittest.main(verbosity=2)
