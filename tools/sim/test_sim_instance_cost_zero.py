"""实例代价修正（goal 轮 64）：`imperial_weapon_no_2`
「将 4 张“试制橘花”置于卡组顶。使其花费和行动花费为 0。」。

此前：第二句单独编译成 `set_cost_zero`（**要求指定目标**）⇒ 无法独立执行、被静默丢弃。
本批新增 `tools/sim/instance_cost_zero.py`：主句结果暴露"刚创建的实例"（`placed`／`added`…）时，
把「使其花费(和行动花费)为 0」施加到**那批实例**上（与轮 58 的实例授予同形）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import instance_cost_zero

CARD = 'imperial_weapon_no_2'
NAMED = 'kikka'          # 试制橘花
CONTROL = 'sincerely_yours'      # 无该从句的对照卡


class InstanceCostZeroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 30, 'deck': ['102nd_rifles'],
                                               'hand': list(hand)},
                                      'opp': {'cp': 30}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_only_accepts_this_shape(self):
        self.assertIsNotNone(instance_cost_zero.plan('将 4 张“试制橘花”置于卡组顶。使其花费和行动花费为 0。'))
        self.assertTrue(instance_cost_zero.plan('将 1 张“X”置于卡组顶。使其花费和行动花费为 0。')['also_action'])
        self.assertTrue(instance_cost_zero.plan('将 1 张“X”置于卡组顶。使其花费为 0。')['also_action'] is False)
        # 反例：没有该从句 / 不是句尾从句
        self.assertIsNone(instance_cost_zero.plan('将 2 个“T-70”加入支援阵线。下个友方回合结束时，将其消灭。'))

    def test_placed_cards_end_up_at_zero_cost(self):
        gs, actions = self._setup([CARD])
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result.get('placed') or []), 4, '主句：4 张置顶')
        entries = result.get('instance_cost_zero') or []
        self.assertEqual(len(entries), 4, '第二句应施加到**那 4 张实例**上')
        for entry in entries:
            self.assertTrue(entry['ok'], entry)
        named = [i for i in gs.players['self'].deck if i.card_id == NAMED]
        self.assertEqual(len(named), 4)
        for inst in named:
            self.assertEqual(inst.current_cost(self.facts, gs=gs), 0, '花费应为 0')
            self.assertEqual(inst.action_cost_delta, -3, '行动花费也应为 0（-3）')

    def test_no_instance_list_means_no_application(self):
        """主句不暴露实例清单 ⇒ 如实不施加（记日志）。反例用对照卡（无该从句）。"""
        gs, actions = self._setup([CONTROL])
        order = next(i for i in gs.players['self'].hand if i.card_id == CONTROL)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        self.assertNotIn('instance_cost_zero', result)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([CARD])
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            actions.play_order('self', order)
            snaps.append(tuple(sorted((i.card_id, i.current_cost(self.facts, gs=gs))
                                      for i in gs.players['self'].deck)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
