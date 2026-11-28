# -*- coding: utf-8 -*-
"""`effects_permission_batch2`（「权限／限制位」族批第 2 片）的正反用例（ITEM-0091）。

证明五件事：
  ① 2 张真实牌编译到本层两条模板（`jungle_fever` 改前整卡 `unmatched`、
     `forced_surrender` 改前胜出模板＝`suppress` ⇒ 第二句被静默丢掉），掩码形态同样命中；
  ② 越界守卫：全池命中本层模板的**恰好**这 2 张；既有牌一张都没改选模板；
  ③ 限制**真的**在消费点生效：`Movement.can_act` 因压制拒绝行动；`expire_pin` 因期限 +1
     而在原到期回合**不**解除、在下一回合才解除；
  ④ 临时攻击力走 `temporary_buffs` 账并在回合结束复原（`expire_temporary_buffs`）；
  ⑤ 反例：缺目标／目标不在场／异常实例（无期限字段）／未攻击筛选以外的写法 → 拒绝或跳过，
     且零改动；本层**不接**的族内牌（无消费者的 flag、引号授予、被既有 pin 冻结的卡）逐条钉住。
另附**消费者普查回归**：`FLAG_CONSUMERS` 里每个 flag 都要能在引擎里找到读取方，
`UNCONSUMED_FLAGS` 里的每个都要在源码里查不到读取方（这是本批"拒绝"的依据）。

跑：python -X utf8 tools/sim/test_sim_permission_batch2.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import effect_registry  # noqa: E402
import effects_restriction_conjunction as restrictions  # noqa: E402
import grant_consumer_audit  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts, ON_BOARD  # noqa: E402
from movement import Movement  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_permission_batch2 as layer  # noqa: E402

TEMPLATES = layer.TEMPLATES
CARDS = {'jungle_fever': 'temp_all_attack_then_suppress_unattacked',
         'forced_surrender': 'suppress_target_and_extend_pinned'}
# 本层**不**接的真实族内牌（每张一句为什么；完整理由见层模块 docstring）。
REFUSED_CARDS = {
    # 引号授予句：编译第一步就被 strip_granted_abilities 剥掉，模板永远收不到
    'maginot_line': '限制写在引号授予里（strip 后模板收不到）',
    'on_the_horizon': '限制写在引号授予里（strip 后模板收不到）',
    'hel': '引号里是总部免疫＋带引号卡名筛选（strip 后模板收不到）',
    # 只有引号"忽略"、"忽略"要压过牌文回退 ⇒ 需改 combat.attack（共享）
    'nara_regiment': '群体"忽略"要压过 has_restriction 的牌文回退（共享文件）',
    # 既有测试把选中模板冻结成历史 draw ⇒ 本层不抢
    'rally': '选中模板被既有测试冻结为历史 draw（不抢历史优先级）',
    # 含 若/如果/否则 的指令被 actions._UNMODELED_COND_RE fail-closed，模板名不在共享白名单里
    'sally': '「若是…」被 play_order 的未建模条件守卫挡下（共享白名单）',
    'desert_push': '「若其被压制」同上（共享白名单）',
    'recuperation': '「若其被压制」同上（共享白名单）',
    # 触发/事件钩子缺消费点
    '79th_infantry_regiment': '触发＝「友方使用晴天牌时」；played_card_program 把晴天列为 unsupported_filter',
    'creeping_barrage': '「压制移除时」没有派生事件',
    'exhaust_all_options': '「压制下回合部署或加入的敌方单位」缺部署钩子',
    'wirbelwind': '缺"进入战场"事件消费点',
    # flag 在引擎里没有消费者
    'tottori_regiment': '「无法被修复」没有禁疗消费者',
    'f1m2_pete': '「无法被陆军攻击」没有消费者',
    'c6n_saiun': '「无法被陆军攻击」没有消费者',
    'mud': '「无法攻击」没有消费者',
    'no_3_commando': '「无法攻击」没有消费者',
    't3485_1945': '「无法失去冲击」没有消费者',
    'black_prince': '阵线动态上限没有消费者（且第一句未建模）',
    'national_fire_service': '总部伤害"每次至多 1"没有消费者',
    'u48': '玩家级 AddGameplayRestriction 没有消费者',
    '14_panzergrenadier_vet': '"被压制的单位可以行动"要改 Movement.can_act（共享文件）',
}
# 合成反例
NEGATIVE_TEXTS = (
    ('本回合，使所有单位获得 +3 攻击力。', '只有前句：整句锚定后不命中'),
    ('压制未攻击的友方单位。', '只有后句：整句锚定后不命中'),
    ('本回合，使所有单位获得 +3 攻击力。压制已攻击的友方单位。', '筛选词只接"未攻击的"'),
    ('本回合，使所有单位获得 +3 攻击力。压制未攻击的友方陆军。', '筛选词里多出兵种词，不在表内'),
    ('本回合，使所有单位获得 -3 攻击力。压制未攻击的友方单位。', '只接 +N（负号是另一种写法）'),
    ('压制 1 个单位。', '只有前句：整句锚定后不命中'),
    ('所有被压制的敌方单位额外压制一回合。', '只有后句：整句锚定后不命中'),
    ('压制 1 个单位。所有被压制的敌方单位额外压制二回合。', '只接"一回合"'),
    ('压制 2 个单位。所有被压制的敌方单位额外压制一回合。', '只接"1 个单位"'),
)
BLANK_UNIT = '1_infantry_regiment'          # 无牌文步兵
OTHER_BLANK_UNIT = '104th_infantry_regiment'
THIRD_BLANK_UNIT = '2nd_parachute'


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
                compiled = effect_lang.compile_effect(self.text(card_id), entry['type'])
                self.assertIsNotNone(compiled, self.text(card_id))
                self.assertEqual(compiled['name'], template, self.text(card_id))

    def test_both_are_complete_not_partial(self):
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = effect_lang.compile_effect(self.text(card_id), entry['type'])
                self.assertFalse(compiled.get('partial'), compiled.get('partial_reason'))

    def test_masked_form_still_matches(self):
        """`_matches` 要求掩码后仍命中（本仓库最常见返工点）。"""
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                text = self.text(card_id)
                masked = effect_lang.mask_trigger_clauses(text)
                names = [item['name'] for item in effect_lang.compile_all(masked)]
                self.assertIn(template, names, masked)
                entry = self.facts.get(card_id)
                self.assertEqual(effect_lang.compile_effect(masked, entry['type'])['name'],
                                 template, masked)

    def test_plan_declares_its_shape(self):
        compiled = effect_lang.compile_effect(self.text('jungle_fever'), 'order')
        self.assertEqual(compiled['attack'], 3)
        self.assertEqual(compiled['state_filter'], '未攻击的')
        self.assertFalse(compiled['requires_target'])
        extend = effect_lang.compile_effect(self.text('forced_surrender'), 'order')
        self.assertTrue(extend['requires_target'])
        self.assertTrue(extend.get('player_target'))
        self.assertEqual(extend['state_filter'], '被压制的')

    def test_synthetic_negatives_stay_unmatched(self):
        for text, why in NEGATIVE_TEXTS:
            with self.subTest(text=text, why=why):
                names = [item['name'] for item in effect_lang.compile_all(text)]
                for template in TEMPLATES:
                    self.assertNotIn(template, names, '%s：%s' % (why, text))

    def test_refused_real_cards_are_not_matched_by_this_layer(self):
        for card_id, why in REFUSED_CARDS.items():
            with self.subTest(card_id=card_id, why=why):
                text = self.facts.get(card_id)['effect'] or ''
                names = [item['name'] for item in effect_lang.compile_all(text)]
                for template in TEMPLATES:
                    self.assertNotIn(template, names, '%s：%s' % (card_id, text))

    def test_this_layer_matches_exactly_these_two_cards(self):
        """**越界守卫**：全池命中本层模板的恰好是这 2 张（其它族层/既有模板一张都不许被抢）。"""
        hit = {}
        for card_id in sorted(self.facts.catalog.cards):
            text = self.facts.get(card_id)['effect'] or ''
            if not text.strip():
                continue
            names = [item['name'] for item in effect_lang.compile_all(text)]
            mine = [name for name in names if name in TEMPLATES]
            if mine:
                hit[card_id] = tuple(mine)
        self.assertEqual(sorted(hit), sorted(CARDS),
                         '本层命中的卡集合变了：多一张/少一张都必须显式更新并说明')
        for card_id, mine in hit.items():
            self.assertEqual(mine, (CARDS[card_id],), card_id)


class ConsumerInventoryTests(unittest.TestCase):
    """本批"只接有消费者的 flag"这一纪律的回归：普查表必须与引擎源码一致。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_every_claimed_flag_has_a_read_path_in_the_engine(self):
        for flag, consumer, _note in layer.FLAG_CONSUMERS:
            with self.subTest(flag=flag, consumer=consumer):
                self.assertIn(flag, restrictions.CONTINUATION_FORMS,
                              'has_restriction 必须认识该 flag（牌文回退形）')
                # 牌文回退真的生效：把 flag 写进实例牌文 → has_restriction 为真
                gs = build_state(self.facts, {'self': {'support': [BLANK_UNIT]}, 'opp': {}})
                inst = gs.players['self'].support[0]
                gs.facts._cache[inst.card_id] = dict(self.facts.get(inst.card_id),
                                                     effect='%s。' % flag)
                try:
                    self.assertTrue(restrictions.has_restriction(gs, inst, flag), flag)
                finally:
                    self.facts._cache.pop(inst.card_id, None)

    def test_audited_contracts_cover_the_three_source_checked_flags(self):
        """`grant_consumer_audit.CONTRACTS` 是源码 AST 自检的真源：三条必须都在表里。"""
        for flag in ('无法撤退', '无法被抑制', '无法攻击敌方总部'):
            with self.subTest(flag=flag):
                self.assertIn(flag, grant_consumer_audit.CONTRACTS, flag)
        self.assertEqual(grant_consumer_audit.RESTRICTION_ENTRY, 'has_restriction')

    def test_unconsumed_flags_have_no_read_path(self):
        """没有消费者的限制词：既不在统一入口的 flag 表里，也不在 AST 契约表里。"""
        for flag in layer.UNCONSUMED_FLAGS:
            with self.subTest(flag=flag):
                self.assertNotIn(flag, restrictions.CONTINUATION_FORMS, flag)
                self.assertNotIn(flag, grant_consumer_audit.CONTRACTS, flag)


