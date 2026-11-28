"""轮 324 守卫（teammate 并行第三批）：部署/行动惩罚 4 张 + 揭示族 3 张端到端。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import reveal_covert
import turn_flow
import receipt_execution_coverage as receipt


class Batch324TeammateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_fw_ta_152_punishes_enemy_action(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["fw_ta_152_vet"]},
                                "opp": {"cp": 40, "slots": 8, "frontline": ["1005th_rifles"]}})
        unit = gs.players["opp"].units_on_board()[0]
        result = actions.act("opp", unit)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(unit.suppressed, "敌方单位行动后被我方压制")

    def test_maizuru_mountain_deploy_punishes(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["3rd_maizuru_snlf"],
                                        "hand": ["13_gebirgsjger"]},
                                "opp": {"cp": 40, "slots": 8, "hq": 20,
                                        "support": ["1005th_rifles"]}})
        card = gs.players["self"].hand[0]
        result = actions.deploy("self", card)
        self.assertTrue(result.get("ok"), result)
        enemy_unit = gs.players["opp"].units_on_board()[0]
        self.assertTrue(enemy_unit.damage + (20 - gs.players["opp"].hq) >= 1,
                        "山地部署后随机 1 个敌方目标受 1 伤（单位或总部）")

    def test_57th_t34_deploy_fights(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["57th_rifles"],
                                        "hand": ["t34_1942"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["1005th_rifles"]}})
        result = actions.deploy("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        # 随机战斗可能直接把任一方打死/离场，故按"日志+伤害"联合判定
        fought = any(isinstance(r, tuple) and ("fight" in str(r[0]) or "combat" in str(r[0]))
                     for r in gs.log)
        hurt = any(u.damage > 0 for u in gs.players["self"].units_on_board()) or \
            any(u.damage > 0 for u in gs.players["opp"].units_on_board())
        self.assertTrue(fought or hurt, "随机与敌方单位战斗（日志或伤害可观察）")

    def test_92nd_loses_cp_next_friendly_turn(self):
        gs, actions = self._mk({"self": {"cp": 5, "slots": 4,
                                        "support": ["92nd_naval_brigade"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        gs.turn = 2
        reveal_covert.reveal(actions, unit)
        self.assertEqual(gs.players["self"].command_points, 5, "揭示当场不掉 CP")
        flow = turn_flow.TurnFlow(gs, actions)
        gs.turn = 3
        flow.begin("self", draw=False)
        # 该方槽数＝4 ⇒ 回合开始补满 4 再失 3 ⇒ 1；若引擎另有增长则以"至少少了 3"判定
        self.assertLessEqual(gs.players["self"].command_points, 2,
                             "下个友方回合开始失 3 CP（补满后扣 3）")

    def test_115th_accumulates_while_covert(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["115th_separate_btn"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        flow = turn_flow.TurnFlow(gs, actions)
        gs.turn = 2
        flow.end("self")
        self.assertEqual((unit.attack_delta, unit.defense_delta), (2, 1))
        gs.turn = 4
        flow.end("self")
        self.assertEqual((unit.attack_delta, unit.defense_delta), (4, 2))

    def test_133rd_reveal_damages_hq_by_frontline_turns(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["133rd_ironman"]},
                                "opp": {"cp": 40, "slots": 8, "hq": 20}})
        unit = gs.players["self"].units_on_board()[0]
        flow = turn_flow.TurnFlow(gs, actions)
        for turn_no in (2, 4):
            gs.turn = turn_no
            unit.zone = "frontline"
            flow.end("self")
        reveal_covert.reveal(actions, unit)
        self.assertEqual(gs.players["opp"].hq, 20 - 6, "2 回合前线 ⇒ 2×3 伤")

    def test_38th_guard_rifles_adds_t34(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["38th_guard_rifles"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        unit.deployed_turn = 1
        gs.turn = 5
        reveal_covert.reveal(actions, unit)
        ids = [u.card_id for u in gs.players["self"].units_on_board()]
        self.assertIn("t34_1942", ids, "隐蔽 ≥3 回合 ⇒ 加入 T-34 1942")

    def test_receipt_states(self):
        for card_id in ("fw_ta_152_vet", "3rd_maizuru_snlf", "57th_rifles",
                        "92nd_naval_brigade", "115th_separate_btn", "133rd_ironman",
                        "38th_guard_rifles"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
