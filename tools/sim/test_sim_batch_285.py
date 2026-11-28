"""轮 285 守卫：事件型晋升（天气/部署/击杀/行动/在场回合）真实流程。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow
from movement import Movement
import damage
import promotion_producers as pp
import receipt_execution_coverage as receipt


class Batch285Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_weather_played_promotes(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "support": ["16th_infantry_brigade"],
                                        "hand": ["mist"]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        actions.play_order("self", gs.players["self"].hand[0])
        self.assertEqual(unit.card_id, "16th_infantry_brigade_vet",
                         "使用降雨牌后 ⇒ 升为老兵")

    def test_friendly_deploy_promotes_deployed(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12,
                                         "support": ["266th_guard_rifles_vet"],
                                         "hand": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12}})
        deployed = gs.players["self"].hand[0]
        actions.deploy("self", deployed)
        self.assertEqual(deployed.card_id, "102nd_rifles_vet",
                         "友方部署单位时 ⇒ 该单位升为老兵（若可能）")

    def test_enemy_kills_promote(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "support": ["190th_guard_rifles"]},
                                "opp": {"cp": 10, "slots": 12,
                                        "support": ["102nd_rifles"] * 4}})
        watcher = gs.players["self"].units_on_board()[0]
        killer = gs.new_instance("102nd_rifles", "self", "support")
        gs.players["self"].place(killer, "support", 1)
        for _ in range(3):
            damage.destroy_unit(actions, gs.players["opp"].units_on_board()[0], killer=killer)
        self.assertEqual(watcher.card_id, "190th_guard_rifles", "3 杀 < 4 ⇒ 不晋升")
        damage.destroy_unit(actions, gs.players["opp"].units_on_board()[0], killer=killer)
        self.assertEqual(watcher.card_id, "190th_guard_rifles_vet", "第 4 杀 ⇒ 升为老兵")

    def test_three_team_actions_promote(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "support": ["182_landwehr"],
                                         "frontline": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12}})
        watcher = next(u for u in gs.players["self"].units_on_board()
                       if u.card_id == "182_landwehr")
        mover = next(u for u in gs.players["self"].units_on_board()
                     if u.card_id == "102nd_rifles")
        movement = Movement(actions)
        for _ in range(2):
            gs.turn += 2
            for unit in gs.players["self"].units_on_board():
                unit.move_used = unit.attack_used = unit.action_used = 0
            movement.move("self", mover, "support" if mover.zone == "frontline" else "frontline")
        self.assertEqual(watcher.card_id, "182_landwehr", "2 次行动 < 3 ⇒ 不晋升")
        gs.turn += 2
        for unit in gs.players["self"].units_on_board():
            unit.move_used = unit.attack_used = unit.action_used = 0
        movement.move("self", mover, "support" if mover.zone == "frontline" else "frontline")
        self.assertEqual(watcher.card_id, "182_landwehr_vet", "累计第 3 次行动 ⇒ 升为老兵")

    def test_turns_on_board_promotion(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "support": ["bt7_1937"]},
                                "opp": {"cp": 10, "slots": 12}})
        unit = gs.players["self"].units_on_board()[0]
        unit.deployed_turn = 2
        gs.turn = 4                      # (4-2)//2+1 = 2 回合
        TurnFlow(gs, actions).begin("self")
        self.assertEqual(unit.card_id, "bt7_1937", "第 2 回合 ⇒ 不晋升")
        unit.deployed_turn = 0
        gs.turn = 6                      # (6-0)//2+1 = 4 回合
        TurnFlow(gs, actions).begin("self")
        self.assertEqual(unit.card_id, "bt7_1937_vet", "在场第 4 回合开始 ⇒ 升为老兵")

    def test_receipt_states(self):
        for card_id in ("16th_infantry_brigade", "266th_guard_rifles_vet",
                        "190th_guard_rifles", "182_landwehr", "bt7_1937"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
