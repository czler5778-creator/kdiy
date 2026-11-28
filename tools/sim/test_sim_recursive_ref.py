# -*- coding: utf-8 -*-
"""R59「指向后转化」＋ R60「此单位/此效果回指递归」规划器的正反用例
（ITEM-0091，2026-10-20；task-4 workerD）。

覆盖：
  ① 四个真实卡形状（`5th_wilno_brigade`／`123s`／`crossfire`／`kokuras_sword`）逐个 pin；
  ② R59：部署时指向场上**任意**单位（**可含敌方**）→ 本单位按 R49 换成该卡号全新实例
     （旧实例进 removed、状态不继承）；无目标/目标不在场/指向自己/同卡号 ⇒ 拒绝或跳过且零改动；
  ③ R60a：123s 转化后**新实例获得"此效果"标记**，且**可递归**（新实例再遇部署继续转换）；
  ④ R60b：crossfire **整句重放**直到无单位／某次无死亡；无敌人 ⇒ 零改动；
  ⑤ R60c：kokuras 亡计在敌方回合随机加入日本陆军并**授予继承标记**（可无限继承链）；
     友方回合/支援阵线满 ⇒ 零改动；阵营词无卡池字段 ⇒ 计划 None；
  ⑥ 递归护栏：`MAX_RECURSION == 200`；budget 第 201 次拒绝并记 `recursion_limit`；
     两个循环/递归计划在低上限下确实停在护栏处（不改语义）。
跑：python -X utf8 tools/sim/test_sim_recursive_ref.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts, ON_BOARD, REMOVED, SUPPORT  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_recursive_ref as layer  # noqa: E402

BLANK_INF = '1_infantry_regiment'      # 无牌文步兵（防御 2）
BLANK_SMALL = '2nd_parachute'          # 无牌文步兵（防御 1）
BIG_BLANK = '104th_infantry_regiment'  # 无牌文步兵（防御 6）

WILNO_TEXT = '部署：将本单位转换为 1 个单位。'
SELF_EFFECT_TEXT_CARD = '123s'
CROSSFIRE_TEXT = '对所有敌方单位造成 1 点伤害。若有单位被消灭，重复此效果。'
KOKURAS_TEXT = '亡计：若是敌方回合，随机将 1 个日本陆军加入支援阵线，使其获得此效果。'
JAPAN_LAND_TYPES = ('infantry', 'tank', 'artillery')


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _state(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def text(self, card_id):
        text = self.facts.get(card_id)['effect'] or ''
        self.assertTrue(text.strip(), '%s 牌文为空（卡池版本变了？）' % card_id)
        return text

    def new_inst(self, gs, inst_id):
        found = gs.find(inst_id)
        self.assertIsNotNone(found, inst_id)
        return found


class ShapeTests(_Base):
    def test_the_four_real_cards_hit_their_planners(self):
        self.assertEqual(layer.plan(self.text('5th_wilno_brigade'))['name'],
                         'self_convert_target')
        self.assertEqual(layer.plan(self.text('123s'))['name'], 'self_effect_grant')
        self.assertEqual(layer.plan(self.text('crossfire'))['name'],
                         'repeat_until_no_death')
        self.assertEqual(layer.plan(self.text('kokuras_sword'))['name'],
                         'deathrattle_inherit')

    def test_plan_fields_are_what_the_integration_needs(self):
        convert = layer.plan_self_convert_target(self.text('5th_wilno_brigade'))
        self.assertTrue(convert['requires_target'])
        self.assertTrue(convert['player_target'], '目标由玩家选（可含敌方）')
        self.assertTrue(convert['requires_source'], '既有部署执行器按此把本单位当 source 传入')
        grant = layer.plan_self_effect_grant(self.text('123s'))
        self.assertEqual(grant['trigger'], 'friendly_deploy')
        self.assertEqual(grant['grant_text'], layer.SELF_EFFECT_TEXT)
        repeat = layer.plan_repeat_until_no_death(self.text('crossfire'))
        self.assertEqual(repeat['value'], 1)
        self.assertEqual(repeat['target_side'], '敌方')
        inherit = layer.plan_deathrattle_inherit(self.text('kokuras_sword'))
        self.assertEqual(inherit['trigger'], 'deathrattle')
        self.assertEqual(inherit['faction'], 'Japan')
        self.assertEqual(tuple(inherit['classes']), JAPAN_LAND_TYPES)
        self.assertEqual(inherit['turn_side'], '敌方')

    def test_masked_trigger_form_still_hits(self):
        """句首触发从句被 `mask_trigger_clauses` 换成 `〇` 后仍要命中（Lead 包成模板时必需）。"""
        raw = self.text('123s')
        masked = effect_lang.mask_trigger_clauses(raw)
        self.assertNotEqual(masked, raw, '该牌文应含触发从句')
        self.assertIn('〇', masked)
        self.assertIsNotNone(layer.plan_self_effect_grant(masked), masked)

    def test_unrelated_texts_do_not_match(self):
        for card_id in ('60th_infantry_regiment', 'sherwood_foresters', 'maginot_line',
                        '5th_wilno_brigade_vet' if False else 'rout'):
            with self.subTest(card_id=card_id):
                self.assertIsNone(layer.plan(self.text(card_id)), card_id)
        self.assertIsNone(layer.plan_self_convert_target('将本单位转换为“溃军”。'))
        self.assertIsNone(layer.plan_self_convert_target('将本单位转换为 1 个单位。'),
                          '没有部署前缀的裸句不接（避免与既有 convert_* 层抢形状）')

    def test_deathrattle_without_pool_faction_is_refused(self):
        text = '亡计：若是敌方回合，随机将 1 个火星陆军加入支援阵线，使其获得此效果。'
        self.assertIsNone(layer.plan_deathrattle_inherit(text),
                          '阵营词没有卡池字段 ⇒ 整条拒绝（不猜）')


class SelfConvertTargetTests(_Base):
    """R59：`5th_wilno_brigade` 部署时指向场上任意单位（可含敌方）后转化为它。"""

    def _board(self):
        gs, actions = self._state({'self': {'support': ['5th_wilno_brigade']},
                                   'opp': {'support': [BLANK_INF]}})
        source = gs.players['self'].support[0]
        target = gs.players['opp'].support[0]
        return gs, actions, source, target

    def test_points_at_an_enemy_unit_and_converts_into_its_card(self):
        gs, actions, source, target = self._board()
        source.damage = 1                     # R49：原件状态不得继承
        source.attack_delta = 2
        plan = layer.plan_self_convert_target(self.text('5th_wilno_brigade'))
        result = plan['run'](actions, 'self', target=target, source=source)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['converted'], result)
        self.assertEqual(result['card_id'], BLANK_INF)
        self.assertEqual(result['pointed'], target.inst, '被指向的敌方单位')
        new = self.new_inst(gs, result['new'])
        self.assertEqual(new.card_id, BLANK_INF, '换成被指向单位的卡号')
        self.assertEqual(new.owner, 'self')
        self.assertEqual(new.zone, SUPPORT)
        self.assertEqual(new.damage, 0, 'R49：伤害不继承')
        self.assertEqual(new.attack_delta, 0)
        self.assertEqual(new.deployed_turn, 1, '新实例记当前回合（召唤失调口径）')
        self.assertEqual(source.zone, REMOVED, '旧实例进 removed 区')
        self.assertIsNone(gs.find(source.inst), '旧实例不在任何可查区')
        self.assertIs(gs.players['opp'].support[0], target, '被指向的单位本身不被改动')
        self.assertTrue([row for row in gs.log if row[0] == 'convert'])
        # 没有把任何一个"全新实例"当成部署事件
        self.assertFalse([row for row in gs.log if row[0] == 'deploy'])

    def test_can_point_at_a_friendly_unit(self):
        gs, actions = self._state({'self': {'support': ['5th_wilno_brigade', BLANK_INF]},
                                   'opp': {}})
        source, friend = gs.players['self'].support[0], gs.players['self'].support[1]
        plan = layer.plan_self_convert_target(self.text('5th_wilno_brigade'))
        result = plan['run'](actions, 'self', target=friend, source=source)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].support[0].card_id, BLANK_INF,
                         'R59：可含敌方 ⇒ 友方当然也可以')

    def test_negative_paths_are_refused_with_zero_change(self):
        gs, actions, source, target = self._board()
        plan = layer.plan_self_convert_target(self.text('5th_wilno_brigade'))
        # ① 无目标
        outcome = plan['run'](actions, 'self', source=source)
        self.assertFalse(outcome['ok'], outcome)
        self.assertIn('目标', outcome['reason'])
        # ② 目标不在场（手牌里的实例）
        gs2, actions2 = self._state({'self': {'support': ['5th_wilno_brigade'],
                                              'hand': [BLANK_INF]}, 'opp': {}})
        source2 = gs2.players['self'].support[0]
        in_hand = gs2.players['self'].hand[0]
        outcome = plan['run'](actions2, 'self', target=in_hand, source=source2)
        self.assertFalse(outcome['ok'], outcome)
        self.assertIn('不在场上', outcome['reason'])
        self.assertIs(gs2.players['self'].support[0], source2, '零改动')
        self.assertEqual(_effect_mutations(actions2), [])
        # ③ 缺 source（不是自指调用）
        outcome = plan['run'](actions, 'self', target=target)
        self.assertFalse(outcome['ok'], outcome)
        self.assertIn('本单位', outcome['reason'])

    def test_pointing_at_itself_or_the_same_card_is_skipped(self):
        gs, actions = self._state({'self': {'support': ['5th_wilno_brigade']}, 'opp': {}})
        source = gs.players['self'].support[0]
        plan = layer.plan_self_convert_target(self.text('5th_wilno_brigade'))
        outcome = plan['run'](actions, 'self', target=source, source=source)
        self.assertTrue(outcome['ok'], outcome)
        self.assertFalse(outcome['converted'])
        self.assertIs(gs.players['self'].support[0], source, '指向自己：零改动')
        # 同卡号目标：本单位已经是该卡 ⇒ 跳过（不重置换新）
        gs2, actions2 = self._state({'self': {'support': ['5th_wilno_brigade']},
                                     'opp': {'support': ['5th_wilno_brigade']}})
        src2, same = gs2.players['self'].support[0], gs2.players['opp'].support[0]
        outcome = plan['run'](actions2, 'self', target=same, source=src2)
        self.assertTrue(outcome['ok'], outcome)
        self.assertFalse(outcome['converted'])
        self.assertIs(gs2.players['self'].support[0], src2, '零改动')


def _effect_mutations(actions):
    return [m for m in actions.mutations if m.kind not in ('play_order', 'deploy')]


class SelfEffectGrantTests(_Base):
    """R60a：123s —— 转换后新实例获得"此效果"，且可递归。"""

    def _board(self):
        gs, actions = self._state({'self': {'support': ['123s', BLANK_INF]}, 'opp': {}})
        source = gs.players['self'].support[0]
        deployed = gs.players['self'].support[1]
        deployed.deployed_turn = gs.turn
        return gs, actions, source, deployed

    def test_converts_into_the_deployed_unit_and_grants_the_effect(self):
        gs, actions, source, deployed = self._board()
        plan = layer.plan_self_effect_grant(self.text('123s'))
        result = plan['run'](actions, 'self', target=deployed, source=source)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['converted'], result)
        self.assertEqual(result['card_id'], BLANK_INF, '转成**被部署单位**的卡号')
        new = self.new_inst(gs, result['new'])
        self.assertEqual(new.card_id, BLANK_INF)
        self.assertTrue(layer.has_granted_effect(gs, new),
                        'R60a：转化后获得"此效果"（标记写入 gs 级存储）')
        self.assertEqual(layer.granted_effects(gs)[new.inst], layer.SELF_EFFECT_TEXT)
        self.assertEqual(source.zone, REMOVED, '旧 123s 实例进 removed')
        self.assertTrue(gs.players['self'].support[1] is deployed, '被部署单位不被改动')
        self.assertEqual(result['recursion']['event'], 'self_effect_grant:%s' % source.inst)
        self.assertEqual(layer.event_counts(gs), {}, '事件结束清计数（护栏按事件计）')

    def test_recursion_works_on_the_next_friendly_deploy(self):
        gs, actions, source, deployed = self._board()
        plan = layer.plan_self_effect_grant(self.text('123s'))
        first = plan['run'](actions, 'self', target=deployed, source=source)
        self.assertTrue(first['ok'], first)
        converted = self.new_inst(gs, first['new'])
        self.assertTrue(layer.has_granted_effect(gs, converted))
        # 第二个友方单位部署 ⇒ 带标记的转换体再次触发（R60a：可递归）
        third = gs.new_instance(BLANK_SMALL, 'self', SUPPORT)
        gs.players['self'].place(third, SUPPORT)
        third.deployed_turn = gs.turn
        second = plan['run'](actions, 'self', target=third, source=converted)
        self.assertTrue(second['ok'], second)
        self.assertTrue(second['converted'], second)
        self.assertEqual(second['card_id'], BLANK_SMALL, '递归转换到第二个部署单位的卡号')
        again = self.new_inst(gs, second['new'])
        self.assertTrue(layer.has_granted_effect(gs, again), '递归后的实例同样带此效果')
        self.assertEqual(converted.zone, REMOVED)

    def test_guard_trips_and_logs_instead_of_hanging(self):
        gs, actions, source, deployed = self._board()
        plan = layer.plan_self_effect_grant(self.text('123s'))
        saved = layer.MAX_RECURSION
        layer.MAX_RECURSION = 0
        try:
            result = plan['run'](actions, 'self', target=deployed, source=source)
        finally:
            layer.MAX_RECURSION = saved
        self.assertFalse(result['ok'], result)
        self.assertTrue(result['limited'])
        self.assertIn('护栏', result['reason'])
        self.assertTrue([row for row in gs.log if row[0] == 'recursion_limit'],
                        '超限必须记日志')
        self.assertIs(gs.players['self'].support[0], source, '护栏中止时零改动')

    def test_needs_source_and_target(self):
        gs, actions, source, deployed = self._board()
        plan = layer.plan_self_effect_grant(self.text('123s'))
        self.assertFalse(plan['run'](actions, 'self', target=deployed)['ok'])
        self.assertFalse(plan['run'](actions, 'self', source=source)['ok'])
        self.assertIs(gs.players['self'].support[0], source)


class RepeatUntilNoDeathTests(_Base):
    """R60b：crossfire —— 整句重放直到无单位／某次无死亡。"""

    def test_repeats_while_a_pass_kills_a_unit(self):
        # 防御 1 的单位第一轮必死，防御 2 的单位要两轮 ⇒ 恰好 2 次结算
        gs, actions = self._state({'self': {'support': [BLANK_INF]},
                                   'opp': {'support': [BLANK_SMALL, BLANK_INF]}})
        friend = gs.players['self'].support[0]
        plan = layer.plan_repeat_until_no_death(self.text('crossfire'))
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['passes'], 2, result)
        self.assertEqual(result['killed'], 2, result)
        self.assertEqual([row['killed'] and len(row['killed']) for row in result['per_pass']],
                         [1, 1])
        self.assertEqual(gs.players['opp'].units_on_board(), [], '敌方单位被打光后停止')
        self.assertEqual(friend.damage, 0, '友方单位不受影响')
        self.assertFalse(result['limited'])

    def test_stops_after_a_pass_without_death(self):
        gs, actions = self._state({'self': {}, 'opp': {'support': [BIG_BLANK]}})
        plan = layer.plan_repeat_until_no_death(self.text('crossfire'))
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['passes'], 1, '一次结算没有死亡 ⇒ 停')
        self.assertEqual(result['killed'], 0)
        self.assertEqual(gs.players['opp'].support[0].damage, 1, '只挨了一次 1 伤')

    def test_no_enemy_units_is_a_zero_change_no_op(self):
        gs, actions = self._state({'self': {'support': [BLANK_INF]}, 'opp': {}})
        plan = layer.plan_repeat_until_no_death(self.text('crossfire'))
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['passes'], 0)
        self.assertEqual(_effect_mutations(actions), [])
        self.assertEqual(gs.players['self'].support[0].damage, 0)

    def test_guard_trips_instead_of_looping_forever(self):
        gs, actions = self._state({'self': {}, 'opp': {'support': [BLANK_SMALL, BLANK_INF]}})
        plan = layer.plan_repeat_until_no_death(self.text('crossfire'))
        saved = layer.MAX_RECURSION
        layer.MAX_RECURSION = 1
        try:
            result = plan['run'](actions, 'self')
        finally:
            layer.MAX_RECURSION = saved
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['limited'], result)
        self.assertEqual(result['passes'], 1, '低上限下只跑 1 轮就停在护栏')
        self.assertTrue([row for row in gs.log if row[0] == 'recursion_limit'])


class DeathrattleInheritTests(_Base):
    """R60c：kokuras_sword —— 亡计随机加入日本陆军并获得"此效果"（可无限继承）。"""

    def _board(self, support=None):
        gs, actions = self._state({'self': {'support': support or ['kokuras_sword']},
                                   'opp': {}})
        gs.active = 'opp'                        # 敌方回合（相对 self）
        return gs, actions, gs.players['self'].support[0]

    def test_fires_on_enemy_turn_and_grants_inheritance(self):
        gs, actions, dying = self._board()
        support_before = len(gs.players['self'].units_on_board())
        plan = layer.plan_deathrattle_inherit(self.text('kokuras_sword'))
        result = plan['run'](actions, 'self', dying=dying)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['fired'], result)
        self.assertEqual(result['count'], 1)
        added = self.new_inst(gs, result['added'][0])
        row = self.facts.get(added.card_id)
        self.assertEqual(row['faction'], 'Japan', 'R60c：随机日本单位')
        self.assertIn(row['type'], JAPAN_LAND_TYPES, 'R60c：随机"陆军"（不含空军）')
        self.assertEqual(added.owner, 'self')
        self.assertEqual(added.zone, SUPPORT)
        self.assertEqual(added.deployed_turn, gs.turn, '召唤失调口径')
        self.assertTrue(layer.has_granted_effect(gs, added), 'R60c：新单位获得"此效果"')
        self.assertEqual(len(gs.players['self'].units_on_board()), support_before + 1)
        self.assertTrue([m for m in actions.mutations if m.kind == 'deathrattle_inherit'])

    def test_inheritance_chain_can_continue(self):
        gs, actions, dying = self._board()
        plan = layer.plan_deathrattle_inherit(self.text('kokuras_sword'))
        first = plan['run'](actions, 'self', dying=dying)
        self.assertTrue(first['ok'], first)
        heir = self.new_inst(gs, first['added'][0])
        self.assertTrue(layer.has_granted_effect(gs, heir))
        second = plan['run'](actions, 'self', dying=heir)   # 继承者死亡 ⇒ 再次生成
        self.assertTrue(second['fired'], second)
        self.assertEqual(len(second['added']), 1)
        self.assertTrue(layer.has_granted_effect(gs, self.new_inst(gs, second['added'][0])))

    def test_does_not_fire_on_a_friendly_turn(self):
        gs, actions, dying = self._board()
        gs.active = 'self'
        plan = layer.plan_deathrattle_inherit(self.text('kokuras_sword'))
        board_before = list(gs.players['self'].support)
        result = plan['run'](actions, 'self', dying=dying)
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['fired'])
        self.assertIn('敌方回合', result['reason'])
        self.assertEqual(gs.players['self'].support, board_before, '零改动')
        self.assertEqual(_effect_mutations(actions), [])

    def test_full_support_line_skips(self):
        gs, actions, dying = self._board(support=['kokuras_sword', BLANK_INF, BLANK_INF,
                                                 BLANK_INF])
        plan = layer.plan_deathrattle_inherit(self.text('kokuras_sword'))
        result = plan['run'](actions, 'self', dying=dying)
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['fired'])
        self.assertIn('支援阵线已满', result['reason'])
        self.assertEqual(len(gs.players['self'].units_on_board()), 4)

    def test_pick_is_reproducible_with_the_same_seed(self):
        picks = []
        for _ in range(2):
            gs, actions, dying = self._board()
            plan = layer.plan_deathrattle_inherit(self.text('kokuras_sword'))
            result = plan['run'](actions, 'self', dying=dying)
            picks.append(self.new_inst(gs, result['added'][0]).card_id)
        self.assertEqual(picks[0], picks[1], '引擎种子化 RNG：同种子同结果（裁定 R2）')


class GuardTests(_Base):
    def test_max_recursion_is_two_hundred(self):
        self.assertEqual(layer.MAX_RECURSION, 200)

    def test_budget_allows_200_and_rejects_the_201st(self):
        gs, _ = self._state({'self': {}, 'opp': {}})
        budget = layer.RecursionBudget(gs, 'unit-test')
        self.assertEqual([budget.step() for _ in range(200)], [True] * 200)
        self.assertFalse(budget.step(), '第 201 次必须拒绝')
        self.assertTrue(budget.exceeded)
        self.assertEqual(budget.count, 200)
        rows = [row for row in gs.log if row[0] == 'recursion_limit']
        self.assertEqual(len(rows), 1, '只记一次（不刷屏）')
        self.assertEqual(rows[0][1], 'unit-test')
        self.assertFalse(budget.step(), '继续调用仍然拒绝')
        self.assertEqual(len([row for row in gs.log if row[0] == 'recursion_limit']), 1)

    def test_event_counts_are_cleared_when_the_event_ends(self):
        gs, _ = self._state({'self': {}, 'opp': {}})
        budget = layer.begin_event(gs, 'evt')
        budget.step()
        layer.end_event(gs, 'evt')
        self.assertEqual(layer.event_counts(gs), {})
        self.assertIsNone(layer.end_event(gs, '不存在的键'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
