"""静态规则模板（goal 轮 92）：

背景：轮 91 发现"静态规则早已生效、但自身牌文无模板" ⇒ 编译尺把它们算 unmatched。
本轮加 `static_rule_passthrough` 只做**编译绑定**（空操作），规则执行点仍在别处；
同时把两条此前**没有消费者**的规则接上执行点：
  · `finnish_boys`「友方手牌无法被弃掉」⇒ 回合结束溢出弃牌漏斗守卫；
  · `tottori_regiment`「所有单位无法被修复」⇒ `heal_or_repair` 守卫。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
import static_rule_faces

STATIC_RULES = {
    'kagoshima_regiment': '双方总部无法获得防御力。',
    'big_red_one': '友方手牌花费为 4。',
    'finnish_boys': '友方手牌无法被弃掉。',
    'tottori_regiment': '所有单位无法被修复。',
}


class StaticRuleTemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support=(), hand=(), deck_size=8):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * deck_size,
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ① 编译绑定
    def test_four_static_rules_compile_to_the_passthrough_template(self):
        for cid, text in STATIC_RULES.items():
            with self.subTest(card=cid):
                compiled = compile_effect(text, self.facts.get(cid).get('type'))
                self.assertIsNotNone(compiled, '%s 的规则已生效，编译绑定不应为 None' % cid)
                self.assertEqual(compiled['name'], 'static_rule_passthrough')
                self.assertEqual(compiled['rule_owner'], cid)

    def test_passthrough_run_is_a_noop(self):
        gs, actions = self._setup()
        compiled = compile_effect('友方手牌无法被弃掉。', 'infantry')
        out = compiled['run'](actions, 'self')
        self.assertTrue(out['ok'])
        self.assertTrue(out.get('static'), '只登记，不执行任何主动效果')

    # ② finnish_boys：溢出弃牌被阻断
    def test_finnish_boys_blocks_overflow_discard(self):
        gs, actions = self._setup(support=['finnish_boys'], hand=['102nd_rifles'] * 11)
        before = len(gs.players['self'].hand)
        discarded = actions.deck.end_of_turn_discard('self')
        self.assertEqual(discarded, [], '有 finnish_boys 时不得弃手牌')
        self.assertEqual(len(gs.players['self'].hand), before, '手牌数量不变')

    def test_overflow_discard_works_without_the_unit(self):
        gs, actions = self._setup(hand=['102nd_rifles'] * 11)
        discarded = actions.deck.end_of_turn_discard('self')
        self.assertTrue(discarded, '无该单位时应正常弃到上限（反例）')
        self.assertEqual(len(gs.players['self'].hand), 9)

    # ③ tottori_regiment：修复被阻断
    def test_tottori_regiment_blocks_repair(self):
        gs, actions = self._setup(support=['tottori_regiment', '101_infantry_regiment'])
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == '101_infantry_regiment')
        unit.damage = 2
        compiled = compile_effect('修复 2 点。')
        self.assertIsNotNone(compiled)
        out = compiled['run'](actions, 'self', target=unit)
        self.assertFalse(out['ok'], '有 tottori_regiment 时修复应被禁止')
        self.assertEqual(unit.damage, 2, '伤害不得变化（零改动拒绝）')

    def test_repair_works_without_the_unit(self):
        gs, actions = self._setup(support=['101_infantry_regiment'])
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == '101_infantry_regiment')
        unit.damage = 2
        compiled = compile_effect('修复 2 点。')
        out = compiled['run'](actions, 'self', target=unit)
        self.assertTrue(out['ok'], out)
        self.assertEqual(unit.damage, 0, '无阻断源时应正常修复（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(support=['finnish_boys'], hand=['102nd_rifles'] * 11)
            discarded = actions.deck.end_of_turn_discard('self')
            snaps.append((discarded, len(gs.players['self'].hand)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
