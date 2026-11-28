"""轮 328 Lead 批次测试：wave / shirakumo / t70_b。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import turn_flow
import receipt_execution_coverage as receipt


class Batch328Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_wave_scales_on_second_order(self):
        for first_order, want in ((False, 2), (True, 4)):
            spec = {"self": {"cp": 40, "slots": 8,
                             "hand": ["wave_after_wave"] + (["precision_bombing"] if first_order else [])},
                    "opp": {"cp": 40, "slots": 8, "support": ["1005th_rifles"]}}
            gs, actions = self._mk(spec)
            target = gs.players["opp"].units_on_board()[0]
            if first_order:
                first = next(c for c in gs.players["self"].hand
                             if c.card_id == "precision_bombing")
                actions.play_order("self", first, target=target)
            wave = next(c for c in gs.players["self"].hand if c.card_id == "wave_after_wave")
            result = actions.play_order("self", wave)
            self.assertTrue(result.get("ok"), result)
            self.assertEqual(result["result"]["amount"], want,
                             "第二张指令 ⇒ 4 伤，否则 2 伤")
            self.assertEqual(result["result"]["second_order"], first_order)

    def test_shirakumo_pins_then_removes(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["ijn_shirakumo"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["1005th_rifles"]}})
        target = gs.players["opp"].units_on_board()[0]
        hq_before = gs.players["self"].hq
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(target.suppressed, "压制 1 个单位")
        self.assertEqual(gs.players["self"].hq, hq_before + 2, "友方总部 +2 防御")

    def test_t70b_dies_at_next_friendly_turn_end(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["t70_b"]},
                                "opp": {"cp": 40, "slots": 8}})
        gs.turn = 2
        self.assertTrue(actions.deploy("self", gs.players["self"].hand[0]).get("ok"))
        unit = gs.players["self"].units_on_board()[0]
        flow = turn_flow.TurnFlow(gs, actions)
        flow.end("self")
        self.assertEqual(unit.zone, "support", "部署当回合结束不结算")
        gs.turn = 3
        flow.end("self")
        self.assertEqual(unit.zone, "discard", "下个友方回合结束 ⇒ 消灭本单位")


    def test_choice_round3_branches(self):
        cases = (("planned_attack", (0, 1)), ("rationing", (0, 1)), ("red_dawn", (0, 1)))
        for card_id, choices in cases:
            for choice in choices:
                gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": [card_id]},
                                        "opp": {"cp": 40, "slots": 8,
                                                "support": ["1005th_rifles"], "hq": 20}})
                target = gs.players["opp"].units_on_board()[0]
                result = actions.play_order("self", gs.players["self"].hand[0],
                                            target=target, choice=choice)
                self.assertTrue(result.get("ok"), (card_id, choice, result))

    def test_refit_branches(self):
        spit = "spitfire_mk_ia"
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["refit"],
                                        "deck": ["1005th_rifles", spit]},
                                "opp": {"cp": 40, "slots": 8}})
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual([c.card_id for c in gs.players["self"].hand], [spit])
        gs2, actions2 = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["refit"],
                                          "support": [spit]},
                                  "opp": {"cp": 40, "slots": 8}})
        unit = gs2.players["self"].units_on_board()[0]
        result2 = actions2.play_order("self", gs2.players["self"].hand[0], choice=1, target=unit)
        self.assertTrue(result2.get("ok"), result2)
        self.assertIn("blitz", self.facts.effective_attributes(unit))

    def test_naval_battle_odd_even(self):
        odd = next(cid for cid, c in self.facts.catalog.cards.items()
                   if int(c.get("cost") or 0) % 2 == 1
                   and c.get("type") in ("infantry", "tank", "artillery"))
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["naval_battle"],
                                        "support": [odd]},
                                "opp": {"cp": 40, "slots": 8, "support": ["1005th_rifles"]}})
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual([u.card_id for u in gs.players["self"].units_on_board()], [],
                         "奇数花费单位被消灭")
        self.assertEqual([u.card_id for u in gs.players["opp"].units_on_board()], ["1005th_rifles"])

    def test_choice_round3_receipt_states(self):
        # 轮 338：这五张的抉择分支已进编译表 ⇒ 回执可为「打出即结算」（同一实现层）。
        for card_id in ("planned_attack", "rationing", "red_dawn", "refit", "naval_battle"):
            with self.subTest(card=card_id):
                self.assertIn(self.states.get(card_id),
                              ("触发派发已接线", "打出即结算"))


    def test_m2a4_blitz_when_attack_three(self):
        from movement import Movement
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["m2a4"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        self.assertNotIn("blitz", self.facts.effective_attributes(unit))
        unit.attack_delta += 1
        Movement(actions).can_act(unit)
        self.assertIn("blitz", self.facts.effective_attributes(unit), "攻击力≥3 ⇒ 闪击")

    def test_sd_kfz_2509_bonus_on_draw(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["sd_kfz_2509"],
                                        "deck": ["102nd_rifles"] * 4},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        before = unit.current_stats(self.facts, gs)["attack"]
        actions.deck.draw("self", 1, actions)
        self.assertEqual(unit.current_stats(self.facts, gs)["attack"], before + 2,
                         "抽 1 张牌时 +2 攻击力")

    def test_panzer_iiil_counts_non_tank_types(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["panzer_iiil", "102nd_rifles", "10_5_cm_lefh"]},
                                "opp": {"cp": 40, "slots": 8}})
        panzer = next(u for u in gs.players["self"].units_on_board()
                      if u.card_id == "panzer_iiil")
        base = int(self.facts.get("panzer_iiil")["attack"])
        self.assertGreaterEqual(panzer.current_stats(self.facts, gs)["attack"], base + 2,
                                "每种非坦克兵种 +1（至少步兵+炮兵 2 种）")

    def test_static_aura_round3_receipt_states(self):
        for card_id in ("m2a4", "sd_kfz_2509", "type_98_keni", "panzer_iiil"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")

    def test_receipt_states(self):
        for card_id in ("wave_after_wave", "ijn_shirakumo", "t70_b"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
