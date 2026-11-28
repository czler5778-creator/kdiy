"""第四十四批：卡片规则层（逐卡规则）的**行为证明** ＋ 两个实测缺陷的回归。

为什么需要（ITEM-0091，所有者要求"不降质"）：
  `receipt_execution_coverage`（第二把尺）此前**完全不认识** `card_rules` 里的逐卡规则，
  于是第 30 步兵团／第 3 装甲掷弹兵团／蓝色军团／虎王坦克／豹式坦克 A 型／别-4／35(t) 坦克
  这 7 张**早已在真实事件上执行**的卡被一律计入「缺接线」——反向空头计数。
  本批给第二把尺加了派生口径，但**口径必须能被行为证明**，否则就是把"规则里有这段代码"
  当成"卡能执行"。因此这里的每个用例都走真实引擎路径（`Movement.move`／`Actions.deploy`／
  `Actions.act` ＋ `drain_events`），断言可观测状态变化；并且：
    · 主张集合必须等于被证明的集合（多了就是口径放宽，测试立刻红）；
    · 没有生产派发点的 kind（实测：`leave_board`）必须**仍算缺口**（不得靠规则代码上线）。

同时修掉本轮实测出的三个问题（都有正/反例）：
  D1 第 3 装甲掷弹兵团未校验行动者国籍 → 非德国单位行动也 +1+1（牌文是「友方**德国**单位行动后」）；
  D2 豹式 A 型「本局对战本单位行动次数」计数挂在规则实例上 → 新建 RuleRegistry 即重置；
  D3 虎王「本单位部署**或**行动后」缺了**部署**半边（通用「部署：」执行器接不到这句）。

跑：python -X utf8 tools/sim/test_sim_card_rule_wiring.py
"""
import json
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions, Event  # noqa: E402
from deck import Deck  # noqa: E402
from facts import FRONTLINE, SUPPORT, CardFacts  # noqa: E402
from movement import Movement  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402

import once_per_turn  # noqa: E402
import receipt_execution_coverage as receipt  # noqa: E402

GREN = '3_panzergrenadier'
INF30 = '30_infantry_regiment'
BLUE = 'blue_legion'
TIGER = 'king_tiger'
PANTHER = 'panther_a_zimmerit'
BE4 = 'beriev_be4'
TANKS = 'panzer_35t'
SOVIET = '102nd_rifles'
KANAZAWA = 'kanazawa_regiment'
DORNIER = 'dornier_do_17z'
SAPPORO = 'sapporo_regiment'

