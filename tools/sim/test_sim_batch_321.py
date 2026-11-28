"""轮 321 守卫：被敌方指向复制到总部相邻处 / 攻击后移除+双倍复制 / 授予交战存活加军团。"""
import pathlib
import sys
import unittest

sys.path.insert(0, pathlib.Path(__file__).resolve().parent)

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import receipt_execution_coverage as receipt


class Batch321Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}
        cls.zero_attack = [cid for cid, card in cls.facts.catalog.cards.items()
                           if (card.get("attack") or 0) == 0 and card.get("type") != "order"]

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_75th_copies_on_enemy_effect_target(self):
        gs, actions = self._mk({"self": {"slots": 8, "support": ["75th_rifle_regiment"]},
                                "opp": {"cp": 40, "slots": 8, "hand": ["tactical_strike"]}},
                               active="opp")
        target = gs.players["self"].units_on_board()[0]
        result = actions.play_order("opp", gs.players["opp"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        ids = [u.card_id for u in gs.players["self"].units_on_board()]
        self.assertEqual(ids.count("75th_rifle_regiment"), 2, "复制加入友方总部相邻处")
        self.assertTrue(any("copy75_hq_adjacent" in str(row[0]) for row in gs.log))

    def test_meteor_removes_self_and_copies_doubled(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "frontline": ["meteor"],
                                        "deck": ["102nd_rifles"] * 3},
                                "opp": {"cp": 40, "slots": 8, "hq": 20}})
        attacker = gs.players["self"].units_on_board()[0]
        printed = self.facts.get("meteor")
        result = Combat(actions).attack("self", attacker, face=True)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(attacker.zone, "removed", "攻击后移除本单位")
        copies = [c for c in gs.players["self"].deck if c.card_id == "meteor"]
        self.assertEqual(len(copies), 1, "复制加入卡组")
        self.assertEqual((copies[0].attack_delta, copies[0].defense_delta),
                         (printed.get("attack"), printed.get("defense")), "双倍攻击力和防御力")

    def test_first_to_fight_grants_legions_on_survive(self):
        target_id = self.zero_attack[1] if len(self.zero_attack) > 1 else self.zero_attack[0]
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["first_to_fight"],
                                        "frontline": ["1005th_rifles"]},
                                "opp": {"cp": 40, "slots": 8, "support": [target_id]}})
        unit = gs.players["self"].units_on_board()[0]
        granted = actions.play_order("self", gs.players["self"].hand[0], target=unit)
        self.assertTrue(granted.get("ok"), granted)
        result = Combat(actions).attack("self", unit,
                                        target=gs.players["opp"].units_on_board()[0])
        self.assertTrue(result.get("ok"), result)
        ids = [u.card_id for u in gs.players["self"].units_on_board()]
        self.assertIn("legions", ids, "交战并存活后加入军团")
        self.assertEqual([u.zone for u in gs.players["self"].units_on_board()
                          if u.card_id == "legions"], ["support"])

    def test_receipt_states(self):
        for card_id in ("75th_rifle_regiment", "first_to_fight"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")
        # 轮 337：`meteor` 的编译模板由 `effects_trigger_observer_compile` 承接后，
        # 回执链把它归到更具体的「攻击后已接线」（同一实现层）。
        with self.subTest(card="meteor"):
            self.assertEqual(self.states.get("meteor"), "攻击后已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
