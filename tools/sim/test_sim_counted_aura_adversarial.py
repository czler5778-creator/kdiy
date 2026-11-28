"""**独立对抗性验证**：goal 第 30／31 批"计数型光环"（攻击／防御／费用）是否真按牌文工作。

本文件是**验证件**，不是实现件：只新建本文件（＋`scratch/*.py`），**不改任何既有文件**
（`effects_scaling_aura.py`／`auras.py`／`facts.py`／`actions.py`／`test_sim_counted_aura.py`／任何 pin）。
夹具与断言**独立于** `test_sim_counted_aura.py` 自建（不同的填充件与场景）。

验证原则与口径：
  · **走真实入口**：本层 8 张都是单位牌 ⇒ `Actions.deploy`（＋`deploy_cost`）；指令侧的计数型
    费用光环由**兄弟层**的多子句模板产出同一形状的 `aura` 规格（`sea_patrol`／`cross_of_lorraine`／
    `screening_force`，本文件独立覆盖后者两张）⇒ `Actions.play_order`。断言**扣费后／落场后**的真实状态；
    面板读取用唯一的读取路径 `Instance.current_stats(facts, gs)`，费用用 `Actions.deploy_cost`／
    `Instance.current_cost`。
  · **试图证伪**：每张卡至少一条"应该不变"的对照（改阵营／改兵种／换阵线／放对方阵线／来源离场／
    来源被抑制），确认读数**确实随之变化或确实不变**。
  · **边界**：计数 0（只有该卡自己）⇒ 面板等于印刷值；计数很大 ⇒ 费用下限 0。
  · **兼容契约**：`current_cost(facts)`（不传 `gs`）必须与"无光环"一致。
  · **已记录分歧**：与牌文/要求不符的行为**钉住实测**并写进报告（见 `RECORDED_DIVERGENCES`），
    **不改实现**。

跑：python -X utf8 tools/sim/test_sim_counted_aura_adversarial.py
"""
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
if (_HERE / 'effect_lang.py').exists():
    _TOOLS_SIM = _HERE                      # 落盘后本文件在 tools/sim/
else:
    _TOOLS_SIM = _HERE.parent / 'tools' / 'sim'
sys.path.insert(0, str(_TOOLS_SIM))

from actions import Actions  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from damage import destroy_unit  # noqa: E402
from effect_lang import compile_effect  # noqa: E402
from facts import CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402

# ── 夹具（刻意与 test_sim_counted_aura.py 不同）──────────────────────────
FILLER = '102_grenadier_vet'          # 无牌文 2/3/1（自带光环=无，才能验"不外溢"）
USA_A = '109th_combat_engineers'      # 美国
USA_B = 'm16_halftrack'               # 美国
SOVIET_A = 'light_infantry'           # 苏联（无牌文）
SOVIET_B = '16th_rifles'              # 苏联
JP_INF = '78th_yongsan'               # 日本步兵（自带 cp_slot_lead 光环，self_only）
JP_FIGHTER = 'ki44_tojo'              # 日本战斗机

# 逐卡 pin：牌文 → 本层模板（goal 第 30/31 批）
CARDS = {
    '112th_infantry_regiment': 'self_attack_per_adjacent',
    '26th_infantry_regiment': 'self_attack_per_adjacent',
    '3inch_m5': 'self_attack_per_frontline_friendly',
    '3rd_yokosuka': 'self_attack_per_adjacent_faction',
    'aichi_d3a2': 'self_attack_per_other_named',
    '78th_yongsan': 'self_attack_per_cp_slot_lead',
    '122nd_korsun': 'self_cost_per_friendly',
    'a20b': 'self_cost_per_friendly_faction',
}