# 第二把尺的"卡片规则层已接线"主张（必须与专项文件的行为证明一一对应）
# 第五批追加：部署观察者族（行为证明见 test_sim_deploy_observers）
# 第六批追加：多子句（airstrike／night_hunters／potez_63_11／ski_troops）与回合结束文本头
#            （行为证明见 test_sim_turn_end_observers）
# 轮 299：`m4a1`（友方因敌方弃牌时抽自身）——行为证明见 test_sim_batch_299。
EXPECTED_CLAIMS = {'m4a1', GREN, INF30, BLUE, TIGER, PANTHER, BE4, TANKS,
                   KANAZAWA, DORNIER,
                   '139_gebirgsjger', '13_gebirgsjger', '15_cm_autokanone', '186th_folgore',
                   '96_infantry_regiment', 'from_the_deep', 'hit_the_drop_point', 'lost_convoy',
                   'airstrike', 'night_hunters', 'potez_63_11', 'ski_troops',
                   '35_grenadier_vet', 't34_1942_b', 'komet', 'pzl_23_karas', 'tigercat', 't35',
                   # 第七批：deploy 语序放宽「单位部署或加入时」（行为证明见 test_sim_deploy_observers）
                   'argyllshire_highlanders', 'caproni_ca_133', 'oxford',
                   # 第 13 轮（口径 A 最低风险措辞族，行为证明见 test_sim_deploy_observer_wording）：
                   #   · 模板放宽同义宾语位「对其造成 N 点伤害」→ careless_talk／pak_36
                   #   · 部署头「单位」可省（省了必须带兵种词）→ 敌方坦克部署时／其他友方英国空军部署时
                   #     → beaufighter_vi_f
                   'careless_talk', 'pak_36', 'beaufighter_vi_f',
                   # 第 22 轮（召唤原语接线）：`event_program.HEADS['turn_end']` 放宽后（允许一个前置
                   # 声明句），TurnEndObserverProgramRule 能认领这批「回合结束时，将 N 个“X”加入…」的卡。
                   # **主张＝规则能服务该卡**，与"该卡能否出场"是两回事：`uusimaa_regiment`／
                   # `f4f4_wildcat` 因召唤未接入 token 被 `machine_turn_support` 的第⑤条挡在**出场**之外，
                   # 但其规则主张仍成立（行为证明见 test_sim_spawn 与 test_sim_machine_turn_derivation）。
                   'night_attack', 'shadow_strike', 'eagle_day', 'danuta',
                   '25th_infantry_regiment', 'final_push', 'honor',
                   'bp43_armored_train', 'uusimaa_regiment', 'edge_of_the_empire',
                   # 第 25 轮：所有者裁定 R23「流亡＝卡池 exile 字段」接线后，
                   # 「其他友方流亡单位部署时…」被 DeployObserverProgramRule 认领
                   'battle_mk_i_pl',
                   # goal 第 12 批：部署头放宽「部署或加入**后**」＋正文表补「（使其）获得 ±N 行动花费」
                   # ⇒ `p40_n5`「敌方单位部署时，使其获得 +2 行动花费。」被观察者规则认领
                   # （行为证明见 test_sim_action_cost_auras.DeployObserverTests）
                   'p40_n5',
                   # goal 第 22 批：回合结束观察者认领「钳击：友方回合结束时，完全修复本单位。」
                   # （行为证明见 test_sim_pincer.PincerGroupAndTurnEndTests）
                   '222nd_guard_rifles',
                   # goal 第 24 批：`repaired` 观察者（`60th_infantry_regiment`）
                   # ＋ 卡组顶族／压制族带出的三张（行为证明见各自专项测试文件）
                   '60th_infantry_regiment', '1357th_rifles', 'seabees', 'the_regulars',
                   # goal 第 25 批：`returned_to_hand` 观察者认领 `iosef_stalin_ii`
                   # （行为证明见 test_sim_returned_observer.py）
                   'iosef_stalin_ii',
                   # goal 第 26 批：`convert` 事件观察者认领三张「友方转换卡牌时，…」
                   # （行为证明见 test_sim_convert_and_turnend.py）
                   '312th_novgorod', '51st_rifle_brigade', 'bergmann_battalion',
    '158th_bushmasters',
    # 轮 137（W-05）：部署观察者族新增「按对战词条数 +N/+N」计划（effects_combat_keywords
    # plan_deploy_keyword_count_buff ＋ deploy_observers 派发）⇒ coastal_battalion_7 主张成立；
    # 行为证明见 test_sim_combat_keywords.py::CoastalBattalionTests。
    'coastal_battalion_7',
    # 轮 138（W-05）：`77th_guards`「其他友方单位部署或加入时，使其获得 1 个随机对战词条」接通
    # （第三种部署计划 plan_deploy_random_keyword＋引擎 RNG 抽官方 7 词条；行为证明见
    # test_sim_combat_keywords.py::Guards77Tests）。
    '77th_guards',   # goal 第 37 批：族批已实现其子句（行为证据＝该层测试）
    # 轮 245：部署观察者正文「使其移至前线。」被 event_program.BODY_SHAPES 认领
    # （行为证明见 test_sim_batch_245.py::Batch245Tests）
    'dornier_do_18g',
    # 轮 251：「友方回合结束时」专用计划 7 张（行为证明见 test_sim_batch_251）
    '1er_hussards', '22_infantry_regiment', '2e_rima', '34th_infantry_regiment',
    '507th_pir', 'c47_skytrain', 'me_bf_110',
}
# 本文件轨迹亲自驱动的卡（其余族的轨迹在各自专项文件里）
TRACED_HERE = {GREN, INF30, BLUE, TIGER, PANTHER, BE4, TANKS, KANAZAWA, DORNIER,
               '139_gebirgsjger', '13_gebirgsjger', '15_cm_autokanone', '186th_folgore',
               '96_infantry_regiment', 'from_the_deep', 'hit_the_drop_point', 'lost_convoy'}
# 规则命中 text_pattern 但**没实现该卡子句**的卡：必须留在缺口里
NOT_SERVED = {SAPPORO}
# goal 第 37 批：`158th_bushmasters`（单位被完全修复时按修复数值随机分配伤害给敌方）
# 已由族批 `effects_random_filter_batch.repaired_amount_random_enemy_damage` 实现
# （真实链路：受伤→完全修复→`repaired` 观察者→模板；行为证据＝该层测试）⇒ 从 NOT_SERVED 移出。
# （族批如实拒绝）⇒ 必须留在缺口里。


class _Base(unittest.TestCase):
    traces = []

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    @classmethod
    def tearDownClass(cls):
        root = pathlib.Path(os.environ.get('KARDS_SIM_EVIDENCE_DIR',
                                           'artifacts/sim/after-action-20261007'))
        root.mkdir(parents=True, exist_ok=True)
        (root / 'card-rule-layer-traces.json').write_text(
            json.dumps(cls.traces, ensure_ascii=False, indent=2), encoding='utf-8')
        claims, undrained, unserved, evidence = receipt._card_rule_layer(cls.facts)
        (root / 'card-rule-claims.json').write_text(
            json.dumps({'method': '注册规则声明的 text_pattern ＋ serves(text) ＋ 该 kind 的生产派发点证据（源码片段）',
                        'dispatch_sites': {k: [list(i) for i in v]
                                           for k, v in receipt.CARD_RULE_DISPATCH_SITES.items()},
                        'wired': claims, 'undrained_rule_events': undrained,
                        'not_served_by_rule': unserved,
                        'evidence': evidence}, ensure_ascii=False, indent=2), encoding='utf-8')

    def record(self, **row):
        self.__class__.traces.append(row)
        return row

    def state(self, support, cp=30, hand=None):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': cp,
                                                'support': support,
                                                'hand': hand or []}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    @staticmethod
    def unit(gs, cid, side='self'):
        return [i for i in gs.players[side].units_on_board() if i.card_id == cid][0]


