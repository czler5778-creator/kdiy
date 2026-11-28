"""轮 299 守卫：110e 洗切群体增益 / m4a1 因敌方弃牌抽自身 / g4m1 被弃改为加入支援阵线+部署随机弃牌。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions, Event
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effects_trigger_dispatch as td
import group_buff_and_discard_draw as gbd
import receipt_execution_coverage as receipt


class Batch299Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_110e_group_buff_excludes_self(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "support": ["110e_rgiment_motoris",
                                                    "102nd_rifles", "102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12}})
        units = gs.players["self"].units_on_board()
        observer, other1, other2 = units[0], units[1], units[2]
        receipts = td.fire_trigger(actions, "self",
                                   Event("deck_shuffled", side="self", ordinal=1))
        self.assertTrue(any(r.get("fired") for r in receipts), receipts)
        self.assertEqual(observer.attack_delta, 0, "「其他」排除观察者自身")
        self.assertEqual((other1.attack_delta, other1.defense_delta), (1, 1))
        self.assertEqual((other2.attack_delta, other2.defense_delta), (1, 1))
        # 第二次洗切不再触发（首次限定）
        receipts2 = td.fire_trigger(actions, "self",
                                    Event("deck_shuffled", side="self", ordinal=2))
        self.assertFalse(any(r.get("fired") for r in receipts2), receipts2)
        self.assertEqual(other1.attack_delta, 1)

    def test_m4a1_draws_self_on_enemy_discard(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "hand": ["102nd_rifles"],
                                        "deck": ["m4a1"]},
                                "opp": {"cp": 30, "slots": 12, "hand": ["punish"]}},
                               active="opp")
        result = actions.play_order("opp", gs.players["opp"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertIn("m4a1", [c.card_id for c in gs.players["self"].hand],
                      "因敌方弃牌 ⇒ 此牌从卡组进手")

    def test_g4m1_lands_in_support_on_discard(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "hand": ["g4m1_betty"]},
                                "opp": {"cp": 30, "slots": 12, "hand": ["punish"]}},
                               active="opp")
        result = actions.play_order("opp", gs.players["opp"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual([u.card_id for u in gs.players["self"].units_on_board()],
                         ["g4m1_betty"], "被弃掉时改为加入支援阵线")

    def test_g4m1_deploy_discards_random(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "hand": ["g4m1_betty", "102nd_rifles",
                                                 "102_grenadier"]},
                                "opp": {"cp": 10, "slots": 12}})
        card = next(c for c in gs.players["self"].hand if c.card_id == "g4m1_betty")
        hand_before = len(gs.players["self"].hand)
        result = actions.deploy("self", card)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].hand), hand_before - 2,
                         "部署（-1）＋随机弃 1 张（-1）")
        self.assertEqual(len(gs.players["self"].discard), 1)

    def test_receipt_states(self):
        for card_id in ("110e_rgiment_motoris", "m4a1", "g4m1_betty"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