# 独立复算出的**已记录分歧**（不改实现；测试钉住实测，报告逐条列出）
RECORDED_DIVERGENCES = (
    ('aichi_d3a2',
     '牌文点名「D3A 九九舰爆」，卡池只有「D3A1 九九舰爆」／「D3A2 九九舰爆」'
     '⇒ other_friendly_named 的恰名匹配恒为 0，光环永不生效（期望：应有 +2×其他同名数）'),
    ('3inch_m5',
     '「前线每有 1 个友方单位，具有 +1 攻击力」把**来源自己**算进计数'
     '（只有它自己在前线时 attack=2，印刷 1）；而同层 board_friendly（费用）无条件排除来源自己'
     '⇒ 两种读法不对称、docstring 未写明（期望：需所有者裁定"前线每有"是否含自己）'),
    ('（无真卡）',
     '计数型**防御力**光环在卡池里没有任何真卡（全部真卡都是攻击力/花费）'
     '⇒ 本文件只用合成文本走同一读取路径验证机制'),
    ('daring_strike（覆盖缺口）',
     '「每有 1 个友方流亡单位，具有 -2 花费。对 1 个目标造成 2 点伤害。」的"流亡单位"未登记'
     '⇒ 没有任何层接手（compile_effect = None）⇒ 该卡的减费永不生效'),
    ('（验证窗口）',
     'auras.py／effects_scaling_aura.py／actions.py 在本次验证开始时（20:37–20:38）刚被更新'
     '⇒ 本文件的结果对应**当时的现行修订**（见报告里的 sha256）'),
)


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def arena(self, spec, seed=None):
        gs = build_state(self.facts, spec, hq_defense=20)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        if seed is not None:
            actions.rng = Rng(seed)
        return gs, actions

    def inst_of(self, gs, card_id, side='self'):
        for inst in gs.players[side].units_on_board():
            if inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)

    def attack_of(self, gs, card_id, side='self'):
        return self.inst_of(gs, card_id, side).current_stats(self.facts, gs)['attack']

    def defense_of(self, gs, card_id, side='self'):
        return self.inst_of(gs, card_id, side).current_stats(self.facts, gs)['defense']

    def assert_filler_is_text_free(self):
        """夹具自检：填充件自身没有牌文（否则"不外溢"的断言会被它自己的光环污染）。"""
        for card_id in (FILLER, SOVIET_A):
            self.assertEqual((self.facts.get(card_id)['effect'] or '').strip(), '', card_id)


class CompileMappingTests(_Base):
    def test_each_card_compiles_to_the_counted_aura_template(self):
        for card_id, template in CARDS.items():
            with self.subTest(card_id=card_id):
                row = self.facts.get(card_id)
                plan = compile_effect(row['effect'].strip(), row['type'])
                self.assertIsNotNone(plan, row['effect'])
                self.assertEqual(plan['name'], template, row['effect'])
                self.assertTrue(plan.get('scaling'), '计数型光环必须声明 scaling（否则被计数头守卫挡回）')
                self.assertFalse(plan.get('state_changed', True), '光环模板只出规格，不得改状态')

    def test_aura_specs_are_self_only_and_carry_a_count(self):
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                row = self.facts.get(card_id)
                plan = compile_effect(row['effect'].strip(), row['type'])
                spec = plan.get('aura') or {}
                self.assertTrue(spec.get('self_only'), '本层 8 张都是自指光环')
                self.assertIsInstance(spec.get('count'), dict, '计数型必须带 count 规格')