class DispatchEvidenceTests(_Base):
    """第二把尺的派发点证据必须仍在（否则派生口径失效）。"""

    def test_dispatch_evidence_fragments_still_exist(self):
        self.assertTrue(receipt.CARD_RULE_DISPATCH_SITES)
        for kind, sites in receipt.CARD_RULE_DISPATCH_SITES.items():
            self.assertTrue(sites, '%s 没有派发点证据' % kind)
            for filename, fragment in sites:
                self.assertIn(fragment, receipt._source(filename),
                              '%s 里的派发点证据丢失：%s' % (filename, fragment))

    def test_leave_board_dispatch_point_exists_and_partial_rules_stay_gaps(self):
        """第四十五批：`leave_board` 有了生产派发点；但"规则未实现该卡子句"的卡仍算缺口。"""
        claims, undrained, unserved, evidence = receipt._card_rule_layer(self.facts)
        self.assertTrue(evidence['leave_board']['registered'],
                        'Actions.retreat 内应已补上 leave_board 的唯一排空点')
        self.assertEqual(evidence['leave_board']['missing'], [])
        self.assertEqual(undrained, {}, '已登记派发点的 kind 不应再出现在"跑不到"清单')
        self.assertEqual(set(unserved), NOT_SERVED)
        for card_id, info in unserved.items():
            self.assertIn('未实现', info['reason'])
            self.assertNotIn(card_id, claims)
        self.assertIn(KANAZAWA, claims)

    def test_claims_equal_the_behaviorally_proven_set(self):
        """主张集合＝行为证明集合：口径放宽（多出主张）会立刻红。"""
        claims, _, _, _ = receipt._card_rule_layer(self.facts)
        self.assertEqual(set(claims), EXPECTED_CLAIMS)

    def test_receipt_classifies_every_claim_as_wired(self):
        report = receipt.audit(self.facts)
        by_id = {row['card_id']: row['state'] for row in report['rows']}
        for card_id in (GREN, INF30, BLUE, TIGER, BE4, KANAZAWA):
            self.assertEqual(by_id.get(card_id), '卡片规则已接线（逐卡）',
                             '%s 应被计为逐卡规则已接线' % card_id)
        # 轮 337：`panther_a_zimmerit` 的编译模板由 `effects_cost_count_compile` 承接后，
        # 回执链把它归到更具体的「行动后已接线」（同一实现层，非缺口）。
        self.assertEqual(by_id.get(PANTHER), '行动后已接线')
        # 35(t) 坦克更具体的状态优先（部署已接线），但仍在派生主张里
        self.assertEqual(by_id.get(TANKS), '部署已接线')
        self.assertTrue(report['card_rule_layer']['selfcheck']['no_missing_dispatch_site'])


