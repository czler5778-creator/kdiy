"""轮 343（W-02／R65）：随机分配伤害——逐点独立随机、目标＝单位＋总部。

覆盖 6 张真实卡：
  · `stalins_organ`／`thunderstorm`（指令打出即结算）
  · `b29_superfortress`／`m8_howitzer`（部署：部署事件排空后执行）
  · `long_tom`（本单位攻击时）
  · `1081st_smolensk`（友方使用“爆破”时，具名观察者）
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import event_hooks
import random_ops
import receipt_execution_coverage as receipt


class RandomSplitR65Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_primitive_includes_hq_and_is_per_point(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8},
                                "opp": {"cp": 40, "slots": 8}})
        before = gs.players["opp"].hq
        out = random_ops.split_damage_random(actions, "self", 6)
        self.assertEqual(out["assigned"], 6)
        self.assertEqual(gs.players["opp"].hq, before - 6, "无单位时每点都应落到总部")
        self.assertEqual(out["landed"].get("hq"), 6)

    def test_orders_distribute_total_points(self):
        for card_id, damage in (("stalins_organ", 8), ("thunderstorm", 3)):
            with self.subTest(card=card_id):
                gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": [card_id]},
                                        "opp": {"cp": 40, "slots": 8,
                                                "support": ["101_infantry_regiment"]}})
                hq_before = gs.players["opp"].hq
                result = actions.play_order("self", gs.players["self"].hand[0])
                self.assertTrue(result.get("ok"), result)
                unit = gs.players["opp"].units_on_board()
                unit_damage = sum(u.damage for u in unit) + (0 if unit else 0)
                total = (hq_before - gs.players["opp"].hq) + unit_damage
                self.assertEqual(total, damage, "总伤害应等于牌面点数（总部+单位）")

    def test_deploy_cards_apply_on_deploy_event(self):
        for card_id, damage in (("b29_superfortress", 6), ("m8_howitzer", 3)):
            with self.subTest(card=card_id):
                gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": [card_id]},
                                        "opp": {"cp": 40, "slots": 8,
                                                "support": ["101_infantry_regiment"]}})
                hq_before = gs.players["opp"].hq
                result = actions.deploy("self", gs.players["self"].hand[0])
                actions.drain_events(result.get("event"))
                self.assertTrue(result.get("ok"), result)
                unit = gs.players["opp"].units_on_board()
                unit_damage = sum(u.damage for u in unit)
                total = (hq_before - gs.players["opp"].hq) + unit_damage
                self.assertEqual(total, damage, "部署随机分配总伤害应等于牌面点数")
                self.assertTrue(getattr(gs, "deploy_triggers", None), "部署效果应有派发记录")

    def test_attack_trigger_runs_split(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "frontline": ["long_tom"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"]}})
        attacker = gs.players["self"].units_on_board()[0]
        attacker.deployed_turn = gs.turn - 2
        hq_before = gs.players["opp"].hq
        rows = event_hooks.on_unit_attacks(actions, attacker)
        self.assertTrue(rows, "本单位攻击时应触发随机分配")
        landed = rows[0].get("result", {}).get("landed") or {}
        self.assertEqual(sum(landed.values()), 3, "3 点逐点分配")

    def test_1081st_named_use_observer(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["1081st_smolensk"], "hand": ["blast"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"]}})
        target = gs.players["opp"].units_on_board()[0]
        hq_before = gs.players["opp"].hq
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        actions.drain_events()
        self.assertTrue(result.get("ok"), result)
        logs = [row for row in gs.log if row[0] == "named_order_use"]
        self.assertTrue(logs, "1081st 应在打出“爆破”后触发")
        self.assertEqual(logs[0][4], "random_damage_split")
        unit = gs.players["opp"].units_on_board()
        unit_damage = sum(u.damage for u in unit)
        self.assertEqual((hq_before - gs.players["opp"].hq) + unit_damage, 2 + 1,
                         "爆破自身 1 伤 + 1081st 的 2 点随机分配")

    def test_no_random_split_refusals_left(self):
        refused = [cid for cid, state in self.states.items()
                   if state == "有意拒绝（随机分配细则未核实）"]
        self.assertEqual(refused, [], "R65 已裁定 ⇒ 不应再有随机分配拒绝卡")
        for card_id in ("1081st_smolensk", "b29_superfortress", "long_tom",
                        "m8_howitzer", "stalins_organ", "thunderstorm"):
            with self.subTest(card=card_id):
                self.assertIn(self.states.get(card_id),
                              ("使用牌触发已接线", "部署已接线", "攻击时已接线", "打出即结算"),
                              "6 张卡都应有真实执行状态")

class R66R67RulingTests(unittest.TestCase):
    """R66 动员 + R67 空地基线／c6n 反制封印的行为回归。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_mobilize_gains_plus_one_each_turn_start(self):
        import turn_flow
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["1st_airborne"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = next(u for u in gs.players["self"].units_on_board() if u.card_id == "1st_airborne")
        before = unit.current_stats(self.facts, gs)
        flow = turn_flow.TurnFlow(gs, actions)
        flow.begin("self", draw=False)
        after = unit.current_stats(self.facts, gs)
        self.assertEqual(after["attack"], before["attack"] + 1, "R66：回合开始 +1 攻击")
        self.assertEqual(after["defense"], before["defense"] + 1, "R66：回合开始 +1 防御")
        # 受伤后失去动员（轮 337 已实现）
        import damage
        damage.damage_unit(actions, unit, 1, source="test")
        self.assertNotIn("mobilize", self.facts.effective_attributes(unit))
        flow.begin("self", draw=False)
        self.assertEqual(unit.current_stats(self.facts, gs)["attack"], after["attack"],
                         "失去动员后不再获得 +1+1")

    def test_mobilize_units_are_turn_supported(self):
        import test_sim_machine_turn_derivation as turnmod
        report = {row["card_id"]: row for row in turnmod.turn_support_report(self.facts)}
        for card_id in ("1st_airborne", "2e_brigade", "2nd_parachute", "43e_rgiment_motoris",
                        "48e_rgiment_dinfanterie", "5th_parachute_brigade"):
            with self.subTest(card=card_id):
                self.assertTrue(report[card_id]["supported"],
                                "R66 后动员词条已解决：%s (%s)" % (card_id, report[card_id]["reason"]))

    def test_c6n_blocks_counter_triggering(self):
        import c6n_and_seized_kill as c6n
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["c6n_saiun"]},
                                "opp": {"cp": 40, "slots": 8}})
        self.assertTrue(c6n.counters_blocked(gs))
        # 已激活的反制在 c6n 在场时不应触发（用总部伤害反制的触发点验证）
        import damage
        player = gs.players["self"]
        player.hq = 20
        from facts import CardFacts as _CF
        inst = gs.new_instance("sisu", "self", "hand")
        inst.counter_activated = True
        player.hand.append(inst)
        damage.damage_hq(actions, "self", 5)
        logs = [row for row in gs.log if row[0] == "counter_triggered"]
        blocked = [row for row in gs.log if row[0] == "counters_blocked_by_c6n"]
        self.assertTrue(blocked, "c6n 在场时应记录反制封印")
        self.assertEqual(logs, [], "反制不应触发")

    def test_ground_attacks_air_in_combat(self):
        # 目标用**普通空军**（f1m2_pete／c6n_saiun 自带"支援阵线不可被陆军攻击"特效，不适用本用例）
        from combat import Combat
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "frontline": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["meteor"]}})
        attacker = gs.players["self"].units_on_board()[0]
        attacker.deployed_turn = gs.turn - 2
        target = gs.players["opp"].units_on_board()[0]
        result = Combat(actions).attack("self", attacker, target=target)
        self.assertTrue(result.get("ok"), "R67：陆军可以攻击空军（%s）" % (result,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