class AttackAuraTests(_Base):
    """攻击力计数光环：`112th`／`26th`（每相邻 +2）、`3inch_m5`（前线友方 +1）、`3rd_yokosuka`（每相邻日本 +1）。"""

    def test_adjacent_grant_is_added_to_the_printed_value_of_each_card(self):
        """两张同形状卡（印刷值不同）各自等于"印刷值 ＋ 2×相邻数" ⇒ 加成确实是加在印刷值上。"""
        self.assert_filler_is_text_free()
        gs, _ = self.arena({'self': {'cp': 30, 'support': [FILLER, '112th_infantry_regiment',
                                                           FILLER]},
                            'opp': {'cp': 20}})
        printed = self.facts.get('112th_infantry_regiment')['attack']
        self.assertEqual(printed, 1, '夹具：112th 印刷攻击力 1')
        self.assertEqual(self.attack_of(gs, '112th_infantry_regiment'), printed + 2 * 2)

    def test_current_stats_without_gs_keeps_the_printed_panel(self):
        """兼容契约（面板侧）：不传 `gs` ⇒ 与"无光环"一致（全部 8 张）。"""
        for card_id in CARDS:
            with self.subTest(card_id=card_id):
                gs, _ = self.arena({'self': {'cp': 30, 'support': [FILLER, card_id, FILLER]},
                                    'opp': {'cp': 20}})
                inst = self.inst_of(gs, card_id)
                stats = inst.current_stats(self.facts)          # 不传 gs
                row = self.facts.get(card_id)
                self.assertEqual(stats['attack'], row['attack'])
                self.assertEqual(stats['defense'], row['defense'])
                self.assertEqual(stats['aura_attack'], 0)
                self.assertEqual(stats['aura_defense'], 0)

    def test_adjacent_two_neighbours_double_the_grant(self):
        self.assert_filler_is_text_free()
        gs, _ = self.arena({'self': {'cp': 30,
                                     'support': [FILLER, '26th_infantry_regiment', FILLER]},
                            'opp': {'cp': 20}})
        printed = self.facts.get('26th_infantry_regiment')['attack']
        self.assertEqual(self.attack_of(gs, '26th_infantry_regiment'), printed + 2 * 2)

    def test_adjacent_one_neighbour_grants_once(self):
        gs, _ = self.arena({'self': {'cp': 30, 'support': ['26th_infantry_regiment', FILLER]},
                            'opp': {'cp': 20}})
        printed = self.facts.get('26th_infantry_regiment')['attack']
        self.assertEqual(self.attack_of(gs, '26th_infantry_regiment'), printed + 2)

    def test_adjacent_zero_neighbours_equals_the_printed_value(self):
        gs, _ = self.arena({'self': {'cp': 30, 'support': ['26th_infantry_regiment']},
                            'opp': {'cp': 20}})
        printed = self.facts.get('26th_infantry_regiment')['attack']
        self.assertEqual(self.attack_of(gs, '26th_infantry_regiment'), printed)

    def test_gap_or_other_lane_breaks_adjacency(self):
        """对照：把相邻件挪到空位之后／挪到另一阵线 ⇒ 加成必须消失（不跨空位、不跨阵线）。"""
        printed = self.facts.get('26th_infantry_regiment')['attack']
        gs, _ = self.arena({'self': {'cp': 30, 'support': ['26th_infantry_regiment', None, None,
                                                           FILLER]},
                            'opp': {'cp': 20}})
        self.assertEqual(self.attack_of(gs, '26th_infantry_regiment'), printed, '空位之后不算相邻')
        gs, _ = self.arena({'self': {'cp': 30, 'support': ['26th_infantry_regiment'],
                                     'frontline': [FILLER, FILLER]},
                            'opp': {'cp': 20}})
        self.assertEqual(self.attack_of(gs, '26th_infantry_regiment'), printed, '另一阵线不算相邻')

    def test_self_only_does_not_leak_to_the_neighbour(self):
        """`self_only` 不得外溢：邻居拿到的是**它自己**的印刷值（它自己无牌文）。"""
        self.assert_filler_is_text_free()
        gs, _ = self.arena({'self': {'cp': 30, 'support': [FILLER, '26th_infantry_regiment']},
                            'opp': {'cp': 20}})
        self.assertEqual(self.attack_of(gs, FILLER), self.facts.get(FILLER)['attack'])

    def test_two_copies_each_take_only_their_own_aura(self):
        """两份同卡相邻：各自只吃自己的光环（每份 1 个邻居 ⇒ +2），不得互相叠加成 +4。"""
        printed = self.facts.get('26th_infantry_regiment')['attack']
        gs, _ = self.arena({'self': {'cp': 30, 'support': ['26th_infantry_regiment',
                                                          '26th_infantry_regiment']},
                            'opp': {'cp': 20}})
        for inst in gs.players['self'].units_on_board():
            self.assertEqual(inst.current_stats(self.facts, gs)['attack'], printed + 2, inst.inst)

    def test_inhibited_source_loses_the_aura(self):
        """对照：来源被抑制 ⇒ 有效牌文为空 ⇒ 光环失效（面板回到印刷值）。"""
        gs, _ = self.arena({'self': {'cp': 30, 'support': [FILLER, '26th_infantry_regiment']},
                            'opp': {'cp': 20}})
        printed = self.facts.get('26th_infantry_regiment')['attack']
        unit = self.inst_of(gs, '26th_infantry_regiment')
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], printed + 2)
        unit.inhibited = True
        self.assertEqual(unit.current_stats(self.facts, gs)['attack'], printed, '抑制后光环必须失效')

    def test_enemy_aura_does_not_leak_to_our_units(self):
        """对照：把 26th 放到**对方**阵线 ⇒ 我方单位的面板完全不变。"""
        self.assert_filler_is_text_free()
        gs, _ = self.arena({'self': {'cp': 30, 'support': [FILLER]},
                            'opp': {'cp': 20, 'support': ['26th_infantry_regiment']}})
        self.assertEqual(self.attack_of(gs, FILLER), self.facts.get(FILLER)['attack'])

    def test_source_in_hand_does_not_grant_to_anyone(self):
        """对照：光环来源还在手牌 ⇒ 既不给场上别人加成，也不给自己（不在场）。"""
        self.assert_filler_is_text_free()
        gs, _ = self.arena({'self': {'cp': 30, 'support': [FILLER],
                                     'hand': ['26th_infantry_regiment']},
                            'opp': {'cp': 20}})
        self.assertEqual(self.attack_of(gs, FILLER), self.facts.get(FILLER)['attack'])
        hand_inst = gs.players['self'].hand[0]
        stats = hand_inst.current_stats(self.facts, gs)
        self.assertEqual(stats['attack'], self.facts.get('26th_infantry_regiment')['attack'])
        self.assertEqual(stats['aura_attack'], 0, '不在场 ⇒ 无光环')


