"""轮 342（T01/W-04）：`lovat_scouts`「友方卡组顶的牌算作是海军。」的接线回归。

- 执行尺：该卡从「触发未知」转「静态规则已接线」（通道 deck_top_naval_grant）；
- 行为：本体在场时，本方卡组顶的牌被算作海军（`naval_rules.deck_top_is_naval`）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
from scenario import build_state
import naval_rules
import receipt_execution_coverage as receipt


class LovatScoutsWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def test_receipt_no_longer_unknown(self):
        self.assertEqual(self.states.get("lovat_scouts"), "静态规则已接线")

    def test_unknown_bucket_is_empty(self):
        unknown = [cid for cid, state in self.states.items() if state == "触发未知"]
        self.assertEqual(unknown, [], "触发未知桶必须为空")

    def test_deck_top_counts_as_naval_while_lovat_on_board(self):
        gs = build_state(self.facts, {
            "self": {"cp": 40, "slots": 8, "support": ["lovat_scouts"],
                     "deck": ["102nd_rifles"]},
            "opp": {"cp": 40, "slots": 8}})
        allowed, why = naval_rules.deck_top_is_naval(gs, "self")
        self.assertTrue(allowed, "本体在场时，卡组顶的牌应算作海军（%r）" % (why,))
        # 负例：本体不在场时不授予
        gs2 = build_state(self.facts, {
            "self": {"cp": 40, "slots": 8, "support": [],
                     "deck": ["102nd_rifles"]},
            "opp": {"cp": 40, "slots": 8}})
        allowed2, why2 = naval_rules.deck_top_is_naval(gs2, "self")
        self.assertFalse(allowed2, "本体不在场时不授予（%r）" % (why2,))


class SecondSegmentWiringTests(unittest.TestCase):
    """T02/W-03：三张静态伤害修正 + 两张触发型第二段的接线回归。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        from actions import Actions
        from triggers import RuleRegistry
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_receipt_states_of_second_segments(self):
        for cid, expected in (("kv2", "静态规则已接线"), ("the_rangers", "静态规则已接线"),
                              ("national_fire_service", "静态规则已接线"),
                              ("t19_howitzer", "攻击后已接线"),
                              ("infantry_regiment_2", "伤害事件已接线")):
            with self.subTest(card=cid):
                self.assertEqual(self.states.get(cid), expected)
        self.assertEqual([c for c, s in self.states.items() if s == "触发未知"], [])

    def test_kv2_heavy_armor_reduces_order_damage(self):
        import damage
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["kv2", "maus"]},
                                "opp": {"cp": 40, "slots": 8}})
        victim = next(u for u in gs.players["self"].units_on_board() if u.card_id == "maus")
        from combat import Combat
        armor = Combat(actions).heavy_armor(victim)
        self.assertGreaterEqual(armor, 1)
        gs.resolving_order_side = "self"
        try:
            damage.damage_unit(actions, victim, 5, source="效果")
        finally:
            gs.resolving_order_side = None
        self.assertEqual(victim.damage, max(0, 5 - armor), "指令伤害按重甲扣减")

    def test_rangers_bonus_on_non_combat_damage(self):
        import damage
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["the_rangers", "102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"]}})
        source = next(u for u in gs.players["self"].units_on_board() if u.card_id == "102nd_rifles")
        target = gs.players["opp"].units_on_board()[0]
        damage.damage_unit(actions, target, 2, source="效果", source_inst=source)
        self.assertEqual(target.damage, 3, "友方单位造成的非对战/非攻击伤害 +1")

    def test_national_fire_service_caps_hq_damage(self):
        import damage
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8}, "opp": {"cp": 40, "slots": 8}})
        gs.national_fire_service_active = {"self"}
        before = gs.players["self"].hq
        damage.damage_hq(actions, "self", 3)
        self.assertEqual(before - gs.players["self"].hq, 1, "单次总部伤害至多为 1")

    def test_c6n_remains_the_only_multi_trigger_gap(self):
        multi = [c for c, s in self.states.items()
                 if s == receipt.MULTI_TRIGGER_UNWIRED_STATE]
        self.assertEqual(multi, [], "R67 后 c6n 反制封印已接消费者 ⇒ 多触发缺口清空")

if __name__ == "__main__":
    unittest.main(verbosity=2)