class ActionAfterFamilyTests(_Base):
    """「行动后」族：真实引擎路径（Movement.move → act → drain）正例与反例。"""

    def test_grenadier_grows_when_a_german_unit_acts_through_the_move_path(self):
        gs, actions = self.state([GREN, TIGER, None, None])
        gren, tiger = self.unit(gs, GREN), self.unit(gs, TIGER)
        result = Movement(actions).move('self', tiger, FRONTLINE)
        self.assertTrue(result['ok'], result)
        self.assertEqual((gren.attack_delta, gren.defense_delta), (1, 1),
                         '德国单位行动后，第 3 装甲掷弹兵团 +1+1')

    def test_grenadier_does_not_grow_when_a_non_german_unit_acts(self):
        """D1 反例：牌文是「友方**德国**单位行动后」，苏联单位行动不得触发。"""
        gs, actions = self.state([GREN, INF30, SOVIET, None])
        gren, inf30 = self.unit(gs, GREN), self.unit(gs, INF30)
        soviet = self.unit(gs, SOVIET)
        self.assertEqual(gs.facts.get(SOVIET)['faction'], 'Soviet')
        paid = actions.act('self', soviet)
        self.assertTrue(paid['ok'], paid)
        actions.drain_events(paid['event'])
        self.assertEqual(gren.attack_delta, 0, '非德国单位行动不得给第 3 装甲掷弹兵团加成')
        self.assertEqual(gren.defense_delta, 0)
        self.assertEqual(inf30.action_cost_delta, 0, '第 30 步兵团同样不应被触发')

    def test_discount_card_reduces_its_own_action_cost(self):
        gs, actions = self.state([INF30, TIGER, None, None])
        inf30, tiger = self.unit(gs, INF30), self.unit(gs, TIGER)
        paid = actions.act('self', tiger)
        actions.drain_events(paid['event'])
        self.assertEqual(inf30.action_cost_delta, -1,
                         '牌文"**本单位**获得 -1 行动花费"→ 减的是它自己')
        self.assertEqual(tiger.action_cost_delta, 0)

    def test_blue_legion_grows_the_actor_by_the_cost_actually_paid(self):
        gs, actions = self.state([BLUE, None, None, None])
        blue = self.unit(gs, BLUE)
        actor = gs.new_instance(TIGER, 'self', SUPPORT)
        gs.players['self'].place(actor, SUPPORT)
        paid = actions.act('self', actor)
        actions.drain_events(paid['event'])
        self.assertEqual(paid['cost'], 4)
        self.assertEqual((actor.attack_delta, actor.defense_delta), (4, 4),
                         '行动每花费 1 个指挥点 → 行动者 +1+1')
        self.assertEqual(blue.attack_delta, 0, '加成给行动者（"使其"），不是蓝色军团自己')

    def test_blue_legion_gives_nothing_for_a_zero_cost_action(self):
        gs, actions = self.state([BLUE, None, None, None])
        actor = gs.new_instance(TIGER, 'self', SUPPORT)
        gs.players['self'].place(actor, SUPPORT)
        actor.action_cost_delta = -99
        paid = actions.act('self', actor)
        actions.drain_events(paid['event'])
        self.assertEqual(paid['cost'], 0)
        self.assertEqual(actor.attack_delta, 0, '花费 0 → 「每花费 1 个指挥点」无从触发')

    def test_tiger_payoff_on_action_scales_with_the_german_board(self):
        gs, actions = self.state([TIGER, INF30, None, None], cp=20)
        tiger = self.unit(gs, TIGER)
        german = sum(1 for i in gs.players['self'].units_on_board()
                     if gs.facts.get(i.card_id)['faction'] == 'Germany')
        paid = actions.act('self', tiger)
        actions.drain_events(paid['event'])
        gains = [row for row in gs.log if row[0] == 'cp_gain']
        self.assertTrue(gains, '行动后应回指挥点')
        self.assertEqual(gains[-1][3], 2 * german, '回蓝＝2×在场德国单位数')

    def test_tiger_payoff_also_fires_on_deploy(self):
        """D3：牌文是「本单位**部署或**行动后」——部署半边此前完全没实现。"""
        gs, actions = self.state([INF30, None, None, None], cp=20, hand=[TIGER])
        before = gs.players['self'].command_points
        tiger = gs.players['self'].hand[0]
        result = actions.deploy('self', tiger)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        german = sum(1 for i in gs.players['self'].units_on_board()
                     if gs.facts.get(i.card_id)['faction'] == 'Germany')
        gains = [row for row in gs.log if row[0] == 'cp_gain']
        self.assertTrue(gains, '部署后也应回指挥点（部署半边）')
        self.assertEqual(gains[-1][3], 2 * german)
        self.assertEqual(gs.players['self'].command_points,
                         before - result['cost'] + 2 * german)

    def test_tiger_deploy_half_runs_through_the_standard_turn_flow(self):
        """标准回合入口（`TurnFlow._execute` 的 deploy＋drain）也要走通，不是只有裸 API。"""
        gs, actions = self.state([INF30, None, None, None], cp=20, hand=[TIGER])
        flow = TurnFlow(gs, actions)
        before = gs.players['self'].command_points
        step = flow._execute('self', {'op': 'deploy', 'card_id': TIGER})
        self.assertTrue(step['ok'], step)
        gains = [row for row in gs.log if row[0] == 'cp_gain']
        self.assertTrue(gains, '标准回合部署路径应触发部署半边')
        self.assertGreater(gs.players['self'].command_points, before - step['cost'])

    def test_tank_track_growth_counts_the_whole_match_not_the_rule_instance(self):
        """D2：新建 `Actions`／`RuleRegistry`（match_session 每请求如此）不得把计数清零。"""
        gs, actions = self.state([PANTHER, None, None, None], cp=40)
        panther = self.unit(gs, PANTHER)
        paid = actions.act('self', panther)
        actions.drain_events(paid['event'])
        self.assertEqual(panther.attack_delta, 1, '第 1 次行动 → +1')

        fresh = Actions(gs, RuleRegistry().as_actions_rules())   # 新规则实例
        paid = fresh.act('self', panther)
        fresh.drain_events(paid['event'])
        self.assertEqual(panther.attack_delta, 3,
                         '第 2 次行动应 +2（本局第 2 次），累计 3；重置成 2 就是 D2 复发')
        self.assertEqual(panther.defense_delta, 3)

    def test_tank_track_growth_is_deterministic_across_identical_runs(self):
        def run():
            gs, actions = self.state([PANTHER, None, None, None], cp=40)
            panther = self.unit(gs, PANTHER)
            for _ in range(3):
                paid = actions.act('self', panther)
                actions.drain_events(paid['event'])
            return (panther.attack_delta, panther.defense_delta,
                    dict(gs.action_counts or {}))
        self.assertEqual(run(), run())
        self.assertEqual(run()[0], 1 + 2 + 3, '三次行动的累计值＝1+2+3')


