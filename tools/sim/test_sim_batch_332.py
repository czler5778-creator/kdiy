"""轮 332 Lead 批次测试：royal_sussex 三个令牌加成 + type_89_chiro 加防改伤害。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state
import effect_lang
import receipt_execution_coverage as receipt


class Batch332Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play_token(self, token):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["royal_sussex_regiment"],
                                        "hand": [token],
                                        "deck": ["102nd_rifles"] * 6},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["1005th_rifles"]}})
        card = gs.players["self"].hand[0]
        target = gs.players["opp"].units_on_board()[0] if token == "blast" else None
        hand_before = len(gs.players["self"].hand)
        cp_before = gs.players["self"].command_points
        result = actions.play_order("self", card, target=target)
        return gs, result, hand_before, cp_before, target

    def test_royal_sussex_plan_draw_bonus(self):
        gs, result, hand_before, _, _ = self._play_token("plan")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].hand), hand_before - 1 + 2,
                         "计划抽 1+1=2 张")

    def test_royal_sussex_production_cp_bonus(self):
        gs, result, _, cp_before, _ = self._play_token("production")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(gs.players["self"].command_points, cp_before + 2,
                         "生产 +1+1=2 个指挥点")

    def test_royal_sussex_blast_damage_bonus(self):
        _, result, _, _, target = self._play_token("blast")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(target.damage, 2, "爆破 1+1=2 伤")

    def test_chiro_replaces_hq_defense_gain_with_damage(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": []},
                                "opp": {"cp": 40, "slots": 8, "hq": 20}}, "opp")
        inst = gs.new_instance("type_89_chiro", "self", SUPPORT)
        gs.players["self"].place(inst, SUPPORT)
        compiled = effect_lang.compile_effect("使友方总部获得 +4 防御力。", "order")
        before = gs.players["opp"].hq
        out = compiled["run"](actions, "opp")
        self.assertTrue(out.get("ok"), out)
        self.assertEqual(gs.players["opp"].hq, before - 4, "获得防御力改为等量伤害")
        self.assertTrue(out.get("replaced_by_damage"), out)


    def _attack_face(self, attacker_card, support=()):
        from combat import Combat
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": list(support), "frontline": [attacker_card]},
                                "opp": {"cp": 40, "slots": 8, "hq": 40}}, "self")
        attacker = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == attacker_card)
        attacker.deployed_turn = gs.turn - 2
        result = Combat(actions).attack("self", attacker, face=True)
        return gs, actions, attacker, result

    def test_kawasaki_ki10_buffs_after_friendly_attack(self):
        japan = next(cid for cid, c in self.facts.catalog.cards.items()
                     if c.get("faction") == "Japan" and c.get("type") == "infantry")
        gs, actions, attacker, result = self._attack_face(japan, ["kawasaki_ki10"])
        self.assertTrue(result.get("ok"), result)
        ki = next(u for u in gs.players["self"].units_on_board()
                  if u.card_id == "kawasaki_ki10")
        self.assertGreaterEqual(ki.current_stats(self.facts, gs)["attack"], 2)

    def test_il2m_buffs_heavy_armor_survivor(self):
        import effects_fight_batch as efb
        heavy = next(cid for cid, c in self.facts.catalog.cards.items()
                     if any(a_.startswith("heavyArmor") for a_ in (c.get("attributes") or [])))
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["il2m_pl", heavy]},
                                "opp": {"cp": 40, "slots": 8, "support": ["102nd_rifles"]}})
        unit = next(u for u in gs.players["self"].units_on_board() if u.card_id == heavy)
        unit.defense_delta += 5
        efb.fight(actions, unit, gs.players["opp"].units_on_board()[0])
        self.assertGreaterEqual(unit.attack_delta, 1)
        self.assertGreaterEqual(unit.defense_delta, 6)

    def test_infantry_regiment_25_hq_defense_on_keyword_attack(self):
        import residual_family_a as rfa
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["infantry_regiment_25"],
                                        "frontline": ["101st_airborne"]},
                                "opp": {"cp": 40, "slots": 8}})
        attacker = gs.players["self"].units_on_board()[0]
        before = gs.players["self"].hq
        receipt = rfa.on_friendly_attack_hq_defense(actions, "self", attacker)
        self.assertTrue(receipt and receipt.get("ok"), receipt)
        self.assertEqual(gs.players["self"].hq, before + 2)

    def test_light_detachment_and_61st_on_deploy(self):
        unit_card = "1005th_rifles"
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["light_detachment_15"],
                                        "hand": [unit_card]},
                                "opp": {"cp": 40, "slots": 8}})
        observer = gs.players["self"].units_on_board()[0]
        actions.deploy("self", gs.players["self"].hand[0])
        self.assertEqual(observer.attack_delta, 1, "更高攻单位部署 ⇒ 本体 +1 攻")
        gs2, actions2 = self._mk({"self": {"cp": 40, "slots": 8,
                                          "support": ["infantry_regiment_61"],
                                          "hand": [unit_card]},
                                  "opp": {"cp": 40, "slots": 8}})
        card = gs2.players["self"].hand[0]
        gs2.seized_copies = {card.inst}
        actions2.deploy("self", card)
        deployed = next(u for u in gs2.players["self"].units_on_board()
                        if u.card_id == unit_card)
        self.assertEqual((deployed.attack_delta, deployed.defense_delta), (3, 3))

    def test_residual_orders(self):
        # cruiser_scouts：cp==花费 ⇒ 压制且 CP 归 0
        cost = int(self.facts.get("cruiser_scouts")["cost"])
        gs, actions = self._mk({"self": {"cp": cost, "slots": 8,
                                        "hand": ["cruiser_scouts"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "support": ["1005th_rifles"],
                                        "hand": ["blast", "gale", "plan", "production"]}})
        target = gs.players["opp"].units_on_board()[0]
        result = actions.play_order("self", gs.players["self"].hand[0], target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(target.suppressed)
        # frappe：有动员单位 ⇒ 消灭防御≤3 单位
        mobil = next(cid for cid, c in self.facts.catalog.cards.items()
                     if "mobilize" in (c.get("attributes") or []))
        gs2, actions2 = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["frappe"],
                                          "support": [mobil]},
                                  "opp": {"cp": 40, "slots": 8,
                                          "support": ["1005th_rifles"]}})
        victim = gs2.players["opp"].units_on_board()[0]
        result2 = actions2.play_order("self", gs2.players["self"].hand[0], target=victim)
        self.assertTrue(result2.get("ok"), result2)
        self.assertEqual(victim.zone, "discard")
        # harass：返回手牌（有空军 ⇒ 同费转换）
        gs3, actions3 = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["harass"],
                                          "support": ["spitfire_mk_ia"]},
                                  "opp": {"cp": 40, "slots": 8,
                                          "support": ["1005th_rifles"]}})
        victim3 = gs3.players["opp"].units_on_board()[0]
        result3 = actions3.play_order("self", gs3.players["self"].hand[0], target=victim3)
        self.assertTrue(result3.get("ok"), result3)
        self.assertNotIn(victim3.zone, ("support", "frontline"))

    def test_hasty_and_horizon(self):
        import immunity
        import effects_restriction_conjunction as erc
        import turn_flow
        inf = next(cid for cid, c in self.facts.catalog.cards.items()
                   if c.get("type") == "infantry")
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["hasty_reinforcements", inf]},
                                "opp": {"cp": 40, "slots": 8}})
        actions.play_order("self", next(c for c in gs.players["self"].hand
                                        if c.card_id == "hasty_reinforcements"))
        actions.deploy("self", next(c for c in gs.players["self"].hand
                                    if c.card_id == inf))
        deployed = next(u for u in gs.players["self"].units_on_board()
                        if u.card_id == inf)
        keywords = [k for k in ("blitz", "ambush") if k in self.facts.effective_attributes(deployed)]
        self.assertTrue(keywords or (deployed.attack_delta, deployed.defense_delta) == (1, 1))
        gs2, actions2 = self._mk({"self": {"cp": 40, "slots": 8,
                                          "hand": ["on_the_horizon"],
                                          "support": ["102nd_rifles"]},
                                  "opp": {"cp": 40, "slots": 8}})
        unit = gs2.players["self"].units_on_board()[0]
        result2 = actions2.play_order("self", gs2.players["self"].hand[0])
        self.assertTrue(result2.get("ok"), result2)
        self.assertTrue(immunity.unit_immune(gs2, unit))
        self.assertTrue(erc.has_restriction(gs2, unit, "无法攻击敌方总部"))
        flow = turn_flow.TurnFlow(gs2, actions2)
        gs2.turn += 3
        flow.end("self")
        self.assertFalse(immunity.unit_immune(gs2, unit))

    def test_residual_receipt_states(self):
        for card_id in ("kawasaki_ki10", "il2m_pl", "infantry_regiment_25",
                        "light_detachment_15", "infantry_regiment_61",
                        "cruiser_scouts", "frappe", "harass",
                        "hasty_reinforcements", "on_the_horizon"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")

    def test_receipt_states(self):
        for card_id in ("royal_sussex_regiment", "type_89_chiro"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