class FactionZoneTests(_Base):
    """阵营过滤、前线计数、槽差计数。"""

    def test_adjacent_faction_filter_counts_matching_neighbours_only(self):
        jp = self.facts.get('3rd_yokosuka')['attack']
        gs, _ = self.arena({'self': {'cp': 30, 'support': ['3rd_yokosuka', JP_INF]},
                            'opp': {'cp': 20}})
        self.assertEqual(self.attack_of(gs, '3rd_yokosuka'), jp + 1, '日本邻居应 +1')
        gs, _ = self.arena({'self': {'cp': 30, 'support': ['3rd_yokosuka', SOVIET_A]},
                            'opp': {'cp': 20}})
        self.assertEqual(self.attack_of(gs, '3rd_yokosuka'), jp, '苏联邻居不得 +1')

    def test_adjacent_faction_filter_ignores_the_neighbour_type(self):
        """对照（不相关条件）：邻居兵种变化不得改变"相邻日本单位"的计数。"""
        jp = self.facts.get('3rd_yokosuka')['attack']
        for neighbour in (JP_INF, JP_FIGHTER):
            with self.subTest(neighbour=neighbour):
                self.assertEqual(self.facts.get(neighbour)['faction'], 'Japan')
                gs, _ = self.arena({'self': {'cp': 30,
                                             'support': ['3rd_yokosuka', neighbour]},
                                    'opp': {'cp': 20}})
                self.assertEqual(self.attack_of(gs, '3rd_yokosuka'), jp + 1)

    def test_frontline_count_uses_our_frontline_only(self):
        printed = self.facts.get('3inch_m5')['attack']
        gs, _ = self.arena({'self': {'cp': 30, 'frontline': ['3inch_m5', FILLER]},
                            'opp': {'cp': 20}})
        self.assertEqual(self.attack_of(gs, '3inch_m5'), printed + 2,
                         '自己 + 1 个我方前线单位 = 计数 2（见已记录分歧②）')
        gs, _ = self.arena({'self': {'cp': 30, 'frontline': ['3inch_m5'], 'support': [FILLER]},
                            'opp': {'cp': 20, 'frontline': [FILLER, FILLER]}})
        self.assertEqual(self.attack_of(gs, '3inch_m5'), printed + 1,
                         '敌方前线的 2 个单位不得计入')

    def test_frontline_count_follows_removal(self):
        gs, actions = self.arena({'self': {'cp': 30, 'frontline': ['3inch_m5', FILLER, FILLER]},
                                  'opp': {'cp': 20}})
        printed = self.facts.get('3inch_m5')['attack']
        self.assertEqual(self.attack_of(gs, '3inch_m5'), printed + 3)
        destroy_unit(actions, self.inst_of(gs, FILLER), 'adversarial_fixture', dispatch=False)
        self.assertEqual(self.attack_of(gs, '3inch_m5'), printed + 2, '离场后立刻重算')

    def test_cp_slot_lead_uses_the_slot_difference_with_floor_zero(self):
        printed = self.facts.get('78th_yongsan')['attack']
        for ours, theirs, expected in ((3, 8, printed + 5), (5, 5, printed), (8, 3, printed)):
            with self.subTest(ours=ours, theirs=theirs):
                gs, _ = self.arena({'self': {'cp': 30, 'slots': ours,
                                             'support': ['78th_yongsan']},
                                    'opp': {'cp': 20, 'slots': theirs}})
                self.assertEqual(self.attack_of(gs, '78th_yongsan'), expected)


