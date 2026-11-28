"""219 迁移：两张新牌文编译/执行回归（轮 368 建立，轮 371 迁移后更新到 219 基线）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

NEW_YOKOSUKA = "部署：预报。"
NEW_TACTICAL = "使 1 个花费不大于 4 的友方德国单位撤退。将 1 张复制加入手中。"
OLD_YOKOSUKA = "部署：预报。若指挥点数为 0，抽 1 张牌。"
OLD_TACTICAL = "友方单位被攻击时，在伤害造成前将其返回手中。"


class Patch219WiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_new_texts_compile(self):
        self.assertEqual(effect_lang.compile_effect(NEW_YOKOSUKA, "fighter")["name"],
                         "deploy_forecast_only")
        self.assertEqual(effect_lang.compile_effect(NEW_TACTICAL, "order")["name"],
                         "retreat_then_copy")

    def test_legacy_texts_still_compile_to_old_templates(self):
        self.assertEqual(effect_lang.compile_effect(OLD_YOKOSUKA, "fighter")["name"], "draw")
        self.assertEqual(effect_lang.compile_effect(OLD_TACTICAL, "countermeasure")["name"],
                         "bounce_to_hand")

    def _deploy(self, card_id="yokosuka_e14y"):
        gs = build_state(self.facts, {"self": {"cp": 10, "hand": [card_id],
                                               "deck": ["102nd_rifles"] * 2},
                                      "opp": {"cp": 10, "deck": ["102nd_rifles"] * 2}})
        gs.active = "self"
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.deploy("self", gs.players["self"].hand[0])
        return result, gs

    def test_yokosuka_219_baseline_triggers_forecast(self):
        result, gs = self._deploy()
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(getattr(gs, "weather_pending", []) or []), 1,
                         "219 整卡「部署：预报」⇒ 部署触发一次预报")

    def _play_tactical(self, support):
        gs = build_state(self.facts, {"self": {"cp": 10, "hand": ["tactical_retreat"],
                                               "support": support,
                                               "deck": ["102nd_rifles"] * 2},
                                      "opp": {"cp": 10, "deck": ["102nd_rifles"] * 2}})
        gs.active = "self"
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.play_order("self", gs.players["self"].hand[0])
        return result, gs

    def test_tactical_retreat_219_retreat_then_copy(self):
        result, gs = self._play_tactical(["101_infantry_regiment"])
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result.get("template"), "retreat_then_copy")
        hand = [inst.card_id for inst in gs.players["self"].hand]
        self.assertEqual(hand.count("101_infantry_regiment"), 2, "撤退回手 + 复制入手")
        self.assertEqual(gs.players["self"].units_on_board(), [])

    def test_tactical_retreat_219_no_target_fails_closed(self):
        result, gs = self._play_tactical(["102nd_rifles"])  # Soviet unit
        self.assertFalse(result.get("ok"))
        self.assertIn("没有花费≤4的友方德国单位", result.get("reason", ""))
        self.assertEqual(len(gs.players["self"].hand), 1, "失败必须零改动")


if __name__ == "__main__":
    unittest.main(verbosity=2)