class DeployFamilyTests(_Base):
    """同族的部署侧逐卡规则（别-4／35(t) 坦克）也用真实路径证明。"""

    def test_be4_retreats_when_a_friendly_unit_deploys(self):
        gs, actions = self.state([BE4, None, None, None], cp=20, hand=[INF30])
        be4 = self.unit(gs, BE4)
        result = actions.deploy('self', gs.players['self'].hand[0])
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertNotIn(be4.inst, [i.inst for i in gs.players['self'].units_on_board()],
                         '别-4 应在友方部署单位时撤退离场')
        self.assertIn(be4.inst, [i.inst for i in gs.players['self'].hand])

    def test_35t_gets_the_discount_when_a_friendly_infantry_is_on_board(self):
        gs, actions = self.state([INF30, None, None, None], cp=20, hand=[TANKS])
        tank = gs.players['self'].hand[0]
        result = actions.deploy('self', tank)
        self.assertTrue(result['ok'], result)
        actions.drain_events(result['event'])
        self.assertEqual(tank.action_cost_delta, -1, '有友方步兵 → 减 1 行动花费')


class LeaveBoardFamilyTests(_Base):
    """第四十五批：离场触发族的**生产派发点**与逐句分档。"""

    def state(self, observer, cp=30):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': cp,
                                               'support': [observer, SOVIET, None, None]},
                                      'opp': {'hq': 20}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    @staticmethod
    def victim(gs):
        return [i for i in gs.players['self'].units_on_board() if i.card_id == SOVIET][0]

    def test_effect_driven_retreat_now_dispatches_the_leave_board_trigger(self):
        """改前：`retreat_one` 只拿 `result`、丢掉 `event` → 生产路径 0 次派发。"""
        import effect_lang
        gs, actions = self.state(KANAZAWA)
        compiled = effect_lang.compile_effect('使 1 个单位撤退', 'order')
        result = compiled['run'](actions, 'self', target=self.victim(gs))
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['opp'].hq, 18, '对敌方总部造成 2 点伤害')
        self.assertEqual(gs.players['self'].hq, 22, '使友方总部获得 +2 防御力（本批新实现）')

    def test_direct_retreat_dispatches_once_and_never_twice(self):
        gs, actions = self.state(KANAZAWA)
        result = actions.retreat('self', self.victim(gs))
        self.assertEqual((gs.players['opp'].hq, gs.players['self'].hq), (18, 22))
        actions.drain_events(result['event'])          # 调用方再排空一次
        self.assertEqual((gs.players['opp'].hq, gs.players['self'].hq), (18, 22),
                         '同一个事件对象不得被结算两次（Event.dispatched 守卫）')
        self.assertEqual(len([r for r in gs.log if r[0] == 'leave_damage']), 1)

    def test_unimplemented_clauses_do_nothing_and_are_not_claimed(self):
        for card_id in (SAPPORO,):
            gs, actions = self.state(card_id)
            before = (gs.players['opp'].hq, gs.players['self'].hq, len(gs.players['self'].hand))
            actions.retreat('self', self.victim(gs))
            self.assertIn('leave_clause_refused',
                          [r[0] for r in gs.log if r[0].startswith('leave')],
                          '%s 的句子没实现 → 必须显式记拒绝，不得静默' % card_id)
            self.assertEqual((gs.players['opp'].hq, gs.players['self'].hq),
                             (before[0], before[1]))

    def test_serves_requires_every_clause_to_be_implemented(self):
        """`serves` 不是"有一句能匹配就算"：任何一句没实现 → 整条不宣称接线。"""
        from triggers import LeaveBoardPayoffRule as R
        self.assertTrue(R.serves('单位不因消灭离开战场时，对敌方总部造成 2 点伤害，使友方总部获得 +2 防御力。'))
        self.assertTrue(R.serves('一回合一次，单位不因消灭离开战场时，获得 2 个指挥点，抽 1 张牌。'))
        self.assertFalse(R.serves('单位不因消灭离开战场时，本单位获得 +1+1 和 1 个随机对战词条。'))
        self.assertFalse(R.serves('单位不因消灭离开战场时，对敌方总部造成 2 点伤害，随机分配至所有敌方目标。'))
        self.assertFalse(R.serves('单位不因消灭离开战场时。'))