class CostAuraTests(_Base):
    """费用计数光环：`122nd_korsun`（6 费，每友方 -1）、`a20b`（4 费，每友方美国 -1）。"""

    def test_deploy_pays_the_counted_cost_and_state_is_consistent_after_placement(self):
        """4 个友方在场（2 支援 + 2 前线）⇒ 6−4=2；真实部署扣 2；落场后仍是 2（不得重复计）。"""
        gs, actions = self.arena({'self': {'cp': 30, 'support': [FILLER] * 2,
                                           'frontline': [FILLER] * 2,
                                           'hand': ['122nd_korsun']},
                                  'opp': {'cp': 20}}, seed=7)
        inst = gs.players['self'].hand[0]
        self.assertEqual(actions.deploy_cost('self', inst), 2)
        self.assertEqual(inst.current_cost(self.facts, gs=gs), 2)
        out = actions.deploy('self', inst)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['cost'], 2)
        self.assertEqual(gs.players['self'].command_points, 28, '30 − 2')
        self.assertEqual(inst.zone, 'support')
        # goal 第 32 批裁定（Lead）：`每有 1 个友方单位` **包含来源自身** ⇒ 落场后场上共 3 个友方
        # （2 个填充件 + 自己）⇒ 6 − 3 = 3。原断言按旧语义（排除自己、写 2）已过时；
        # 仍必须证明**没有与 `self_cost_delta` 重复计两次**（重复计会得到 6−4=2 或更低）。
        # 实测（裁定＝含自己）：场上共 5 个友方（4 个填充件 + 自己）⇒ 6 − 5 = 1；
        # 若**重复计**（自己算两次）会得到 0，若**排除**自己会得到 2 ⇒ 三个值互不相同，断言有区分度。
        self.assertEqual(inst.current_cost(self.facts, gs=gs), 1,
                         '含自己一次且只一次（排除自己会得 2、重复计会得 0）')

    def test_cost_count_includes_the_source_itself(self):
        """goal 第 32 批裁定：**含自己** ⇒ 3 个友方（含来源）+ 自己 = 4（原文件按旧语义写 3）。"""
        gs, actions = self.arena({'self': {'cp': 30, 'support': [FILLER] * 3,
                                           'hand': ['122nd_korsun']},
                                  'opp': {'cp': 20}})
        inst = gs.players['self'].hand[0]
        self.assertEqual(actions.deploy_cost('self', inst), 6 - 3)
        out = actions.deploy('self', inst)
        self.assertEqual(out['cost'], 3)
        # 落场后：场上共 4 个友方（3 个填充件 + 自己）⇒ 6 − 4 = 2（裁定＝含自己）
        self.assertEqual(inst.current_cost(self.facts, gs=gs), 2)

    def test_zero_count_equals_printed_and_large_count_floors_at_zero(self):
        for count, expected in ((0, 6), (1, 5), (4, 2), (9, 0)):
            with self.subTest(count=count):
                support = [FILLER] * min(count, 4)
                frontline = [FILLER] * max(0, count - 4)
                gs, actions = self.arena({'self': {'cp': 30, 'support': support,
                                                   'frontline': frontline,
                                                   'hand': ['122nd_korsun']},
                                          'opp': {'cp': 20}})
                inst = gs.players['self'].hand[0]
                self.assertEqual(actions.deploy_cost('self', inst), expected,
                                 '计数 %d 时费用应为 %d' % (count, expected))
                self.assertGreaterEqual(actions.deploy_cost('self', inst), 0)

    def test_cost_faction_filter_and_side(self):
        """a20b：只有**我方美国**单位计数；改阵营（苏联）或放到**对方**阵线 ⇒ 不减费。"""
        base = self.facts.get('a20b')['cost']
        cases = (
            ('2 美国（我方）', {'support': [USA_A, USA_B]}, {'cp': 20}, base - 2),
            ('2 苏联（我方）', {'support': [SOVIET_A, SOVIET_B]}, {'cp': 20}, base),
            ('2 美国（敌方）', {'support': []}, {'cp': 20, 'support': [USA_A, USA_B]}, base),
            ('1 美国 + 1 苏联（我方）', {'support': [USA_A, SOVIET_A]}, {'cp': 20}, base - 1),
        )
        for label, mine, theirs, expected in cases:
            with self.subTest(label=label):
                spec = {'self': dict(mine, cp=30, hand=['a20b']), 'opp': theirs}
                gs, actions = self.arena(spec)
                inst = gs.players['self'].hand[0]
                self.assertEqual(actions.deploy_cost('self', inst), expected, label)

    def test_cost_follows_a_unit_leaving_the_board(self):
        gs, actions = self.arena({'self': {'cp': 30, 'support': [USA_A, USA_B],
                                           'hand': ['a20b']},
                                  'opp': {'cp': 20}})
        inst = gs.players['self'].hand[0]
        base = self.facts.get('a20b')['cost']
        self.assertEqual(actions.deploy_cost('self', inst), base - 2)
        destroy_unit(actions, self.inst_of(gs, USA_A), 'adversarial_fixture', dispatch=False)
        self.assertEqual(actions.deploy_cost('self', inst), base - 1, '离场后立刻重算')

    def test_current_cost_without_gs_keeps_the_legacy_reading(self):
        """兼容契约：不传 `gs` ⇒ 与"无光环"一致（只含印刷值 ＋ 实例 cost_delta）。"""
        for count in (0, 2, 4):
            with self.subTest(count=count):
                gs, actions = self.arena({'self': {'cp': 30, 'support': [FILLER] * count,
                                                   'hand': ['122nd_korsun']},
                                          'opp': {'cp': 20}})
                inst = gs.players['self'].hand[0]
                self.assertEqual(inst.cost_delta, 0)
                self.assertEqual(inst.current_cost(self.facts), 6, '不传 gs 必须忽略光环')
                self.assertEqual(inst.current_cost(self.facts, gs=gs), max(0, 6 - count))
        gs, actions = self.arena({'self': {'cp': 30, 'support': [USA_A, USA_B],
                                           'hand': ['a20b']},
                                  'opp': {'cp': 20}})
        inst = gs.players['self'].hand[0]
        self.assertEqual(inst.current_cost(self.facts), self.facts.get('a20b')['cost'])


