# -*- coding: utf-8 -*-
"""`effects_transform_batch`（「身份改写／转化」族批）的正反用例（ITEM-0091，sweep-transform）。

证明五件事，每条都能逐卡／逐句核对：
  ① 7 张真实缺口牌编译到本层五条模板，且**掩码形态**（句首触发从句被换成 `〇`）同样命中；
  ② 整句锚定：缺"友方/敌方"、"若…"条件头、尾随子句、目标卡名没写、"变为 2/2"、缺触发头的自指
     —— 一律不命中；本层也没有抢走任何既有牌的模板（逐卡比对）；
  ③ 真实运行：**场上真的换成了目标卡**——新实例 card_id／zone／owner／格位正确、旧实例已离开
     场上并进入 `removed` 区、`gs.log` 有 `convert` 记录；
  ④ 转化口径：逐实例状态（伤害／增益／关键词／行动计数／压制）**不继承**、
     `deployed_turn`＝当前回合、**不发** deploy／离场／亡计事件（依据见层模块 docstring：
     PLAYER-038／PLAYER-045 ＋ 官方百科「换成新的一张卡牌，伤害、花费和其他效果都将重置」）；
  ⑤ 反例：目标不在场／限定不符／卡名不存在／没有死亡记录／目标已是目标卡 → 拒绝或跳过，且零改动。

跑：python -X utf8 tools/sim/test_sim_transform_batch.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_registry  # noqa: E402
from actions import Actions  # noqa: E402
from effect_lang import compile_effect, mask_trigger_clauses  # noqa: E402
from facts import CardFacts, ON_BOARD, REMOVED  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_transform_batch as layer  # noqa: E402

# 本层五条模板（顺序＝declare_priority 的顺序）
TEMPLATES = ('convert_unit_and_adjacent_to_named', 'convert_all_units_to_named',
             'convert_unit_to_last_dead_friendly', 'convert_self_to_named',
             'convert_unit_to_named')
# 逐模板真实正例（卡号 → 模板）
CARDS = {'3rd_carpathian': 'convert_unit_to_named',
         'rout': 'convert_unit_to_named',
         'capitulation': 'convert_all_units_to_named',
         'orp_general_haller': 'convert_unit_and_adjacent_to_named',
         'mosquito_b_mk_iv': 'convert_self_to_named',
         'mosquito_f_mk_ii': 'convert_self_to_named',
         'honorifics': 'convert_unit_to_last_dead_friendly'}
# 本层**不**接的真实卡（每张都写清为什么，见层模块 docstring）
REFUSED_CARDS = {
    '15th_wolves_regiment': '尾随条件从句「若是友方，抽 2 张牌。」且已被既有守卫钉住',
    '108_panzergrenadier': '尾随「，使其撤退」必须一起做，否则半编译',
    '5th_wilno_brigade': '转化后的卡名没写（"1 个单位"）',
    'surveil': '转化后的卡名没写（"1 个单位"）',
    '123s': '"此单位"回指触发主体且要继承其效果，与"重置其他效果"的依据冲突',
    'kv85': '手牌区的转化＋尾随子句',
    '6th_motor_rifles': '卡组里的"2 张牌"是哪两张说不清',
    'semper_fi': '"前 8 张中的 4 张"要选牌，且有未建模的"算作海军"',
    'the_american_guard': '属"选择＋后果"通道族（改选模板会动既有通道层）',
    'happy_time': '选择＋复制＋双转换，属通道族',
    'harass': '随机＋花费相同，抽签细则未核实',
    'jagdpanzer_iv': '随机敌方手牌＋触发未接线',
    'out_with_the_old': '要先触发亡计再转化，本层不做一半',
    'engage_at_range': '"若被返回卡组"的延迟条件未建模',
    'victory_banners': '"此单位"回指＋目标自身是否也重置换新说不清（待规则核实）',
    'sniped': '"变为 2/2"是面板数值，不是换卡',
    'savoia_cavalleria': '"也算作是坦克"是兵种归属，不是换卡',
}
# 既有卡：本层不得让它们改选模板（逐张比对登记的现有模板名）
EXISTING_CARDS = {
    'hms_sceptre': 'countermeasure', 'km_prinz_eugen': 'countermeasure',
    '336th_guards_naval': 'select_hand_copy_into_support',
    'ilyushin_il2': 'select_hand_into_play',
    'special_assignment': 'select_hand_into_play',
}
# 合成反例：形状相近但本层必须不命中（每条都写清为什么）
NEGATIVE_TEXTS = (
    ('将所有单位转换为“溃军”。', '缺"友方/敌方"：谁的单位说不清'),
    ('若前线没有单位，将 1 个友方单位转换为“溃军”。', '条件从句（若…）不是触发头 ⇒ 本层不接受'),
    ('部署：将 1 个友方单位转换为“第 24 乌兰骑兵团”，使其撤退。', '尾随子句 ⇒ 半编译，拒绝'),
    ('将 1 个友方单位转换为 1 个单位。', '转化后的卡名没写在牌文里'),
    ('将 1 个友方单位转换为上 1 个被消灭的敌方单位。', '死亡账本只接"友方"（牌文如此）'),
    ('将 1 个单位和相邻单位转换为“溃军”。', '缺"其"：相邻于谁说不出'),
    ('将本单位转换为“溃军”。', '自指形态缺触发头：什么时候转化说不清'),
    ('将其变为 2/2。', '面板数值不是换卡（别的族）'),
)
BLANK_UNIT = '1_infantry_regiment'          # 无牌文、花费 1（可被"花费不大于 2"命中）
BIG_BLANK_UNIT = '104th_infantry_regiment'  # 无牌文、花费 4（超"花费不大于 2"）
ROUTED = 'routed_troops'                    # 「溃军」（本层转化结果）
UHLANS = 'iron_division'                    # 219 迁移：3rd_carpathian 新文转换为「钢铁师」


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

    def test_the_seven_become_complete_not_partial(self):
        """7 张的触发本来就能归类（分析产物里 exec_state 已归类）⇒ 编译后不得标 partial。"""
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(self.text(card_id), entry['type'])
                self.assertFalse(compiled.get('partial'), compiled.get('partial_reason'))

    def test_masked_clause_form_is_accepted(self):
        """句首触发从句被掩码成 `〇` 后必须仍命中（`effect_lang._matches` 的硬要求）。

        注意：掩码文本上还可能有别的层模板命中（如历史头的宽松模板），所以这里只断言
        **本层模板仍在命中集合里**；原文选中的模板由 `test_real_cards_compile_to_this_layer` 钉住。
        """
        for card_id in ('mosquito_b_mk_iv', 'mosquito_f_mk_ii'):
            with self.subTest(card_id=card_id):
                raw = self.text(card_id)
                masked = mask_trigger_clauses(raw)
                self.assertNotEqual(masked, raw, '该牌文应含触发从句')
                self.assertIn('〇', masked)
                self.assertIsNotNone(layer._convert_self_to_named(None, None, masked, None),
                                     masked)
                names = [item['name'] for item in layer_registry_matches(masked)]
                self.assertIn('convert_self_to_named', names, masked)

    def test_marker_form_self_transform_is_accepted(self):
        """标记型触发头（`部署：`）＋「将本单位转换为“X”。」也能编译（同一自指模板）。"""
        text = '部署：将本单位转换为“溃军”。'
        compiled = compile_effect(text, 'infantry')
        self.assertIsNotNone(compiled, text)
        self.assertEqual(compiled['name'], 'convert_self_to_named', text)

    def test_self_instance_plan_declares_self(self):
        for card_id in ('mosquito_b_mk_iv', 'mosquito_f_mk_ii'):
            with self.subTest(card_id=card_id):
                compiled = compile_effect(self.text(card_id), 'infantry')
                self.assertTrue(compiled['self_instance'], card_id)
                self.assertEqual(compiled['subject'], '本单位', card_id)
                self.assertFalse(compiled['requires_target'], card_id)

    def test_target_plan_declares_target_and_filter(self):
        compiled = compile_effect(self.text('3rd_carpathian'), 'infantry')
        self.assertTrue(compiled['requires_target'])
        self.assertEqual(compiled['side_relative'], '友方')
        self.assertIsNone(compiled['qualifier'].get('qualifier'))
        rout = compile_effect(self.text('rout'), 'order')
        self.assertEqual(rout['qualifier'].get('qualifier'), 'cost_max')
        self.assertEqual(rout['qualifier'].get('qualifier_value'), 2)
        self.assertIsNone(rout['side_relative'], '「1 个单位」没有友/敌字样 ⇒ 不限side')

    def test_targeted_templates_declare_player_target(self):
        """需要目标的三条模板必须声明 `player_target`（既有约定：目标随 deploy／会话事件传来）。"""
        for card_id in ('3rd_carpathian', 'rout', 'orp_general_haller', 'honorifics'):
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(self.text(card_id), entry['type'])
                self.assertTrue(compiled['requires_target'], card_id)
                self.assertTrue(compiled.get('player_target'), card_id)

    def test_anchored_negatives_stay_unmatched(self):
        for text, why in NEGATIVE_TEXTS:
            with self.subTest(text=text, why=why):
                compiled = compile_effect(text)
                self.assertNotIn(compiled['name'] if compiled else None, TEMPLATES,
                                 '%s：%s' % (why, text))

    def test_refused_real_cards_are_not_matched_by_this_layer(self):
        for card_id, why in REFUSED_CARDS.items():
            with self.subTest(card_id=card_id, why=why):
                text = self.text(card_id)
                compiled = compile_effect(text, self.facts.get(card_id)['type'])
                self.assertNotIn(compiled['name'] if compiled else None, TEMPLATES,
                                 '%s：%s' % (card_id, text))

    def test_this_layer_matches_exactly_these_seven_cards(self):
        """**越界守卫**：全池凡含「转换为」的牌文，本层命中的恰好是这 7 张（不多不少）。

        本层五条正则都以「转换为」为骨架 ⇒ 不含该串的牌文不可能命中，按该串预筛是完备的。
        """
        hit = {}
        for card_id in sorted(self.facts.catalog.cards):
            text = self.facts.get(card_id)['effect'] or ''
            if '转换为' not in text:
                continue
            names = [item['name'] for item in layer_registry_matches(text)]
            mine = [name for name in names if name in TEMPLATES]
            if mine:
                hit[card_id] = tuple(mine)
        self.assertEqual(sorted(hit), sorted(CARDS),
                         '本层命中的卡集合变了：多一张/少一张都必须显式更新并说明')
        for card_id, mine in hit.items():
            self.assertEqual(mine, (CARDS[card_id],), card_id)

    def test_existing_cards_keep_their_template(self):
        for card_id, note in EXISTING_CARDS.items():
            with self.subTest(card_id=card_id, note=note):
                entry = self.facts.get(card_id)
                compiled = compile_effect(self.text(card_id), entry['type'])
                name = compiled['name'] if compiled else None
                self.assertNotIn(name, TEMPLATES,
                                 '%s 被本层抢走模板：%s' % (card_id, self.text(card_id)))


def layer_registry_matches(text):
    """跑一遍全部模板并做与 `effect_lang._matches` 相同的守卫（掩码后必须仍命中）。"""
    from effect_lang import _matches
    return _matches(text)


class RegistrationTests(unittest.TestCase):
    def test_layer_module_is_discovered(self):
        state = effect_registry.state()
        self.assertIn('effects_transform_batch', state['discovered_modules'])
        for name in TEMPLATES:
            self.assertIn(name, state['names'], name)
            self.assertIn(name, state['priority_extra'], name)

    def test_layer_does_not_use_declare_priority_head(self):
        """本层只声明自己（`declare_priority`）：头部声明会改动既有层的上位顺序。"""
        declared = set(effect_registry.state()['priority_head_declared'])
        self.assertEqual(declared, {'select_hand_into_play', 'select_hand_copy_into_support'})


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _state(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, card_id):
        entry = self.facts.get(card_id)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def lane_ids(self, gs, side, zone='support'):
        return [inst.card_id if inst is not None else None
                for inst in gs.players[side].lane(zone)]

    # ── convert_unit_to_named（3rd_carpathian / rout）─────────────────────
    def test_3rd_carpathian_converts_a_friendly_unit_in_place(self):
        gs, actions = self._state({'self': {'cp': 20, 'support': [None, BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        target = gs.players['self'].support[1]
        result = self._plan('3rd_carpathian')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], UHLANS)
        self.assertEqual(result['zone'], 'support')
        self.assertEqual(result['slot'], 1, '落在同一卡位')
        new = gs.players['self'].support[1]
        self.assertIsNotNone(new)
        self.assertEqual(new.card_id, UHLANS)
        self.assertEqual(new.zone, 'support')
        self.assertEqual(new.owner, 'self')
        self.assertNotEqual(new.inst, target.inst, '必须是新实例（PLAYER-038）')
        self.assertEqual(new.inst, result['new'])
        self.assertEqual(result['old'], target.inst)
        self.assertEqual(target.zone, REMOVED, '旧实例已离开场上并进入移除区')
        self.assertIsNone(gs.find(target.inst), '旧实例不再位于任何可查区')
        self.assertEqual([m.kind for m in actions.mutations], ['convert'])
        self.assertIn(('convert', 'self', target.inst, BLANK_UNIT, new.inst, UHLANS,
                       'support', 1), gs.log)

    def test_3rd_carpathian_refuses_an_enemy_target(self):
        gs, actions = self._state({'self': {'cp': 20}, 'opp': {'cp': 20, 'support': [BLANK_UNIT]}})
        enemy = gs.players['opp'].support[0]
        result = self._plan('3rd_carpathian')['run'](actions, 'self', target=enemy)
        self.assertFalse(result['ok'], result)
        self.assertEqual(actions.mutations, [])
        self.assertEqual(gs.players['opp'].support[0].card_id, BLANK_UNIT, '零改动')

    def test_3rd_carpathian_without_target_is_refused(self):
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        result = self._plan('3rd_carpathian')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('目标', result['reason'])
        self.assertEqual(actions.mutations, [])

    def test_rout_converts_any_side_unit_of_cost_at_most_two(self):
        gs, actions = self._state({'self': {'cp': 20},
                                   'opp': {'cp': 20, 'support': [BLANK_UNIT]}})
        enemy = gs.players['opp'].support[0]
        result = self._plan('rout')['run'](actions, 'self', target=enemy)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['opp'].support[0].card_id, ROUTED,
                         '「1 个…单位」没有友/敌字样 ⇒ 敌方目标也接')
        self.assertEqual(gs.players['opp'].support[0].owner, 'opp')

    def test_rout_refuses_a_target_over_the_cost_limit(self):
        gs, actions = self._state({'self': {'cp': 20, 'support': [BIG_BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        target = gs.players['self'].support[0]
        result = self._plan('rout')['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'], result)
        self.assertIn('限定', result['reason'])
        self.assertEqual(gs.players['self'].support[0].card_id, BIG_BLANK_UNIT, '零改动')
        self.assertEqual(actions.mutations, [])

    # ── convert_all_units_to_named（capitulation）────────────────────────
    def test_capitulation_converts_all_enemy_units_and_spares_friendlies(self):
        gs, actions = self._state(
            {'self': {'cp': 20, 'support': [BLANK_UNIT]},
             'opp': {'cp': 20, 'support': [BLANK_UNIT, BIG_BLANK_UNIT]}})
        old = [inst.inst for inst in gs.players['opp'].units_on_board()]
        result = self._plan('capitulation')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2, result)
        self.assertEqual(result['skipped'], [])
        self.assertEqual(self.lane_ids(gs, 'opp'), [ROUTED, ROUTED, None, None])
        self.assertEqual(self.lane_ids(gs, 'self'), [BLANK_UNIT, None, None, None],
                         '友方单位不动')
        for inst_id in old:
            self.assertIsNone(gs.find(inst_id), '敌方旧实例都已离开可查区')
        self.assertEqual([m.kind for m in actions.mutations], ['convert', 'convert'])

    def test_capitulation_on_an_empty_board_is_a_zero_change_no_op(self):
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        result = self._plan('capitulation')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0, result)
        self.assertEqual(result['converted'], [])
        self.assertEqual(actions.mutations, [])
        self.assertEqual(self.lane_ids(gs, 'self'), [BLANK_UNIT, None, None, None])

    def test_capitulation_skips_units_that_are_already_the_target_card(self):
        """「转化为自身」是否重置换新说不清 ⇒ 跳过并如实记 `skipped`，**不重置**该实例。"""
        gs, actions = self._state({'self': {'cp': 20},
                                   'opp': {'cp': 20, 'support': [ROUTED, BLANK_UNIT]}})
        already = gs.players['opp'].support[0]
        already.damage = 1
        result = self._plan('capitulation')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1, result)
        self.assertEqual(result['skipped'], [already.inst])
        self.assertIs(gs.players['opp'].support[0], already, '已是的实例保持原样（含伤害）')
        self.assertEqual(already.damage, 1)
        self.assertEqual(gs.players['opp'].support[1].card_id, ROUTED)
        self.assertEqual(len(actions.mutations), 1)

    # ── convert_unit_and_adjacent_to_named（orp_general_haller）──────────
    def test_orp_general_haller_converts_the_target_and_its_neighbours(self):
        gs, actions = self._state(
            {'self': {'cp': 20, 'support': [BLANK_UNIT, BIG_BLANK_UNIT, None, BLANK_UNIT]},
             'opp': {'cp': 20}})
        target = gs.players['self'].support[1]
        result = self._plan('orp_general_haller')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 2, '目标＋左侧紧邻；右侧是空格 ⇒ 不算相邻')
        self.assertEqual(self.lane_ids(gs, 'self'), [ROUTED, ROUTED, None, BLANK_UNIT])

    def test_orp_general_haller_does_not_jump_over_an_empty_cell(self):
        """相邻口径＝紧邻格、不跨空位（所有者裁定 R11）。"""
        gs, actions = self._state(
            {'self': {'cp': 20, 'support': [BLANK_UNIT, None, BIG_BLANK_UNIT]},
             'opp': {'cp': 20}})
        target = gs.players['self'].support[2]
        result = self._plan('orp_general_haller')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 1, result)
        self.assertEqual(self.lane_ids(gs, 'self'), [BLANK_UNIT, None, ROUTED, None])

    # ── convert_self_to_named（mosquito_b_mk_iv / mosquito_f_mk_ii）──────
    def test_mosquito_pair_convert_themselves_in_place(self):
        for card_id, expected in (('mosquito_b_mk_iv', 'mosquito_f_mk_ii'),
                                  ('mosquito_f_mk_ii', 'mosquito_b_mk_iv')):
            with self.subTest(card_id=card_id):
                gs, actions = self._state({'self': {'cp': 20, 'support': [card_id]},
                                           'opp': {'cp': 20}})
                self_inst = gs.players['self'].support[0]
                result = self._plan(card_id)['run'](actions, 'self', target=self_inst)
                self.assertTrue(result['ok'], result)
                self.assertEqual(result['card_id'], expected)
                new = gs.players['self'].support[0]
                self.assertEqual(new.card_id, expected)
                self.assertEqual(new.zone, 'support')
                self.assertEqual(new.owner, 'self')
                self.assertNotEqual(new.inst, self_inst.inst)
                self.assertEqual(self_inst.zone, REMOVED)

    def test_self_transform_without_the_self_instance_is_refused(self):
        gs, actions = self._state({'self': {'cp': 20, 'support': ['mosquito_b_mk_iv']},
                                   'opp': {'cp': 20}})
        result = self._plan('mosquito_b_mk_iv')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('本单位', result['reason'])
        self.assertEqual(gs.players['self'].support[0].card_id, 'mosquito_b_mk_iv', '零改动')
        self.assertEqual(actions.mutations, [])

    # ── convert_unit_to_last_dead_friendly（honorifics）──────────────────
    def test_honorifics_converts_into_the_last_killed_friendly_unit(self):
        from damage import destroy_unit
        gs, actions = self._state(
            {'self': {'cp': 20, 'support': [BLANK_UNIT, BIG_BLANK_UNIT]}, 'opp': {'cp': 20}})
        victim = gs.players['self'].support[0]
        destroy_unit(actions, victim, reason='test')
        target = gs.players['self'].support[1]
        result = self._plan('honorifics')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], BLANK_UNIT, '＝最近一笔友方死亡记录的卡号')
        self.assertEqual(result['source'], victim.inst)
        self.assertEqual(gs.players['self'].support[1].card_id, BLANK_UNIT)
        self.assertEqual(gs.players['self'].support[1].owner, 'self')

    def test_honorifics_takes_the_most_recent_death(self):
        from damage import destroy_unit
        gs, actions = self._state(
            {'self': {'cp': 20, 'support': [None, None, BLANK_UNIT]}, 'opp': {'cp': 20}})
        # 先把两张"待死"单位放上场（用前线避开与目标抢格位）
        gs.players['self'].support[0] = None
        first = gs.new_instance(BLANK_UNIT, 'self', 'support')
        second = gs.new_instance(BIG_BLANK_UNIT, 'self', 'support')
        gs.players['self'].place(first, 'support', 0)
        gs.players['self'].place(second, 'support', 1)
        destroy_unit(actions, first, reason='test')
        destroy_unit(actions, second, reason='test')
        target = gs.players['self'].support[2]
        result = self._plan('honorifics')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], BIG_BLANK_UNIT, '取最近一笔，不是最早一笔')
        self.assertEqual(result['source'], second.inst)

    def test_honorifics_without_any_death_record_refuses(self):
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        target = gs.players['self'].support[0]
        result = self._plan('honorifics')['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'], result)
        self.assertIn('记录', result['reason'])
        self.assertEqual(gs.players['self'].support[0].card_id, BLANK_UNIT, '零改动')
        self.assertEqual(actions.mutations, [])

    def test_honorifics_refuses_an_enemy_target(self):
        gs, actions = self._state({'self': {'cp': 20},
                                   'opp': {'cp': 20, 'support': [BLANK_UNIT]}})
        enemy = gs.players['opp'].support[0]
        result = self._plan('honorifics')['run'](actions, 'self', target=enemy)
        self.assertFalse(result['ok'], result)
        self.assertEqual(actions.mutations, [])

    # ── 转化口径（逐实例状态不继承、不发事件）────────────────────────────
    def test_per_instance_state_does_not_leak_into_the_new_instance(self):
        """PLAYER-038「其本质为一个新单位」＋百科「伤害、花费和其他效果都将重置」。"""
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        old = gs.players['self'].support[0]
        old.damage = 3
        old.attack_delta = 2
        old.defense_delta = 5
        old.action_cost_delta = -1
        old.granted_keywords.add('guard')
        old.action_used = 1
        old.move_used = 1
        old.suppressed = True
        old.pin_expires_turn = 99
        old.deployed_turn = 1
        result = self._plan('3rd_carpathian')['run'](actions, 'self', target=old)
        self.assertTrue(result['ok'], result)
        new = gs.players['self'].support[0]
        self.assertEqual(new.damage, 0, '已受伤害不继承')
        self.assertEqual(new.attack_delta, 0)
        self.assertEqual(new.defense_delta, 0)
        self.assertEqual(new.action_cost_delta, 0)
        self.assertEqual(new.granted_keywords, set())
        self.assertEqual(new.action_used, 0, '行动计数重新开始（PLAYER-038）')
        self.assertEqual(new.move_used, 0)
        self.assertFalse(new.suppressed)
        self.assertIsNone(new.pin_expires_turn)
        self.assertEqual(new.deployed_turn, gs.turn, '新单位＝本回合入场（召唤失调口径，属推定）')

    def test_conversion_dispatches_no_deploy_or_leave_or_death_event(self):
        """既不产入场事件也不产离场/亡计事件（说不清 ⇒ 宁可不触发，只留 convert 日志）。"""
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        target = gs.players['self'].support[0]
        before_log = len(gs.log)
        result = self._plan('3rd_carpathian')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        # goal 第 26 批（Lead 集成）：转换现在会派发**一个** `convert` 事件
        # （「友方转换卡牌时，…」观察者的唯一派发点）⇒ 允许 `event` 日志行；
        # 语义仍是"不发 deploy／离场／亡计／晋升"，见下方断言。
        kinds = [row[0] for row in gs.log[before_log:]]
        self.assertEqual([kind for kind in kinds if kind == 'convert'], ['convert'], kinds)
        self.assertTrue(set(kinds) <= {'convert', 'event'}, kinds)
        self.assertFalse(getattr(gs, 'dead_by_turn', None) or {}, '旧卡不算被消灭')
        self.assertFalse([row for row in gs.log if row[0] in ('deploy', 'destroyed',
                                                              'leave_board', 'promote')])

    def test_unknown_card_name_is_refused_with_zero_change(self):
        text = '将 1 个友方单位转换为“这张卡不存在”。'
        compiled = compile_effect(text, 'infantry')
        self.assertIsNotNone(compiled, text)
        self.assertEqual(compiled['name'], 'convert_unit_to_named')
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        target = gs.players['self'].support[0]
        result = compiled['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'], result)
        self.assertIn('没有', result['reason'])
        self.assertEqual(gs.players['self'].support[0], target, '零改动')
        self.assertEqual(actions.mutations, [])

    def test_non_unit_result_card_is_refused(self):
        """转化结果必须是单位：把场上单位换成一张指令应被拒绝（本层只做"单位→单位"）。"""
        text = '将 1 个友方单位转换为“生产”。'
        compiled = compile_effect(text, 'infantry')
        self.assertIsNotNone(compiled, text)
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        target = gs.players['self'].support[0]
        result = compiled['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'], result)
        self.assertIn('不是单位', result['reason'])
        self.assertEqual(gs.players['self'].support[0], target)
        self.assertEqual(actions.mutations, [])

    def test_off_board_target_is_refused(self):
        gs, actions = self._state({'self': {'cp': 20, 'hand': [BLANK_UNIT]},
                                   'opp': {'cp': 20}})
        in_hand = gs.players['self'].hand[0]
        result = self._plan('3rd_carpathian')['run'](actions, 'self', target=in_hand)
        self.assertFalse(result['ok'], result)
        self.assertIn('不在场上', result['reason'])
        self.assertEqual(gs.players['self'].hand[0], in_hand)
        self.assertEqual(actions.mutations, [])

    # ── 走**真实入口**（部署动作／指令动作），不只手调模板 ────────────────
    def test_3rd_carpathian_via_the_real_deploy_action(self):
        """`部署：` 的 `player_target` 通路：目标随 `deploy` 事件传进来，场上真的换成新卡。"""
        gs, actions = self._state(
            {'self': {'cp': 20, 'hand': ['3rd_carpathian'], 'support': [BLANK_UNIT]},
             'opp': {'cp': 20}})
        victim = gs.players['self'].support[0]
        inst = gs.players['self'].hand[0]
        result = actions.deploy('self', inst, target=victim)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        records = [row for row in getattr(gs, 'deploy_triggers', []) or []
                   if row['card_id'] == '3rd_carpathian']
        self.assertTrue(records, '部署效果必须有执行记录')
        self.assertEqual(records[0]['template'], 'convert_unit_to_named')
        self.assertTrue((records[0]['result'] or {}).get('ok'), records[0]['result'])
        lane = self.lane_ids(gs, 'self')
        self.assertEqual(lane.count(UHLANS), 1, lane)
        self.assertEqual(lane.count(BLANK_UNIT), 0, lane)
        self.assertIsNone(gs.find(victim.inst), '旧实例已离开可查区')

    def test_rout_via_the_real_order_action(self):
        """指令通路：`play_order(target=…)` 直接把敌方便宜单位换成“溃军”。"""
        gs, actions = self._state({'self': {'cp': 20, 'hand': ['rout']},
                                   'opp': {'cp': 20, 'support': [BLANK_UNIT]}})
        order = gs.players['self'].hand[0]
        enemy = gs.players['opp'].support[0]
        result = actions.play_order('self', order, target=enemy)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['opp'].support[0].card_id, ROUTED)
        self.assertIsNone(gs.find(enemy.inst))
        self.assertTrue(any(row[0] == 'convert' for row in gs.log), gs.log[-5:])


if __name__ == '__main__':
    unittest.main(verbosity=2)
