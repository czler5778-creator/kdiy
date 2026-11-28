"""「授予引号内限制」切片回归（第三十三批，ITEM-0091）。

**背景**：`compile_effect` 会 `strip_granted_abilities`，授予句永远进不了模板 → 本族走卡片规则层
（`grant_ability.plan` 由 `Actions.play_order` 在编译失败时对 raw 文本调用）。

**只接有消费者的限制**（无消费者的分句 → 整条拒绝）：无法撤退／无法被抑制／无法攻击敌方总部。
"""
import sys
import pathlib as _pathlib
import unittest

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                    # noqa: E402
from scenario import build_state                               # noqa: E402
from actions import Actions                                    # noqa: E402
from triggers import RuleRegistry                              # noqa: E402
from combat import Combat                                      # noqa: E402
import grant_ability                                           # noqa: E402


class GrantRestrictionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _play(self, order_card, unit='102nd_rifles'):
        gs = build_state(self.facts, {'self': {'cp': 12, 'hand': [order_card], 'frontline': [unit]},
                                      'opp': {'cp': 12}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        target = next(u for u in gs.players['self'].frontline if u is not None)
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        return gs, actions, target, result

    def test_no_retreat_grants_both_flags(self):
        gs, actions, target, result = self._play('no_retreat')
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual(set(result['granted']), {'无法撤退', '无法被抑制'},
                         '授予的两个标志都必须写入（顺序不敏感）')
        self.assertIn('无法撤退', target.protect_flags)
        self.assertIn('无法被抑制', target.protect_flags)

    def test_granted_cannot_retreat_blocks_the_existing_consumer(self):
        gs, actions, target, result = self._play('no_retreat')
        self.assertTrue(result['ok'])
        retreat = actions.retreat('self', target)
        self.assertFalse(retreat['ok'], '授予的「无法撤退」必须被 Actions.retreat 读到')
        self.assertIn('无法撤退', retreat['reason'])

    def test_firewall_blocks_attacks_on_hq(self):
        gs, actions, target, result = self._play('firewall')
        self.assertTrue(result['ok'], result.get('reason'))
        outcome = Combat(actions).attack('self', target, face=True)
        self.assertFalse(outcome['ok'], '被授予「无法攻击敌方总部」的单位不能打总部')
        self.assertIn('无法攻击敌方总部', outcome['reason'])

    def test_ability_without_consumer_is_refused_entirely(self):
        self.assertIsNone(grant_ability.plan('使 1 个单位获得：“无法移动。”'))
        self.assertIsNone(grant_ability.plan('使 1 个单位获得：“无法撤退或无法移动。”'),
                          '有分句没有消费者 → 整条不编译（不做半授予）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
