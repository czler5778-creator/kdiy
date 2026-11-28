"""总部「每回合累计伤害阈值」回归（第三十五批，授予族第三片 A 类）。

**机制**：「使（敌方|友方）总部获得：“每回合，累计受到的伤害不小于 N 时，<效果>。”」
  ①存储 gs.hq_abilities[side]；②消费者 damage.damage_hq 累加并触发一次；③turn_flow.begin 每回合重置。
**未核实（写入返回值与台账）**：累计口径＝实际受到的伤害之和；效果以**持有该能力的一方**为视角。
"""
import sys
import pathlib as _pathlib
import unittest

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                     # noqa: E402
from scenario import build_state                                # noqa: E402
from actions import Actions                                     # noqa: E402
from triggers import RuleRegistry                               # noqa: E402
from damage import damage_hq                                    # noqa: E402
from turn_flow import TurnFlow                                  # noqa: E402
import grant_ability                                            # noqa: E402


class HqThresholdTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _play_ats(self):
        gs = build_state(self.facts, {'self': {'cp': 12, 'hand': ['ats'], 'deck': ['production_order'] * 3},
                                      'opp': {'cp': 0, 'deck': ['production_order'] * 3}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions, actions.play_order('self', gs.players['self'].hand[0])

    def test_plan_requires_compilable_inner(self):
        plan = grant_ability.plan_hq_grant('使敌方总部获得：“每回合，累计受到的伤害不小于 3 时，抽 1 张牌。”')
        self.assertIsNotNone(plan)
        self.assertEqual(plan['threshold'], 3)
        self.assertEqual(plan['who'], '敌方')
        self.assertIsNone(grant_ability.plan_hq_grant(
            '使敌方总部获得：“每回合，累计受到的伤害不小于 3 时，讲不通的效果。”'))

    def test_threshold_fires_once_per_turn_then_resets(self):
        gs, actions, played = self._play_ats()
        self.assertTrue(played['ok'], played.get('reason'))
        self.assertEqual(played['granted_to'], 'opp', '「敌方总部」→ 能力挂在对手总部上')
        hand0 = len(gs.players['opp'].hand)
        damage_hq(actions, 'opp', 2, source='test')
        self.assertEqual(len(gs.players['opp'].hand), hand0, '未达阈值不得触发')
        damage_hq(actions, 'opp', 1, source='test')
        self.assertEqual(len(gs.players['opp'].hand), hand0 + 1, '累计达 3 应触发一次（持有方抽 1 张）')
        damage_hq(actions, 'opp', 3, source='test')
        self.assertEqual(len(gs.players['opp'].hand), hand0 + 1, '同一回合内不得再次触发')
        ability = gs.hq_abilities['opp'][0]
        TurnFlow(gs, actions).begin('opp')
        self.assertEqual(ability['accumulated'], 0, '回合开始必须重置累计')
        self.assertFalse(ability['fired_this_turn'], '回合开始必须重置本回合已触发标记')

    def test_original_hand_of_the_caster_is_untouched(self):
        gs, actions, played = self._play_ats()
        self.assertTrue(played['ok'])
        before = len(gs.players['self'].hand)
        damage_hq(actions, 'opp', 3, source='test')
        self.assertEqual(len(gs.players['self'].hand), before,
                         '能力挂在对手总部上，施放方不应因此抽牌')


if __name__ == '__main__':
    unittest.main(verbosity=2)
