# -*- coding: utf-8 -*-
"""`effects_develop_deck_compile`（编译模板批次 3，task-41）自测。

跑：python -X utf8 tools/sim/test_sim_effects_develop_deck_compile.py
覆盖 10 张卡：`compile_all` 非空（含本层模板）＋ `compile_effect` 胜出＝本层模板 ＋
`semantics_complete` 为 True ＋ `run` 至少可调用一次（真引擎状态、不 play 牌）。
另含：掩码形态、模板名唯一（无 `choice_` 前缀）、近邻不被吞、其他卡不被抢、真实执行读数。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
from actions import Actions  # noqa: E402
from damage import destroy_unit  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_develop_deck_compile as layer  # noqa: E402

FACTS = CardFacts()
CARDS = tuple(spec['card_id'] for spec in layer.SPECS)
BY_CARD = {spec['card_id']: spec for spec in layer.SPECS}
MASKED_CARDS = ('baker_street_irregulars', '27_fsiliers', 'home_defense')


def _text(card_id):
    return FACTS.get(card_id)['effect'].strip()


def _actions(spec=None):
    gs = build_state(FACTS, spec or {'self': {'cp': 20}, 'opp': {'cp': 20}})
    return gs, Actions(gs, RuleRegistry().as_actions_rules())


def _air_card():
    return next(cid for cid in FACTS.catalog.cards
                if FACTS.get(cid)['type'] in ('fighter', 'bomber'))


class CompileTests(unittest.TestCase):
    def test_all_ten_cards_compile_with_this_layer(self):
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                text = _text(card_id)
                plans = effect_lang.compile_all(text)
                self.assertTrue(plans, '%s 的 compile_all 必须非空' % card_id)
                self.assertIn(BY_CARD[card_id]['name'],
                              [plan['name'] for plan in plans])
                chosen = effect_lang.compile_effect(text, FACTS.get(card_id)['type'])
                self.assertIsNotNone(chosen, card_id)
                self.assertEqual(chosen['name'], BY_CARD[card_id]['name'], card_id)

    def test_semantics_complete_and_not_partial(self):
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                entry = FACTS.get(card_id)
                self.assertTrue(effect_lang.semantics_complete(_text(card_id), entry['type']))
                chosen = effect_lang.compile_effect(_text(card_id), entry['type'])
                self.assertFalse(chosen.get('partial'), card_id)

    def test_masked_form_is_also_matched(self):
        for card_id in MASKED_CARDS:
            with self.subTest(card_id=card_id):
                raw = _text(card_id)
                masked = effect_lang.mask_trigger_clauses(raw).strip()
                self.assertNotEqual(masked, raw, '%s 应含触发从句' % card_id)
                names = [plan['name'] for plan in effect_lang.compile_all(masked)]
                self.assertIn(BY_CARD[card_id]['name'], names)

    def test_quoted_grant_cards_match_after_strip(self):
        """colossus／ijn_yamato 的引号授予段被 compile_all 先剥掉 ⇒ 剥后形态也要命中。"""
        for card_id in ('colossus', 'ijn_yamato'):
            with self.subTest(card_id=card_id):
                stripped = effect_lang.strip_granted_abilities(_text(card_id)).strip()
                names = [plan['name'] for plan in effect_lang.compile_all(stripped)]
                self.assertIn(BY_CARD[card_id]['name'], names)
                self.assertIsNotNone(layer.plan(_text(card_id)))

    def test_template_names_unique_and_no_choice_prefix(self):
        all_names = [name for name, _ in effect_lang.PATTERNS]
        for spec in layer.SPECS:
            with self.subTest(template=spec['name']):
                self.assertIn(spec['name'], effect_registry.BY_NAME)
                self.assertEqual(all_names.count(spec['name']), 1)
                self.assertFalse(spec['name'].startswith('choice_'))
        self.assertEqual(len(layer.TEMPLATE_NAMES), 10)

    def test_near_neighbor_texts_are_not_swallowed(self):
        near_misses = (
            '开发 1 张英国特种单位。',                       # baker 的半句
            '移除卡组顶的 1 张空军。',                       # flight 的半句
            '使卡组中的所有奇数花费的德国卡牌获得 -1 花费。',  # front_and_homeland 半句
            '随机将敌方卡组中的 3 张指令的复制洗入友方卡组。',  # colossus 去引号半句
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
                    '28cm_coastal_howitzer': 'cannot_attack_hq'}
        my_names = set(layer.TEMPLATE_NAMES)
        for card_id, template in expected.items():
            if card_id not in FACTS.catalog.cards:
                continue
            with self.subTest(card_id=card_id):
                names = [plan['name'] for plan in effect_lang.compile_all(_text(card_id))]
                self.assertFalse(set(names) & my_names, card_id)
                chosen = effect_lang.compile_effect(_text(card_id), FACTS.get(card_id)['type'])
                self.assertEqual(chosen['name'], template, card_id)


class DevelopDelegateTests(unittest.TestCase):
    def _run(self, card_id, spec):
        gs, actions = _actions(spec)
        plan = effect_lang.compile_effect(_text(card_id), FACTS.get(card_id)['type'])
        return gs, actions, plan['run'](actions, 'self')

    def test_baker_street_irregulars_develops_a_british_special_unit(self):
        gs, _actions_, result = self._run('baker_street_irregulars', {})
        self.assertTrue(result['ok'], result)
        self.assertIn('first', result)
        self.assertEqual(len(gs.players['self'].hand), 1)
        self.assertEqual(FACTS.get(result['first'])['faction'], 'Britain')
        self.assertIn('develop_capture', result['via'])

    def test_bpf_develops_named_then_british_naval(self):
        gs, _a, result = self._run('bpf', {})
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), 2)
        self.assertIn('first', result)
        self.assertIn('second', result)

    def test_the_rock_of_gibraltar_develops_from_both_decks(self):
        deck = ['102nd_rifles', '1_infantry_regiment']
        gs, _a, result = self._run('the_rock_of_gibraltar',
                                   {'self': {'cp': 20, 'deck': deck},
                                    'opp': {'cp': 20, 'deck': deck}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), 2)
        self.assertIn(result['from_enemy'], deck)
        self.assertIn(result['from_own'], deck)

    def test_pilot_escape_develops_main_faction_air_with_cost_mods(self):
        gs, _a, result = self._run('pilot_escape', {'self': {'cp': 20,
                                                             'deck': ['102nd_rifles']},
                                                   'opp': {'cp': 20}})
        self.assertTrue(result['ok'], result)
        developed = gs.find(result['inst'])
        self.assertIsNotNone(developed)
        self.assertIn(FACTS.get(developed.card_id)['type'], ('fighter', 'bomber'))
        self.assertEqual(developed.cost_delta, -1)
        self.assertEqual(developed.action_cost_delta, -1)
        self.assertEqual(developed.current_cost(FACTS, gs=gs),
                         max(0, FACTS.get(developed.card_id)['cost'] - 1 + FACTS.get(developed.card_id)['cost'] * 0))


class DeckTests(unittest.TestCase):
    def test_colossus_delegates_to_copy_family_round2(self):
        orders = [cid for cid in FACTS.catalog.cards if FACTS.get(cid)['type'] == 'order'][:3]
        gs, actions = _actions({'self': {'cp': 20, 'hand': ['colossus']},
                                'opp': {'cp': 20, 'deck': orders}})
        plan = effect_lang.compile_effect(_text('colossus'), 'order')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 3)
        self.assertEqual(len(gs.players['self'].deck), 3)
        self.assertTrue(all(gs.find(inst) is not None for inst in result['copies']))
        self.assertEqual(gs.find(result['copies'][0]).granted_ability_text,
                         ['抽 1 张牌。'])

    def test_flight_to_oblivion_removes_top_air_and_deals_damage(self):
        air = _air_card()
        gs, actions = _actions({'self': {'cp': 20, 'deck': ['1_infantry_regiment', air]},
                                'opp': {'cp': 20, 'support': ['102nd_rifles']}})
        enemy_hq_before = gs.players['opp'].hq
        enemy_unit = gs.players['opp'].units_on_board()[0]
        hp_before = enemy_unit.damage
        plan = effect_lang.compile_effect(_text('flight_to_oblivion'), 'order')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertIsNone(gs.find(result['removed']), '空军已移出对局（removed 区不参与 find）')
        self.assertEqual(len(gs.players['self'].deck), 1)
        self.assertEqual(result['card_id'], air)
        self.assertGreater(enemy_unit.damage + (enemy_hq_before - gs.players['opp'].hq),
                           0, '伤害必须真的落到敌方目标上')

    def test_flight_to_oblivion_refuses_without_air(self):
        gs, actions = _actions({'self': {'cp': 20, 'deck': ['1_infantry_regiment']},
                                'opp': {'cp': 20}})
        plan = effect_lang.compile_effect(_text('flight_to_oblivion'), 'order')
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('没有空军', result['reason'])
        self.assertEqual(len(gs.players['self'].deck), 1, '拒绝时零改动')

    def test_front_and_homeland_discounts_odd_cost_german_cards_in_deck(self):
        def deck_card(*, german, odd):
            return next(cid for cid in FACTS.catalog.cards
                        if FACTS.get(cid)['faction'] == ('Germany' if german else 'Soviet')
                        and FACTS.get(cid)['type'] in ('infantry', 'tank', 'artillery')
                        and type(FACTS.get(cid)['cost']) is int
                        and (FACTS.get(cid)['cost'] % 2 == 1) == odd)
        german_odd = deck_card(german=True, odd=True)
        german_even = deck_card(german=True, odd=False)
        ally_odd = deck_card(german=False, odd=True)
        gs, actions = _actions({'self': {'cp': 20,
                                         'deck': [german_odd, german_even, ally_odd]},
                                'opp': {'cp': 20}})
        plan = effect_lang.compile_effect(_text('front_and_homeland'), 'order')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1, result['discounted'])
        target = gs.find(result['discounted'][0]['inst'])
        self.assertEqual(target.card_id, german_odd)
        self.assertEqual(target.cost_delta, -1, '奇数花费德国牌 -1 花费')
        for inst in gs.players['self'].deck:
            if inst is target:
                continue
            self.assertEqual(inst.cost_delta, 0, '非目标卡零改动（%s）' % inst.card_id)


class SpecialTests(unittest.TestCase):
    def test_27_fsiliers_registers_join_hand_mark(self):
        gs, actions = _actions()
        plan = effect_lang.compile_effect(_text('27_fsiliers'), 'infantry')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['trigger_pending'])
        self.assertEqual(result['registered'], {'cost_delta': -1, 'cost_floor': 1})
        self.assertEqual(len(gs.devdeck_marks), 1)

    def test_home_defense_adds_named_pair_when_hq_low(self):
        gs, actions = _actions()
        gs.players['self'].hq = 10
        plan = effect_lang.compile_effect(_text('home_defense'), 'order')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['cost_override'], 4)
        self.assertEqual(len(result['placed']), 2)
        card_ids = {row['card_id'] for row in result['placed']}
        self.assertEqual(card_ids, {'type_3_chinu', 'aichi_d3a2'})
        for unit in gs.players['self'].units_on_board():
            self.assertIn(unit.card_id, card_ids)

    def test_home_defense_refused_when_hq_high(self):
        gs, actions = _actions()
        gs.players['self'].hq = 20
        plan = effect_lang.compile_effect(_text('home_defense'), 'order')
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('条件不成立', result['reason'])
        self.assertEqual(gs.players['self'].units_on_board(), [])

    def test_ijn_yamato_grants_deathrattle_and_it_fires(self):
        japan = next(cid for cid in FACTS.catalog.cards
                     if FACTS.get(cid)['faction'] == 'Japan'
                     and FACTS.get(cid)['type'] in ('infantry', 'tank', 'artillery'))
        gs, actions = _actions({'self': {'cp': 20, 'support': [japan]},
                                'opp': {'cp': 20}})
        unit = gs.players['self'].units_on_board()[0]
        plan = effect_lang.compile_effect(_text('ijn_yamato'), 'order')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertGreaterEqual(result['count'], 1)
        self.assertIn(unit.inst, result['granted'])
        self.assertIn(unit.inst, gs.granted_deathrattles)
        self.assertTrue(any('亡计' in mark for mark in unit.granted_ability_text))
        hq_before = gs.players['opp'].hq
        destroy_unit(actions, unit, reason='test')
        self.assertEqual(gs.players['opp'].hq, hq_before - 2,
                         '被授予的亡计必须真的对敌方总部造成 2 点伤害')

    def test_run_without_context_is_refused(self):
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                plan = effect_lang.compile_effect(_text(card_id), FACTS.get(card_id)['type'])
                result = plan['run'](None, 'self')
                self.assertFalse(result['ok'])
                self.assertIn('reason', result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
