# -*- coding: utf-8 -*-
"""`effects_copy_batch`（「复制」族批）的正反用例（ITEM-0091，族批 sweep-copy-family）。

证明四件事，每条都能逐卡/逐句核对：
  ① 5 张真实缺口牌编译到本层模板，且**掩码形态**（句首触发从句被换成 `〇`）同样命中；
  ② 整句锚定：没有触发从句的「将 1 个复制加入支援阵线。」、"抽 2 张…"、缺"友方/敌方"、
     没有"随机"、限定词无依据 —— 一律不命中；
  ③ 真实运行：手牌／支援阵线／卡组**真的**出现卡号正确的复制体（不是只编译）；
  ④ 反例：手牌满时如实报 shortfall 且零改动；支援阵线满时不加入；本层没有抢走任何既有牌的模板。

跑：python -X utf8 tools/sim/test_sim_copy_batch.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_registry  # noqa: E402
from actions import Actions  # noqa: E402
from effect_lang import compile_all, compile_effect, mask_trigger_clauses  # noqa: E402
from facts import CardFacts, SUPPORT  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_copy_batch as layer  # noqa: E402

# 本层四条模板（顺序＝declare_priority 的顺序）
TEMPLATES = ('copy_self_to_support', 'copy_last_dead_friendly_to_hand',
             'copy_random_hand_order_into_deck', 'draw_one_unit_then_copy_to_hand')
# 逐模板真实正例（卡号 → 模板）
CARDS = {'60th_infantry_regiment': 'copy_self_to_support',
         'iosef_stalin_ii': 'copy_self_to_support',
         'special_reinforcements': 'copy_last_dead_friendly_to_hand',
         'double_strength': 'copy_random_hand_order_into_deck',
         'parade': 'draw_one_unit_then_copy_to_hand'}
# 本层**不**接的真实缺口牌（复制对象或落点没写在牌文里）
REFUSED_CARDS = ('75th_rifle_regiment', 'agency_africa', 'colossus', 'covert_operation',
                 'fog_of_war', 'meteor', 'qf_40mm_mk_iii', 'retribution_j', 'seac',
                 'second_front', 'sherwood_foresters', '38th_independent', 'uncle_sam',
                 'rescue_mission')
# 既有「复制」牌：本层不得让它们改选模板（改前读数照抄 19 张缺口普查）
EXISTING = {'47th_infantry_regiment_vet': 'copy_self_to_adjacent',
            'm24_chaffee': 'copy_self_to_adjacent',
            'sb2c_helldiver': 'copy_self_to_hand',
            '442nd_infantry_regiment': 'copy_self_to_hand',
            'ju_88_g6': 'copy_killed_to_hand',
            'mother_russia': 'copy_dead_this_turn_to_hand',
            'manpower': 'heal_or_repair',
            '336th_guards_naval': 'select_hand_copy_into_support',
            '179th_tomahawks': 'promote',
            '36th_cavalry': 'self_buff'}
# 合成反例：形状相近但本层必须不命中（每条都写清为什么）
NEGATIVE_TEXTS = (
    ('部署：将 1 个复制加入支援阵线。', '前缀不是触发从句，复制对象说不清'),
    ('将 1 个复制加入支援阵线。', '连触发从句都没有'),
    ('将 2 个复制加入支援阵线。', '复制 2 个：本层只接"1 个复制"'),
    ('亡计：将 1 个本单位的复制加入支援阵线。', '复制体被限定为"本单位的复制"（179th 形状）'),
    ('将上 2 个被消灭的友方单位的复制加入手牌。', '只接"上 1 个"'),
    ('将上 1 个被消灭的苏联单位的复制加入手牌。', '缺"友方/敌方"，阵营说不清'),
    ('将手牌中的 1 张指令的复制洗入卡组。', '缺"随机"：本层不替玩家挑牌'),
    ('随机将手牌中的 1 张单位的复制洗入卡组。', '洗入卡组的复制只接"指令"'),
    ('抽 2 张单位，将 1 张复制加入手牌。', '抽 2 张时"复制哪一张"说不清'),
    ('抽 1 张明牌，将 1 张复制加入手牌。', '限定词"明牌"没有依据（隐藏信息未建模）'),
    ('抽 1 张单位，将 2 张复制加入手牌。', '只接"1 张复制"'),
    ('将 1 个复制加入友方总部相邻处。', '"总部相邻处"未建模（HQ 是标量 player.hq）'),
)
BLANK_UNIT = '1_infantry_regiment'          # 无牌文的单位（避免触发亡计等副作用）
OTHER_BLANK_UNIT = '104th_infantry_regiment'
ORDER_FILLER = 'production_order'           # 指令（手牌填充与"随机复制指令"用）


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def test_real_cards_compile_to_this_layer(self):
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(self.text(card_id), entry['type'])
                self.assertIsNotNone(compiled, self.text(card_id))
                self.assertEqual(compiled['name'], template, self.text(card_id))

    def test_masked_clause_form_is_accepted(self):
        """句首触发从句被掩码成 `〇` 后必须仍命中（`effect_lang._matches` 的硬要求）。"""
        for card_id in ('60th_infantry_regiment', 'iosef_stalin_ii'):
            with self.subTest(card_id=card_id):
                raw = self.text(card_id)
                masked = mask_trigger_clauses(raw)
                self.assertNotEqual(masked, raw, '该牌文应含触发从句')
                self.assertIn('〇', masked)
                self.assertIsNotNone(layer._copy_self_to_support(None, None, masked, None),
                                     masked)
                self.assertEqual(compile_effect(masked)['name'], 'copy_self_to_support', masked)

    def test_self_instance_plan_declares_self(self):
        for card_id in ('60th_infantry_regiment', 'iosef_stalin_ii'):
            with self.subTest(card_id=card_id):
                compiled = compile_effect(self.text(card_id), 'infantry')
                self.assertTrue(compiled['self_instance'], card_id)
                self.assertEqual(compiled['subject'], '本单位', card_id)
                self.assertFalse(compiled['requires_target'], card_id)

    def test_anchored_negatives_stay_unmatched(self):
        for text, why in NEGATIVE_TEXTS:
            with self.subTest(text=text, why=why):
                names = [item['name'] for item in compile_all(text)]
                for template in TEMPLATES:
                    self.assertNotIn(template, names, '%s：%s' % (why, text))

    def test_refused_real_cards_are_not_matched_by_this_layer(self):
        for card_id in REFUSED_CARDS:
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect'] or ''
                names = [item['name'] for item in compile_all(text)]
                for template in TEMPLATES:
                    self.assertNotIn(template, names, '%s：%s' % (card_id, text))

    def test_existing_copy_cards_keep_their_template(self):
        for card_id, template in EXISTING.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(self.text(card_id), entry['type'])
                self.assertIsNotNone(compiled, card_id)
                self.assertEqual(compiled['name'], template, self.text(card_id))


class RegistrationTests(unittest.TestCase):
    def test_layer_module_is_discovered(self):
        state = effect_registry.state()
        self.assertIn('effects_copy_batch', state['discovered_modules'])
        for name in TEMPLATES:
            self.assertIn(name, state['names'], name)
            self.assertIn(name, state['priority_extra'], name)

    def test_layer_does_not_use_declare_priority_head(self):
        """本层只声明自己（`declare_priority`）：头部声明会改动既有层的上位顺序。"""
        self.assertEqual(set(effect_registry.state()['priority_head_declared']),
                         {'select_hand_into_play', 'select_hand_copy_into_support'})


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _actions(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, card_id):
        entry = self.facts.get(card_id)
        return compile_effect(entry['effect'].strip(), entry['type'])

    # ── copy_last_dead_friendly_to_hand（special_reinforcements）─────────
    def test_special_reinforcements_copies_the_last_killed_friendly_unit(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                     'opp': {'cp': 20, 'support': [OTHER_BLANK_UNIT]}})
        from damage import destroy_unit
        friend = gs.players['self'].units_on_board()[0]
        enemy = gs.players['opp'].units_on_board()[0]
        destroy_unit(actions, enemy, reason='test')          # 敌方死亡不该被复制
        self.assertEqual(gs.players['self'].hand, [])
        destroy_unit(actions, friend, reason='test')
        plan = self._plan('special_reinforcements')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1, result)
        self.assertEqual(result['source'], friend.inst, '复制对象＝最近被消灭的**友方**单位')
        hand = gs.players['self'].hand
        self.assertEqual([card.card_id for card in hand], [BLANK_UNIT])
        self.assertEqual(hand[0].zone, 'hand')

    def test_last_killed_lookup_crosses_turns(self):
        """"上 1 个被消灭的"＝账本里最近一笔：下一个回合打出仍然生效（已写进 assumption）。"""
        gs, actions = self._actions({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                     'opp': {'cp': 20}})
        from damage import destroy_unit
        friend = gs.players['self'].units_on_board()[0]
        destroy_unit(actions, friend, reason='test')
        gs.turn += 1
        result = self._plan('special_reinforcements')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1, result)
        self.assertEqual(gs.players['self'].hand[-1].card_id, BLANK_UNIT)

    def test_no_death_record_yields_zero_change(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                     'opp': {'cp': 20}})
        result = self._plan('special_reinforcements')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0, result)
        self.assertEqual(gs.players['self'].hand, [])
        self.assertEqual(actions.mutations, [])

    def test_hand_limit_reports_shortfall_without_mutation(self):
        gs, actions = self._actions(
            {'self': {'cp': 20, 'hand': [ORDER_FILLER] * 9, 'support': [BLANK_UNIT]},
             'opp': {'cp': 20}})
        from damage import destroy_unit
        destroy_unit(actions, gs.players['self'].units_on_board()[0], reason='test')
        writes_before = len(actions.mutations)
        result = self._plan('special_reinforcements')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0, result)
        self.assertEqual(result['shortfall'], 1, '手牌满时必须如实报 shortfall')
        self.assertEqual(len(gs.players['self'].hand), 9)
        self.assertEqual(len(actions.mutations), writes_before,
                         '手牌满时不得留下任何新写记录')

    # ── copy_random_hand_order_into_deck（double_strength）───────────────
    def test_double_strength_shuffles_a_copy_of_a_hand_order_into_deck(self):
        gs, actions = self._actions(
            {'self': {'cp': 20, 'hand': [ORDER_FILLER, BLANK_UNIT],
                      'deck': [BLANK_UNIT] * 3},
             'opp': {'cp': 20}})
        original = next(card for card in gs.players['self'].hand
                        if card.card_id == ORDER_FILLER)
        deck_before = list(gs.players['self'].deck)
        hand_before = list(gs.players['self'].hand)
        result = self._plan('double_strength')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1, result)
        self.assertEqual(result['card_id'], ORDER_FILLER, '只有手牌里的指令会被复制')
        self.assertEqual(result['source'], original.inst)
        self.assertIn(original, gs.players['self'].hand, '原件留在手牌')
        self.assertEqual(len(gs.players['self'].deck), len(deck_before) + 1)
        added = [card for card in gs.players['self'].deck if card not in deck_before]
        self.assertEqual([card.card_id for card in added], [ORDER_FILLER])
        self.assertEqual(added[0].zone, 'deck')
        self.assertEqual([card.inst for card in gs.players['self'].hand],
                         [card.inst for card in hand_before], '手牌内容不变')
        self.assertEqual([m.kind for m in actions.mutations],
                         ['copy_random_hand_order_into_deck'])

    def test_double_strength_without_orders_changes_nothing(self):
        gs, actions = self._actions({'self': {'cp': 20, 'hand': [BLANK_UNIT],
                                             'deck': [BLANK_UNIT]},
                                     'opp': {'cp': 20}})
        deck_before = list(gs.players['self'].deck)
        result = self._plan('double_strength')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0, result)
        self.assertEqual(gs.players['self'].deck, deck_before)
        self.assertEqual(actions.mutations, [])

    def test_double_strength_pick_is_reproducible_with_the_same_seed(self):
        spec = {'self': {'cp': 20, 'hand': [ORDER_FILLER, '10th_recon'],
                         'deck': [BLANK_UNIT] * 2},
                'opp': {'cp': 20}}
        picked = []
        for _ in range(2):
            gs, actions = self._actions(spec)
            result = self._plan('double_strength')['run'](actions, 'self')
            self.assertTrue(result['ok'], result)
            picked.append(result['card_id'])
        self.assertEqual(picked[0], picked[1], '同一 seed／同一初态必须抽到同一张')

    # ── draw_one_unit_then_copy_to_hand（parade）────────────────────────
    def test_parade_draws_a_unit_then_copies_it_into_hand(self):
        gs, actions = self._actions({'self': {'cp': 20, 'deck': [BLANK_UNIT, ORDER_FILLER]},
                                     'opp': {'cp': 20}})
        deck_before = list(gs.players['self'].deck)
        result = self._plan('parade')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], BLANK_UNIT, '限定＝单位：只抽单位')
        self.assertEqual([card.card_id for card in gs.players['self'].hand],
                         [BLANK_UNIT, BLANK_UNIT], '手牌＝抽到的 1 张＋其复制 1 张')
        self.assertEqual(len(gs.players['self'].deck), len(deck_before) - 1)
        self.assertEqual(gs.players['self'].deck[0].card_id, ORDER_FILLER)

    def test_parade_refuses_when_hand_is_full(self):
        gs, actions = self._actions({'self': {'cp': 20, 'hand': [ORDER_FILLER] * 9,
                                              'deck': [BLANK_UNIT]},
                                     'opp': {'cp': 20}})
        deck_before = list(gs.players['self'].deck)
        result = self._plan('parade')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), 9)
        self.assertEqual(gs.players['self'].deck, deck_before, '拒绝时零改动')
        self.assertEqual(actions.mutations, [])

    # ── copy_self_to_support（60th_infantry_regiment / iosef_stalin_ii）──
    def test_self_copy_lands_in_the_support_line(self):
        for card_id in ('60th_infantry_regiment', 'iosef_stalin_ii'):
            with self.subTest(card_id=card_id):
                gs, actions = self._actions({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                             'opp': {'cp': 20}})
                source = gs.players['self'].units_on_board()[0]
                result = self._plan(card_id)['run'](actions, 'self', target=source)
                self.assertTrue(result['ok'], result)
                self.assertEqual(result['card_id'], BLANK_UNIT)
                units = gs.players['self'].units_on_board()
                self.assertEqual(len(units), 2, '支援阵线出现 1 个复制体')
                copy = next(unit for unit in units if unit.inst != source.inst)
                self.assertEqual(copy.card_id, source.card_id)
                self.assertEqual(copy.zone, SUPPORT)
                self.assertEqual(copy.owner, 'self')
                self.assertEqual(copy.deployed_turn, gs.turn, '召唤失调口径')
                self.assertEqual(gs.players['self'].lane(SUPPORT)[result['slot']], copy)
                self.assertEqual([m.kind for m in actions.mutations], ['copy_self_to_support'])

    def test_self_copy_needs_the_self_instance(self):
        gs, actions = self._actions({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                     'opp': {'cp': 20}})
        result = self._plan('60th_infantry_regiment')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('本单位', result['reason'])
        self.assertEqual(len(gs.players['self'].units_on_board()), 1)
        self.assertEqual(actions.mutations, [])

    def test_self_copy_refuses_when_support_is_full(self):
        gs, actions = self._actions(
            {'self': {'cp': 20, 'support': [BLANK_UNIT] * 4}, 'opp': {'cp': 20}})
        source = gs.players['self'].units_on_board()[0]
        result = self._plan('iosef_stalin_ii')['run'](actions, 'self', target=source)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['made'], [], result)
        self.assertEqual(result['not_added'], 1, result)
        self.assertEqual(len(gs.players['self'].units_on_board()), 4, '满员时零改动')
        self.assertEqual(actions.mutations, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
