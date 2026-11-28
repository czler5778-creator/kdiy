"""轮 303 守卫：R53 天气 4k 八个变体 + R64 落点（m36_jackson）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt


class Batch303Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _base(self):
        return {"self": {"cp": 40, "slots": 8, "deck": ["102nd_rifles"] * 10,
                         "hand": ["102nd_rifles"], "support": ["102nd_rifles",
                                                                "101_infantry_regiment"]},
                "opp": {"cp": 40, "slots": 8, "deck": ["102nd_rifles"] * 10,
                        "hand": ["102nd_rifles"] * 2,
                        "support": ["102nd_rifles", "101_infantry_regiment"]}}

    def _play_wx(self, card_id, **kw):
        gs, actions = self._mk(self._base())
        wx = gs.new_instance(card_id, "self", "hand")
        gs.players["self"].hand.append(wx)
        return gs, actions, actions.play_order("self", wx, **kw)

    def test_4b_deploy_blitz_stats(self):
        gs, actions, result = self._play_wx("wx_blue_sky_4b")
        self.assertTrue(result.get("ok"), result)
        card = gs.players["self"].hand[0]
        self.assertTrue(actions.deploy("self", card).get("ok"))
        self.assertEqual(card.attack_delta, 2)
        self.assertIn("blitz", self.facts.effective_attributes(card))

    def test_4c_copy_to_support_pinned(self):
        gs, actions = self._mk(self._base())
        unit = gs.players["self"].units_on_board()[0]
        before = len(gs.players["self"].units_on_board())
        wx = gs.new_instance("wx_blue_sky_4c", "self", "hand")
        gs.players["self"].hand.append(wx)
        result = actions.play_order("self", wx, target=unit)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(gs.players["self"].units_on_board()), before + 1, "复制加入支援阵线")
        copied = [u for u in gs.players["self"].units_on_board()
                  if u.inst == result["result"]["copy"]][0]
        self.assertTrue(copied.suppressed, "复制品被压制")

    def test_mist_4a_defense_by_type(self):
        gs, actions, result = self._play_wx("wx_mist_4a")
        self.assertTrue(result.get("ok"), result)
        hq_before = gs.players["self"].hq
        self.assertEqual(hq_before, 23, "总部 +3 防御力")

    def test_mist_4b_pin_all_enemies(self):
        gs, actions, result = self._play_wx("wx_mist_4b")
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(all(u.suppressed for u in gs.players["opp"].units_on_board()))

    def test_mist_4c_draw_then_discard(self):
        gs, actions, result = self._play_wx("wx_mist_4c", choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertIsNotNone(result["result"]["discarded"])

    def test_gale_4a_both_shuffle_draw(self):
        gs, actions, result = self._play_wx("wx_gale_4a")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result["result"]["counts"], {"self": 2, "opp": 2})
        self.assertEqual(result["result"]["drawn"], {"self": 2, "opp": 2}, "抽等同最大洗入数量")

    def test_gale_4b_damage_repeat(self):
        gs, actions = self._mk(self._base())
        target = gs.players["opp"].units_on_board()[0]
        wx = gs.new_instance("wx_gale_4b", "self", "hand")
        gs.players["self"].hand.append(wx)
        result = actions.play_order("self", wx, target=target)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(result["result"]["dealt"], [3, 2, 1], "3 伤 + 随机重复 2/1")

    def test_gale_4c_retreat_then_destroy(self):
        gs, actions, result = self._play_wx("wx_gale_4c")
        self.assertTrue(result.get("ok"), result)
        self.assertIsNotNone(result["result"]["retreated"])
        self.assertIsNotNone(result["result"]["destroyed"])

    def test_m36_jackson_lands_in_support(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 8, "hand": []},
                                "opp": {"cp": 30, "slots": 8, "hand": ["punish"]}},
                               active="opp")
        card = gs.new_instance("m36_jackson", "self", "hand")
        gs.players["self"].hand.append(card)
        result = actions.play_order("opp", gs.players["opp"].hand[0])
        self.assertTrue(result.get("ok"), result)
        self.assertIn("m36_jackson",
                      [u.card_id for u in gs.players["self"].units_on_board()],
                      "因敌方弃掉 ⇒ 加入战场（支援阵线最右侧）")

    def test_receipt_state(self):
        self.assertEqual(self.states.get("m36_jackson"), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