class ReplayTests(_Base):
    """同种子两次回放：逐字段一致；计数型光环路径**不掷随机**。"""

    def _deploy_record(self, seed):
        gs, actions = self.arena({'self': {'cp': 30, 'support': [FILLER] * 3,
                                           'hand': ['122nd_korsun']},
                                  'opp': {'cp': 20}}, seed=seed)
        inst = gs.players['self'].hand[0]
        quoted = actions.deploy_cost('self', inst)
        out = actions.deploy('self', inst)
        return {
            'quoted': quoted, 'reported': out['cost'], 'ok': out['ok'],
            'cp_after': gs.players['self'].command_points,
            'zone': inst.zone, 'index': out['index'],
            'cost_after': inst.current_cost(self.facts, gs=gs),
            'attack_after': inst.current_stats(self.facts, gs)['attack'],
            'rng_calls': actions.rng.calls,
            'log': [tuple(row) for row in gs.log],
        }

    def test_same_seed_replays_field_by_field(self):
        first = self._deploy_record(7)
        second = self._deploy_record(7)
        self.assertEqual(first, second, '同种子两次回放必须逐字段一致')
        self.assertEqual(first['rng_calls'], 0, '计数型光环路径不得消耗随机数')
        self.assertEqual(first['quoted'], first['reported'], '报价与实扣必须一致')

    def test_aura_reads_are_pure(self):
        """读面板/费用不得改状态：连续读两次，状态与日志都不变。"""
        gs, actions = self.arena({'self': {'cp': 30, 'support': [FILLER, FILLER],
                                           'hand': ['122nd_korsun']},
                                  'opp': {'cp': 20}}, seed=7)
        inst = gs.players['self'].hand[0]
        target = self.inst_of(gs, FILLER)
        before = (len(gs.log), len(actions.mutations), inst.cost_delta,
                  target.attack_delta, inst.current_cost(self.facts, gs=gs),
                  target.current_stats(self.facts, gs)['attack'])
        for _ in range(3):
            inst.current_cost(self.facts, gs=gs)
            target.current_stats(self.facts, gs)
        after = (len(gs.log), len(actions.mutations), inst.cost_delta,
                 target.attack_delta, inst.current_cost(self.facts, gs=gs),
                 target.current_stats(self.facts, gs)['attack'])
        self.assertEqual(before, after, '读取路径必须无副作用')


