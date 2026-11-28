"""轮 292 守卫：本回合部署规则（移至前线/+2-1）与光环+效果指令（daring_strike）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import effects_order_aura_plus_effect as oae
import turn_deploy_rules as tdr
import receipt_execution_coverage as receipt


class Batch292Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, gs, actions, cid, **kw):
        card = next(c for c in gs.players["self"].hand if c.card_id == cid)
        return actions.play_order("self", card, **kw)

    def test_provence_moves_deployed_to_frontline(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                        "hand": ["provence_landing", "102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12}})
        self.assertTrue(self._play(gs, actions, "provence_landing").get("ok"))
        unit = next(c for c in gs.players["self"].hand if c.card_id == "102nd_rifles")
        actions.deploy("self", unit, zone="support")
        self.assertEqual(unit.zone, "frontline", "本回合部署 ⇒ 移至前线")

    def test_rush_buffs_german_unit(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                        "hand": ["rush_production", "102_grenadier"]},
                                "opp": {"cp": 10, "slots": 12}})
        self.assertTrue(self._play(gs, actions, "rush_production").get("ok"))
        unit = next(c for c in gs.players["self"].hand if c.card_id == "102_grenadier")
        actions.deploy("self", unit, zone="support")
        self.assertEqual((unit.attack_delta, unit.defense_delta), (2, -1),
                         "德国单位部署 ⇒ +2-1")

    def test_daring_strike_aura_plus_effect(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["daring_strike"],
                                        "support": ["1st_grenadier_regiment"]},
                                "opp": {"cp": 10, "slots": 12, "support": ["102nd_rifles"]}})
        card = gs.players["self"].hand[0]
        self.assertEqual(auras.cost_delta(gs, card), -2, "每有 1 个友方流亡单位 ⇒ -2 花费")
        target = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", card, target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result.get("cost"), 2, "扣费已减 2")
        self.assertEqual(target.damage, 2, "对目标造成 2 点伤害")
        self.assertIsNotNone(oae.plan(self.facts.get("daring_strike")["effect"]))

    def test_unknown_text_not_planned(self):
        self.assertIsNone(oae.plan("抽 1 张牌。"))
        self.assertIsNone(tdr.plan("使所有友方单位获得 +1+1。"))

    def test_receipt_states(self):
        for card_id in ("provence_landing", "rush_production", "daring_strike"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
