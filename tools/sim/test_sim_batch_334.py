"""轮 334 Lead 批次测试：b5n_kate / evasive_action / raf_mitchell / spitfire_mk_ii /
royal_scots / sd_kfz_10_pak_38（b26_marauder 与 petlyakov_pe2ft 由既有
`test_sim_deploy_trigger_modifiers` 覆盖，此处只校验回执状态）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import effect_lang
import event_hooks
import random_ops
import receipt_execution_coverage as receipt


class Batch334Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_b5n_kate_damages_enemy_on_friendly_discard(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["scrap_metal", "1005th_rifles"],
                                        "support": ["b5n_kate"],
                                        "deck": ["102nd_rifles"] * 4},
                                "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"],
                                        "deck": ["102nd_rifles"] * 6, "hq": 20}})
        discard = next(c for c in gs.players["self"].hand if c.card_id == "1005th_rifles")
        enemy = gs.players["opp"].units_on_board()[0]
        before = gs.players["opp"].hq
        result = actions.play_order(
            "self", next(c for c in gs.players["self"].hand if c.card_id == "scrap_metal"),
            target=discard)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(enemy.damage, 1, "敌方单位受 1 点伤害")
        self.assertEqual(before - gs.players["opp"].hq, 1, "敌方总部受 1 点伤害")

    def test_evasive_action_cancels_enemy_deploy_effect(self):
        deploy_unit = next(cid for cid in self.facts.catalog.cards
                           if (self.facts.get(cid).get("effect") or "").startswith("部署：")
                           and "抽" in (self.facts.get(cid).get("effect") or ""))
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["evasive_action"]},
                                "opp": {"cp": 40, "slots": 8, "hand": [deploy_unit],
                                        "deck": ["102nd_rifles"] * 6}})
        counter = gs.players["self"].hand[0]
        self.assertTrue(actions.activate_counter("self", counter).get("ok"))
        gs.active = "opp"
        result = actions.deploy("opp", gs.players["opp"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(any(row[0] == "counter_triggered" for row in gs.log),
                        "反制已触发（取消该单位的部署效果）")

    def test_raf_mitchell_guarded_has_seize(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["raf_mitchell"]},
                                "opp": {"cp": 40, "slots": 8, "support": ["101_infantry_regiment"]}})
        raf = gs.players["self"].units_on_board()[0]
        victim = gs.players["opp"].units_on_board()[0]
        self.assertFalse(event_hooks.on_seize(actions, raf, victim), "未被守护 ⇒ 不收缴")
        raf.granted_keywords.add("guard")
        before = len(gs.players["self"].hand)
        self.assertTrue(event_hooks.on_seize(actions, raf, victim), "被守护 ⇒ 收缴")
        self.assertEqual(len(gs.players["self"].hand), before + 1, "1/1 复制入手")

    def test_spitfire_guarded_attack_bonus(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "support": ["spitfire_mk_ii"]},
                                "opp": {"cp": 40, "slots": 8}})
        plane = gs.players["self"].units_on_board()[0]
        base = plane.current_stats(self.facts, gs)["attack"]
        plane.granted_keywords.add("guard")
        self.assertEqual(plane.current_stats(self.facts, gs)["attack"], base + 2)

    def test_royal_scots_forced_into_random_targets(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8},
                                "opp": {"cp": 40, "slots": 8, "hand": ["royal_scots"]}})
        candidates = random_ops.enemy_targets(actions, "self")
        self.assertIn("royal_scots", [c.card_id for c in candidates])

    def test_sd_kfz_gains_extra_attack_from_other_card(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "support": ["sd_kfz_10_pak_38"]},
                                "opp": {"cp": 40, "slots": 8}})
        tank = gs.players["self"].units_on_board()[0]
        compiled = effect_lang.compile_effect("获得 +2+2。", "order")
        result = compiled["run"](actions, "self", target=tank)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(tank.attack_delta, 3, "+2 来自卡牌，+1 来自本卡")

    def test_receipt_states(self):
        for card_id in ("b5n_kate", "evasive_action", "raf_mitchell", "spitfire_mk_ii",
                        "royal_scots", "sd_kfz_10_pak_38", "b26_marauder",
                        "petlyakov_pe2ft"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