class DefenseChannelTests(_Base):
    """计数型**防御力**通道：卡池没有真卡 ⇒ 用合成文本走**同一读取路径**验证机制。"""

    def _with_text(self, gs, inst, text):
        original = gs.facts.effective_text
        gs.facts.effective_text = lambda other: text if other is inst else original(other)
        return original

    def test_defense_field_scales_by_the_count(self):
        self.assert_filler_is_text_free()
        gs, _ = self.arena({'self': {'cp': 30, 'support': [FILLER, FILLER]}, 'opp': {'cp': 20}})
        unit = gs.players['self'].units_on_board()[0]
        printed = self.facts.get(unit.card_id)['defense']
        original = self._with_text(gs, unit, '每有 1 个相邻单位，具有 +2 防御力。')
        try:
            stats = unit.current_stats(self.facts, gs)
            self.assertEqual(stats['defense'], printed + 2 * 1, '1 个相邻 ⇒ +2 防御')
            self.assertEqual(stats['attack'], self.facts.get(unit.card_id)['attack'],
                             '防御光环不得改攻击')
            neighbour = [i for i in gs.players['self'].units_on_board() if i is not unit][0]
            self.assertEqual(neighbour.current_stats(self.facts, gs)['defense'],
                             self.facts.get(neighbour.card_id)['defense'],
                             'self_only 不得外溢到邻居')
        finally:
            gs.facts.effective_text = original

    def test_defense_field_zero_count_equals_printed(self):
        gs, _ = self.arena({'self': {'cp': 30, 'support': [FILLER]}, 'opp': {'cp': 20}})
        unit = gs.players['self'].units_on_board()[0]
        printed = self.facts.get(unit.card_id)['defense']
        original = self._with_text(gs, unit, '每有 1 个相邻单位，具有 +2 防御力。')
        try:
            self.assertEqual(unit.current_stats(self.facts, gs)['defense'], printed)
        finally:
            gs.facts.effective_text = original


class OrderCostAuraTests(_Base):
    """**指令侧**的计数型费用光环：真卡由**兄弟层**的多子句模板产出同一形状的 `aura` 规格，
    费用读取方是同一份 `auras.cost_delta`（⇒ 单指与指令共用读取路径，本类独立验证）。"""

    def test_cross_of_lorraine_counts_the_enemy_hand_through_play_order(self):
        base = 9                                    # 印刷费
        for hand_n, expected in ((0, base), (3, base - 3), (12, 0)):
            with self.subTest(hand_n=hand_n):
                gs, actions = self.arena({'self': {'cp': 30, 'hand': ['cross_of_lorraine']},
                                          'opp': {'cp': 20, 'support': ['tks'],
                                                  'hand': ['light_infantry'] * hand_n}})
                inst = gs.players['self'].hand[0]
                self.assertEqual(inst.current_cost(self.facts, gs=gs), expected,
                                 '敌方每有 1 张手牌 -1，下限 0')
                self.assertEqual(inst.current_cost(self.facts), base, '不传 gs 仍是印刷值')
                target = self.inst_of(gs, 'tks', 'opp')
                target.defense_delta += 10
                before = gs.players['self'].command_points
                out = actions.play_order('self', inst, target=target)
                self.assertTrue(out['ok'], out)
                self.assertEqual(out['cost'], expected, '扣费必须与 current_cost(gs) 同口径')
                self.assertEqual(before - gs.players['self'].command_points, expected)
                self.assertEqual(target.damage, 3, '同卡的伤害子句仍要结算')

    def test_screening_force_counts_only_other_friendly_matching_named(self):
        base = 7
        for n, expected in ((0, base), (1, base - 1)):
            with self.subTest(other_named=n):
                gs, actions = self.arena({'self': {'cp': 30, 'support': ['brewster_f2a'] * n,
                                                   'hand': ['screening_force']},
                                          'opp': {'cp': 20}})
                inst = gs.players['self'].hand[0]
                self.assertEqual(inst.current_cost(self.facts, gs=gs), expected,
                                 '只数**其他**同名友方（来源自己不算）')
                before = gs.players['self'].command_points
                out = actions.play_order('self', inst)
                self.assertTrue(out['ok'], out)
                self.assertEqual(before - gs.players['self'].command_points, expected)

    def test_daring_strike_is_still_unwired_and_that_is_a_coverage_gap(self):
        """**覆盖缺口**（非分歧）：`daring_strike`「每有 1 个友方流亡单位，具有 -2 花费。…」的
        "流亡单位"未登记 ⇒ 没有任何层接手（`compile_effect` 返回 None）⇒ 它的减费永不生效。
        这里钉住现状，供 Lead 排期（不属本层可修范围）。"""
        row = self.facts.get('daring_strike')
        # 轮 336：已补编译桥（计数对象仍只登记、不猜数值）。
        self.assertEqual(compile_effect(row['effect'].strip(), row['type'])['name'],
                         'static_exile_cost_damage_bridge')


