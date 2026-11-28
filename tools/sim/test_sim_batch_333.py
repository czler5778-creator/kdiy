"""轮 333 Lead 批次测试：残余 C/D 各 5 张 + 34th_guards。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import damage
import movement
import pincer_rules
import promotion
import turn_flow
import receipt_execution_coverage as receipt


class Batch333Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_392nd_buffs_other_deploy(self):
        inf = next(cid for cid in self.facts.catalog.cards
                   if self.facts.get(cid).get("type") == "infantry" and cid != "392nd_rifles")
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["392nd_rifles"], "hand": [inf]},
                                "opp": {"cp": 40, "slots": 8}})
        actions.deploy("self", gs.players["self"].hand[0])
        deployed = next(u for u in gs.players["self"].units_on_board() if u.card_id == inf)
        self.assertEqual(deployed.attack_delta, 2, "+2 攻击力")
        self.assertEqual(deployed.damage, 1, "对其造成 1 点伤害")

    def test_henschel_bonus_against_hq(self):
        from combat import Combat
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "frontline": ["henschel_hs_129"]},
                                "opp": {"cp": 40, "slots": 8, "hq": 40}})
        attacker = gs.players["self"].units_on_board()[0]
        attacker.deployed_turn = gs.turn - 2
        before = gs.players["opp"].hq
        result = Combat(actions).attack("self", attacker, face=True)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(before - gs.players["opp"].hq, 6, "4 攻 + 对抗总部 +2")

    def test_stz5_adds_blast_on_damage(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["stz5_katyusha"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["1005th_rifles"]}})
        stz = gs.players["self"].units_on_board()[0]
        victim = gs.players["opp"].units_on_board()[0]
        before = len(gs.players["self"].hand)
        damage.damage_unit(actions, victim, 3, source="对战", source_inst=stz)
        added = [c.card_id for c in gs.players["self"].hand]
        self.assertEqual(added.count("blast"), 3, "等量爆破入手")
        self.assertEqual(len(gs.players["self"].hand), before + 3)

    def test_run_the_battlefield_effects(self):
        strong = [cid for cid in self.facts.catalog.cards
                  if (self.facts.get(cid).get("attack") or 0) >= 4
                  and self.facts.get(cid).get("type") in ("infantry", "tank", "artillery")][:2]
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["run_the_battlefield"], "support": strong},
                                "opp": {"cp": 40, "slots": 8}})
        units = gs.players["self"].units_on_board()
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        buffed = [u for u in units if (u.attack_delta, u.defense_delta) == (2, 2)]
        self.assertTrue(buffed or gs.players["self"].command_points > 36, "至少一项随机效果生效")

    def test_123s_converts_on_friendly_deploy(self):
        inf = next(cid for cid in self.facts.catalog.cards
                   if self.facts.get(cid).get("type") == "infantry" and cid != "123s")
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["123s"], "hand": [inf]},
                                "opp": {"cp": 40, "slots": 8}})
        actions.deploy("self", gs.players["self"].hand[0])
        board = [u.card_id for u in gs.players["self"].units_on_board()]
        self.assertNotIn("123s", board, "本体已转换")
        self.assertEqual(board.count(inf), 2, "本体转为该单位（与被部署单位同卡号）")

    def test_91st_pincer_bonus(self):
        import residual_family_d as rfd
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["91st_astrakhan"]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        receipt_ = rfd.on_pincer_gained(actions, "self", unit)
        self.assertTrue(receipt_ and receipt_.get("ok"), receipt_)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 2))

    def test_partisans_control_and_return(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["partisans"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["1005th_rifles"]}})
        victim = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=victim)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(victim.owner, "self", "控制权转移")
        flow = turn_flow.TurnFlow(gs, actions)
        flow.end("self")
        self.assertEqual(victim.owner, "opp", "友方回合结束返回原主")

    def test_protect_the_pocket_ends_next_enemy_turn(self):
        pincers = [cid for cid in self.facts.catalog.cards
                   if pincer_rules.pincer_body(self.facts.get(cid).get("effect") or "")][:4]
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["protect_the_pocket"], "support": pincers,
                                        "deck": ["102nd_rifles"] * 8},
                                "opp": {"cp": 40, "slots": 8}})
        hand_before = len(gs.players["self"].hand)
        result = actions.play_order("self", gs.players["self"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].hand), hand_before - 1 + 4, "抽 4 张牌")
        flow = turn_flow.TurnFlow(gs, actions)
        out = flow.begin("opp")
        self.assertTrue(out.get("ended_immediately"), out)

    def test_pz_befehlswagen_joins_frontline(self):
        mover = next(cid for cid in self.facts.catalog.cards
                     if self.facts.get(cid).get("type") == "infantry"
                     and (self.facts.get(cid).get("cost") or 99) <= 3)
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["pz_befehlswagen_35t"], "support": [mover]},
                                "opp": {"cp": 40, "slots": 8}})
        unit = gs.players["self"].units_on_board()[0]
        result = movement.Movement(actions).move("self", unit, "frontline")
        self.assertTrue(result.get("ok"), result)
        frontline = [u.card_id for u in gs.players["self"].units_on_board()
                     if u.zone == "frontline"]
        self.assertIn("pz_befehlswagen_35t", frontline)

    def test_34th_guards_cost_down(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["34th_guards", "anders_army"],
                                        "deck": ["102nd_rifles"] * 4},
                                "opp": {"cp": 40, "slots": 8}})
        guard = next(i for i in gs.players["self"].hand if i.card_id == "34th_guards")
        card = next(i for i in gs.players["self"].hand if i.card_id == "anders_army")
        result = actions.play_order("self", card)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(guard.cost_delta, -2, "友方总部受友方伤害 ⇒ -2 花费")

    def test_receipt_states(self):
        for card_id in ("392nd_rifles", "henschel_hs_129",
                        "stz5_katyusha", "run_the_battlefield", "123s",
                        "91st_astrakhan", "partisans", "protect_the_pocket",
                        "pz_befehlswagen_35t", "34th_guards"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
