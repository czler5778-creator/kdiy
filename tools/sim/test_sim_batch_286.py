"""轮 286 守卫：晋升族三种形态（敌方陆军被消灭 / 受到伤害后 / 敌方总部累计伤害）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import damage
import receipt_execution_coverage as receipt


class Batch286Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_enemy_land_killed_promotes(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "support": ["stuka_87g"]},
                                "opp": {"cp": 10, "slots": 12, "support": ["102nd_rifles"]}})
        watcher = gs.players["self"].units_on_board()[0]
        killer = gs.new_instance("102nd_rifles", "self", "support")
        gs.players["self"].place(killer, "support", 1)
        damage.destroy_unit(actions, gs.players["opp"].units_on_board()[0], killer=killer)
        self.assertEqual(watcher.card_id, "stuka_87g_vet", "敌方陆军被消灭 ⇒ 升为老兵")

    def test_took_damage_promotes(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                        "support": ["511th_regiment"]},
                                "opp": {"cp": 10, "slots": 12}})
        watcher = gs.players["self"].units_on_board()[0]
        damage.damage_unit(actions, watcher, 1, source="测试")
        self.assertEqual(watcher.card_id, "511th_regiment_vet", "受到伤害后 ⇒ 升为老兵")

    def test_enemy_hq_damage_threshold_promotes(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "support": ["panzer_iiij_late"]},
                                "opp": {"cp": 10, "slots": 12, "hq": 20}})
        watcher = gs.players["self"].units_on_board()[0]
        damage.damage_hq(actions, "opp", 3, source="测试")
        self.assertEqual(watcher.card_id, "panzer_iiij_late", "累计 3 伤 < 4 ⇒ 不晋升")
        damage.damage_hq(actions, "opp", 2, source="测试")
        self.assertEqual(watcher.card_id, "panzer_iiij_late_vet", "累计 5 伤 ⇒ 升为老兵")

    def test_receipt_states(self):
        for card_id in ("stuka_87g", "511th_regiment", "panzer_iiij_late"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
