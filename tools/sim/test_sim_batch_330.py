"""轮 330 守卫（Lead 批次）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import damage
import effects_fight_batch as efb
import receipt_execution_coverage as receipt


class Batch330Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_wolfhounds_buffs_friendly_infantry(self):
        inf = next(cid for cid, c in self.facts.catalog.cards.items()
                   if c.get("type") == "infantry" and cid != "wolfhounds")
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["wolfhounds"], "hand": [inf]},
                                "opp": {"cp": 40, "slots": 8}})
        result = actions.deploy("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        unit = next(u for u in gs.players["self"].units_on_board() if u.card_id == inf)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1))

    def test_sissiosasto_buffs_on_enemy_deploy_and_death(self):
        inf = next(cid for cid, c in self.facts.catalog.cards.items()
                   if c.get("type") == "infantry" and cid != "sissiosasto_5_d")
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["sissiosasto_5_d"]},
                                "opp": {"cp": 40, "slots": 8, "hand": [inf]}}, "opp")
        obs = gs.players["self"].units_on_board()[0]
        actions.deploy("opp", gs.players["opp"].hand[0])
        self.assertEqual((obs.attack_delta, obs.defense_delta), (1, 1), "敌方部署 ⇒ +1+1")
        damage.destroy_unit(actions, gs.players["opp"].units_on_board()[0], reason="test")
        self.assertEqual((obs.attack_delta, obs.defense_delta), (2, 2), "敌方被消灭 ⇒ +1+1")

    def test_slashers_adds_garrison_when_surviving(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["slashers", "102nd_rifles"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]}})
        own = next(u for u in gs.players["self"].units_on_board()
                   if u.card_id == "102nd_rifles")
        own.attack_delta += 5
        own.defense_delta += 5
        before = len(gs.players["self"].units_on_board())
        efb.fight(actions, own, gs.players["opp"].units_on_board()[0])
        self.assertEqual(own.zone, "support", "友方存活")
        self.assertEqual(len(gs.players["self"].units_on_board()), before + 1,
                         "加入 1 个卫戍")
        self.assertTrue(any(str(row[0]) == "slashers_token" for row in gs.log))


    def test_whirlwind_deals_three_to_enemy_hq(self):
        from combat import Combat
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["whirlwind"]},
                                "opp": {"cp": 40, "slots": 8, "hand": ["tactical_strike"],
                                        "hq": 20}}, "opp")
        own = gs.players["self"].units_on_board()[0]
        result = actions.play_order("opp", gs.players["opp"].hand[0], target=own)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["opp"].hq, 17, "敌方指向本单位 ⇒ 其总部 3 伤")
        air = next(cid for cid, c in self.facts.catalog.cards.items()
                   if c.get("type") == "fighter")
        gs2, actions2 = self._mk({"self": {"cp": 40, "slots": 8, "support": ["whirlwind"]},
                                  "opp": {"cp": 40, "slots": 8, "frontline": [air],
                                          "hq": 20}}, "opp")
        own2 = gs2.players["self"].units_on_board()[0]
        attacker = gs2.players["opp"].units_on_board()[0]
        result2 = Combat(actions2).attack("opp", attacker, target=own2)
        self.assertTrue(result2.get("ok"), result2)
        self.assertEqual(gs2.players["opp"].hq, 17, "敌方攻击本单位 ⇒ 其总部 3 伤")

    def test_wirbelwind_and_type96_on_air_deploy(self):
        air = next(cid for cid, c in self.facts.catalog.cards.items()
                   if c.get("type") == "fighter")
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "frontline": ["wirbelwind"]},
                                "opp": {"cp": 40, "slots": 8, "hand": [air]}}, "opp")
        actions.deploy("opp", gs.players["opp"].hand[0])
        self.assertTrue(gs.players["opp"].units_on_board()[0].suppressed,
                        "本体在前线 ⇒ 敌方空军进场被压制")
        gs2, actions2 = self._mk({"self": {"cp": 40, "slots": 8, "support": ["type_96_aa_gun"]},
                                  "opp": {"cp": 40, "slots": 8, "hand": [air]}}, "opp")
        actions2.deploy("opp", gs2.players["opp"].hand[0])
        enemy_air = gs2.players["opp"].units_on_board()[0]
        self.assertEqual(enemy_air.current_stats(self.facts, gs2)["defense"], 1,
                         "敌方空军进场 ⇒ 防御力为 1")

    def test_typhoon_draws_on_ground_retreat(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["typhoon_mk_ib", "102nd_rifles"],
                                        "deck": ["1005th_rifles"] * 3},
                                "opp": {"cp": 40, "slots": 8}})
        mover = next(u for u in gs.players["self"].units_on_board()
                     if u.card_id == "102nd_rifles")
        before = len(gs.players["self"].hand)
        result = actions.retreat("self", mover)
        self.assertTrue(result.get("ok"), result)
        self.assertGreater(len(gs.players["self"].hand), before, "陆军撤退 ⇒ 抽 1")

    def test_defensive_observer_receipt_states(self):
        for card_id in ("whirlwind", "wirbelwind", "type_96_aa_gun", "typhoon_mk_ib"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")

    def test_receipt_states(self):
        for card_id in ("wolfhounds", "sissiosasto_5_d", "slashers"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
