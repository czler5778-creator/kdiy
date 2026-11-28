"""轮 272 守卫：静态批2 能力（计数光环已接 auras）＋ 部署组合模块级验证（引擎接线待下轮）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions, Event
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import effects_static_batch2 as sb2
import receipt_execution_coverage as receipt


class Batch272Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_count_aura(self):
        gs, _a = self._mk({"self": {"cp": 20, "slots": 12, "support": ["sdf", "101st_bezhitsa"],
                                    "frontline": ["102nd_rifles"]},
                           "opp": {"cp": 20, "slots": 12}})
        target = next(u for u in gs.players["self"].units_on_board() if u.card_id == "102nd_rifles")
        self.assertEqual(auras.attack_delta(gs, target), 1, "每有 1 个友方守护单位 ⇒ 其他友方 +1 攻")

    def test_deploy_combo_module_332nd(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["332nd_engineer_regiment"]},
                                "opp": {"cp": 20, "slots": 12}})
        inst = gs.players["self"].hand[0]
        actions.deploy("self", inst)
        slots, hq = gs.players["self"].slots, gs.players["self"].hq
        out = sb2.apply_deploy(actions, "self", inst)
        self.assertTrue(out.get("ok"), out)
        self.assertEqual(gs.players["self"].slots, slots + 1, "部署：额外获得 1 个指挥点槽")
        self.assertEqual(gs.players["self"].hq, hq + 2, "部署：使友方总部获得 +2 防御力")

    def test_deploy_combo_module_40_pz(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                         "hand": ["40_panzergrenadier"],
                                         "support": ["102nd_rifles"],
                                         "deck": ["102nd_rifles"] * 6},
                                "opp": {"cp": 20, "slots": 12}})
        inst = gs.players["self"].hand[0]
        actions.deploy("self", inst)
        friendly = next(u for u in gs.players["self"].units_on_board() if u is not inst)
        hand_before = len(gs.players["self"].hand)
        out = sb2.apply_deploy(actions, "self", inst, target=friendly)
        self.assertTrue(out.get("ok"), out)
        self.assertEqual(friendly.zone, "hand", "将 1 个单位返回手牌")
        self.assertEqual(len(gs.players["self"].hand), hand_before + 2,
                         "返回手牌 +1，再抽 1 张")

    def test_receipt_state(self):
        self.assertEqual(self.states.get("sdf"), "光环已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
