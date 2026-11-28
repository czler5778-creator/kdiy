"""**head 族 E：筛选条件部署触发头**（`head_plans_deploy_filtered`）的正反验证。

完成判据：
  ① 四类形状各 2–4 张真实卡的解析断言（`plan_head` → `(head, kind, params)`）；
  ② **真实引擎**实测：真实 `actions.deploy` + 构造 `unit_deployed` 事件走 `fire()`
     （事件守卫 → `promote_deploy_face.run_face_body`），可观察结果逐卡断言
     （指挥点槽 +1／抽 1 张／自身 +1+1／被部署者获闪击／自身 +1 攻击力／被部署者移到前线）；
  ③ 反例：筛选不满足（攻击力不足／行动花费不足／兵种不符／阵营不符／非流亡）⇒ 守卫拒绝且**零改动**；
     「其他友方」抽到观察者自身 ⇒ 拒绝；
  ④ 如实记录**正文绑定缺口**：`升为老兵。`／`消灭本单位。` 这两类正文 `run_face_body` 尚未绑定到
     观察者自身（实测拿回「该效果需要自身实例」）——断言"守卫放行、正文真的交给了执行器、
     但没有状态变化"，并给出 Lead 的 2 行修法（`params['body_binding']`）；
  ⑤ 与既有 `effects_trigger_dispatch` 头 1 的**合并兼容性**：重叠卡的公共筛选字段逐字段相等，
     并给出覆盖差异读数（本层是超集）。

只跑本文件：`python -X utf8 tools/sim/test_head_plans_deploy_filtered.py`
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402,F401  （先触发 discover）
import effects_trigger_dispatch as dispatch  # noqa: E402
import head_plans_deploy_filtered as planner  # noqa: E402
from actions import Actions, Event  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

COMMON_FILTER_KEYS = ('types', 'faction', 'not_faction', 'attribute', 'not_attribute')


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def text(self, card_id):
        return (self.facts.get(card_id)['effect'] or '').strip()

    def scenario(self, observers, hand=()):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': list(observers), 'hand': list(hand),
                     'deck': ['102_grenadier'] * 4},
            'opp': {'cp': 30, 'support': ['102_grenadier']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=0)
        return gs, actions

    def baseline(self, gs, card_id):
        """部署**之后**、本层 fire **之前**的观察者快照（部署本身可能已触发别的通道）。"""
        observer = next((inst for inst in gs.players['self'].units_on_board()
                         if inst.card_id == card_id), None)
        return {'observer': observer,
                'hand': len(gs.players['self'].hand),
                'slots': gs.players['self'].slots,
                'attack_delta': getattr(observer, 'attack_delta', 0),
                'defense_delta': getattr(observer, 'defense_delta', 0)}

    def deploy_and_fire(self, observers, deploy_id):
        gs, actions = self.scenario(observers, hand=(deploy_id,))
        deployed = next(inst for inst in gs.players['self'].hand
                        if inst.card_id == deploy_id)
        out = actions.deploy('self', deployed)
        self.assertTrue(out['ok'], out)
        baseline = self.baseline(gs, observers[0])
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=deployed))
        return {'gs': gs, 'actions': actions, 'deployed': deployed,
                'baseline': baseline, 'receipts': receipts,
                'receipt': self.receipt_for(receipts, observers[0])}

    def receipt_for(self, receipts, card_id):
        found = [row for row in receipts if row['card_id'] == card_id]
        return found[0] if found else None


class PlanShapeTests(_Base):
    """① 四类形状的真实卡解析。"""

    EXPECT = {
        # ① 攻击力门槛
        '12th_guards_mechanised': {'family': '①攻击力门槛', 'attack_min': 4,
                                   'filter_text': '坦克', 'body': '升为老兵。'},
        '269th_rifles': {'family': '①攻击力门槛', 'attack_min': 4,
                         'filter_text': '坦克', 'body': '升为老兵。'},
        # ② 行动花费门槛
        '13th_engineers_battalion': {'family': '②行动花费门槛', 'action_cost_min': 3,
                                     'body': '额外获得 1 个指挥点槽。'},
        'les_terribles': {'family': '②行动花费门槛', 'action_cost_min': 3,
                          'other': True, 'body': '抽 1 张牌。'},
        # ③ 兵种/阵营（含动词在前、阵营并列、词条、非国家）
        '14_panzergrenadier': {'family': '③友方兵种/阵营', 'filter_text': '坦克',
                               'shape': 'verb_first', 'body': '升为老兵。'},
        '199th_rifle_regiment': {'family': '③友方兵种/阵营',
                                 'body': '本单位获得 +1+1。'},
        '186th_folgore': {'family': '③友方兵种/阵营', 'filter_text': '山地',
                          'body': '使其获得闪击。'},
        'hotchkiss_h35': {'family': '③友方兵种/阵营', 'filter_text': '非法国',
                          'body': '获得 +1 攻击力。'},
        # ④ 其他友方（排自身）
        '96_infantry_regiment': {'family': '④其他友方（排自身）', 'other': True,
                                 'body': '消灭本单位。'},
        'dornier_do_18g': {'family': '④其他友方（排自身）', 'other': True,
                           'body': '使其移至前线。'},
        'battle_mk_i_pl': {'family': '④其他友方（排自身）', 'other': True,
                           'filter_text': '流亡', 'body': '使其获得 +1+1。'},
    }

    def test_plan_contract(self):
        for card_id in self.EXPECT:
            with self.subTest(card_id=card_id):
                plan = planner.plan_head(self.text(card_id))
                self.assertIsNotNone(plan, self.text(card_id))
                head, kind, params = plan
                self.assertEqual(head, planner.HEAD_NAME)
                self.assertEqual(kind, planner.EVENT_KIND)
                self.assertTrue(params['body'].endswith('。'))
                self.assertIn('filter', params)
                self.assertIsNone(params['refuse'])
                for key in ('once', 'duration', 'other', 'filter_text', 'include_join',
                            'family', 'follow_sentences', 'assumption',
                            'body_binding'):
                    self.assertIn(key, params, key)

    def test_expected_fields(self):
        for card_id, expected in self.EXPECT.items():
            plan = planner.plan_head(self.text(card_id))
            _head, _kind, params = plan
            for key, value in expected.items():
                with self.subTest(card_id=card_id, key=key):
                    self.assertEqual(params[key], value)

    def test_filter_specs(self):
        cases = {
            '12th_guards_mechanised': {'types': ('tank',)},
            '14_panzergrenadier': {'types': ('tank',)},
            '186th_folgore': {'attribute': 'alpine'},
            'hotchkiss_h35': {'not_faction': 'France'},
            'battle_mk_i_pl': {'word': '流亡'},
            '199th_rifle_regiment': {'factions_any': ('Britain', 'USA')},
            '13th_engineers_battalion': {},
        }
        for card_id, expected in cases.items():
            plan = planner.plan_head(self.text(card_id))
            spec = plan[2]['filter']
            with self.subTest(card_id=card_id):
                for key in COMMON_FILTER_KEYS + ('factions_any', 'word', 'name_prefix'):
                    if key in expected:
                        self.assertEqual(spec.get(key), expected[key], key)
                    elif key not in ('factions_any', 'word', 'name_prefix'):
                        self.assertIn(spec.get(key), (None, ()), key)

    def test_join_and_other_flags(self):
        join_cards = ('199th_rifle_regiment', 'argyllshire_highlanders', 'p40b_tomahawk',
                      'potez_63_11')
        for card_id in join_cards:
            plan = planner.plan_head(self.text(card_id))
            with self.subTest(card_id=card_id):
                self.assertIsNotNone(plan)
                self.assertTrue(plan[2]['include_join'], '「部署或加入／加入或部署」记 join')
        self.assertFalse(planner.plan_head(
            self.text('12th_guards_mechanised'))[2]['include_join'])
        for card_id in ('96_infantry_regiment', 'dornier_do_18g', 'battle_mk_i_pl',
                        'les_terribles'):
            with self.subTest(card_id=card_id):
                self.assertTrue(planner.plan_head(self.text(card_id))[2]['other'])

    def test_body_binding_hints(self):
        expected = {
            '12th_guards_mechanised': 'self',   # 升为老兵 → 观察者自身（执行器尚未绑）
            '96_infantry_regiment': 'self',     # 消灭本单位 → 观察者自身（尚未绑）
            '186th_folgore': 'promoted',        # 使其获得闪击 → 被部署者
            'dornier_do_18g': 'promoted',
            '199th_rifle_regiment': 'self',     # 本单位获得 +1+1
        }
        for card_id, binding in expected.items():
            with self.subTest(card_id=card_id):
                self.assertEqual(planner.plan_head(self.text(card_id))[2]['body_binding'],
                                 binding)


class RefusalTests(_Base):
    """反例：判不出/不该接的形状一律不承接或标 refuse。"""

    def test_unknown_heads_are_not_claimed(self):
        for text in ('友方从手中最左侧部署时，抽 1 张牌。',
                     '被从卡组中移除时，改为加入战场。',
                     '抽 1 张牌。', '', None):
            with self.subTest(text=text):
                self.assertIsNone(planner.plan_head(text or ''))

    def test_refused_list_is_documented(self):
        self.assertGreaterEqual(len(planner.REFUSED), 8)
        for card_id, reason in planner.REFUSED:
            with self.subTest(card_id=card_id):
                self.assertIn(card_id, self.facts.catalog.cards)
                self.assertGreater(len(reason.strip()), 8, '理由要写清')

    def test_unknown_filter_word_is_refused(self):
        for text in ('友方不存在的词条单位部署时，抽 1 张牌。',
                     '友方坦克或步兵单位部署时，抽 1 张牌。',
                     '攻击力更高的友方单位部署时，抽 1 张牌。'):
            with self.subTest(text=text):
                self.assertIsNone(planner.plan_head(text))

    def test_conditional_bodies_are_refused_not_guessed(self):
        plan = planner.plan_head(self.text('266th_guard_rifles_vet'))
        self.assertIsNotNone(plan)
        self.assertEqual(plan[2]['refuse'], 'conditional_body')
        plan = planner.plan_head('友方单位部署时，抽 1 张牌。若其具有闪击，改为消灭它。')
        self.assertIsNotNone(plan)
        self.assertEqual(plan[2]['refuse'], 'conditional_follow_up')


class FireTests(_Base):
    """② 真实引擎实测（真实 deploy + 构造 `unit_deployed` 事件走 fire 路径）。"""

    def test_13th_engineers_battalion_grant_cp_slot(self):
        run = self.deploy_and_fire(['13th_engineers_battalion'], 'm6')
        receipt = run['receipt']
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(run['gs'].players['self'].slots, run['baseline']['slots'] + 1,
                         '「额外获得 1 个指挥点槽」真的 +1')
        gs, actions = self.scenario(['13th_engineers_battalion'], hand=('102_grenadier',))
        deployed = gs.players['self'].hand[0]
        self.assertTrue(actions.deploy('self', deployed)['ok'])
        slots = gs.players['self'].slots
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=deployed))
        receipt = self.receipt_for(receipts, '13th_engineers_battalion')
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:action_cost_below_min')
        self.assertEqual(gs.players['self'].slots, slots, '不满足门槛 ⇒ 零改动')

    def test_les_terribles_draws_when_cost_high_enough(self):
        run = self.deploy_and_fire(['les_terribles'], 'm6')
        receipt = run['receipt']
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(len(run['gs'].players['self'].hand),
                         run['baseline']['hand'] + 1, '「抽 1 张牌」真的 +1 张')
        gs, actions = self.scenario(['les_terribles'], hand=('102_grenadier',))
        deployed = gs.players['self'].hand[0]
        actions.deploy('self', deployed)
        hand = len(gs.players['self'].hand)
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=deployed))
        receipt = self.receipt_for(receipts, 'les_terribles')
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:action_cost_below_min')
        self.assertEqual(len(gs.players['self'].hand), hand)

    def test_199th_rifle_regiment_buffs_itself_for_british_or_us(self):
        run = self.deploy_and_fire(['199th_rifle_regiment'], 'a34_comet')
        observer = run['baseline']['observer']
        self.assertTrue(run['receipt']['fired'], run['receipt'])
        self.assertEqual(observer.attack_delta - run['baseline']['attack_delta'], 1,
                         '「本单位获得 +1+1」真的加到观察者（相对部署后基线）')
        self.assertEqual(observer.defense_delta - run['baseline']['defense_delta'], 1)
        gs, actions = self.scenario(['199th_rifle_regiment'], hand=('t3485',))
        deployed = gs.players['self'].hand[0]
        actions.deploy('self', deployed)
        observer = next(inst for inst in gs.players['self'].units_on_board()
                        if inst.card_id == '199th_rifle_regiment')
        base = (observer.attack_delta, observer.defense_delta)
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=deployed))
        receipt = self.receipt_for(receipts, '199th_rifle_regiment')
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:filter_mismatch')
        self.assertEqual((observer.attack_delta, observer.defense_delta), base,
                         '苏联单位不满足「英国或美国」⇒ 零改动')

    def test_186th_folgore_grants_blitz_to_mountain(self):
        run = self.deploy_and_fire(['186th_folgore'], '13_gebirgsjger')
        deployed = run['deployed']
        self.assertTrue(run['receipt']['fired'], run['receipt'])
        self.assertIn('blitz', self.facts.effective_attributes(deployed),
                      '被部署的山地单位真的获得闪击')
        gs, actions = self.scenario(['186th_folgore'], hand=('102_grenadier',))
        other = gs.players['self'].hand[0]
        actions.deploy('self', other)
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=other))
        receipt = self.receipt_for(receipts, '186th_folgore')
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:filter_mismatch')
        self.assertNotIn('blitz', self.facts.effective_attributes(other), '非山地 ⇒ 零改动')

    def test_hotchkiss_h35_gains_attack_from_non_french(self):
        run = self.deploy_and_fire(['hotchkiss_h35'], 'a34_comet')
        observer = run['baseline']['observer']
        self.assertTrue(run['receipt']['fired'], run['receipt'])
        self.assertEqual(observer.attack_delta - run['baseline']['attack_delta'], 1,
                         '「获得 +1 攻击力」真的加到自身（相对部署后基线）')
        gs, actions = self.scenario(['hotchkiss_h35'], hand=('1er_bcp',))
        french = gs.players['self'].hand[0]
        self.assertEqual(self.facts.get('1er_bcp')['faction'], 'France')
        actions.deploy('self', french)
        observer = next(inst for inst in gs.players['self'].units_on_board()
                        if inst.card_id == 'hotchkiss_h35')
        delta = observer.attack_delta
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=french))
        receipt = self.receipt_for(receipts, 'hotchkiss_h35')
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:filter_mismatch')
        self.assertEqual(observer.attack_delta, delta, '法国单位被「非法国」排除 ⇒ 零改动')

    def test_dornier_do_18g_moves_deployed_to_frontline(self):
        run = self.deploy_and_fire(['dornier_do_18g'], 'm6')
        deployed = run['deployed']
        self.assertTrue(run['receipt']['fired'], run['receipt'])
        self.assertEqual(deployed.zone, 'frontline', '「使其移至前线」真的移动了被部署者')
        gs, actions = self.scenario(['dornier_do_18g'], hand=('m6',))
        observer = next(inst for inst in gs.players['self'].units_on_board()
                        if inst.card_id == 'dornier_do_18g')
        params = planner.plan_head(self.text('dornier_do_18g'))[2]
        ok, reason = planner.guard_event(actions, observer, params,
                                         Event('unit_deployed', side='self', inst=observer))
        self.assertFalse(ok)
        self.assertEqual(reason, 'other_is_source', '「其他友方」排除观察者自身')

    def test_battle_mk_i_pl_buffs_exile_unit(self):
        run = self.deploy_and_fire(['battle_mk_i_pl'], '1st_grenadier_regiment')
        deployed = run['deployed']
        self.assertTrue(run['receipt']['fired'], run['receipt'])
        self.assertEqual((deployed.attack_delta, deployed.defense_delta), (1, 1),
                         '「使其获得 +1+1」真的加到被部署的流亡单位')
        gs, actions = self.scenario(['battle_mk_i_pl'], hand=('m6',))
        other = gs.players['self'].hand[0]
        actions.deploy('self', other)
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=other))
        receipt = self.receipt_for(receipts, 'battle_mk_i_pl')
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:filter_mismatch')
        self.assertEqual((other.attack_delta, other.defense_delta), (0, 0), '非流亡 ⇒ 零改动')

    def test_12th_guards_mechanised_guard_is_the_observable_part(self):
        """① 的正文「升为老兵。」`run_face_body` 尚未绑定自身 ⇒ 只到"守卫放行＋交出正文"。"""
        run = self.deploy_and_fire(['12th_guards_mechanised'], 'm6')
        receipt = run['receipt']
        self.assertTrue(receipt['body_ran'], receipt)
        self.assertIn('promote', (receipt['result'] or {}).get('templates', []))
        self.assertFalse(receipt['fired'], '正文仍拿回「该效果需要自身实例」（已如实记录）')
        reasons = [clause.get('result', {}).get('reason')
                   for clause in (receipt['result'] or {}).get('runs', [])]
        self.assertIn('该效果需要自身实例', reasons)
        gs, actions = self.scenario(['12th_guards_mechanised'], hand=('102_grenadier',))
        weak = gs.players['self'].hand[0]
        actions.deploy('self', weak)
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=weak))
        receipt = self.receipt_for(receipts, '12th_guards_mechanised')
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:attack_below_min')
        self.assertIsNone(receipt['result'], '守卫拒绝时不执行正文')
        gs, actions = self.scenario(['12th_guards_mechanised'],
                                    hand=('110_panzergrenadier',))
        strong = gs.players['self'].hand[0]
        actions.deploy('self', strong)
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=strong))
        receipt = self.receipt_for(receipts, '12th_guards_mechanised')
        self.assertEqual(receipt['skipped'], 'event_guard:filter_mismatch',
                         '攻击力够但不是坦克')

    def test_14_panzergrenadier_verb_first_shape(self):
        run = self.deploy_and_fire(['14_panzergrenadier'], 'm6')
        receipt = run['receipt']
        self.assertTrue(receipt['body_ran'], receipt)
        self.assertIn('promote', (receipt['result'] or {}).get('templates', []))
        gs, actions = self.scenario(['14_panzergrenadier'], hand=('102_grenadier',))
        infantry = gs.players['self'].hand[0]
        actions.deploy('self', infantry)
        receipts = planner.fire(actions, 'self',
                                Event('unit_deployed', side='self', inst=infantry))
        receipt = self.receipt_for(receipts, '14_panzergrenadier')
        self.assertEqual(receipt['skipped'], 'event_guard:filter_mismatch',
                         '步兵不满足「友方部署坦克时」')

    def test_96_infantry_regiment_guard_passes_but_body_binding_missing(self):
        run = self.deploy_and_fire(['96_infantry_regiment'], 'm6')
        receipt = run['receipt']
        self.assertTrue(receipt['body_ran'], receipt)
        self.assertIn('destroy_self', (receipt['result'] or {}).get('templates', []))
        self.assertFalse(receipt['fired'], '正文未绑定自身（已如实记录）')
        survivors = [inst.card_id for inst in run['gs'].players['self'].units_on_board()]
        self.assertIn('96_infantry_regiment', survivors, '观察者没有被误消灭')

    def test_refused_cards_produce_no_state_change(self):
        """`REFUSED` 的卡头能认出，但正文不可执行 ⇒ 实测零状态变化（宁缺勿错）。"""
        for card_id in ('77th_guards', '57th_rifles'):
            with self.subTest(card_id=card_id):
                run = self.deploy_and_fire([card_id], 'm6')
                receipt = run['receipt']
                self.assertIsNotNone(receipt)
                self.assertFalse(receipt['fired'], receipt)
                deployed = run['deployed']
                self.assertEqual((deployed.attack_delta, deployed.defense_delta), (0, 0))
                observer = run['baseline']['observer']
                self.assertEqual(observer.attack_delta, 0)
                self.assertEqual(observer.defense_delta, 0)


class MergeCompatTests(_Base):
    """⑤ 与既有头 1 的合并兼容性读数。"""

    def test_overlapping_cards_have_equal_common_filter_fields(self):
        overlap = 0
        for card_id, _family in planner.COVERED:
            text = self.text(card_id)
            mine = planner.plan_head(text)
            theirs = dispatch.plan_trigger_head(text)
            if theirs is None:
                continue
            overlap += 1
            their_spec = theirs[2]['filter']
            my_spec = mine[2]['filter']
            for key in COMMON_FILTER_KEYS:
                with self.subTest(card_id=card_id, key=key):
                    self.assertEqual(their_spec.get(key), my_spec.get(key))
        self.assertGreaterEqual(overlap, 6, '至少 6 张与头 1 重叠且字段一致')

    def test_coverage_is_a_superset_of_head_one(self):
        deploy_cards = [card_id for card_id in sorted(self.facts.catalog.cards)
                        if re.search(r'部署(?:或加入)?[^，。]{0,8}时[，,]',
                                     self.facts.get(card_id)['effect'] or '')]
        mine = [cid for cid in deploy_cards
                if planner.plan_head(self.facts.get(cid)['effect'] or '') is not None]
        theirs = [cid for cid in deploy_cards
                  if dispatch.plan_trigger_head(self.facts.get(cid)['effect'] or '')
                  is not None]
        only_mine = sorted(set(mine) - set(theirs))
        self.assertGreaterEqual(len(mine), 40, '本层应覆盖 40+ 张部署头卡')
        self.assertGreaterEqual(len(only_mine), 12, '本层至少多认 12 张（超集）')
        for card_id in ('14_panzergrenadier', '199th_rifle_regiment', 'battle_mk_i_pl',
                        'p40b_tomahawk', 'argyllshire_highlanders', 'oxford'):
            with self.subTest(card_id=card_id):
                self.assertIn(card_id, only_mine,
                              '既有头 1 认不出（动词在前／阵营并列／词条筛选／或加入）')

    def test_head_shape_is_merge_ready(self):
        head, kind, params = planner.plan_head(self.text('199th_rifle_regiment'))
        self.assertEqual(head, 'deploy_filtered')
        self.assertEqual(kind, 'unit_deployed')
        for key in ('body', 'once', 'duration', 'other', 'filter', 'filter_text',
                    'include_join', 'family', 'follow_sentences', 'refuse',
                    'body_binding', 'assumption'):
            self.assertIn(key, params, key)


if __name__ == '__main__':
    unittest.main(verbosity=2)
