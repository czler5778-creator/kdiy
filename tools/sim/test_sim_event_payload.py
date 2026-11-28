"""事件参数契约的回归测试（ITEM-0091 第三十七批，Lead 写域）。

来源：独立验证方首轮交接 `artifacts/sim/independent-validation/HANDOFF.md` 的
**P2 IND-0091-002／003**——`amount`／`drawn` 传 `True`／`1.5`／`"2"` 曾被 `int()` 强转后照常改状态，
传 garbage／列表／字典直接抛异常。本文件把修好的契约钉住：
**非负整数**，bool 排除，非法值 → `ok=False` 且**零状态改动**。
（验证方自己的红色复现仍在 `artifacts/sim/independent-validation/`，不进正式套件。）
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state
from triggers import RuleRegistry

BAD_VALUES = (True, False, 1.5, '2', -1, 'garbage', [1], {'a': 1}, None)


class EventPayloadContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _hq_link(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'frontline': ['461st_rifles']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = compile_effect('本单位受到伤害时，使友方总部获得等量的防御力。', 'infantry')
        return gs, actions, compiled

    def _draw_punish(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['bt7_1937_vet']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        compiled = compile_effect('敌方每抽 1 张牌，对其总部造成 2 点伤害。', 'tank')
        return gs, actions, compiled

    def test_hq_link_rejects_every_invalid_amount(self):
        for value in BAD_VALUES:
            with self.subTest(amount=value):
                gs, actions, compiled = self._hq_link()
                before = gs.players['self'].hq
                result = compiled['run'](actions, 'self', amount=value)
                self.assertFalse(result['ok'], '非法 amount 必须拒绝：%r' % (value,))
                self.assertIsNotNone(result.get('reason'), '拒绝必须给出原因')
                self.assertEqual(gs.players['self'].hq, before, '拒绝时不得改动总部')
                self.assertEqual(actions.mutations, [], '拒绝时不得产生变更记录')

    def test_hq_link_accepts_a_legal_amount(self):
        gs, actions, compiled = self._hq_link()
        before = gs.players['self'].hq
        result = compiled['run'](actions, 'self', amount=2)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].hq, before + 2)

    def test_hq_link_rejects_bool_explicitly(self):
        """bool 是 int 的子类，必须**显式**排除，否则 True 会被当成 1 悄悄加血。"""
        gs, actions, compiled = self._hq_link()
        before = gs.players['self'].hq
        result = compiled['run'](actions, 'self', amount=True)
        self.assertFalse(result['ok'])
        self.assertEqual(gs.players['self'].hq, before)

    def test_draw_punish_rejects_every_invalid_drawn(self):
        for value in BAD_VALUES:
            with self.subTest(drawn=value):
                gs, actions, compiled = self._draw_punish()
                before = gs.players['opp'].hq
                result = compiled['run'](actions, 'self', drawn=value)
                self.assertFalse(result['ok'], '非法 drawn 必须拒绝：%r' % (value,))
                self.assertEqual(gs.players['opp'].hq, before, '拒绝时不得改动敌方总部')
                self.assertEqual(actions.mutations, [], '拒绝时不得产生变更记录')

    def test_draw_punish_accepts_a_legal_count(self):
        gs, actions, compiled = self._draw_punish()
        before = gs.players['opp'].hq
        result = compiled['run'](actions, 'self', drawn=2)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['triggers'], 2)
        self.assertEqual(gs.players['opp'].hq, before - 4, '每抽 1 张 → 2 点，抽 2 张 → 4 点')


if __name__ == '__main__':
    unittest.main(verbosity=2)
