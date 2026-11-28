"""授句族「runtime 已接线 / 编译尺 unmatched」通道差异守卫（goal 轮 103）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
import grant_ability


class GrantChannelGapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, card_id, support=('101_infantry_regiment',)):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [card_id], 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': ['1005th_rifles']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_grant_cards_are_stripped_by_compile_so_they_read_as_unmatched(self):
        """根因：`compile_effect` 先 strip 授予句 ⇒ 授句类卡编译为 None（尺子记 unmatched）。"""
        for cid in ('firewall', 'greater_purpose'):
            with self.subTest(card=cid):
                text = (self.facts.get(cid).get('effect') or '').strip()
                self.assertIsNone(compile_effect(text, self.facts.get(cid).get('type')),
                                  '授予句会被 strip ⇒ 模板收不到 ⇒ 编译为 None')

    def test_grant_ability_planner_recognises_the_shape(self):
        """`grant_ability` 的 plan 能在**原文**上识别该形状（＝运行时兜底通道存在）。"""
        planned = grant_ability.plan('使 1 个单位获得：“无法攻击敌方总部”。')
        self.assertIsNotNone(planned, '限制类授予应被 plan 识别')
        self.assertEqual(planned['flags'], ['无法攻击敌方总部'])
        self.assertTrue(planned['consumers'])

    def test_firewall_actually_works_at_runtime(self):
        """`firewall`：授予目标「无法攻击敌方总部」⇒ protect_flags 生效（消费者＝combat）。"""
        gs, actions = self._setup('firewall')
        target = next(i for i in gs.players['opp'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == 'firewall')
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertIn('无法攻击敌方总部', target.protect_flags, '授予必须真的挂到目标上')

    def test_grant_unrecognised_shape_is_still_refused(self):
        """反例：**内文没有消费者**的授予仍应如实拒绝（不半授予）。

        轮 320 起 `bocage_warfare` 已有消费者（`movement` 的「移至前线」钩子）⇒ 反例改用
        仍无消费者的 `colossus`（「使其获得：抽 1 张牌」的授予内层尚无消费者）。
        """
        gs, actions = self._setup('colossus')
        target = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == 'colossus')
        res = actions.play_order('self', order, target=target)
        self.assertFalse(res.get('ok'), '无消费者的授予不得半执行：%s' % res)


if __name__ == '__main__':
    unittest.main(verbosity=2)
