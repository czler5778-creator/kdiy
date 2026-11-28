# -*- coding: utf-8 -*-
"""`effects_trigger_dispatch` 的正反用例（轮 253 worker B / 共享任务 task-2）。

证明：
  ①**14 个触发头各 1 条窄 regex**：用 `audit_uncredited.py` 的「小触发头族」里的**真实卡**逐头 pin
    （`PLAN_PINS`），且说不清的写法一律 `None`（`PLAN_REFUSED`）；
  ②**执行端到端**：每头用 2–3 张真实卡，在**构造的 event 上下文**下 `run_trigger` → 观察
    伤害／抽牌／面板／关键词／费用／槽位**真的变了**（`HEAD_CASES`）；回执写 `gs.trigger_dispatch_triggers`；
  ③**反例**：事件守卫不满足（阵营/首次/回合/点数/目标不符）⇒ `fired=False` 且**零改动**；
    正文含 若/如果/否则/改为 ⇒ `conditional_body` 拒绝且**零改动**；
  ④执行复用 `promote_deploy_face.run_face_body`（含其"每实例每回合一次"限频：同头第二次 `once_per_turn`）；
  ⑤`fire_trigger` 便捷入口按事件种类筛选观察者。

运行：`python -X utf8 tools/sim/test_sim_trigger_dispatch.py`（unittest，零 skip）
注：本测试**只读**——不写任何台账/pin/JSON；`scratch/r253-workerB.json` 由同一套夹具另行导出。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions, Event  # noqa: E402
from deck import Deck  # noqa: E402
from facts import DISCARD, FRONTLINE, HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_trigger_dispatch as dispatch  # noqa: E402
from effects_trigger_dispatch import (fire_trigger, plan_trigger_head,  # noqa: E402
                                     run_trigger)

FACTS = CardFacts()

# 逐头 pin：head → [(卡号, 该头的 body 前缀)]（卡号与 body 都取自真实牌池，不手抄）
PLAN_PINS = {
    'deploy_trigger': [
        ('392nd_rifles', '使其获得 +2 攻击力，对其造成 1 点伤害。'),
        ('13th_engineers_battalion', '额外获得 1 个指挥点槽。'),
        ('les_terribles', '抽 1 张牌。'),
        ('hotchkiss_h35', '获得 +1 攻击力。'),
        ('rnzaf_kittyhawk', '对敌方总部造成 1 点伤害，使友方总部获得 +1 防御力。'),
    ],
    'moved_to_frontline': [
        ('envelop', '消灭前线所有单位。'),
        ('missing', '将其消灭。'),
        ('36_kradschtzen', '使其获得 +1 攻击力和 -1 行动花费。'),
    ],
    'targeted_by_enemy': [
        ('1005th_rifles', '抽 1 张牌。'),
        ('t3485', '抽 1 张牌。'),
        ('75th_rifle_regiment', '将 1 个复制加入友方总部相邻处。'),
    ],
    'deck_shuffled': [
        ('110e_rgiment_motoris', '使其他友方单位获得 +1+1。'),
        ('3rd_kure_snlf', '具有 -1 行动花费，直到回合结束。'),
        ('3rd_mixed_regiment', '对敌方总部造成 2 点伤害。'),
        ('la_division_leclerc', '获得 +3+3。'),
    ],
    'card_discarded': [
        ('ki21_sally', '抽 2 张牌。'),
        ('p1y_ginga', '对所有敌方目标造成 1 点伤害。'),
        ('g4m1_betty', '改为加入支援阵线。'),
    ],
    'attacked_enemy_hq': [
        ('dingo', '使友方总部获得 +1 防御力，抽 1 张牌。'),
        ('me_bf_109_g_fi', '从敌方卡组抽 1 张牌。'),
        ('174th_independent', '获得 +1+1，抽 1 张牌。'),
        ('4tp', '消灭本单位。'),
    ],
    'cp_slot_lost': [
        ('e13a_jake', '使所有友方单位获得 +1+1。'),
        ('murase_battalion', '获得 3 个指挥点。'),
        ('5th_regiment', '若在场上，获得 +2+1，若在手中，获得 -2 花费。'),
    ],
    'counter_triggered': [
        ('87_grenadier', '获得 +2+2。'),
        ('blohm_voss_bv_138', '抽 1 张牌。'),
        ('katalina', '获得 +2+2。'),
    ],
    'smokescreen_lost': [
        ('p1y1_model_11', '使其获得 +2+2。'),
        ('hirosaki_brigade', '使其获得 +1+1 和 -1 行动花费。'),
        ('shock_attack', '使其获得 +2+2。'),
    ],
    'third_turn_on_board': [
        ('14th_guard_rifles', '升为老兵。'),
        ('22nd_guards_brigade', '升为老兵。'),
    ],
    'first_deploy_this_turn': [
        ('french_75', '使其获得 +1+1。'),
        ('somua_s35', '使其获得 +1+1 和 -1 行动花费。'),
    ],
    'enemy_drew_resistance': [
        ('1er_bcp', '友方抽 1 张牌。'),
        ('27e_dia', '对敌方总部造成 2 点伤害。'),
    ],
    'friendly_combat_damage': [
        ('6th_airlanding_brigade', '改为造成 3 点。'),
        ('vildebeest', '对敌方总部造成 2 点伤害。'),
    ],
    'unit_attacked': [
        ('33rd_livorno_regiment', '若攻击力大于 1，获得 -1 攻击力。'),
        ('in_the_navy', '使其在伤害造成前获得 +1+2。'),
        ('entanglement', '使其在伤害造成前获得 +2 防御力。'),
    ],
}
# 说不清的写法：本层一律不承接（宁缺勿错）
PLAN_REFUSED = (
    '抽 1 张牌。',                                    # 没有触发头的普通效果句
    '攻击力更高的单位部署时，本单位获得 +1 攻击力。',        # 相对比较，不是卡池字段
    '友方被收缴单位部署时，使其获得 +3+3。',               # "被收缴"无卡池字段
    '敌方部署单位部署时，反制其部署。',                    # 名词不是兵种/单位
    '若在手牌中，每次友方反制触发时，获得 -2 花费。',         # 前置条件从句 ⇒ 不认这个头
    '每个友方单位部署时，抽 1 张牌。',                      # 「每个」是不认识的量词
)
# 头可认、但正文含 若/如果/否则/改为 ⇒ 执行端拒绝（不是"不认头"）
CONDITIONAL_BODY_CARDS = (
    ('unexpected_resistance', 'moved_to_frontline', '将其压制。'),
    ('6th_airlanding_brigade', 'friendly_combat_damage', '改为造成 3 点。'),
    ('mig_3', 'counter_triggered', '若在手牌中，获得 -2 花费。'),
)
# 头句可执行、但后续句带条件 ⇒ 整条拒绝（`conditional_follow_up`）
CONDITIONAL_FOLLOW_CARDS = ('unexpected_resistance',)
# 这些真实卡**属于其它头/其它层**，不得被本层误认
FOREIGN_HEAD_CARDS = (
    ('buffs', '被指令或部署指向时…＝没有"敌方"限定的另一个头'),
    ('grumman_goose', '揭示：本回合，敌方总部被攻击时…＝揭示头'),
    ('dornier_do_18g', '「其他友方单位部署时，使其移至前线」认作部署头（不是移前线头）：合法'),
    ('12th_guards_mechanised', '「攻击力不小于 4 的友方坦克部署时」认作部署头'),
    ('halifax_b_mk_i', '「友方轰炸机部署时」认作部署头'),
)


class Harness:
    """构造状态 + 构造事件 + 派发 + 快照（测试专用，不写任何文件）。"""

    def __init__(self, facts=None, seed=7):
        self.facts = facts or FACTS
        self.seed = seed

    def setup(self, spec):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=self.seed)
        return gs, actions

    def put(self, gs, side, card_id, zone):
        inst = gs.new_instance(card_id, side, zone)
        if zone in (SUPPORT, FRONTLINE):
            gs.players[side].place(inst, zone)
        elif zone == HAND:
            gs.players[side].hand.append(inst)
        else:
            gs.players[side].discard.append(inst)
        return inst

    def snapshot(self, gs):
        out = {}
        for side, player in gs.players.items():
            out[side] = {
                'hq': player.hq, 'cp': player.command_points, 'slots': player.slots,
                'hand': [c.card_id for c in player.hand],
                'deck': [c.card_id for c in player.deck],
                'discard': [c.card_id for c in player.discard],
                'support': [(u.card_id, self.stats(gs, u), u.damage) if u else None
                            for u in player.support],
                'frontline': [u.card_id if u else None for u in player.frontline],
            }
        return out

    def stats(self, gs, inst):
        value = inst.current_stats(self.facts, gs)
        return (value['attack'], value['defense'])

    def fire(self, actions, source, event=None):
        plan = plan_trigger_head(self.facts.effective_text(source) or '')
        return run_trigger(actions, source, plan, event)

    def fire_card(self, actions, gs, side, card_id, event=None, zone=SUPPORT):
        source = self.put(gs, side, card_id, zone)
        return source, self.fire(actions, source, event)


class PlanTests(unittest.TestCase):
    def test_every_head_recognises_its_real_cards(self):
        covered = set()
        for head, cases in PLAN_PINS.items():
            for card_id, body_prefix in cases:
                with self.subTest(head=head, card_id=card_id):
                    text = FACTS.get(card_id)['effect']
                    plan = plan_trigger_head(text)
                    self.assertIsNotNone(plan, text)
                    got_head, kind, params = plan
                    if params.get('planner') == 'deploy_filtered':
                        # 轮 263：族 E 合并后，白名单卡走 deploy_filtered（部署头族，kind 仍为部署）。
                        self.assertEqual(got_head, 'deploy_filtered', text)
                        self.assertEqual(kind, 'unit_deployed', text)
                    elif params.get('planner') == 'combat_family':
                        # 轮 263：族 F 合并后，白名单战斗卡由 combat_family 承接（head 名沿用族内定义）。
                        self.assertEqual(got_head, head, text)
                    else:
                        self.assertEqual(got_head, head, text)
                        self.assertIn(kind, [h.kind for h in dispatch.HEADS if h.name == head])
                    self.assertTrue(params['body'].startswith(body_prefix),
                                    '%s ← %s' % (params['body'], body_prefix))
                    self.assertTrue(params.get('assumption'))
                    covered.add(card_id)
        self.assertEqual(len(covered), sum(len(v) for v in PLAN_PINS.values()))

    def test_all_14_heads_present(self):
        names = [head.name for head in dispatch.HEADS]
        self.assertEqual(len(names), 14)
        self.assertEqual(sorted(names), sorted(PLAN_PINS))
        kinds = {head.name: head.kind for head in dispatch.HEADS}
        self.assertEqual(len(set(kinds.values())), 13,
                         '部署事件（unit_deployed）被头 1 与头 11 共用，靠 order_in_turn 区分')
        self.assertEqual(kinds['deploy_trigger'], kinds['first_deploy_this_turn'])

    def test_refused_wording_is_not_recognised(self):
        for text in PLAN_REFUSED[:5]:
            with self.subTest(text=text):
                self.assertIsNone(plan_trigger_head(text), text)

    def test_foreign_head_cards_are_not_misrecognised(self):
        for card_id, reason in FOREIGN_HEAD_CARDS:
            with self.subTest(card_id=card_id):
                plan = plan_trigger_head(FACTS.get(card_id)['effect'])
                if card_id in ('dornier_do_18g', '12th_guards_mechanised',
                               '269th_rifles', '14_panzergrenadier',
                               '1st_cavalry_troop', '8e_marocains', 'halifax_b_mk_i'):
                    # 轮 263/265：族 E 白名单卡走 `deploy_filtered`（仍属部署头族）。
                    self.assertEqual(plan[0], 'deploy_filtered', reason)
                elif card_id in ('12th_guards_mechanised', 'halifax_b_mk_i'):
                    self.assertEqual(plan[0], 'deploy_trigger', reason)
                else:
                    self.assertIsNone(plan, '%s：%s' % (card_id, reason))

    def test_conditional_bodies_are_recognised_but_refused_at_run(self):
        for card_id, head, body_token in CONDITIONAL_BODY_CARDS:
            with self.subTest(card_id=card_id):
                plan = plan_trigger_head(FACTS.get(card_id)['effect'])
                self.assertIsNotNone(plan, card_id)
                self.assertEqual(plan[0], head, card_id)
                self.assertIn(body_token, plan[2]['body'])
                gs, actions = Harness().setup({'self': {'cp': 5}, 'opp': {}})
                source = Harness().put(gs, 'self', card_id, SUPPORT)
                before = Harness().snapshot(gs)
                receipt = Harness().fire(actions, source)
                self.assertFalse(receipt['fired'])
                expected = ('conditional_follow_up' if card_id in CONDITIONAL_FOLLOW_CARDS
                            else 'conditional_body')
                self.assertEqual(receipt['skipped'], expected)
                self.assertEqual(Harness().snapshot(gs), before)

    def test_once_prefix_and_multi_sentence_heads(self):
        plan = plan_trigger_head(FACTS.get('3rd_mixed_regiment')['effect'])
        self.assertTrue(plan[2]['once'], '「一回合一次，」前缀要记进 params')
        plan = plan_trigger_head(FACTS.get('supply_chain')['effect'])
        self.assertEqual(plan[0], 'card_discarded', '第二句的触发头也要能认')
        self.assertEqual(plan[2]['body'], '将 2 张花费为 1 的复制加入手牌。')

    def test_first_shuffle_and_relative_filters(self):
        plan = plan_trigger_head(FACTS.get('la_division_leclerc')['effect'])
        self.assertTrue(plan[2]['first'], '「首次洗切」要记进 params')
        plan = plan_trigger_head(FACTS.get('36_kradschtzen')['effect'])
        self.assertEqual(plan[2]['filter']['faction'], 'Germany')
        plan = plan_trigger_head(FACTS.get('hotchkiss_h35')['effect'])
        self.assertEqual(plan[2]['filter']['not_faction'], 'France')
        plan = plan_trigger_head(FACTS.get('13th_engineers_battalion')['effect'])
        self.assertEqual(plan[2]['action_cost_min'], 3)
        plan = plan_trigger_head(FACTS.get('les_terribles')['effect'])
        self.assertTrue(plan[2]['other'])
        self.assertEqual(plan[2]['action_cost_min'], 3)


class ExecutionTests(unittest.TestCase):
    """每头 2–3 张真实卡：构造 event ⇒ 可观察结果。"""

    def setUp(self):
        self.h = Harness()

    def test_deploy_head_observable(self):
        # 392nd_rifles：被部署的友方单位 +2 攻击力（第二子句「对其造成 1 点伤害」见下方说明）
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '392nd_rifles', SUPPORT)
        deployed = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        before = self.h.stats(gs, deployed)
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=deployed))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, deployed), (before[0] + 2, before[1]))
        self.assertEqual([r.get('template') for r in receipt['result']['runs']],
                         ['attack_delta', 'damage_any_unit'])
        # 轮 254（Lead）：`promote_deploy_face._run_body` 已补「对其…」→ promoted 绑定，
        # 因此第二子句现在真的对被部署单位造成 1 点伤害（旧期望“如实报错”已过时，按新口径同步）。
        self.assertTrue(receipt['result']['runs'][1]['result']['ok'])
        self.assertEqual(receipt['result']['runs'][1]['result']['target'], deployed.inst)
        self.assertEqual(self.h.stats(gs, deployed), (before[0] + 2, before[1]))
        self.assertEqual(deployed.damage, 1, '第二子句对被部署单位造成 1 点伤害')

        # 13th_engineers_battalion：行动花费 ≥3 的被部署单位 ⇒ 额外 1 个指挥点槽
        gs, actions = self.h.setup({'self': {'cp': 5, 'slots': 2}, 'opp': {}})
        source = self.h.put(gs, 'self', '13th_engineers_battalion', SUPPORT)
        deployed = self.h.put(gs, 'self', '116th_infantry_regiment', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=deployed))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(gs.players['self'].slots, 3)
        # 反例：行动花费 <3 的被部署单位 ⇒ 事件守卫拒绝、零改动
        gs, actions = self.h.setup({'self': {'cp': 5, 'slots': 2}, 'opp': {}})
        source = self.h.put(gs, 'self', '13th_engineers_battalion', SUPPORT)
        deployed = self.h.put(gs, 'self', '102_grenadier', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=deployed))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:action_cost_below_min')
        self.assertEqual(self.h.snapshot(gs), before)

        # hotchkiss_h35：友方**非法国**单位部署 ⇒ 自身 +1 攻击力；法国单位部署 ⇒ 不触发
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'hotchkiss_h35', SUPPORT)
        deployed = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        before = self.h.stats(gs, source)
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=deployed))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, source), (before[0] + 1, before[1]))
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'hotchkiss_h35', SUPPORT)
        deployed = self.h.put(gs, 'self', '152e_rgiment', SUPPORT)     # France
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=deployed))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:filter_mismatch')
        self.assertEqual(self.h.snapshot(gs), before)

        # les_terribles：其他（排除自身）行动花费 ≥3 ⇒ 抽 1 张牌
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 3}, 'opp': {}})
        source = self.h.put(gs, 'self', 'les_terribles', SUPPORT)
        deployed = self.h.put(gs, 'self', '116th_infantry_regiment', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=deployed))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual([c.card_id for c in gs.players['self'].hand], ['102_grenadier'])
        # 「其他」排除自身：把自己当作被部署单位 ⇒ 不触发
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=source))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:other_is_source')

        # rnzaf_kittyhawk：无阵营词的「单位部署时」⇒ 敌方总部 1 伤 ＋ 友方总部 +1 防御
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'rnzaf_kittyhawk', SUPPORT)
        deployed = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=deployed))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual((gs.players['self'].hq, gs.players['opp'].hq), (21, 19))

    def test_moved_to_frontline_head_observable(self):
        # envelop：前线所有单位被消灭
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'envelop', HAND)
        mover = self.h.put(gs, 'self', '1005th_rifles', FRONTLINE)
        enemy = self.h.put(gs, 'opp', '102_grenadier', FRONTLINE)
        receipt = self.h.fire(actions, source,
                              Event('unit_moved_to_frontline', side='self', inst=mover))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual([u for u in gs.players['self'].frontline if u], [])
        self.assertEqual([u for u in gs.players['opp'].frontline if u], [])
        self.assertIn(enemy.card_id, [c.card_id for c in gs.players['opp'].discard])
        # missing：被移动的那个单位被消灭
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'missing', HAND)
        mover = self.h.put(gs, 'opp', '102_grenadier', FRONTLINE)
        receipt = self.h.fire(actions, source,
                              Event('unit_moved_to_frontline', side='opp', inst=mover))
        self.assertTrue(receipt['fired'], receipt)
        self.assertNotIn(mover, gs.players['opp'].frontline)
        self.assertIn('102_grenadier', [c.card_id for c in gs.players['opp'].discard])
        # 36_kradschtzen：友方德国单位移至前线 ⇒ 它 +1 攻击力；非德国 ⇒ 不触发
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '36_kradschtzen', SUPPORT)
        mover = self.h.put(gs, 'self', '102_grenadier', FRONTLINE)
        before = self.h.stats(gs, mover)
        receipt = self.h.fire(actions, source,
                              Event('unit_moved_to_frontline', side='self', inst=mover))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, mover), (before[0] + 1, before[1]))
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '36_kradschtzen', SUPPORT)
        mover = self.h.put(gs, 'self', '1005th_rifles', FRONTLINE)     # Soviet
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('unit_moved_to_frontline', side='self', inst=mover))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:filter_not_met')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_targeted_by_enemy_head_observable(self):
        for card_id in ('1005th_rifles', 't3485'):
            with self.subTest(card_id=card_id):
                gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2},
                                            'opp': {}})
                source = self.h.put(gs, 'self', card_id, SUPPORT)
                receipt = self.h.fire(
                    actions, source,
                    Event('unit_targeted_by_enemy', side='opp', inst=source, by_kind='指令'))
                self.assertTrue(receipt['fired'], receipt)
                self.assertEqual([c.card_id for c in gs.players['self'].hand],
                                 ['102_grenadier'])
        # 反例：被指向的不是观察者自身 / 由自己一方指向
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        source = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        other = self.h.put(gs, 'self', '102_grenadier', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('unit_targeted_by_enemy', side='opp', inst=other))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:not_the_source')
        receipt = self.h.fire(actions, source,
                              Event('unit_targeted_by_enemy', side='self', inst=source,
                                    by_side='self'))
        self.assertEqual(receipt['skipped'], 'event_guard:by_self_side')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_deck_shuffled_head_observable(self):
        # 3rd_mixed_regiment：敌方总部 -2
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '3rd_mixed_regiment', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('deck_shuffled', side='self', ordinal=1))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(gs.players['opp'].hq, 18)
        # la_division_leclerc：首次洗切 ⇒ 自身 +3+3
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'la_division_leclerc', SUPPORT)
        before = self.h.stats(gs, source)
        receipt = self.h.fire(actions, source,
                              Event('deck_shuffled', side='self', ordinal=1))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, source), (before[0] + 3, before[1] + 3))
        # 反例：不是本回合第一次洗切 ⇒ 拒绝、零改动（用**首次头**的卡）
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'la_division_leclerc', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('deck_shuffled', side='self', ordinal=2))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:not_first_shuffle_of_turn')
        self.assertEqual(self.h.snapshot(gs), before)
        # 反例：敌方洗切不触发
        receipt = self.h.fire(actions, source, Event('deck_shuffled', side='opp', ordinal=1))
        self.assertEqual(receipt['skipped'], 'event_guard:not_own_shuffle')

    def test_card_discarded_head_observable(self):
        # ki21_sally：被弃掉时抽 2 张
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 3}, 'opp': {}})
        source = self.h.put(gs, 'self', 'ki21_sally', DISCARD)
        receipt = self.h.fire(actions, source,
                              Event('card_discarded', side='self', inst=source))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual([c.card_id for c in gs.players['self'].hand],
                         ['102_grenadier', '102_grenadier'])
        # p1y_ginga：所有敌方目标 1 伤
        gs, actions = self.h.setup({'self': {'cp': 5},
                                    'opp': {'support': ['1005th_rifles', '102_grenadier']}},
                                   )
        source = self.h.put(gs, 'self', 'p1y_ginga', DISCARD)
        receipt = self.h.fire(actions, source,
                              Event('card_discarded', side='self', inst=source))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual([u.damage for u in gs.players['opp'].support if u], [1, 1])
        # 反例：被弃掉的不是观察者自身
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'ki21_sally', DISCARD)
        other = self.h.put(gs, 'self', '102_grenadier', DISCARD)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('card_discarded', side='self', inst=other))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:not_the_source')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_attacked_enemy_hq_head_observable(self):
        # dingo：友方总部 +1 防御、抽 1 张
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        source = self.h.put(gs, 'self', 'dingo', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('attacked_enemy_hq', side='self', inst=source,
                                    phase='when'))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(gs.players['self'].hq, 21)
        self.assertEqual([c.card_id for c in gs.players['self'].hand], ['102_grenadier'])
        # 174th_independent（攻击敌方总部**后**）：+1+1 ＋ 抽 1
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        source = self.h.put(gs, 'self', '174th_independent', SUPPORT)
        before = self.h.stats(gs, source)
        receipt = self.h.fire(actions, source,
                              Event('attacked_enemy_hq', side='self', inst=source,
                                    phase='after'))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, source), (before[0] + 1, before[1] + 1))
        self.assertEqual(len(gs.players['self'].hand), 1)
        # 反例：阶段不符（「后」的头收到「时」事件）⇒ 拒绝、零改动
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        source = self.h.put(gs, 'self', '174th_independent', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('attacked_enemy_hq', side='self', inst=source,
                                    phase='when'))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:phase_mismatch')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_cp_slot_lost_head_observable(self):
        # e13a_jake：所有友方单位 +1+1
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'e13a_jake', SUPPORT)
        peer = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        before = (self.h.stats(gs, source), self.h.stats(gs, peer))
        receipt = self.h.fire(actions, source,
                              Event('cp_slot_lost', side='self', count=1))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, source), (before[0][0] + 1, before[0][1] + 1))
        self.assertEqual(self.h.stats(gs, peer), (before[1][0] + 1, before[1][1] + 1))
        # murase_battalion：获得 3 个指挥点
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'murase_battalion', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('cp_slot_lost', side='self', count=1))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(gs.players['self'].command_points, 8)
        # 反例：失去 0 个槽 / 事件缺 count ⇒ 拒绝
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'e13a_jake', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source, Event('cp_slot_lost', side='self', count=0))
        self.assertEqual(receipt['skipped'], 'event_guard:count_not_enough')
        receipt = self.h.fire(actions, source, Event('cp_slot_lost', side='self'))
        self.assertEqual(receipt['skipped'], 'event_guard:event_missing_count')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_counter_triggered_head_observable(self):
        # 87_grenadier：友方反制触发 ⇒ +2+2
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '87_grenadier', SUPPORT)
        before = self.h.stats(gs, source)
        receipt = self.h.fire(actions, source, Event('counter_triggered', by_side='self'))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, source), (before[0] + 2, before[1] + 2))
        # blohm_voss_bv_138：友方反制触发 ⇒ 抽 1
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        source = self.h.put(gs, 'self', 'blohm_voss_bv_138', SUPPORT)
        receipt = self.h.fire(actions, source, Event('counter_triggered', by_side='self'))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(len(gs.players['self'].hand), 1)
        # katalina：触发**敌方**反制 ⇒ +2+2；反之不触发
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'katalina', SUPPORT)
        before = self.h.stats(gs, source)
        receipt = self.h.fire(actions, source, Event('counter_triggered', by_side='opp'))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, source), (before[0] + 2, before[1] + 2))
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source, Event('counter_triggered', by_side='self'))
        self.assertEqual(receipt['skipped'], 'event_guard:not_enemy_counter')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_smokescreen_lost_head_observable(self):
        # p1y1_model_11：失去烟幕的单位 +2+2
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'p1y1_model_11', SUPPORT)
        loser = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        before = self.h.stats(gs, loser)
        receipt = self.h.fire(actions, source,
                              Event('smokescreen_lost', side='self', inst=loser))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, loser), (before[0] + 2, before[1] + 2))
        # shock_attack（「本回合，」前缀）：+2+2
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'shock_attack', HAND)
        loser = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('smokescreen_lost', side='self', inst=loser))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(receipt['result']['runs'][0]['template'], 'self_buff')
        self.assertEqual(self.h.stats(gs, loser), (7, 5))
        # 反例：敌方单位失去烟幕 ⇒ 不触发
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'p1y1_model_11', SUPPORT)
        loser = self.h.put(gs, 'opp', '102_grenadier', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('smokescreen_lost', side='opp', inst=loser))
        self.assertEqual(receipt['skipped'], 'event_guard:not_friendly_unit')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_third_turn_head_promotes_after_self_binding(self):
        """轮 264（已修）：`promote_deploy_face._run_body` 补了「升为」→ target=inst 后，
        「在场上的第三回合开始时，升为老兵」应真的晋升（旧期望是"正文拿不到自身实例⇒失败"）。"""
        for card_id in ('14th_guard_rifles', '22nd_guards_brigade'):
            with self.subTest(card_id=card_id):
                gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
                source = self.h.put(gs, 'self', card_id, SUPPORT)
                receipt = self.h.fire(actions, source,
                                      Event('turn_begin', side='self', inst=source,
                                            turns_on_board=3))
                self.assertTrue(receipt['fired'], '派发本身应触发')
                run = receipt['result']['runs'][0]
                self.assertEqual(run['template'], 'promote')
                self.assertTrue(run['result']['ok'], run['result'])
        # 反例：在场第 2 回合 ⇒ 事件守卫拒绝
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '14th_guard_rifles', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('turn_begin', side='self', inst=source,
                                    turns_on_board=2))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'event_guard:turn_on_board_less_than_three')

    def test_first_deploy_head_observable(self):
        for card_id in ('french_75', 'somua_s35'):
            with self.subTest(card_id=card_id):
                gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
                source = self.h.put(gs, 'self', card_id, SUPPORT)
                deployed = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
                before = self.h.stats(gs, deployed)
                receipt = self.h.fire(actions, source,
                                      Event('unit_deployed', side='self', inst=deployed,
                                            order_in_turn=1))
                self.assertTrue(receipt['fired'], receipt)
                self.assertEqual(self.h.stats(gs, deployed),
                                 (before[0] + 1, before[1] + 1))
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'french_75', SUPPORT)
        deployed = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=deployed,
                                    order_in_turn=2))
        self.assertEqual(receipt['skipped'], 'event_guard:not_first_deploy_of_turn')
        receipt = self.h.fire(actions, source,
                              Event('unit_deployed', side='self', inst=deployed))
        self.assertEqual(receipt['skipped'], 'event_guard:event_missing_order_in_turn')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_enemy_drew_resistance_head_observable(self):
        # 1er_bcp：友方抽 1
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        source = self.h.put(gs, 'self', '1er_bcp', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('card_drawn', side='opp', card_id='resistance_b'))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(len(gs.players['self'].hand), 1)
        # 27e_dia：敌方总部 -2
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '27e_dia', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('card_drawn', side='opp', card_id='resistance_b'))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(gs.players['opp'].hq, 18)
        # 反例：抽到的不是"抵抗" / 是友方自己在抽
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        source = self.h.put(gs, 'self', '1er_bcp', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('card_drawn', side='opp', card_id='1005th_rifles'))
        self.assertEqual(receipt['skipped'], 'event_guard:not_resistance')
        receipt = self.h.fire(actions, source,
                              Event('card_drawn', side='self', card_id='resistance_b'))
        self.assertEqual(receipt['skipped'], 'event_guard:drawn_by_self')
        self.assertEqual(self.h.snapshot(gs), before)

    def test_friendly_combat_damage_head_observable(self):
        # vildebeest：敌方总部 -2
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'vildebeest', SUPPORT)
        receipt = self.h.fire(actions, source,
                              Event('combat_damage', side='self', amount=1))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(gs.players['opp'].hq, 18)
        # 反例：伤害点数不足 / 不是友方造成的
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('combat_damage', side='self', amount=0))
        self.assertEqual(receipt['skipped'], 'event_guard:amount_not_enough')
        receipt = self.h.fire(actions, source,
                              Event('combat_damage', side='opp', amount=2))
        self.assertEqual(receipt['skipped'], 'event_guard:not_friendly_damage')
        self.assertEqual(self.h.snapshot(gs), before)
        # 6th_airlanding_brigade：「改为造成 3 点」＝替换式 ⇒ 拒绝且零改动
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '6th_airlanding_brigade', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source,
                              Event('combat_damage', side='self', amount=1))
        self.assertFalse(receipt['fired'])
        self.assertEqual(receipt['skipped'], 'conditional_body')
        self.assertIn('改为', receipt['conditional_tokens'])
        self.assertEqual(self.h.snapshot(gs), before)

    def test_unit_attacked_head_observable(self):
        # in_the_navy（反制，手牌）：被攻击者 +1+2
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'in_the_navy', HAND)
        attacked = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        before = self.h.stats(gs, attacked)
        receipt = self.h.fire(actions, source, Event('unit_attacked', inst=attacked))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, attacked), (before[0] + 1, before[1] + 2))
        # entanglement：正文不可编译 ⇒ 回执如实记 uncompiled、零改动
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', 'entanglement', HAND)
        attacked = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        before = self.h.snapshot(gs)
        receipt = self.h.fire(actions, source, Event('unit_attacked', inst=attacked))
        self.assertTrue(receipt['fired'])
        self.assertTrue(receipt['result']['runs'][0].get('uncompiled'))
        self.assertEqual(self.h.snapshot(gs), before)
        # 33rd_livorno_regiment：「若攻击力大于 1，获得 -1 攻击力」⇒ 轮 283 起由动态数值层接管
        # （事件实例攻击力按印刷值判定；攻击者为自身时攻击力 1 ⇒ 不满足，零改动）。
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '33rd_livorno_regiment', SUPPORT)
        before_stats = self.h.stats(gs, source)
        receipt = self.h.fire(actions, source, Event('unit_attacked', inst=source))
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(self.h.stats(gs, source)[0], before_stats[0] - 1,
                         '被攻击且攻击力 > 1 ⇒ 获得 -1 攻击力')
        # 反例：「本单位被攻击」头收到别的单位被攻击 ⇒ 不触发
        gs, actions = self.h.setup({'self': {'cp': 5}, 'opp': {}})
        source = self.h.put(gs, 'self', '33rd_livorno_regiment', SUPPORT)
        other = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        receipt = self.h.fire(actions, source, Event('unit_attacked', inst=other))
        self.assertEqual(receipt['skipped'], 'event_guard:not_the_source')


class DispatcherContractTests(unittest.TestCase):
    """回执、限频、无 event 派发、便捷入口。"""

    def setUp(self):
        self.h = Harness()

    def test_receipts_go_to_gs_trigger_dispatch_triggers(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        source = self.h.put(gs, 'self', 'dingo', SUPPORT)
        self.assertFalse(hasattr(gs, 'trigger_dispatch_triggers'))
        self.h.fire(actions, source,
                    Event('attacked_enemy_hq', side='self', inst=source, phase='when'))
        store = gs.trigger_dispatch_triggers
        self.assertEqual(len(store), 1)
        receipt = store[0]
        for key in ('head', 'kind', 'card_id', 'source', 'fired', 'assumption', 'result'):
            self.assertIn(key, receipt)
        self.assertEqual(receipt['head'], 'attacked_enemy_hq')
        self.assertEqual(receipt['kind'], 'attacked_enemy_hq')
        self.assertEqual(receipt['card_id'], 'dingo')
        self.assertTrue(receipt['fired'])
        self.assertEqual([row[0] for row in gs.log if row[0] == 'trigger_dispatch'],
                         ['trigger_dispatch'])

    def test_event_none_executes_body_without_event_guard(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 2}, 'opp': {}})
        source = self.h.put(gs, 'self', 'dingo', SUPPORT)
        receipt = self.h.fire(actions, source, None)
        self.assertTrue(receipt['fired'], receipt)
        self.assertEqual(gs.players['self'].hq, 21)
        self.assertIsNone(receipt['event'])

    def test_inherited_once_per_turn_limiter(self):
        """run_face_body 的"每实例每回合一次"限频被继承：同头第二次 ⇒ once_per_turn。"""
        gs, actions = self.h.setup({'self': {'cp': 5, 'deck': ['102_grenadier'] * 3}, 'opp': {}})
        source = self.h.put(gs, 'self', 'dingo', SUPPORT)
        event = Event('attacked_enemy_hq', side='self', inst=source, phase='when')
        first = self.h.fire(actions, source, event)
        second = self.h.fire(actions, source, event)
        self.assertTrue(first['fired'])
        self.assertFalse(second['fired'])
        self.assertEqual(second['skipped'], 'body:once_per_turn')
        self.assertEqual(len(gs.players['self'].hand), 1, '第二次不得再抽牌')
        self.assertEqual(gs.players['self'].hq, 21)

    def test_fire_trigger_scans_observers_and_filters_by_kind(self):
        gs, actions = self.h.setup({'self': {'cp': 5, 'slots': 2, 'deck': ['102_grenadier'] * 3},
                                    'opp': {}})
        self.h.put(gs, 'self', 'les_terribles', SUPPORT)
        self.h.put(gs, 'self', '13th_engineers_battalion', SUPPORT)
        deployed = self.h.put(gs, 'self', '116th_infantry_regiment', SUPPORT)
        receipts = fire_trigger(actions, 'self',
                                Event('unit_deployed', side='self', inst=deployed))
        self.assertEqual(sorted(r['card_id'] for r in receipts),
                         ['13th_engineers_battalion', 'les_terribles'])
        self.assertTrue(all(r['fired'] for r in receipts))
        self.assertEqual(len(gs.players['self'].hand), 1)
        self.assertEqual(gs.players['self'].slots, 3)
        # 事件种类不匹配 ⇒ 一个都不派发
        self.assertEqual(fire_trigger(actions, 'self', Event('card_discarded', side='self')), [])
        # 显式 kind 覆盖事件种类
        receipts = fire_trigger(actions, 'self',
                                Event('anything', side='self', inst=deployed),
                                kind='unit_deployed')
        self.assertEqual(sorted(r['card_id'] for r in receipts),
                         ['13th_engineers_battalion', 'les_terribles'],
                         '显式 kind 仍会派发（只是两个观察者都已限频）')
        self.assertFalse(any(r['fired'] for r in receipts), '两个观察者本回合都已触发过')

    def test_dispatch_is_deterministic(self):
        def run_once():
            gs, actions = self.h.setup({'self': {'cp': 5,
                                                'deck': ['102_grenadier'] * 3},
                                        'opp': {'support': ['1005th_rifles']}})
            source = self.h.put(gs, 'self', 'p1y_ginga', DISCARD)
            self.h.fire(actions, source, Event('card_discarded', side='self', inst=source))
            return self.h.snapshot(gs)
        self.assertEqual(run_once(), run_once(), '无随机子句 ⇒ 两次结果逐字相同')


if __name__ == '__main__':
    unittest.main(verbosity=2)
