"""轮 329 守卫（Lead 批次）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt


class Batch329Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_commonwealth_hq_threshold(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["the_commonwealth"],
                                        "deck": ["102nd_rifles"] * 8},
                                "opp": {"cp": 40, "slots": 8, "hq": 20}})
        gs.players["self"].hq = 30
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["opp"].hq, 0, "总部防御≥30 ⇒ 20 伤")
        self.assertEqual(len(gs.players["self"].hand), 4, "抽 4 张")
        gs2, actions2 = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["the_commonwealth"],
                                          "deck": ["102nd_rifles"] * 8},
                                  "opp": {"cp": 40, "slots": 8, "hq": 20}})
        result2 = actions2.play_order("self", gs2.players["self"].hand[0])
        self.assertTrue(result2.get("ok"), result2)
        self.assertEqual(gs2.players["opp"].hq, 20, "总部<30 ⇒ 不伤害（仍抽 4）")

    def test_biscuit_boys_on_neutral_order(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["the_biscuit_boys"],
                                        "hand": ["blue_sky"]},
                                "opp": {"cp": 40, "slots": 8}})
        before = gs.players["self"].hq
        result = actions.play_order("self", gs.players["self"].hand[0], choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["self"].hq, before + 1, "友方使用中立牌 ⇒ 总部 +1 防御")

    def test_no_10_commando_after_british_order(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["no_10_commando"],
                                        "hand": ["precision_bombing"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["1005th_rifles"], "hq": 20}})
        target = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        fired = [row for row in gs.log if str(row[0]).startswith("no_10_commando")]
        self.assertEqual(len(fired), 1, "英国指令后随机 1 个敌方目标 1 伤")
        total = (20 - gs.players["opp"].hq) + target.damage
        self.assertGreaterEqual(total, 1)


    def test_stuka_discards_on_army_kill(self):
        from combat import Combat
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["stuka_87g_vet"],
                                        "frontline": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"],
                                        "hand": ["1005th_rifles", "blast", "gale"]}})
        attacker = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == "102nd_rifles")
        attacker.attack_delta += 5
        target = gs.players["opp"].units_on_board()[0]
        before = len(gs.players["opp"].hand)
        result = Combat(actions).attack("self", attacker, target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.zone, "discard")
        self.assertEqual(len(gs.players["opp"].hand), before - 1, "敌方随机弃 1")

    def test_jagdpanzer_converts_enemy_hand(self):
        from combat import Combat
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["jagdpanzer_iv"],
                                        "frontline": ["102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"],
                                        "hand": ["blast"]}})
        attacker = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == "102nd_rifles")
        attacker.attack_delta += 5
        result = Combat(actions).attack("self", attacker,
                                        target=gs.players["opp"].units_on_board()[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual([c.card_id for c in gs.players["opp"].hand], ["production"],
                         "随机 1 张敌方手牌转换为生产")

    def test_type_88_pins_air_after_fight(self):
        import effects_fight_batch as efb
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["type_88_aa_gun"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["albacore_mk_i"]}})
        aa = gs.players["self"].units_on_board()[0]
        air = gs.players["opp"].units_on_board()[0]
        result = efb.fight(actions, aa, air)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(air.suppressed, "空军交战后被压制")

    def test_attack_observer_receipt_states(self):
        for card_id in ("stuka_87g_vet", "jagdpanzer_iv", "type_88_aa_gun"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")

    def test_receipt_states(self):
        for card_id in ("the_commonwealth", "the_biscuit_boys", "no_10_commando"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
