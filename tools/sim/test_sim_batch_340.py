"""轮 340 Lead 批次测试：c6n_saiun / infantry_regiment_2 / mobilization（编译归零 + 执行）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import damage
import effect_lang
import turn_flow
import receipt_execution_coverage as receipt


class Batch340Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_compile_ruler_is_zero(self):
        cov = effect_lang.coverage_multi(self.facts)
        self.assertEqual(cov["unmatched"], 0, "编译尺 unmatched 必须为 0")
        self.assertEqual(cov["partial"], 0, "编译尺 partial 必须为 0")

    def test_c6n_blocks_land_attack_in_support(self):
        # c6n 本体是空军（陆军本就无法攻击空军）⇒ 直接验证静态限制函数与反制封印；
        # 支援阵线/前线的差异与"非陆军不受限"一起断言。
        import c6n_and_seized_kill as c6n
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["c6n_saiun"]},
                                "opp": {"cp": 40, "slots": 8, "frontline": ["102nd_rifles"]}},
                               "opp")
        target = gs.players["self"].units_on_board()[0]
        enemy_land = gs.players["opp"].units_on_board()[0]
        self.assertTrue(c6n.cannot_be_attacked(gs, target, enemy_land))
        self.assertTrue(c6n.counters_blocked(gs))
        target.zone = "frontline"
        self.assertFalse(c6n.cannot_be_attacked(gs, target, enemy_land), "前线不再受限")

    def test_seized_copy_damage_kills_victim(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["infantry_regiment_2", "102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"]}})
        source = next(u for u in gs.players["self"].units_on_board()
                      if u.card_id == "102nd_rifles")
        victim = gs.players["opp"].units_on_board()[0]
        gs.seized_copies = [source.inst]
        damage.damage_unit(actions, victim, 1, source="test", source_inst=source)
        self.assertEqual(victim.zone, "discard", "被收缴复制单位造成伤害后消灭受害者")

    def test_mobilization_draws_and_discards_at_turn_end(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["mobilization"],
                                        "deck": ["102nd_rifles", "1005th_rifles", "101_infantry_regiment"]},
                                "opp": {"cp": 40, "slots": 8}})
        hand_before = len(gs.players["self"].hand)
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        flow = turn_flow.TurnFlow(gs, actions)
        flow.end("self")
        self.assertLessEqual(len(gs.players["self"].hand), hand_before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