class OncePerTurnTests(_Base):
    """「一回合一次」限额（全池 15 张带此前缀，此前无任何实现）。"""

    def state(self, support, cp=5, deck=None):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': cp, 'support': support},
                                      'opp': {'hq': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        actions.deck.load('self', deck or ['mito_regiment'] * 6)
        return gs, actions

    @staticmethod
    def victims(gs):
        return [i for i in gs.players['self'].units_on_board() if i.card_id == SOVIET]

    def test_dornier_pays_once_per_turn_then_again_next_turn(self):
        gs, actions = self.state([DORNIER, SOVIET, SOVIET, SOVIET])
        victims = self.victims(gs)
        self.assertEqual(len(victims), 3)
        cp0 = gs.players['self'].command_points
        hand0 = len(gs.players['self'].hand)
        actions.retreat('self', victims[0])
        self.assertEqual(gs.players['self'].command_points, cp0 + 2, '获得 2 个指挥点')
        self.assertEqual(len(gs.players['self'].hand), hand0 + 2,
                         '离场单位回手 1 张 ＋ 抽 1 张牌')
        actions.retreat('self', victims[1])
        self.assertEqual(gs.players['self'].command_points, cp0 + 2,
                         '同一回合第二次离场不得再结算（一回合一次）')
        self.assertIn('leave_once_skipped', [r[0] for r in gs.log])
        gs.turn += 1
        actions.retreat('self', victims[2])
        self.assertEqual(gs.players['self'].command_points, cp0 + 4, '下一回合应再次结算')
        self.assertIn('leave_draw', [r[0] for r in gs.log])

    def test_two_dorniers_each_pay_once_per_turn(self):
        gs, actions = self.state([DORNIER, DORNIER, SOVIET, None])
        cp0 = gs.players['self'].command_points
        actions.retreat('self', self.victims(gs)[0])
        self.assertEqual(gs.players['self'].command_points, cp0 + 4,
                         '两张道尼尔各结算一次（限额是按持有者实例记的）')

    def test_once_per_turn_is_not_consumed_when_clauses_are_unimplemented(self):
        """限额只在**真的结算**时占用：句子没实现 → 不占用（否则会白吃一次限额）。"""
        gs, actions = self.state([SAPPORO, SOVIET, SOVIET, None])
        victims = self.victims(gs)
        actions.retreat('self', victims[0])
        actions.retreat('self', victims[1])
        self.assertFalse(once_per_turn.fired_this_turn(gs, 'leave_board:%s' % self.holder(gs, SAPPORO).inst))
        self.assertNotIn('leave_once_skipped', [r[0] for r in gs.log])

    @staticmethod
    def holder(gs, card_id):
        return [i for i in gs.players['self'].units_on_board() if i.card_id == card_id][0]


class LeaveBoardInhibitTests(LeaveBoardFamilyTests):
    """被抑制的持有者不结算（继承离场族的 `state`/`victim` 夹具）。"""

    def test_inhibited_holder_does_not_pay(self):
        gs, actions = self.state(KANAZAWA)
        holder = [i for i in gs.players['self'].units_on_board() if i.card_id == KANAZAWA][0]
        holder.inhibited = True
        actions.retreat('self', self.victim(gs))
        self.assertEqual((gs.players['opp'].hq, gs.players['self'].hq), (20, 20))


class EvidenceTraceTests(_Base):
    """把整族落到**机器可读**证据：逐卡「驱动方式 → 观测值」，并同时断言期望值。"""

    def test_trace_the_whole_card_rule_layer(self):
        rows = []

        # ① 德国单位行动（真实 move 路径）→ 第 3 装甲掷弹兵团 +1+1
        gs, actions = self.state([GREN, TIGER, None, None])
        gren, tiger = self.unit(gs, GREN), self.unit(gs, TIGER)
        Movement(actions).move('self', tiger, FRONTLINE)
        rows.append(self.record(card=GREN, driver='Movement.move(德国虎王)',
                                observed={'attack_delta': gren.attack_delta,
                                          'defense_delta': gren.defense_delta},
                                expected={'attack_delta': 1, 'defense_delta': 1}))

        # ② 反例：苏联单位行动 → 0（D1）
        gs, actions = self.state([GREN, INF30, SOVIET, None])
        gren, inf30 = self.unit(gs, GREN), self.unit(gs, INF30)
        paid = actions.act('self', self.unit(gs, SOVIET))
        actions.drain_events(paid['event'])
        rows.append(self.record(card=GREN, driver='Actions.act(苏联单位) 反例',
                                observed={'attack_delta': gren.attack_delta,
                                          'inf30_action_cost_delta': inf30.action_cost_delta},
                                expected={'attack_delta': 0, 'inf30_action_cost_delta': 0}))

        # ③ 第 30 步兵团：行动后减自己的行动费
        gs, actions = self.state([INF30, TIGER, None, None])
        inf30, tiger = self.unit(gs, INF30), self.unit(gs, TIGER)
        paid = actions.act('self', tiger)
        actions.drain_events(paid['event'])
        rows.append(self.record(card=INF30, driver='Actions.act(德国虎王)',
                                observed={'action_cost_delta': inf30.action_cost_delta},
                                expected={'action_cost_delta': -1}))

        # ④ 蓝色军团：目标＝行动者，值＝实际花费
        gs, actions = self.state([BLUE, None, None, None])
        actor = gs.new_instance(TIGER, 'self', SUPPORT)
        gs.players['self'].place(actor, SUPPORT)
        paid = actions.act('self', actor)
        actions.drain_events(paid['event'])
        rows.append(self.record(card=BLUE, driver='Actions.act(虎王)',
                                observed={'cost': paid['cost'],
                                          'actor_attack_delta': actor.attack_delta},
                                expected={'cost': 4, 'actor_attack_delta': 4}))
        gs2, actions2 = self.state([BLUE, None, None, None])
        actor2 = gs2.new_instance(TIGER, 'self', SUPPORT)
        gs2.players['self'].place(actor2, SUPPORT)
        actor2.action_cost_delta = -99
        paid2 = actions2.act('self', actor2)
        actions2.drain_events(paid2['event'])
        rows.append(self.record(card=BLUE, driver='Actions.act(行动费压到 0) 反例',
                                observed={'cost': paid2['cost'],
                                          'actor_attack_delta': actor2.attack_delta},
                                expected={'cost': 0, 'actor_attack_delta': 0}))

        # ⑤ 虎王：行动回蓝 ＋ 部署回蓝（D3）
        gs, actions = self.state([TIGER, INF30, None, None], cp=20)
        tiger = self.unit(gs, TIGER)
        german = sum(1 for i in gs.players['self'].units_on_board()
                     if gs.facts.get(i.card_id)['faction'] == 'Germany')
        paid = actions.act('self', tiger)
        actions.drain_events(paid['event'])
        act_gain = [r[3] for r in gs.log if r[0] == 'cp_gain'][-1]
        rows.append(self.record(card=TIGER, driver='Actions.act',
                                observed={'cp_gain': act_gain, 'german_on_board': german},
                                expected={'cp_gain': 2 * german, 'german_on_board': 2}))

        gs, actions = self.state([INF30, None, None, None], cp=20, hand=[TIGER])
        result = actions.deploy('self', gs.players['self'].hand[0])
        actions.drain_events(result['event'])
        german = sum(1 for i in gs.players['self'].units_on_board()
                     if gs.facts.get(i.card_id)['faction'] == 'Germany')
        deploy_gain = [r[3] for r in gs.log if r[0] == 'cp_gain'][-1]
        rows.append(self.record(card=TIGER, driver='Actions.deploy(部署半边)',
                                observed={'cp_gain': deploy_gain, 'german_on_board': german},
                                expected={'cp_gain': 2 * german, 'german_on_board': 2}))

        # ⑥ 豹式 A 型：跨 registry 的整局行动次数（D2）
        gs, actions = self.state([PANTHER, None, None, None], cp=40)
        panther = self.unit(gs, PANTHER)
        for index in (1, 2):
            paid = actions.act('self', panther)
            actions.drain_events(paid['event'])
            actions = Actions(gs, RuleRegistry().as_actions_rules())   # 每请求新建（复现原缺陷场景）
        rows.append(self.record(card=PANTHER,
                                driver='Actions.act ×2，每次新建 RuleRegistry',
                                observed={'attack_delta': panther.attack_delta,
                                          'action_counts': dict(gs.action_counts or {})},
                                expected={'cumulative_value': 3}))

        # ⑦ 别-4：友方部署单位时撤退
        gs, actions = self.state([BE4, None, None, None], cp=20, hand=[INF30])
        be4 = self.unit(gs, BE4)
        result = actions.deploy('self', gs.players['self'].hand[0])
        actions.drain_events(result['event'])
        on_board = be4.inst in [i.inst for i in gs.players['self'].units_on_board()]
        in_hand = be4.inst in [i.inst for i in gs.players['self'].hand]
        rows.append(self.record(card=BE4, driver='Actions.deploy(友方步兵)',
                                observed={'still_on_board': on_board, 'in_hand': in_hand},
                                expected={'still_on_board': False, 'in_hand': True}))

        # ⑧ 35(t) 坦克：部署时若有友方步兵 → -1 行动花费
        gs, actions = self.state([INF30, None, None, None], cp=20, hand=[TANKS])
        tank = gs.players['self'].hand[0]
        result = actions.deploy('self', tank)
        actions.drain_events(result['event'])
        rows.append(self.record(card=TANKS, driver='Actions.deploy(场上有友方步兵)',
                                observed={'action_cost_delta': tank.action_cost_delta},
                                expected={'action_cost_delta': -1}))

        # ⑨ 金泽联队：效果驱动的撤退（改前该路径完全不派发 leave_board）→ 两个子句都结算
        import effect_lang
        gs, actions = self.state([KANAZAWA, SOVIET, None, None])
        gs.players['opp'].hq = 20
        victim = [i for i in gs.players['self'].units_on_board() if i.card_id == SOVIET][0]
        effect_lang.compile_effect('使 1 个单位撤退', 'order')['run'](actions, 'self', target=victim)
        rows.append(self.record(card=KANAZAWA, driver='effect_lang retreat_one → Actions.retreat',
                                observed={'opp_hq': gs.players['opp'].hq,
                                          'friendly_hq': gs.players['self'].hq,
                                          'leave_damage_logs': len([r for r in gs.log
                                                                    if r[0] == 'leave_damage'])},
                                expected={'opp_hq': 18, 'friendly_hq': 22,
                                          'leave_damage_logs': 1}))

        # ⑩ 道尼尔：一回合一次限额 ＋ 指挥点 ＋ 抽牌（此前该卡一句都没实现）
        gs, actions = self.state([DORNIER, SOVIET, SOVIET, None])
        actions.deck = Deck(gs, None, seed=7)
        actions.deck.load('self', ['mito_regiment'] * 6)
        victims = [i for i in gs.players['self'].units_on_board() if i.card_id == SOVIET]
        cp0 = gs.players['self'].command_points
        actions.retreat('self', victims[0])
        actions.retreat('self', victims[1])
        rows.append(self.record(card=DORNIER, driver='Actions.retreat ×2（同回合）',
                                observed={'cp_gain': gs.players['self'].command_points - cp0,
                                          'once_skipped': len([r for r in gs.log
                                                               if r[0] == 'leave_once_skipped'])},
                                expected={'cp_gain': 2, 'once_skipped': 1}))

        # ⑪ 部署观察者族 8 张（行为证明详见 test_sim_deploy_observers）
        mountain = next(cid for cid, card in self.facts.catalog.cards.items()
                        if 'alpine' in (card.get('attributes') or [])
                        and not (card.get('effect') or '').strip())

        def deploy_case(observer, deploy_card, deploy_side):
            """观察者固定在 `self`；`deploy_side='self'` 表示友方观察者、`'opp'` 表示敌方观察者。"""
            spec = {'self': {'slots': 12, 'cp': 30, 'support': [observer], 'hq': 20},
                    'opp': {'slots': 12, 'cp': 30, 'hq': 20}}
            spec[deploy_side].setdefault('hand', []).append(deploy_card)
            gs = build_state(self.facts, spec)
            actions = Actions(gs, RuleRegistry().as_actions_rules())
            result = actions.deploy(deploy_side, gs.players[deploy_side].hand[0])
            if result.get('event'):
                actions.drain_events(result['event'])
            return gs

        gs = deploy_case('15_cm_autokanone', SOVIET, 'self')
        rows.append(self.record(card='15_cm_autokanone', driver='Actions.deploy(友方单位)',
                                observed={'opp_hq': gs.players['opp'].hq},
                                expected={'opp_hq': 19}))
        gs = deploy_case('13_gebirgsjger', mountain, 'self')
        holder = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == '13_gebirgsjger')
        rows.append(self.record(card='13_gebirgsjger', driver='Actions.deploy(友方山地单位)',
                                observed={'attack_delta': holder.attack_delta},
                                expected={'attack_delta': 1}))
        gs = deploy_case('139_gebirgsjger', mountain, 'self')
        rows.append(self.record(card='139_gebirgsjger', driver='Actions.deploy(友方山地单位)',
                                observed={'opp_hq': gs.players['opp'].hq},
                                expected={'opp_hq': 18}))
        gs = deploy_case('186th_folgore', mountain, 'self')
        deployed = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == mountain)
        rows.append(self.record(card='186th_folgore', driver='Actions.deploy(友方山地单位)',
                                observed={'blitz_granted': 'blitz' in deployed.granted_keywords},
                                expected={'blitz_granted': True}))
        gs = deploy_case('96_infantry_regiment', SOVIET, 'self')
        rows.append(self.record(card='96_infantry_regiment', driver='Actions.deploy(其他友方单位)',
                                observed={'holder_left': all(
                                    i.card_id != '96_infantry_regiment'
                                    for i in gs.players['self'].units_on_board())},
                                expected={'holder_left': True}))
        gs = deploy_case('from_the_deep', SOVIET, 'opp')
        rows.append(self.record(card='from_the_deep', driver='Actions.deploy(敌方单位)',
                                observed={'enemy_left': all(
                                    i.card_id != SOVIET for i in gs.players['opp'].units_on_board())},
                                expected={'enemy_left': True}))
        gs = deploy_case('lost_convoy', SOVIET, 'opp')
        enemy = next(i for i in gs.players['opp'].units_on_board() if i.card_id == SOVIET)
        rows.append(self.record(card='lost_convoy', driver='Actions.deploy(敌方单位)',
                                observed={'enemy_attack_delta': enemy.attack_delta},
                                expected={'enemy_attack_delta': -2}))
        gs = deploy_case('hit_the_drop_point', SOVIET, 'opp')
        enemy = next(i for i in gs.players['opp'].units_on_board() if i.card_id == SOVIET)
        rows.append(self.record(card='hit_the_drop_point', driver='Actions.deploy(敌方单位)',
                                observed={'enemy_inhibited': enemy.inhibited},
                                expected={'enemy_inhibited': True}))

        self.assertEqual({r['card'] for r in rows}, TRACED_HERE,
                         '本文件负责的族必须逐卡有轨迹')
        self.assertTrue(TRACED_HERE <= EXPECTED_CLAIMS,
                        '轨迹里的卡必须都是已接线主张；新增族请在各自专项文件里给轨迹')
        for row in rows:
            observed = row['observed']
            for key, want in row['expected'].items():
                if key == 'cumulative_value':
                    self.assertEqual(observed['attack_delta'], want, row)
                else:
                    self.assertEqual(observed[key], want, row)


if __name__ == '__main__':
    unittest.main(verbosity=2)
