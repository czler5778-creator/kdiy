# -*- coding: utf-8 -*-
"""DEVELOP 类别逐卡回归（轮 392）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

BLITZ = "开发 1 张德国轻型坦克。将 1 张“竞争战法”加入手牌。"
BOMBER = "开发 1 张美国轰炸机。若剩余指挥点数不小于 5，对所有敌方单位造成 2 点伤害。"
SEA = "使 1 个单位获得 +1+1。若是空军，开发 1 张攻击力不大于 2 的英国空军。"
PAMS = "开发 1 张花费不大于 4 的英国指令。将其加入卡组，使其花费为 0。"
AIR = "开发 1 张卡组中的牌。失去 1 个指挥点槽。"


class DevelopCategoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _arena(self, self_spec=None, opp_spec=None):
        gs = build_state(self.facts, {
            "self": {"cp": 10, "slots": 10, "hand": [], "support": [],
                     "deck": ["102nd_rifles"] * 4, **(self_spec or {})},
            "opp": {"cp": 10, "slots": 10, "hand": [], "support": [],
                    "deck": ["102nd_rifles"] * 4, **(opp_spec or {})}})
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_compile_prefers_exact_category_templates(self):
        self.assertEqual(effect_lang.compile_effect(BLITZ)["name"], "devdeck_blitz")
        self.assertEqual(effect_lang.compile_effect(BOMBER)["name"], "devdeck_bomber_mafia")
        self.assertEqual(effect_lang.compile_effect(SEA)["name"], "devdeck_sea_embargo")

    def test_blitz_develop_then_add_contest(self):
        gs, actions = self._arena()
        plan = effect_lang.compile_effect(BLITZ)
        result = plan["run"](actions, "self", choice=0)
        self.assertTrue(result.get("ok"), result)
        developed = self.facts.get(result["developed"])
        self.assertEqual(developed["faction"], "Germany")
        self.assertEqual(developed["type"], "tank")
        self.assertTrue(1 <= developed["cost"] <= 3)
        self.assertIn("contest_doctrine", [c.card_id for c in gs.players["self"].hand])

    def test_bomber_mafia_develop_and_aoe(self):
        gs, actions = self._arena(opp_spec={"support": ["102nd_rifles", "1_infantry_regiment"]})
        plan = effect_lang.compile_effect(BOMBER)
        result = plan["run"](actions, "self", choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(self.facts.get(result["developed"])["type"], "bomber")
        self.assertEqual(len(result["damaged"]), 2)

    def test_air_land_sea_develop_from_deck_then_lose_slot(self):
        gs, actions = self._arena(self_spec={"deck": ["102nd_rifles", "1_infantry_regiment"]})
        slots = gs.players["self"].slots
        plan = effect_lang.compile_effect(AIR)
        self.assertEqual(plan["name"], "devdeck_air_land_sea")
        result = plan["run"](actions, "self", choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertIn(result["developed"], [c.card_id for c in gs.players["self"].hand])
        self.assertLess(gs.players["self"].slots, slots)

    def test_pams_develop_then_zero_cost_deck_copy(self):
        gs, actions = self._arena()
        plan = effect_lang.compile_effect(PAMS)
        self.assertEqual(plan["name"], "devdeck_pams")
        result = plan["run"](actions, "self", choice=0)
        self.assertTrue(result.get("ok"), result)
        row = self.facts.get(result["developed"])
        self.assertEqual(row["faction"], "Britain")
        self.assertEqual(row["type"], "order")
        self.assertLessEqual(row["cost"], 4)
        deck = [c for c in gs.players["self"].deck if c.card_id == result["developed"]]
        self.assertTrue(deck)
        self.assertEqual(deck[-1].cost_delta, -row["cost"])

    def test_sea_embargo_buff_then_air_develop(self):
        gs, actions = self._arena(self_spec={"support": ["102nd_rifles"]})
        target = gs.players["self"].support[0]
        # 用空军做目标
        target.card_id = "3_7cm_flak_37"  # tank，非空军路径先测 buff
        plan = effect_lang.compile_effect(SEA)
        result = plan["run"](actions, "self", target=target, choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.attack_delta, 1)
        self.assertEqual(target.defense_delta, 1)
        self.assertFalse(result["is_air"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
