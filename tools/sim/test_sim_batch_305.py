"""轮 305 守卫：对战减伤（252nd）、唯一部署行动费 0（18e）、攻击总部抽敌方牌并延迟弃（me_bf_109）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import turn_flow
import receipt_execution_coverage as receipt


class Batch305Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_252_reduces_ground_combat_damage_only(self):
        # 陆军攻击 1 伤 ⇒ 减为 0
        gs, actions = self._mk({"self": {"slots": 8, "frontline": ["252nd_rifles_vet"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]}},
                               active="opp")
        attacker = gs.players["opp"].units_on_board()[0]
        defender = gs.players["self"].units_on_board()[0]
        self.assertTrue(Combat(actions).attack("opp", attacker, target=defender).get("ok"))
        self.assertEqual(defender.damage, 0, "对陆军受到的对战伤害 -1（1→0）")
        # 空军攻击 2 伤 ⇒ 不减
        gs, actions = self._mk({"self": {"slots": 8, "frontline": ["252nd_rifles_vet"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["a20_havoc"]}},
                               active="opp")
        attacker = gs.players["opp"].units_on_board()[0]
        defender = gs.players["self"].units_on_board()[0]
        self.assertTrue(Combat(actions).attack("opp", attacker, target=defender).get("ok"))
        self.assertEqual(defender.damage, 2, "空军攻击不减伤")

    def test_18e_unique_deploy_zero_op_cost(self):
        for extra, expected in ((False, -3), (True, 0)):
            gs, actions = self._mk({"self": {"cp": 30, "slots": 8,
                                            "hand": ["18e_rgiment"] if not extra
                                            else ["18e_rgiment", "102nd_rifles"]},
                                    "opp": {"cp": 30, "slots": 8}})
            card = gs.players["self"].hand[0]
            self.assertTrue(actions.deploy("self", card).get("ok"))
            if extra:
                actions.deploy("self", gs.players["self"].hand[0])
            turn_flow.TurnFlow(gs, actions).end("self")
            self.assertEqual(card.action_cost_delta, expected,
                             "唯一部署才把行动花费设为 0")

    def test_me_bf_109_draws_from_enemy_deck_then_discards(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8,
                                        "frontline": ["me_bf_109_g_fi"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 30, "slots": 8, "hq": 30,
                                        "deck": ["101_infantry_regiment"] * 6}})
        unit = gs.players["self"].units_on_board()[0]
        enemy_deck_before = len(gs.players["opp"].deck)
        self.assertTrue(Combat(actions).attack("self", unit, face=True).get("ok"))
        self.assertEqual(len(gs.players["self"].hand), 1, "从敌方卡组抽 1 张")
        self.assertEqual(len(gs.players["opp"].deck), enemy_deck_before - 1)
        self.assertEqual(gs.players["self"].hand[0].card_id, "101_infantry_regiment")
        turn_flow.TurnFlow(gs, actions).end("self")
        self.assertEqual(len(gs.players["self"].hand), 0)
        self.assertEqual([c.card_id for c in gs.players["self"].discard],
                         ["101_infantry_regiment"], "回合结束时弃掉")

    def test_receipt_states(self):
        for card_id in ("252nd_rifles_vet", "18e_rgiment", "me_bf_109_g_fi"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
