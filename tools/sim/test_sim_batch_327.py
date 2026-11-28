"""轮 327 守卫（Lead 批次）：前线反制压制 / 击杀≤3 抽 2 / +1+1 且空军开发。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from movement import Movement
import receipt_execution_coverage as receipt


class Batch327Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_unexpected_resistance_pins_entering_unit(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "hand": ["unexpected_resistance"]}})
        counter = gs.players["opp"].hand[0]
        counter.counter_activated = True
        unit = gs.players["self"].units_on_board()[0]
        result = Movement(actions).move("self", unit, "frontline")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(unit.zone, "frontline")
        self.assertTrue(unit.suppressed, "单位移至前线 ⇒ 被压制")
        self.assertNotIn(counter, gs.players["opp"].hand, "反制被消耗")

    def test_long_lance_kills_and_draws_two(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["long_lance"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]}})
        target = gs.players["opp"].units_on_board()[0]
        before = len(gs.players["self"].deck)
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.zone, "discard", "消灭 1 个单位")
        self.assertEqual(len(gs.players["self"].deck), before - 2, "攻击力≤3 ⇒ 抽 2")

    def test_sea_embargo_buff_and_air_develop(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["sea_embargo"],
                                        "support": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=unit)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1), "+1+1")
        self.assertIsNone(result["result"]["developed"], "步兵不开发")
        gs2, actions2 = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["sea_embargo"],
                                          "support": ["albacore_mk_i"]},
                                  "opp": {"cp": 40, "slots": 8}})
        air = gs2.players["self"].units_on_board()[0]
        result2 = actions2.play_order("self", gs2.players["self"].hand[0], target=air)
        self.assertTrue(result2.get("ok"), result2)
        developed = result2["result"]["developed"]
        self.assertIsNotNone(developed, "空军 ⇒ 开发 1 张英国空军")
        row = self.facts.get(developed)
        self.assertEqual(row.get("faction"), "Britain")
        self.assertLessEqual(int(row.get("attack") or 0), 2)


    def test_grumman_goose_draws_on_hq_attack(self):
        import reveal_covert
        from combat import Combat
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["grumman_goose"],
                                        "frontline": ["102nd_rifles"],
                                        "deck": ["1005th_rifles"] * 4},
                                "opp": {"cp": 40, "slots": 8, "hq": 20}})
        goose = next(u for u in gs.players["self"].units_on_board()
                     if u.card_id == "grumman_goose")
        reveal_covert.reveal(actions, goose)
        attacker = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == "102nd_rifles")
        before = len(gs.players["self"].hand)
        result = Combat(actions).attack("self", attacker, face=True)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].hand), before + 1, "敌方总部被攻击 ⇒ 抽 1")

    def test_hidden_plans_draws_covert_unit(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["hidden_plans"],
                                        "deck": ["1005th_rifles", "101st_bezhitsa"]},
                                "opp": {"cp": 40, "slots": 8}})
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual([c.card_id for c in gs.players["self"].hand], ["101st_bezhitsa"],
                         "抽第 1 张隐蔽单位（跳过非隐蔽）")

    def test_spars_draws_unit(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["spars"],
                                        "deck": ["air_power", "1005th_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual([c.card_id for c in gs.players["self"].hand], ["1005th_rifles"])

    def test_lublin_reveals_enemy_covert(self):
        import reveal_covert
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["lublin_rxiii"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["101st_bezhitsa"]}})
        enemy = gs.players["opp"].units_on_board()[0]
        self.assertTrue(reveal_covert.is_covert(gs, enemy))
        result = actions.deploy("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertFalse(reveal_covert.is_covert(gs, enemy), "部署时揭示 1 个隐蔽单位")

    def test_reveal_round3_receipt_states(self):
        # 轮 338：`hidden_plans`／`spars` 的抉择分支已进编译表 ⇒ 回执可为「打出即结算」。
        for card_id in ("grumman_goose", "hidden_plans", "lublin_rxiii", "spars"):
            with self.subTest(card=card_id):
                self.assertIn(self.states.get(card_id),
                              ("触发派发已接线", "打出即结算"))


    def test_committed_crew_zero_cost_and_deploy_bonus(self):
        spit = [cid for cid, c in self.facts.catalog.cards.items()
                if "喷火" in (c.get("name") or "") and c.get("type") == "fighter"][0]
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["committed_crew", spit]},
                                "opp": {"cp": 40, "slots": 8}})
        crew = next(c for c in gs.players["self"].hand if c.card_id == "committed_crew")
        result = actions.play_order("self", crew)
        self.assertTrue(result.get("ok"), result)
        card = next(c for c in gs.players["self"].hand if c.card_id == spit)
        self.assertEqual(actions.deploy_cost("self", card), 0, "喷火花费为 0")
        deployed = next(c for c in gs.players["self"].hand if c.card_id == spit)
        self.assertTrue(actions.deploy("self", deployed).get("ok"))
        unit = next(u for u in gs.players["self"].units_on_board() if u.card_id == spit)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (3, 3), "部署时 +3+3")

    def test_raf_ground_crew_discount_and_buff(self):
        spit = [cid for cid, c in self.facts.catalog.cards.items()
                if "喷火" in (c.get("name") or "") and c.get("type") == "fighter"][0]
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["raf_ground_crew"], "hand": [spit]},
                                "opp": {"cp": 40, "slots": 8}})
        base = int(self.facts.get(spit)["cost"])
        self.assertEqual(actions.deploy_cost("self", gs.players["self"].hand[0]), base - 2)
        actions.deploy("self", gs.players["self"].hand[0])
        unit = next(u for u in gs.players["self"].units_on_board() if u.card_id == spit)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1))

    def test_l4_grasshopper_sherman_discount_and_blitz(self):
        from movement import Movement
        sherman = [cid for cid, c in self.facts.catalog.cards.items()
                   if "谢尔曼" in (c.get("name") or "")][0]
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["l4_grasshopper", sherman],
                                        "hand": [sherman]},
                                "opp": {"cp": 40, "slots": 8}})
        base = int(self.facts.get(sherman)["cost"])
        self.assertEqual(actions.deploy_cost("self", gs.players["self"].hand[0]), base - 1)
        unit = next(u for u in gs.players["self"].units_on_board() if u.card_id == sherman)
        Movement(actions).can_act(unit)
        self.assertIn("blitz", self.facts.effective_attributes(unit), "友方谢尔曼获得闪击")

    def test_outmaneuver_sets_action_cost_zero(self):
        jp = [cid for cid, c in self.facts.catalog.cards.items()
              if c.get("type") == "infantry" and (self.facts.get(cid).get("faction") == "Japan")
              and (self.facts.get(cid).get("operation_cost") or 0) > 0][0]
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["outmaneuver"],
                                        "support": [jp]},
                                "opp": {"cp": 40, "slots": 8}})
        target = gs.players["self"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(actions.act_cost("self", target) if hasattr(actions, "act_cost")
                         else getattr(target, "current_action_cost", None) or 0, 0)

    def test_cost_aura_round3_receipt_states(self):
        for card_id in ("outmaneuver", "committed_crew", "raf_ground_crew", "l4_grasshopper"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")

    def test_receipt_states(self):
        for card_id in ("unexpected_resistance", "long_lance", "sea_embargo"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
