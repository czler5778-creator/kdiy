# -*- coding: utf-8 -*-
"""`head_plans_combat`（P2 head 族 F：战斗/受伤类触发头）的正反用例
（ITEM-0091 轮 262 worker F，共享任务 task-6）。

覆盖：
  ① 计划器：4 类头的真实卡逐个 pin（`su85`／`avro_anson`／`ki51_sonia`／`beaufighter_tf_mk_x`／
     `p40_k`／`stz5_katyusha`），既有同族头（④ 攻击敌方总部时/后、对战伤害、被攻击）**委派一致**；
  ② **真实战斗路径**（`Combat.attack`，非纯合成事件）→ 再按 producer 时点派发 → 断言**可观察结果**
     （总部防御力 +3／抽 1 张牌／被压制目标被消灭／攻击方先吃 3 伤／敌方随机 1 个单位被消灭）；
  ③ 反例（不匹配的阵营/兵种/卡名族/阶段/条件、事件缺字段、目标未被压制）⇒ 不触发且零改动；
  ④ 计划期 fail-closed：`duration_body`／`amount_binding_body`／`body_uncompiled`／
     `unhandled_follow_sentence`／`conditional_body` ⇒ `refuse` 且执行时零改动；
  ⑤ 本族**不接**的形状（复合头/无判据/钳击/临时观察者）⇒ `plan_head` 返回 None；
  ⑥ 合并开关：`require_verified=True` 时白名单外一律不派发（`dispatch_verified` 是合并后的闸门）。

跑：python -X utf8 tools/sim/test_head_plans_combat.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
import effects_trigger_dispatch as dispatch  # noqa: E402
from facts import CardFacts, DISCARD  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import head_plans_combat as H  # noqa: E402

# 本族成功接通的 5 张（真实卡 → 头）
CARDS = {
    'su85': 'friendly_unit_attacks',
    'avro_anson': 'friendly_unit_attacks',
    'ki51_sonia': 'self_attacks_suppressed_target',
    'beaufighter_tf_mk_x': 'other_unit_attacks_self',
    'p40_k': 'friendly_unit_killed',
}
# 计划得到但**正文不可执行/被计划期拒绝**的真实卡（逐条写原因）
PLANNED_BUT_REFUSED = {
    'pzl_37_o': 'body_uncompiled',
    'stz5_katyusha': 'amount_binding_body',
    'kawasaki_ki10': 'duration_body',
    'meteor': 'unhandled_follow_sentence',
    'me_bf_109_g_fi': 'unhandled_follow_sentence',   # 委派来的既有头也补了本族的计划期拒绝
    'kingfisher': 'body_uncompiled',                 # 「预报」暂无模板
    '6th_airlanding_brigade': 'conditional_body',    # 「改为」替换词
}
# 本族**不接**的真实卡（plan_head 返回 None；理由见模块 docstring）
REFUSED = {
    '2nd_michigan': '「移动或攻击时」复合头（需移动+攻击两个 producer）',
    'infantry_regiment_25': '「对战词条数」没有判据',
    'layforce': '「被敌方指向或攻击时」复合头',
    'raf_mustang': '同上',
    't28': '钳击门控＋正文「返回所有者卡组顶」不可编译',
    'jagdpanzer_iv': '「攻击并消灭」复合头＋隐藏信息',
    'stuka_87g_vet': '「攻击并消灭」复合头＋隐藏信息',
    'grumman_goose': '「本回合，敌方总部被攻击时」＝临时观察者（另一族）',
    'do_or_die': '「本回合，友方单位被消灭时」＝临时观察者（另一族）',
}
# 非本族牌文（不得被本族抢走）
NOT_MY_FAMILY = ('60th_infantry_regiment', '123s', '5th_wilno_brigade', 'crossfire')


def _effects_mutations(actions):
    return [m for m in actions.mutations if m.kind not in ('play_order', 'deploy')]


class _CombatBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text.strip()

    def _state(self, spec):
        spec = dict(spec)
        for side in ('self', 'opp'):
            block = dict(spec.get(side) or {})
            block.setdefault('cp', 20)
            block.setdefault('slots', 12)
            spec[side] = block
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _receipts(self, gs):
        return list(getattr(gs, 'trigger_dispatch_triggers', []) or [])


class PlanTests(_CombatBase):
    def test_real_cards_hit_their_heads(self):
        for card_id, head in CARDS.items():
            with self.subTest(card_id=card_id):
                planned = H.plan_head(self.text(card_id))
                self.assertIsNotNone(planned, card_id)
                head_name, kind, params = planned
                self.assertEqual(head_name, head, card_id)
                self.assertIn(kind, H.FAMILY_KINDS)
                self.assertIsNone(params.get('refuse'), (card_id, params.get('refuse')))
                self.assertTrue(params.get('body', '').endswith('。'), params)

    def test_plan_returns_the_three_tuple_contract(self):
        planned = H.plan_head(self.text('su85'))
        self.assertIsInstance(planned, tuple)
        self.assertEqual(len(planned), 3)
        head_name, kind, params = planned
        self.assertEqual((head_name, kind), ('friendly_unit_attacks', 'unit_attacks'))
        self.assertEqual(params['phase'], 'when')
        self.assertEqual(params['filter_text'], '苏联坦克')
        self.assertEqual(params['filter']['faction'], 'Soviet')
        self.assertEqual(params['filter']['types'], ('tank',))
        avro = H.plan_head(self.text('avro_anson'))
        self.assertEqual(avro[2]['name_contains'], '喷火', '卡名族筛选（实测只认喷火一族）')
        ki51 = H.plan_head(self.text('ki51_sonia'))
        self.assertEqual(ki51[2]['target_state'], 'suppressed')
        beau = H.plan_head(self.text('beaufighter_tf_mk_x'))
        self.assertTrue(beau[2]['before_damage'], '「先」＝伤害造成前（由 producer 时点保证）')
        self.assertEqual(beau[2]['body'], '对其造成 3 点伤害。', '「先」已剥离，正文可编译')
        p40 = H.plan_head(self.text('p40_k'))
        self.assertEqual(p40[2]['filter_text'], '轰炸机')

    def test_existing_family_heads_are_delegated_identically(self):
        """④「攻击敌方总部时/后」等**既有头**：本族返回与 dispatcher 完全一致的 (head, kind, params)。"""
        for card_id in ('dingo', '174th_independent', '4tp', 'vildebeest'):
            with self.subTest(card_id=card_id):
                mine = H.plan_head(self.text(card_id))
                theirs = dispatch.plan_trigger_head(self.text(card_id))
                self.assertEqual(mine, theirs, card_id)
                self.assertIsNotNone(mine, card_id)

    def test_planned_but_refused_cards_carry_the_reason(self):
        for card_id, reason in PLANNED_BUT_REFUSED.items():
            with self.subTest(card_id=card_id):
                planned = H.plan_head(self.text(card_id))
                self.assertIsNotNone(planned, card_id)
                self.assertEqual(planned[2].get('refuse'), reason, card_id)

    def test_not_my_family_cards_produce_no_plan(self):
        for card_id in NOT_MY_FAMILY:
            with self.subTest(card_id=card_id):
                self.assertIsNone(H.plan_head(self.text(card_id)), card_id)
        self.assertIsNone(H.plan_head('友方单位部署时，抽 1 张牌。'))
        self.assertIsNone(H.plan_head(''))

    def test_refused_shapes_produce_no_plan(self):
        for card_id, why in REFUSED.items():
            with self.subTest(card_id=card_id, why=why):
                self.assertIsNone(H.plan_head(self.text(card_id)),
                                  '%s：%s' % (why, self.text(card_id)))

    def test_heads_table_is_exposed(self):
        names = [head['name'] for head in H.HEAD_DOC]
        self.assertEqual(len(names), 6)
        for name in CARDS.values():
            self.assertIn(name, names)
        self.assertEqual(set(head['kind'] for head in H.HEAD_DOC),
                         {'unit_attacks', 'unit_attacked', 'unit_killed', 'combat_damage'})


class RealCombatTests(_CombatBase):
    """真实 `Combat.attack` 路径 → 按 producer 时点派发 → 断言可观察结果。"""

    def test_su85_friendly_soviet_tank_attacks_grants_hq_defense(self):
        gs, actions = self._state(
            {'self': {'frontline': [None, 'bt7'], 'support': ['su85'],
                      'deck': ['1_infantry_regiment']},
             'opp': {'support': ['1_infantry_regiment']}})
        attacker = gs.players['self'].frontline[1]          # bt7：苏联坦克
        target = gs.players['opp'].support[0]
        result = Combat(actions).attack('self', attacker, target=target)
        self.assertTrue(result.get('ok'), result)
        hq_before = gs.players['self'].hq
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacks', 'inst': attacker,
                                                 'data': {'phase': 'when', 'target': target}})
        self.assertEqual([(r['head'], r['fired']) for r in receipts],
                         [('friendly_unit_attacks', True)], receipts)
        self.assertEqual(gs.players['self'].hq, hq_before + 3, '正文：使友方总部获得 +3 防御力')

    def test_su85_filter_rejects_a_non_soviet_attacker(self):
        gs, actions = self._state(
            {'self': {'frontline': [None, '1_infantry_regiment'], 'support': ['su85']},
             'opp': {'support': ['1_infantry_regiment']}})
        attacker = gs.players['self'].frontline[1]          # 德国步兵：不是苏联坦克
        target = gs.players['opp'].support[0]
        Combat(actions).attack('self', attacker, target=target)
        hq_before = gs.players['self'].hq
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacks', 'inst': attacker,
                                                 'data': {'phase': 'when', 'target': target}})
        self.assertEqual([(r['head'], r['fired'], r['skipped']) for r in receipts],
                         [('friendly_unit_attacks', False, 'event_guard:filter_mismatch')])
        self.assertEqual(gs.players['self'].hq, hq_before, '反例：零改动')

    def test_su85_phase_and_side_guards(self):
        gs, actions = self._state(
            {'self': {'frontline': [None, 'bt7'], 'support': ['su85']},
             'opp': {'support': ['1_infantry_regiment']}})
        attacker = gs.players['self'].frontline[1]
        target = gs.players['opp'].support[0]
        # 阶段不匹配（牌文写「攻击时」，事件给 after）
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacks', 'inst': attacker,
                                                 'data': {'phase': 'after'}})
        self.assertEqual(receipts[0]['skipped'], 'event_guard:phase_mismatch')
        # 事件种类不匹配（给 unit_killed）
        self.assertEqual(H.fire_head(actions, 'self', {'kind': 'unit_killed', 'inst': target}), [])
        # 敌方攻击（观察者在我方）⇒ 不属于"友方单位攻击"
        receipts = H.fire_head(actions, 'opp', {'kind': 'unit_attacks', 'inst': attacker,
                                                'data': {'phase': 'when'}})
        self.assertEqual(receipts, [], '观察者是 su85（我方），不该在我方之外派发')

    def test_avro_anson_friendly_spitfire_attack_draws(self):
        gs, actions = self._state(
            {'self': {'support': ['avro_anson', 'spitfire_mk_ia'], 'deck': ['1_infantry_regiment']},
             'opp': {'support': ['1_infantry_regiment']}})
        attacker = gs.players['self'].support[1]            # 喷火 Mk Ia
        target = gs.players['opp'].support[0]
        result = Combat(actions).attack('self', attacker, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(len(gs.players['self'].hand), 0)
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacks', 'inst': attacker,
                                                 'data': {'phase': 'when', 'target': target}})
        self.assertEqual([(r['head'], r['fired']) for r in receipts],
                         [('friendly_unit_attacks', True)], receipts)
        self.assertEqual(len(gs.players['self'].hand), 1, '正文：抽 1 张牌')

    def test_avro_anson_rejects_a_non_spitfire_attack(self):
        gs, actions = self._state(
            {'self': {'support': ['avro_anson', 'gladiator_mk_i'], 'deck': ['1_infantry_regiment']},
             'opp': {'support': ['1_infantry_regiment']}})
        attacker = gs.players['self'].support[1]            # 角斗士：不是喷火
        target = gs.players['opp'].support[0]
        Combat(actions).attack('self', attacker, target=target)
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacks', 'inst': attacker,
                                                 'data': {'phase': 'when', 'target': target}})
        self.assertEqual(receipts[0]['skipped'], 'event_guard:filter_mismatch')
        self.assertEqual(len(gs.players['self'].hand), 0, '反例：零改动')

    def test_ki51_sonia_destroys_the_suppressed_target(self):
        gs, actions = self._state(
            {'self': {'support': ['ki51_sonia']},
             'opp': {'support': ['1_infantry_regiment', '2nd_parachute']}})
        attacker = gs.players['self'].support[0]
        target = gs.players['opp'].support[0]
        target.pin(gs)                                      # 被压制
        result = Combat(actions).attack('self', attacker, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(target.zone, 'support', '1 点伤害不足以消灭（夹具前提）')
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacks', 'inst': attacker,
                                                 'data': {'phase': 'when', 'target': target}})
        self.assertEqual([(r['head'], r['fired']) for r in receipts],
                         [('self_attacks_suppressed_target', True)], receipts)
        self.assertEqual(target.zone, DISCARD, '正文「将其消灭」绑定到**被攻击单位**')
        self.assertEqual(gs.find(target.inst).zone, DISCARD, '实例进弃牌堆')

    def test_ki51_sonia_requires_a_suppressed_target(self):
        gs, actions = self._state(
            {'self': {'support': ['ki51_sonia']},
             'opp': {'support': ['1_infantry_regiment']}})
        attacker = gs.players['self'].support[0]
        target = gs.players['opp'].support[0]               # 未被压制
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacks', 'inst': attacker,
                                                 'data': {'phase': 'when', 'target': target}})
        self.assertEqual(receipts[0]['skipped'], 'event_guard:target_not_suppressed')
        # 事件缺 target
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacks', 'inst': attacker,
                                                 'data': {'phase': 'when'}})
        self.assertEqual(receipts[0]['skipped'], 'event_guard:event_missing_target')
        self.assertEqual(target.zone, 'support', '反例：零改动')

    def test_beaufighter_punishes_the_attacker_before_damage(self):
        gs, actions = self._state(
            {'self': {'support': ['beaufighter_tf_mk_x']},
             'opp': {'support': ['spitfire_mk_ia']}})
        defender = gs.players['self'].support[0]
        attacker = gs.players['opp'].support[0]             # 喷火（5/5）：吃 3 伤仍存活
        # 按 producer 时点（伤害造成**前**）派发：攻击方先吃 3 点伤害
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacked', 'inst': defender,
                                                 'data': {'attacker': attacker}})
        self.assertEqual([(r['head'], r['fired']) for r in receipts],
                         [('other_unit_attacks_self', True)], receipts)
        self.assertEqual(attacker.damage, 3, '正文「对其造成 3 点伤害」绑定到**攻击方**')
        # 随后真实战斗路径照常结算（顺序由 producer 时点保证；本测试先派发再攻击即同序）
        result = Combat(actions).attack('opp', attacker, target=defender)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result.get('damage_dealt'), 5, '真实路径：对总部/单位伤害照常')
        self.assertEqual(defender.zone, DISCARD, '被攻击方吃满 5 伤后被消灭')
        self.assertEqual(attacker.damage, 3, '攻击方身上仍只挂着触发头造成的 3 伤')

    def test_beaufighter_needs_the_event_attacker_field(self):
        gs, actions = self._state({'self': {'support': ['beaufighter_tf_mk_x']}, 'opp': {}})
        defender = gs.players['self'].support[0]
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_attacked', 'inst': defender})
        self.assertEqual(receipts[0]['skipped'], 'event_guard:event_missing_attacker')

    def test_p40_k_randomly_destroys_an_enemy_when_a_friendly_bomber_dies(self):
        gs, actions = self._state(
            {'self': {'support': ['blenheim_mk_iv', 'p40_k']},
             'opp': {'support': ['hurricane_mk_i', '1_infantry_regiment']}})
        victim = gs.players['self'].support[0]              # 我方轰炸机
        killer = gs.players['opp'].support[0]
        result = Combat(actions).attack('opp', killer, target=victim)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(victim.zone, DISCARD, '真实路径：轰炸机被消灭')
        enemy_before = [inst.inst for inst in gs.players['opp'].units_on_board()]
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_killed', 'inst': victim})
        self.assertEqual([(r['head'], r['fired']) for r in receipts],
                         [('friendly_unit_killed', True)], receipts)
        enemy_after = [inst.inst for inst in gs.players['opp'].units_on_board()]
        self.assertEqual(len(enemy_after), len(enemy_before) - 1,
                         '正文：随机消灭 1 个敌方单位')
        self.assertTrue(set(enemy_after) < set(enemy_before))

    def test_p40_k_filter_rejects_a_dead_fighter(self):
        gs, actions = self._state(
            {'self': {'support': ['gladiator_mk_i', 'p40_k']},
             'opp': {'support': ['hurricane_mk_i', '1_infantry_regiment']}})
        victim = gs.players['self'].support[0]              # 战斗机（不是轰炸机）
        killer = gs.players['opp'].support[0]
        Combat(actions).attack('opp', killer, target=victim)
        self.assertEqual(victim.zone, DISCARD)
        enemy_before = [inst.inst for inst in gs.players['opp'].units_on_board()]
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_killed', 'inst': victim})
        self.assertEqual(receipts[0]['skipped'], 'event_guard:filter_mismatch')
        self.assertEqual([inst.inst for inst in gs.players['opp'].units_on_board()],
                         enemy_before, '反例：零改动')

    def test_p40_k_rejects_an_enemy_death(self):
        gs, actions = self._state(
            {'self': {'support': ['p40_k']},
             'opp': {'support': ['hurricane_mk_i', '1_infantry_regiment']}})
        dead = gs.players['opp'].support[0]
        receipts = H.fire_head(actions, 'self', {'kind': 'unit_killed', 'inst': dead})
        self.assertEqual(receipts[0]['skipped'], 'event_guard:not_friendly_death')

    def test_attacked_enemy_hq_head_is_delegated_and_the_real_path_works(self):
        """④：既有头 `attacked_enemy_hq` 由本模块**委派**，且引擎真实路径确实生效（dingo）。"""
        gs, actions = self._state(
            {'self': {'frontline': [None, 'dingo'], 'deck': ['1_infantry_regiment']},
             'opp': {}})
        attacker = gs.players['self'].frontline[1]
        planned = H.plan_head(self.text('dingo'))
        self.assertEqual(planned[0], 'attacked_enemy_hq')
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(gs.players['self'].hq, 21, '引擎真实路径：攻击总部时→友方总部 +1 防御力')
        self.assertEqual(len(gs.players['self'].hand), 1, '并抽 1 张牌')

    def test_run_head_delegates_existing_heads_to_the_dispatcher(self):
        gs, actions = self._state({'self': {'frontline': [None, 'dingo'],
                                            'deck': ['1_infantry_regiment']}, 'opp': {}})
        source = gs.players['self'].frontline[1]
        planned = H.plan_head(self.text('dingo'))
        self.assertEqual(planned[0], 'attacked_enemy_hq')
        receipt = H.run_head(actions, source, planned,
                             {'kind': 'attacked_enemy_hq', 'inst': source,
                              'data': {'phase': 'when'}})
        self.assertEqual(receipt['head'], 'attacked_enemy_hq')
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(gs.players['self'].hq, 21, '正文：使友方总部获得 +1 防御力')
        self.assertEqual(len(gs.players['self'].hand), 1, '正文：抽 1 张牌')

    def test_no_event_call_runs_the_body_directly(self):
        gs, actions = self._state({'self': {'support': ['su85']}, 'opp': {}})
        source = gs.players['self'].support[0]
        hq_before = gs.players['self'].hq
        receipt = H.run_head(actions, source, H.plan_head(self.text('su85')))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(gs.players['self'].hq, hq_before + 3,
                         'event=None 时只做结构守卫（与既有 dispatcher 同口径）')
        self.assertTrue(self._receipts(gs), '回执写进同一个 gs.trigger_dispatch_triggers 账本')


class RefusalTests(_CombatBase):
    def test_refused_bodies_are_fail_closed_with_zero_change(self):
        cases = (
            ('pzl_37_o', 'friendly_unit_killed', 'body_uncompiled'),
            ('stz5_katyusha', 'self_combat_damage', 'amount_binding_body'),
            ('kawasaki_ki10', 'friendly_unit_attacks', 'duration_body'),
            ('meteor', 'self_attacks', 'unhandled_follow_sentence'),
        )
        for card_id, head, reason in cases:
            with self.subTest(card_id=card_id):
                gs, actions = self._state({'self': {'support': [card_id],
                                                    'deck': ['1_infantry_regiment']},
                                           'opp': {'support': ['1_infantry_regiment']}})
                source = gs.players['self'].support[0]
                plan = H.plan_head(self.text(card_id))
                self.assertEqual(plan[0], head, card_id)
                self.assertEqual(plan[2]['refuse'], reason, card_id)
                snapshot = (gs.players['self'].hq, len(gs.players['self'].hand),
                            [inst.inst for inst in gs.players['self'].units_on_board()],
                            [inst.inst for inst in gs.players['opp'].units_on_board()])
                receipt = H.run_head(actions, source, plan,
                                     {'kind': plan[1], 'inst': source,
                                      'data': {'phase': 'when',
                                               'target': gs.players['opp'].support[0]}})
                self.assertFalse(receipt['fired'], receipt)
                self.assertEqual(receipt['skipped'], reason)
                self.assertEqual(snapshot, (gs.players['self'].hq,
                                            len(gs.players['self'].hand),
                                            [inst.inst for inst in gs.players['self'].units_on_board()],
                                            [inst.inst for inst in gs.players['opp'].units_on_board()]),
                                 '拒绝路径零改动')

    def test_conditional_body_is_refused_through_the_delegated_head(self):
        """`6th_airlanding_brigade`（改为）走既有 `friendly_combat_damage` 头 ⇒ conditional_body。"""
        gs, actions = self._state({'self': {'support': ['6th_airlanding_brigade']}, 'opp': {}})
        source = gs.players['self'].support[0]
        plan = H.plan_head(self.text('6th_airlanding_brigade'))
        self.assertEqual(plan[0], 'friendly_combat_damage')
        receipt = H.run_head(actions, source, plan,
                             {'kind': 'combat_damage', 'inst': source,
                              'data': {'amount': 2}})
        self.assertFalse(receipt['fired'], receipt)
        self.assertEqual(receipt['skipped'], 'conditional_body')
        self.assertEqual(gs.players['self'].hq, 20, '零改动')


class MergeSwitchTests(_CombatBase):
    def test_verified_gate_blocks_everything_until_the_lead_whitelists(self):
        gs, actions = self._state(
            {'self': {'frontline': [None, 'bt7'], 'support': ['su85'],
                      'deck': ['1_infantry_regiment']},
             'opp': {'support': ['1_infantry_regiment']}})
        attacker = gs.players['self'].frontline[1]
        target = gs.players['opp'].support[0]
        Combat(actions).attack('self', attacker, target=target)
        event = {'kind': 'unit_attacks', 'inst': attacker,
                 'data': {'phase': 'when', 'target': target}}
        gated = H.fire_head(actions, 'self', event, require_verified=True)
        self.assertEqual(gated, [], 'dispatch_verified 白名单外⇒不派发（合并后才置 True）')
        self.assertEqual(gs.players['self'].hq, 20)
        ungated = H.fire_head(actions, 'self', event)
        self.assertEqual([(r['head'], r['fired']) for r in ungated],
                         [('friendly_unit_attacks', True)])

    def test_receipts_are_shared_with_the_dispatcher_ledger(self):
        gs, actions = self._state({'self': {'support': ['su85']}, 'opp': {}})
        source = gs.players['self'].support[0]
        H.run_head(actions, source, H.plan_head(self.text('su85')))
        receipts = self._receipts(gs)
        self.assertEqual(len(receipts), 1)
        for key in ('head', 'kind', 'event', 'card_id', 'source', 'fired', 'skipped',
                    'result', 'assumption'):
            self.assertIn(key, receipts[0], key)


if __name__ == '__main__':
    unittest.main(verbosity=2)
