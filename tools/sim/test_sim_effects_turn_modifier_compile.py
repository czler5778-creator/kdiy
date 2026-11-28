# -*- coding: utf-8 -*-
"""`effects_turn_modifier_compile`（编译模板批次 2，task-40）自测。

跑：python -X utf8 tools/sim/test_sim_effects_turn_modifier_compile.py

覆盖 11 张卡：`compile_all` 非空（含本层模板）＋ `semantics_complete` 为 True ＋
`compile_effect` 胜出模板＝本层模板 ＋ `run` 可调用一次（真引擎状态，不必 play 牌）。
另含：掩码形态命中、模板名唯一、近邻文本不命中、其他卡不被抢、账本刷新/过期。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_turn_modifier_compile as layer  # noqa: E402

FACTS = CardFacts()
CARDS = tuple(spec['card_id'] for spec in layer.SPECS)
BY_CARD = {spec['card_id']: spec for spec in layer.SPECS}
# 应被掩码的卡（句首「若…」从句）：原文与掩码两种形态都要能命中
MASKED_CARDS = ('out_of_the_sun', '35th_rifle_regiment')


def _text(card_id):
    return FACTS.get(card_id)['effect'].strip()


def _actions(spec=None):
    gs = build_state(FACTS, spec or {'self': {'cp': 20}, 'opp': {'cp': 20}})
    return gs, Actions(gs, RuleRegistry().as_actions_rules())


class CompileTests(unittest.TestCase):
    def test_all_eleven_cards_compile_with_this_layer(self):
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                text = _text(card_id)
                entry = FACTS.get(card_id)
                plans = effect_lang.compile_all(text)
                self.assertTrue(plans, '%s 的 compile_all 必须非空' % card_id)
                names = [plan['name'] for plan in plans]
                self.assertIn(BY_CARD[card_id]['name'], names)
                chosen = effect_lang.compile_effect(text, entry['type'])
                self.assertIsNotNone(chosen, card_id)
                self.assertEqual(chosen['name'], BY_CARD[card_id]['name'], card_id)

    def test_semantics_complete_is_true(self):
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                entry = FACTS.get(card_id)
                self.assertTrue(effect_lang.semantics_complete(_text(card_id), entry['type']),
                                '%s 必须 semantics_complete' % card_id)
                partial = effect_lang.compile_effect(_text(card_id), entry['type'])
                self.assertFalse(partial.get('partial'), card_id)

    def test_masked_form_is_also_matched(self):
        for card_id in MASKED_CARDS:
            with self.subTest(card_id=card_id):
                raw = _text(card_id)
                masked = effect_lang.mask_trigger_clauses(raw).strip()
                self.assertNotEqual(masked, raw, '%s 应含句首条件从句' % card_id)
                names = [plan['name'] for plan in effect_lang.compile_all(masked)]
                self.assertIn(BY_CARD[card_id]['name'], names)

    def test_identity_masked_cards_accept_raw_text(self):
        for card_id in CARDS:
            if card_id in MASKED_CARDS:
                continue
            with self.subTest(card_id=card_id):
                raw = _text(card_id)
                self.assertEqual(effect_lang.mask_trigger_clauses(raw).strip(), raw)
                names = [plan['name'] for plan in effect_lang.compile_all(raw)]
                self.assertIn(BY_CARD[card_id]['name'], names)

    def test_template_names_are_unique_and_registered_once(self):
        all_names = [name for name, _ in effect_lang.PATTERNS]
        for spec in layer.SPECS:
            with self.subTest(template=spec['name']):
                self.assertIn(spec['name'], effect_registry.BY_NAME)
                self.assertEqual(all_names.count(spec['name']), 1,
                                 '模板名必须唯一：%s' % spec['name'])
        self.assertEqual(len(layer.TEMPLATE_NAMES), 11)

    def test_near_neighbor_texts_are_not_swallowed(self):
        near_misses = (
            '使所有友方日本单位具有 +1 攻击力。',          # for_the_emperor 的片段（缺后半句）
            '本回合，友方单位部署时，移至前线',            # 缺句号（非整卡文本）
            '所有单位造成的对战伤害为 1。',                # desert_raid 的部分文本
            '本回合，友方德国单位部署时，使其获得 +2-1。抽 1 张牌。',  # 同前缀＋尾句
            '抽 1 张牌。',
            '',
        )
        my_names = set(layer.TEMPLATE_NAMES)
        for text in near_misses:
            with self.subTest(text=text):
                names = {plan['name'] for plan in effect_lang.compile_all(text)}
                self.assertFalse(names & my_names, text)

    def test_unrelated_cards_keep_their_templates(self):
        expected = {'tiger_ih': 'restriction_standing_marker',
                    'rout': 'convert_unit_to_named',
                    'mother_russia': 'copy_dead_this_turn_to_hand',
                    '28cm_coastal_howitzer': 'cannot_attack_hq'}
        my_names = set(layer.TEMPLATE_NAMES)
        for card_id, template in expected.items():
            if card_id not in FACTS.catalog.cards:
                continue
            with self.subTest(card_id=card_id):
                text = _text(card_id)
                names = [plan['name'] for plan in effect_lang.compile_all(text)]
                self.assertFalse(set(names) & my_names, card_id)
                chosen = effect_lang.compile_effect(text, FACTS.get(card_id)['type'])
                self.assertEqual(chosen['name'], template, card_id)


class RunTests(unittest.TestCase):
    def test_every_card_run_is_callable_and_registers_marks(self):
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                gs, actions = _actions()
                plan = effect_lang.compile_effect(_text(card_id), FACTS.get(card_id)['type'])
                result = plan['run'](actions, 'self')
                self.assertIn('ok', result)
                self.assertTrue(result['ok'], result)
                self.assertEqual(result['card_id'], card_id)
                self.assertEqual(result['ledger'], 'gs.turnmod_marks')
                self.assertEqual(len(gs.turnmod_marks), 1)
                self.assertTrue(gs.turnmod_marks[0]['marks'], '必须如实返回已登记标记')
                self.assertTrue(any(row[0] == 'turnmod_register' for row in gs.log))

    def test_second_call_same_turn_refreshes_without_stacking(self):
        gs, actions = _actions()
        plan = effect_lang.compile_effect(_text('snowstorm'), 'order')
        first = plan['run'](actions, 'self')
        second = plan['run'](actions, 'self')
        self.assertTrue(first['ok'] and second['ok'])
        self.assertFalse(first['refreshed'])
        self.assertTrue(second['refreshed'], '同卡同方同回合重复登记＝刷新')
        self.assertEqual(len(gs.turnmod_marks), 1, '不叠加')

    def test_timed_cards_also_use_the_timed_restriction_channel(self):
        for card_id in ('desert_raid', 'snowstorm', 'grim_day', 'for_the_emperor',
                        '35th_rifle_regiment'):
            with self.subTest(card_id=card_id):
                gs, actions = _actions()
                plan = effect_lang.compile_effect(_text(card_id), FACTS.get(card_id)['type'])
                result = plan['run'](actions, 'self')
                self.assertTrue(result['timed_registered'], result)
                self.assertGreaterEqual(result['timed_entries'], 1)
                self.assertTrue(getattr(gs, 'timed_restrictions', None))
                self.assertEqual(result['window'], 'ledger_only')

    def test_run_without_context_is_refused(self):
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                plan = effect_lang.compile_effect(_text(card_id), FACTS.get(card_id)['type'])
                result = plan['run'](None, 'self')
                self.assertFalse(result['ok'])
                self.assertIn('reason', result)

    def test_marks_expire_by_duration(self):
        gs, actions = _actions()
        for card_id in ('snowstorm', 'out_of_the_sun'):
            plan = effect_lang.compile_effect(_text(card_id), FACTS.get(card_id)['type'])
            self.assertTrue(plan['run'](actions, 'self')['ok'])
        gs.turn += 1
        expired = layer.expire_turnmod_marks(gs)
        expired_cards = {row['card_id'] for row in expired}
        self.assertIn('snowstorm', expired_cards, '「直到下个友方回合开始」跨回合即过期')
        self.assertNotIn('out_of_the_sun', expired_cards, '牌文未写时限 ⇒ 不回收')
        self.assertEqual([row['card_id'] for row in gs.turnmod_marks], ['out_of_the_sun'])

    def test_mark_active_query(self):
        gs, actions = _actions()
        plan = effect_lang.compile_effect(_text('snowstorm'), 'order')
        plan['run'](actions, 'self')
        self.assertEqual(layer.mark_active(gs, 'self', 'turnmod_op_cost_set'), 4)
        self.assertIsNone(layer.mark_active(gs, 'self', 'turnmod_not_a_key'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