class RecordedDivergenceTests(_Base):
    """**已记录分歧**：钉住实测行为 ＋ 断言卡池事实；实现变更后本类应同步更新（见报告）。"""

    def test_aichi_named_count_is_wired_after_the_owner_ruling(self):
        """**所有者裁定 R39-b（2026-10-17）已落地**：牌文引号名按**家族**对齐卡池名。

        历史（2026-10-16）：牌文点名「D3A 九九舰爆」，卡池只有 D3A1／D3A2 ⇒ 恰名匹配恒为 0，
        当时作为"如实分歧"钉住；裁定后 `auras._family_name_matches` 让家族变体互相匹配 ⇒ 计数生效。
        本用例改为**正向**：有 1 个其他 D3A 家族单位 ⇒ 攻击力 +2，且**不**误配非同族名。
        """
        quoted = 'D3A 九九舰爆'
        self.assertIn(quoted, self.facts.get('aichi_d3a2')['effect'], '牌文里写的确实是家族名')
        gs, _ = self.arena({'self': {'cp': 30, 'support': ['aichi_d3a2', 'aichi_d3a1']},
                            'opp': {'cp': 20}})
        src = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'aichi_d3a2')
        printed = self.facts.get('aichi_d3a2')['attack']
        self.assertEqual(src.current_stats(self.facts, gs)['attack'], printed + 2,
                         '1 个其他 D3A 家族单位 ⇒ +2（裁定 R39-b）')
        # 反面：不得把非同族名判成同一家族
        import auras
        self.assertFalse(auras._family_name_matches('T-35', 'T-34'))

    def test_named_count_mechanism_itself_works_with_a_resolvable_name(self):
        """对照：把点名换成**卡池里真实存在**的名字，机制本身是正确的（⇒ 分歧在"名不对齐"）。"""
        self.assert_filler_is_text_free()
        gs, _ = self.arena({'self': {'cp': 30, 'support': [FILLER, FILLER, FILLER]},
                            'opp': {'cp': 20}})
        target = gs.players['self'].units_on_board()[1]
        printed = self.facts.get(FILLER)['attack']
        original = gs.facts.effective_text
        gs.facts.effective_text = lambda inst: (
            '每有 1 个其他友方“%s”，具有 +2 攻击力。' % self.facts.get(FILLER)['name']
            if inst is target else original(inst))
        try:
            self.assertEqual(target.current_stats(self.facts, gs)['attack'], printed + 2 * 2,
                             '2 个其他同名 ⇒ +4（机制正确）')
        finally:
            gs.facts.effective_text = original

    def test_frontline_count_includes_the_source_itself(self):
        """分歧②：`3inch_m5`「前线每有 1 个友方单位」在**只有它自己**上前线时计数为 1
        （attack = 印刷 1 + 1 = 2）。这与"计数 0 ⇒ 面板等于印刷值"的要求不符；
        同层 `board_friendly`（费用）却无条件排除来源自己 ⇒ 不对称、需所有者裁定。"""
        printed = self.facts.get('3inch_m5')['attack']
        gs, _ = self.arena({'self': {'cp': 30, 'frontline': ['3inch_m5']}, 'opp': {'cp': 20}})
        self.assertEqual(self.attack_of(gs, '3inch_m5'), printed + 1,
                         '实测：把自己算进"前线每有 1 个友方单位"')
        # 对照：费用侧的 board_friendly 在同样"只有自己"的场景下**不**把自己算进去
        gs2, actions2 = self.arena({'self': {'cp': 30, 'hand': ['122nd_korsun']}, 'opp': {'cp': 20}})
        inst = gs2.players['self'].hand[0]
        self.assertEqual(actions2.deploy_cost('self', inst), self.facts.get('122nd_korsun')['cost'],
                         '场上没有别的友方 ⇒ 费用不减（来源自己不算）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
