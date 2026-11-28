"""轮 341 Lead：两张权限指令的真实执行测试 + 接线审计回归。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import action_permissions
import effects_restriction_conjunction as restrictions
import effect_lang
import immunity


class PermissionOrdersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_lightning_conquest_grants_immunity_and_move_attack(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                         "support": ["102nd_rifles", "101_infantry_regiment"],
                                         "hand": ["lightning_conquest"]},
                                "opp": {"cp": 40, "slots": 8}})
        plan = effect_lang.compile_effect(self.facts.get("lightning_conquest")["effect"], "order")
        out = plan["run"](actions, "self")
        self.assertIsNone(out.get("not_wired"), "该指令必须真实执行（不得只登记）")
        infantry = [u for u in gs.players["self"].units_on_board()
                    if self.facts.get(u.card_id)["type"] == "infantry"]
        self.assertTrue(infantry)
        for unit in infantry:
            self.assertTrue(immunity.unit_immune(gs, unit), "本回合所有友方步兵免疫")
            self.assertTrue(action_permissions.can(gs, unit, "move_and_attack"),
                            "本回合步兵可移动并攻击")

    def test_on_the_horizon_blocks_hq_attack(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["102nd_rifles"],
                                         "hand": ["on_the_horizon"]},
                                "opp": {"cp": 40, "slots": 8}})
        plan = effect_lang.compile_effect(self.facts.get("on_the_horizon")["effect"], "order")
        out = plan["run"](actions, "self")
        self.assertIsNone(out.get("not_wired"))
        unit = gs.players["self"].units_on_board()[0]
        self.assertTrue(immunity.unit_immune(gs, unit), "本回合所有友方单位免疫")
        self.assertTrue(restrictions.has_restriction(gs, unit, "无法攻击敌方总部"))
        from combat import Combat
        unit.deployed_turn = gs.turn - 2
        result = Combat(actions).attack("self", unit, target=None, face=True)
        self.assertFalse(result.get("ok"), result)

    def test_permissions_expire_with_turn(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                         "support": ["102nd_rifles"],
                                         "hand": ["lightning_conquest"]},
                                "opp": {"cp": 40, "slots": 8}})
        plan = effect_lang.compile_effect(self.facts.get("lightning_conquest")["effect"], "order")
        plan["run"](actions, "self")
        unit = gs.players["self"].units_on_board()[0]
        self.assertTrue(action_permissions.can(gs, unit, "move_and_attack"))
        gs.turn += 1
        self.assertFalse(action_permissions.can(gs, unit, "move_and_attack"), "下回合失效")
        self.assertFalse(immunity.unit_immune(gs, unit), "免疫只在本回合")

    def test_wiring_audit_has_no_real_gap(self):
        import audit_wiring_not_wired as audit
        rows = audit.audit()
        self.assertEqual(rows["REAL_GAP"], [], "不得存在「有编译计划但执行无人承担」的卡")
        self.assertGreaterEqual(len(rows["compile_bridge"]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