class RegistrationTests(unittest.TestCase):
    def test_layer_module_is_discovered(self):
        state = effect_registry.state()
        self.assertIn('effects_permission_batch2', state['discovered_modules'])
        for name in TEMPLATES:
            self.assertIn(name, state['names'], name)
            self.assertIn(name, state['priority_extra'], name)

    def test_templates_are_declared_whole_sentence(self):
        self.assertTrue(set(TEMPLATES) <= set(effect_registry.combined_claimed()),
                        '整句锚定的模板必须声明 declare_combined，否则历史头会只结算前半句')

    def test_layer_does_not_use_declare_priority_head(self):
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
        return effect_lang.compile_effect(entry['effect'].strip(), entry['type'])

    # ── ① temp_all_attack_then_suppress_unattacked（jungle_fever）──────────
    def test_jungle_fever_buffs_both_sides_and_suppresses_unattacked_friendlies(self):
        gs, actions = self._state(
            {'self': {'cp': 20, 'support': [BLANK_UNIT, OTHER_BLANK_UNIT]},
             'opp': {'cp': 20, 'support': [THIRD_BLANK_UNIT]}})
        attacked = gs.players['self'].support[1]
        attacked.attack_used = 1                     # 本回合已攻击 ⇒ 不该被压制
        result = self._plan('jungle_fever')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['buffed_count'], 3, '「所有单位」含双方（裁定 R3）')
        self.assertEqual(result['suppressed_count'], 1, result)
        self.assertEqual(result['skipped_attacked'], [attacked.inst])
        for side in ('self', 'opp'):
            for inst in gs.players[side].units_on_board():
                self.assertEqual(inst.attack_delta, 3, (side, inst.inst))
                self.assertEqual(inst.temporary_buffs, [(gs.turn, 3, 0)], inst.inst)
        self.assertTrue(gs.players['self'].support[0].suppressed, '未攻击的友方被压制')
        self.assertFalse(attacked.suppressed, '已攻击的友方不得被压制')
        self.assertFalse(gs.players['opp'].support[0].suppressed, '敌方单位不得被压制')
        self.assertEqual([m.kind for m in actions.mutations],
                         ['attack_delta', 'attack_delta', 'attack_delta', 'suppress'])
        self.assertIn(('suppress', gs.players['self'].support[0].inst), gs.log)

    def test_jungle_fever_temporary_buff_expires_at_turn_end(self):
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]}, 'opp': {}})
        self._plan('jungle_fever')['run'](actions, 'self')
        unit = gs.players['self'].support[0]
        self.assertEqual(unit.attack_delta, 3)
        unit.expire_temporary_buffs(gs.turn)          # turn_flow.end 的调用口径
        self.assertEqual(unit.attack_delta, 0, '本回合的临时攻击力必须在回合结束复原')
        self.assertEqual(unit.temporary_buffs, [])

    def test_jungle_fever_suppression_is_consumed_by_movement(self):
        """限制**真的**在消费点生效：被压制的单位不能再行动（`Movement.can_act`）。"""
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]}, 'opp': {}})
        unit = gs.players['self'].support[0]
        self.assertTrue(Movement(actions).can_act(unit)[0], '夹具前提：压制前可以行动')
        self._plan('jungle_fever')['run'](actions, 'self')
        allowed, reason = Movement(actions).can_act(unit)
        self.assertFalse(allowed, reason)
        self.assertIn('压制', reason)

    def test_jungle_fever_synthetic_enemy_variant(self):
        """同一形状的对称写法（卡池暂无此牌）：归属词换成敌方时行为对称。"""
        text = '本回合，使所有单位获得 +2 攻击力。压制未攻击的敌方单位。'
        compiled = effect_lang.compile_effect(text, 'order')
        self.assertIsNotNone(compiled, text)
        self.assertEqual(compiled['name'], 'temp_all_attack_then_suppress_unattacked')
        gs, actions = self._state({'self': {'cp': 20, 'support': [BLANK_UNIT]},
                                   'opp': {'cp': 20, 'support': [THIRD_BLANK_UNIT]}})
        result = compiled['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertTrue(gs.players['opp'].support[0].suppressed)
        self.assertFalse(gs.players['self'].support[0].suppressed)

    def test_jungle_fever_on_an_empty_board_is_a_zero_change_no_op(self):
        gs, actions = self._state({'self': {'cp': 20}, 'opp': {'cp': 20}})
        result = self._plan('jungle_fever')['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual((result['buffed_count'], result['suppressed_count']), (0, 0))
        self.assertEqual(actions.mutations, [])

    # ── ② suppress_target_and_extend_pinned（forced_surrender）────────────
    def test_forced_surrender_suppresses_target_and_extends_pinned_enemies(self):
        gs, actions = self._state(
            {'self': {'cp': 20, 'support': [BLANK_UNIT]},
             'opp': {'cp': 20, 'support': [BLANK_UNIT, OTHER_BLANK_UNIT]}})
        chosen = gs.players['opp'].support[0]
        already = gs.players['opp'].support[1]
        already.pin(gs)                               # 打出前就已被压制
        expires_before = already.pin_expires_turn
        friend = gs.players['self'].support[0]
        friend.pin(gs)                                # 友方即便被压制也不该被延长（牌文写"敌方"）
        friend_expires = friend.pin_expires_turn
        result = self._plan('forced_surrender')['run'](actions, 'self', target=chosen)
        self.assertTrue(result['ok'], result)
        self.assertTrue(chosen.suppressed, '玩家选定的目标被压制')
        self.assertEqual(result['extended'], [already.inst], result)
        self.assertEqual(already.pin_expires_turn, expires_before + 1, '期限 +1 回合')
        self.assertEqual(friend.pin_expires_turn, friend_expires, '友方单位不被延长')
        self.assertEqual(result['suppressed'], [chosen.inst])
        self.assertEqual([m.kind for m in actions.mutations], ['suppress', 'extend_pin'])
        self.assertIn(('extend_pin', already.inst, expires_before + 1), gs.log)

    def test_forced_surrender_extension_is_consumed_by_expire_pin(self):
        """期限 +1 **真的**在消费点生效：原到期回合不解除，下一回合才解除。"""
        gs, actions = self._state(
            {'self': {'cp': 20},
             'opp': {'cp': 20, 'support': [BLANK_UNIT, OTHER_BLANK_UNIT]}})
        chosen = gs.players['opp'].support[0]
        pinned = gs.players['opp'].support[1]
        pinned.pin(gs)
        before = pinned.pin_expires_turn
        self._plan('forced_surrender')['run'](actions, 'self', target=chosen)
        self.assertEqual(pinned.pin_expires_turn, before + 1, '被取集合里的单位期限 +1')
        self.assertFalse(pinned.expire_pin(before), '原到期回合：因 +1 而不解除')
        self.assertTrue(pinned.suppressed)
        self.assertTrue(pinned.expire_pin(before + 1), '+1 之后才解除')
        self.assertFalse(pinned.suppressed)

    def test_forced_surrender_skips_instances_without_an_expiry_field(self):
        gs, actions = self._state({'self': {'cp': 20},
                                   'opp': {'cp': 20, 'support': [BLANK_UNIT, OTHER_BLANK_UNIT]}})
        chosen = gs.players['opp'].support[0]
        odd = gs.players['opp'].support[1]
        odd.suppressed = True                        # 有压制标记但没有期限字段（异常实例）
        odd.pin_expires_turn = None
        result = self._plan('forced_surrender')['run'](actions, 'self', target=chosen)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['extended'], [])
        self.assertEqual(result['skipped_no_expiry'], [odd.inst])
        self.assertIsNone(odd.pin_expires_turn, '异常实例只跳过，不猜期限')
        self.assertTrue(odd.suppressed, '跳过＝一个字段都不动（压制标记保持原样）')

    def test_forced_surrender_without_target_refuses_with_zero_change(self):
        gs, actions = self._state({'self': {'cp': 20},
                                   'opp': {'cp': 20, 'support': [BLANK_UNIT]}})
        other = gs.players['opp'].support[0]
        other.pin(gs)
        expires = other.pin_expires_turn
        result = self._plan('forced_surrender')['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('目标', result['reason'])
        self.assertEqual(other.pin_expires_turn, expires, '零改动')
        self.assertEqual(actions.mutations, [])

    def test_forced_surrender_refuses_an_off_board_target(self):
        gs, actions = self._state({'self': {'cp': 20, 'hand': [BLANK_UNIT]},
                                   'opp': {'cp': 20, 'support': [OTHER_BLANK_UNIT]}})
        other = gs.players['opp'].support[0]
        other.pin(gs)
        expires = other.pin_expires_turn
        in_hand = gs.players['self'].hand[0]
        result = self._plan('forced_surrender')['run'](actions, 'self', target=in_hand)
        self.assertFalse(result['ok'], result)
        self.assertIn('不在场上', result['reason'])
        self.assertEqual(other.pin_expires_turn, expires, '零改动')
        self.assertEqual(actions.mutations, [])

    def test_target_must_be_in_the_on_board_vocabulary(self):
        self.assertIn('support', ON_BOARD)
        self.assertIn('frontline', ON_BOARD)


if __name__ == '__main__':
    unittest.main(verbosity=2)
