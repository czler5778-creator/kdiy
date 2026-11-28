"""静态文本 → spec 解析器（轮 253／共享任务 task-1 workerA）的正反验证。

覆盖：
  ① 解析层：5 类各 3–5 张**真实卡**的 spec 精确断言 ＋ 数值 round-trip（spec 的数字＝牌文数字）
     ＋ 反例（判不出/超范围/无消费者的限制 ⇒ `None`）；
  ② **引擎层**（本层不执行，效果必须由既有消费者跑出来——测试只替换"牌文→spec"这一步）：
     · `panel_aura` → `auras._sum/_matches` → `Instance.current_stats` 面板真的变；
     · `cost` → `auras.op_cost_delta` → `Actions.act` 行动费真的少 1；`auras._sum(cost)` → 部署费；
     · `restriction` → `effects_restriction_conjunction.has_restriction` → `Instance.pin` 被拒、
       `Actions.retreat` 被拒、`Combat.attack(face=True)` 被拒；
     · `damage_modifier` → `damage_modifiers.apply`（来源侧，+3／+1／重甲扣指令伤害）与
       `passives.combat_damage`／`passives.hq_damage`（受害侧，-2／上限 1／总部 -1）；
     · `keyword_grant` → `auras.board_auras` 的 keywords 槽 → `Combat.keywords`／`heavy_armor`；
  ③ 证据文件 `scratch/r253-workerA.json` 的结构与"spec 可复现"一致性。

只跑本文件：`python -X utf8 tools/sim/test_sim_static_spec.py`
"""
import contextlib
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import auras  # noqa: E402
import damage_modifiers  # noqa: E402
import effects_restriction_conjunction as restrictions  # noqa: E402
import passives  # noqa: E402
from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_static_spec as spec_layer  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
# 轮 423：scratch 按轮归档（用户批准），历史证据文件移到 artifacts/archive/scratch/，内容未改
EVIDENCE = ROOT / 'artifacts' / 'archive' / 'scratch' / 'r253-workerA.json'

# ── 逐类覆盖卡（真实卡；spec 期望值＝按既有消费者字段手工核对）──────────────
PANEL_EXPECT = {
    '392nd_rifles_vet': {'attack': 2, 'defense': 0, 'exclude_source': False,
                         'qualifier': {'wounded': True}},
    'panzer_iiie': {'attack': 2, 'defense': 0, 'exclude_source': True,
                    'attribute': 'blitz', 'types': ('tank',)},
    'type_4_chito': {'attack': 2, 'defense': 0, 'exclude_source': False,
                     'attribute': 'shock'},
    '112th_infantry_regiment': {'attack': 2, 'defense': 0,
                                'count': {'kind': 'adjacent'}, 'self_only': True},
    '3rd_yokosuka': {'attack': 1, 'defense': 0,
                     'count': {'kind': 'adjacent', 'factions': ('Japan',)},
                     'self_only': True},
    '220th_rifles': {'attack': 2, 'defense': 0,
                     'count': {'kind': 'wounded_battlefield'}, 'self_only': True},
}
COST_EXPECT = {
    '122nd_korsun': {'cost': -1, 'count': {'kind': 'board_friendly'}, 'self_only': True},
    'a20b': {'cost': -1, 'count': {'kind': 'board_friendly', 'factions': ('USA',)},
             'self_only': True},
    '269th_rifles_vet': {'op_cost': -1, 'types': ('tank',), 'exclude_source': False},
    'greif': {'op_cost': -1, 'types': ('tank',), 'exclude_source': True},
}
RESTRICTION_EXPECT = {
    'tiger_ih': ['无法被压制'],
    '10th_guards_regiment': ['无法撤退', '无法被抑制'],
    '252nd_rifles_vet': ['无法被压制', '无法被抑制'],
    'm4a1': ['无法被敌方指令指向'],
    '28cm_coastal_howitzer': ['无法攻击敌方总部'],
}
DAMAGE_EXPECT = {
    '110_panzergrenadier': {'kind': 'source_attack_min_bonus', 'value': 3,
                            'min_attack': 4,
                            'types': ('infantry', 'tank', 'artillery'),
                            'factions': None},
    'the_rangers': {'kind': 'source_non_combat_bonus', 'value': 1},
    'kv2': {'kind': 'heavy_armor_vs_order', 'heavy_armor_reduces_order_damage': True},
    'p39_airacobra': {'template': 'unit_combat_damage_reduction',
                      'scope': 'self_combat', 'value': -2,
                      'versus_types': ['infantry', 'tank', 'artillery']},
    '2nd_california': {'template': 'unit_combat_damage_cap', 'scope': 'self_combat',
                       'cap': 1},
    '593rd_jasco': {'template': 'hq_damage_reduction', 'scope': 'hq',
                    'side': 'self', 'value': -1},
}
KEYWORD_EXPECT = {
    '909th_roslavl': {'keywords': ('blitz',), 'types': ('infantry',),
                      'exclude_source': False},
    'yak_9_pl': {'keywords': ('blitz',), 'word': '流亡', 'exclude_source': False},
    'panzer_iiif': {'keywords': ('blitz',), 'factions': ('Germany',),
                    'types': ('tank',), 'exclude_source': False},
}
# 解析器**必须拒绝**的真实卡（逐卡理由）
REFUSED_CARDS = {
    'a6m3_zeke': '作用于**敌方**的费用光环：auras 的 cost_delta 只扫本方盘面（无跨方消费者）',
    '93rd_messina': '「构筑之外的」无卡池字段（card_word_filters.UNRESOLVED 同口径）',
    '190th_guard_rifles': '「无法攻击或移动」的「无法移动」在引擎里没有消费者（不当已接住）',
    'for_the_emperor': '临时（直到回合结束）＋行动费；光环机制无到期账本',
    '22nd_pioneers': '句首是触发从句（「友方预报时」），不是静态光环',
}


@contextlib.contextmanager
def patched_board_auras(spec, source):
    """把某一来源的 aura 规格注入**既有读取口** `auras.board_auras`（只替换"牌文→s pec"这一步）。"""
    original = auras.board_auras

    def fake(gs, side):
        player = gs.players.get(side)
        if player is None or source not in player.units_on_board():
            return []
        return [dict(spec, source=source)]

    auras.board_auras = fake
    try:
        yield
    finally:
        auras.board_auras = original


@contextlib.contextmanager
def patched_compiled_auras(specs):
    """把手牌/自身牌文的编译结果替换成给定规格（服务 `auras.self_cost_delta` 通道）。"""
    original = auras._compiled_auras
    auras._compiled_auras = lambda text: tuple(dict(item) for item in specs)
    try:
        yield
    finally:
        auras._compiled_auras = original


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def engine(self, spec):
        """按 spec 搭一个只含"来源在场"的空局。"""
        gs = build_state(self.facts, {'self': {'cp': 30}, 'opp': {'cp': 30}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def text(self, card_id):
        return (self.facts.get(card_id)['effect'] or '').strip()


class ParseTests(_Base):
    def _parse(self, card_id):
        return spec_layer.parse(self.text(card_id), self.facts.get(card_id)['type'])

    def test_panel_aura_specs(self):
        for card_id, expected in PANEL_EXPECT.items():
            with self.subTest(card_id=card_id):
                hit = self._parse(card_id)
                self.assertIsNotNone(hit, self.text(card_id))
                self.assertEqual(hit['class'], 'panel_aura')
                self.assertEqual(hit['spec'], expected)

    def test_cost_specs(self):
        for card_id, expected in COST_EXPECT.items():
            with self.subTest(card_id=card_id):
                hit = self._parse(card_id)
                self.assertIsNotNone(hit, self.text(card_id))
                self.assertEqual(hit['class'], 'cost')
                self.assertEqual(hit['spec'], expected)

    def test_restriction_specs(self):
        for card_id, expected in RESTRICTION_EXPECT.items():
            with self.subTest(card_id=card_id):
                hit = self._parse(card_id)
                self.assertIsNotNone(hit, self.text(card_id))
                self.assertEqual(hit['class'], 'restriction')
                self.assertEqual(hit['spec']['flags'], expected)
                self.assertEqual(hit['spec']['protect_flags'], expected)

    def test_damage_modifier_specs(self):
        for card_id, expected in DAMAGE_EXPECT.items():
            with self.subTest(card_id=card_id):
                hit = self._parse(card_id)
                self.assertIsNotNone(hit, self.text(card_id))
                self.assertEqual(hit['class'], 'damage_modifier')
                self.assertEqual(hit['spec'], expected)

    def test_keyword_grant_specs(self):
        for card_id, expected in KEYWORD_EXPECT.items():
            with self.subTest(card_id=card_id):
                hit = self._parse(card_id)
                self.assertIsNotNone(hit, self.text(card_id))
                self.assertEqual(hit['class'], 'keyword_grant')
                self.assertEqual(hit['spec'], expected)

    def test_numeric_round_trip(self):
        """spec 里的数字必须与牌文里写的数字一一对应（防"正则吃错位"）。"""
        cases = (('p39_airacobra', -2), ('110_panzergrenadier', 3), ('2nd_california', 1),
                 ('593rd_jasco', -1), ('392nd_rifles_vet', 2),
                 ('122nd_korsun', -1), ('a20b', -1), ('269th_rifles_vet', -1))
        for card_id, expected in cases:
            with self.subTest(card_id=card_id):
                spec = self._parse(card_id)['spec']
                values = {value for key, value in spec.items()
                          if key in ('value', 'attack', 'defense', 'cost', 'op_cost', 'cap')
                          and isinstance(value, int) and value}
                self.assertIn(expected, values, spec)
                text = self.text(card_id).replace(' ', '')
                if expected < 0:
                    self.assertIn('-%d' % abs(expected), text, self.text(card_id))
                elif '+%d' % expected in text:
                    pass
                else:
                    self.assertIn(str(expected), text,
                                  '上限/阈值类写法（「至多为 N」）不带符号')

    def test_refused_cards(self):
        for card_id, why in REFUSED_CARDS.items():
            with self.subTest(card_id=card_id, why=why):
                self.assertIsNone(self._parse(card_id), why)

    def test_refused_synthetic_texts(self):
        for text in ('无法攻击或移动。', '友方单位具有 -3 花费，且抽 1 张牌。',
                     '若在手中，获得 -1 花费。', '本单位具有 +2 攻击力。',
                     '使所有友方日本单位具有 +1 攻击力和 -1 行动花费，直到回合结束。',
                     '每有 2 个相邻单位，具有 +2 攻击力。'):
            with self.subTest(text=text):
                self.assertIsNone(spec_layer.parse(text, 'infantry'), text)

    def test_recognized_shape_for_channel_wiring(self):
        """`recognized()` 形状＝`card_rule_channels.recognized` 的认账契约。"""
        hit = spec_layer.recognized(self.text('tiger_ih'), 'tank')
        self.assertIsNotNone(hit)
        self.assertEqual(hit['channel'], 'static_spec')
        self.assertEqual(hit['class'], 'restriction')
        self.assertIn('has_restriction', hit['planner'])
        self.assertEqual(hit['spec'], {'flags': ['无法被压制'],
                                       'protect_flags': ['无法被压制']})
        self.assertIsNone(spec_layer.recognized('', 'infantry'))

    def test_class_coverage_counts(self):
        """每类至少 3 张真实卡（本轮验收口径）。"""
        counts = {name: 0 for name in spec_layer.SPEC_CLASSES}
        table = (PANEL_EXPECT, COST_EXPECT, RESTRICTION_EXPECT, DAMAGE_EXPECT,
                 KEYWORD_EXPECT)
        for mapping in table:
            for card_id in mapping:
                hit = self._parse(card_id)
                self.assertIsNotNone(hit, card_id)
                counts[hit['class']] += 1
        for name, count in counts.items():
            self.assertGreaterEqual(count, 3, name)


class PanelAuraEngineTests(_Base):
    """① 面板光环：spec → `auras` → `Instance.current_stats` 真的变。"""

    def _arena(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['panzer_iiie', 'bt7_1937', 'm4a1',
                                           '102_grenadier']},
            'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions, [inst for inst in gs.players['self'].support if inst]

    def test_attribute_and_type_filter(self):
        gs, actions, lane = self._arena()
        source, blitz_tank, plain_tank, shock_infantry = lane
        spec = spec_layer.parse(self.text('panzer_iiie'), 'tank')['spec']
        stats = {inst.inst: (inst.current_stats(self.facts, gs)['attack'])
                 for inst in lane}
        with patched_board_auras(spec, source):
            self.assertEqual(blitz_tank.current_stats(self.facts, gs)['attack'],
                             self.facts.get('bt7_1937')['attack'] + 2,
                             '闪击坦克应 +2 攻击力')
            self.assertEqual(plain_tank.current_stats(self.facts, gs)['attack'],
                             self.facts.get('m4a1')['attack'], '无闪击的坦克不得加成')
            self.assertEqual(shock_infantry.current_stats(self.facts, gs)['attack'],
                             self.facts.get('102_grenadier')['attack'], '步兵不得加成')
            # exclude_source：来源自身（panzer_iiie 本身带闪击且是坦克）不吃自己的光环
            self.assertFalse(auras._matches(gs, source, dict(spec, source=source)))
            self.assertTrue(auras._matches(gs, blitz_tank, dict(spec, source=source)))
        self.assertEqual({inst.inst: inst.current_stats(self.facts, gs)['attack']
                          for inst in lane}, stats, '撤掉 spec 后回到原值')

    def test_wounded_qualifier(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['392nd_rifles_vet', '102_grenadier',
                                           '102_grenadier_vet']},
            'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        source, healthy, wounded = [inst for inst in gs.players['self'].support if inst]
        wounded.damage = 1
        spec = spec_layer.parse(self.text('392nd_rifles_vet'), 'infantry')['spec']
        with patched_board_auras(spec, source):
            self.assertEqual(wounded.current_stats(self.facts, gs)['attack'],
                             self.facts.get('102_grenadier_vet')['attack'] + 2)
            self.assertEqual(healthy.current_stats(self.facts, gs)['attack'],
                             self.facts.get('102_grenadier')['attack'])

    def test_counting_adjacency(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['106th_infantry_regiment',
                                           '3rd_yokosuka', '102_grenadier']},
            'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        left, source, right = [inst for inst in gs.players['self'].support if inst]
        spec = spec_layer.parse(self.text('3rd_yokosuka'), 'infantry')['spec']
        base = self.facts.get('3rd_yokosuka')['attack']
        with patched_board_auras(spec, source):
            self.assertEqual(source.current_stats(self.facts, gs)['attack'], base + 1,
                             '左右紧邻的**日本**单位只有 1 个 ⇒ +1×1')
        gs2 = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['106th_infantry_regiment',
                                           '3rd_yokosuka', '114th_infantry_regiment']},
            'opp': {'cp': 30}})
        Actions(gs2, RuleRegistry().as_actions_rules())
        left2, source2, right2 = [inst for inst in gs2.players['self'].support if inst]
        with patched_board_auras(spec, source2):
            self.assertEqual(source2.current_stats(self.facts, gs2)['attack'], base + 2,
                             '两个相邻日本单位 ⇒ +1×2')
        gs3 = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['106th_infantry_regiment',
                                           '3rd_yokosuka', '102_grenadier_vet']},
            'opp': {'cp': 30}})
        Actions(gs3, RuleRegistry().as_actions_rules())
        source3 = [inst for inst in gs3.players['self'].support if inst][1]
        left3, source3, right3 = [inst for inst in gs3.players['self'].support if inst]
        with patched_board_auras(spec, source3):
            self.assertEqual(source3.current_stats(self.facts, gs3)['attack'], base + 1,
                             '相邻的德国单位不计入日本计数')

    def test_counting_wounded_battlefield(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['220th_rifles', '102_grenadier']},
            'opp': {'cp': 30, 'support': ['102_grenadier_vet']}})
        Actions(gs, RuleRegistry().as_actions_rules())
        source = [inst for inst in gs.players['self'].support if inst][0]
        [inst for inst in gs.players['self'].support if inst][1].damage = 1
        gs.players['opp'].support[0].damage = 1
        spec = spec_layer.parse(self.text('220th_rifles'), 'tank')['spec']
        with patched_board_auras(spec, source):
            self.assertEqual(source.current_stats(self.facts, gs)['attack'],
                             self.facts.get('220th_rifles')['attack'] + 4,
                             '双方各 1 个受伤单位 ⇒ +2×2')

    def test_shock_attribute(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['type_4_chito', '102_grenadier',
                                           '104th_infantry_regiment']},
            'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        source, shock_unit, plain = [inst for inst in gs.players['self'].support if inst]
        spec = spec_layer.parse(self.text('type_4_chito'), 'tank')['spec']
        with patched_board_auras(spec, source):
            self.assertEqual(shock_unit.current_stats(self.facts, gs)['attack'],
                             self.facts.get('102_grenadier')['attack'] + 2,
                             '冲击单位 +2')
            self.assertEqual(plain.current_stats(self.facts, gs)['attack'],
                             self.facts.get('104th_infantry_regiment')['attack'])


class CostEngineTests(_Base):
    """② 费用：spec → `auras.cost_delta`／`op_cost_delta` → 部署费／行动费真的变。"""

    def test_op_cost_delta_and_act(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['269th_rifles_vet', 'bt7_1937',
                                             '102_grenadier']},
            'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        source, tank, infantry = [inst for inst in gs.players['self'].frontline if inst]
        spec = spec_layer.parse(self.text('269th_rifles_vet'), 'infantry')['spec']
        with patched_board_auras(spec, source):
            delta, sources = auras.op_cost_delta(gs, tank)
            self.assertEqual(delta, -1, sources)
            self.assertEqual(auras.op_cost_delta(gs, infantry)[0], 0, '非坦克不减')
            before = gs.players['self'].command_points
            result = actions.act('self', tank)
            self.assertTrue(result['ok'], result)
            self.assertEqual(before - gs.players['self'].command_points,
                             max(0, self.facts.get('bt7_1937')['operation_cost'] - 1),
                             '行动费真的少 1（Actions.act 的既有 op_cost 读取口）')

    def test_self_cost_counting_deploy_cost(self):
        """`122nd_korsun`：手牌里按场上友方单位数减费（self_only ＋ count），且与真实牌文同值。"""
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'hand': ['122nd_korsun'],
                     'support': ['102_grenadier', '102_grenadier_vet']},
            'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        card = gs.players['self'].hand[0]
        base = self.facts.get('122nd_korsun')['cost']
        real = card.current_cost(self.facts, None, gs)
        self.assertEqual(real, base - 2, '真实牌文路径：场上 2 个友方单位 ⇒ 少 2 费')
        spec = spec_layer.parse(self.text('122nd_korsun'), 'infantry')['spec']
        with patched_compiled_auras([spec]):
            self.assertEqual(card.current_cost(self.facts, None, gs), real,
                             '本层 spec 与真实引擎同值（等价性证据）')

    def test_usa_counting_cost(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'hand': ['a20b'],
                     'support': ['101st_airborne', '104th_infantry_regiment',
                                 '102_grenadier']},
            'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        card = gs.players['self'].hand[0]
        base = self.facts.get('a20b')['cost']
        spec = spec_layer.parse(self.text('a20b'), 'bomber')['spec']
        with patched_compiled_auras([spec]):
            self.assertEqual(card.current_cost(self.facts, None, gs), base - 2,
                             '美国单位 2 个 ⇒ 少 2 费（德国单位不计）')

    def test_zero_count_keeps_base_cost(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'hand': ['122nd_korsun']}, 'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        card = gs.players['self'].hand[0]
        spec = spec_layer.parse(self.text('122nd_korsun'), 'infantry')['spec']
        with patched_compiled_auras([spec]):
            self.assertEqual(card.current_cost(self.facts, None, gs),
                             self.facts.get('122nd_korsun')['cost'])


class RestrictionEngineTests(_Base):
    """③ 限制：spec 的 flags → `has_restriction` → 真实行为被禁。"""

    def _flags_of(self, card_id):
        return spec_layer.parse(self.text(card_id),
                                self.facts.get(card_id)['type'])['spec']['flags']

    def test_has_restriction_reads_every_flag(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['tiger_ih', '10th_guards_regiment',
                                           'm4a1', '28cm_coastal_howitzer'],
                     'frontline': ['252nd_rifles_vet']},
            'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        support = [inst for inst in gs.players['self'].support if inst]
        frontline = [inst for inst in gs.players['self'].frontline if inst]
        pairs = (('tiger_ih', support[0]), ('10th_guards_regiment', support[1]),
                 ('m4a1', support[2]), ('28cm_coastal_howitzer', support[3]),
                 ('252nd_rifles_vet', frontline[0]))
        for card_id, inst in pairs:
            flags = self._flags_of(card_id)
            inst.protect_flags.update(flags)
            for flag in flags:
                with self.subTest(card_id=card_id, flag=flag):
                    self.assertTrue(restrictions.has_restriction(gs, inst, flag),
                                    '%s 的标志必须被唯一判定入口读到' % flag)

    def test_cannot_be_pinned(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': ['m18_hellcat',
                                                                    'tiger_ih']},
                                      'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        control, inst = [inst for inst in gs.players['self'].support if inst]
        control.pin(gs)
        self.assertTrue(control.suppressed, '对照：无该限制的单位会被压制')
        inst.protect_flags.update(self._flags_of('tiger_ih'))
        inst.pin(gs)
        self.assertFalse(inst.suppressed, '「无法被压制」必须挡住 pin')
        self.assertIn(('pin_immuned_by_flag', inst.inst), gs.log,
                      '免疫走的是既有日志分支（Instance.pin 的唯一消费点）')

    def test_cannot_retreat(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['10th_guards_regiment']}, 'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = [inst for inst in gs.players['self'].support if inst][0]
        inst.protect_flags.update(self._flags_of('10th_guards_regiment'))
        result = actions.retreat('self', inst)
        self.assertFalse(result['ok'], result)
        self.assertIn('无法撤退', result['reason'])

    def test_cannot_attack_hq(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['28cm_coastal_howitzer']},
            'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = [inst for inst in gs.players['self'].frontline if inst][0]
        attacker.protect_flags.update(self._flags_of('28cm_coastal_howitzer'))
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertFalse(result['ok'], result)
        self.assertIn('无法攻击敌方总部', result['reason'])


class DamageModifierEngineTests(_Base):
    """④ 伤害修正：来源侧走 `damage_modifiers.apply`；受害侧走 `passives`。"""

    @contextlib.contextmanager
    def _patched_rules(self, rules):
        original = damage_modifiers._board_rules
        damage_modifiers._board_rules = lambda gs, side: dict(rules)
        try:
            yield
        finally:
            damage_modifiers._board_rules = original

    def _kind_to_rules(self, spec):
        kind = spec['kind']
        if kind == 'source_attack_min_bonus':
            return {'panzer': True, 'rangers': False, 'kv2': False}
        if kind == 'source_non_combat_bonus':
            return {'panzer': False, 'rangers': True, 'kv2': False}
        return {'panzer': False, 'rangers': False, 'kv2': True}

    def test_source_bonus_applies(self):
        from damage import damage_unit
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['110_panzergrenadier']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        source = [inst for inst in gs.players['self'].frontline if inst][0]
        victim = gs.players['opp'].frontline[0]
        spec = spec_layer.parse(self.text('110_panzergrenadier'), 'infantry')['spec']
        self.assertGreaterEqual(source.current_stats(self.facts, gs)['attack'],
                                spec['min_attack'], '夹具前提：来源攻击力达阈值')
        with self._patched_rules(self._kind_to_rules(spec)):
            dealt = damage_unit(actions, victim, 5, source='效果', source_inst=source)
        self.assertEqual(dealt, 5 + spec['value'], '「造成的伤害 +3」真的加上去')

    def test_non_combat_bonus_applies(self):
        from damage import damage_unit
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['the_rangers']},
            'opp': {'cp': 30, 'frontline': ['102_grenadier_vet']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        victim = gs.players['opp'].frontline[0]
        spec = spec_layer.parse(self.text('the_rangers'), 'infantry')['spec']
        holder = [i for i in gs.players['self'].support if i][0]
        with self._patched_rules(self._kind_to_rules(spec)):
            dealt = damage_unit(actions, victim, 5, source='效果', source_inst=holder)
        self.assertEqual(dealt, 5 + spec['value'], '「非对战、非攻击伤害 +1」真的加上去')

    def test_victim_versus_reduction(self):
        attacker_gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['102_grenadier']},
            'opp': {'cp': 30, 'frontline': ['p39_airacobra']}})
        Actions(attacker_gs, RuleRegistry().as_actions_rules())
        victim = attacker_gs.players['opp'].frontline[0]
        attacker = [inst for inst in attacker_gs.players['self'].frontline if inst][0]
        spec = spec_layer.parse(self.text('p39_airacobra'), 'fighter')['spec']
        original = passives.unit_specs
        passives.unit_specs = lambda gs, inst: [
            dict(spec, owner=inst.inst)]
        try:
            reduced, steps = passives.combat_damage(attacker_gs, victim, 5,
                                                   attacker=attacker)
        finally:
            passives.unit_specs = original
        self.assertEqual(reduced, 3, steps)
        self.assertEqual(steps[0]['value'], -2)

    def test_victim_cap(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'frontline': ['102_grenadier']},
            'opp': {'cp': 30, 'frontline': ['2nd_california']}})
        Actions(gs, RuleRegistry().as_actions_rules())
        victim = gs.players['opp'].frontline[0]
        attacker = [inst for inst in gs.players['self'].frontline if inst][0]
        spec = spec_layer.parse(self.text('2nd_california'), 'infantry')['spec']
        original = passives.unit_specs
        passives.unit_specs = lambda gs_, inst: [
            dict(spec, owner=inst.inst)]
        try:
            capped, _ = passives.combat_damage(gs, victim, 6, attacker=attacker)
        finally:
            passives.unit_specs = original
        self.assertEqual(capped, spec['cap'])

    def test_hq_reduction(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': ['593rd_jasco']},
                                      'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        holder = [inst for inst in gs.players['self'].support if inst][0]
        spec = spec_layer.parse(self.text('593rd_jasco'), 'infantry')['spec']
        original = passives.board_specs
        passives.board_specs = lambda gs_, side: (
            [dict(spec, owner=holder.inst)]
            if side == 'self' else [])
        try:
            value, steps = passives.hq_damage(gs, 'self', 3)
        finally:
            passives.board_specs = original
        self.assertEqual(value, 3 + spec['value'], steps)
        self.assertEqual(value, 2)


class KeywordGrantEngineTests(_Base):
    """⑤ 关键词授予：spec 的 keywords 槽 → `Combat.keywords`／`heavy_armor`。"""

    def test_group_blitz_grant(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['909th_roslavl', '102_grenadier',
                                           'm4a1']},
            'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        source, infantry, tank = [inst for inst in gs.players['self'].support if inst]
        spec = spec_layer.parse(self.text('909th_roslavl'), 'infantry')['spec']
        with patched_board_auras(spec, source):
            self.assertIn('blitz', Combat(actions).keywords(infantry),
                          '「友方步兵具有闪击」⇒ 步兵获得 blitz')
            self.assertNotIn('blitz', Combat(actions).keywords(tank),
                             '坦克不匹配兵种筛选')

    def test_exile_word_filter(self):
        """`yak_9_pl` 的 `word: 流亡` 走 `card_word_filters`（真实字段判定）。"""
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['yak_9_pl', '1st_grenadier_regiment',
                                           '102_grenadier']},
            'opp': {'cp': 30}})
        Actions(gs, RuleRegistry().as_actions_rules())
        source, exile_unit, plain = [inst for inst in gs.players['self'].support if inst]
        spec = spec_layer.parse(self.text('yak_9_pl'), 'fighter')['spec']
        with patched_board_auras(spec, source):
            self.assertTrue(auras._matches(gs, exile_unit, dict(spec, source=source)),
                            '流亡单位命中')
            self.assertFalse(auras._matches(gs, plain, dict(spec, source=source)),
                             '非流亡单位不命中')

    def test_country_and_type_grant(self):
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['panzer_iiif', 'panzer_38t',
                                           'a34_comet', '102_grenadier']},
            'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        source, german_tank, brit_tank, plain = [
            inst for inst in gs.players['self'].support if inst]
        spec = spec_layer.parse(self.text('panzer_iiif'), 'tank')['spec']
        with patched_board_auras(spec, source):
            self.assertIn('blitz', Combat(actions).keywords(german_tank),
                          '德国坦克获得闪击')
            self.assertNotIn('blitz', Combat(actions).keywords(brit_tank),
                             '英国坦克不匹配国家筛选')
            self.assertNotIn('blitz', Combat(actions).keywords(plain),
                             '步兵不匹配兵种筛选')

    def test_numeric_keyword_path_is_heavy_armor(self):
        """数值型词条（重甲）经同一 keywords 槽 ⇒ `heavy_armor` 真的读到（引擎能力断言）。"""
        gs = build_state(self.facts, {
            'self': {'cp': 30, 'support': ['102_grenadier', 'm4a1']},
            'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        source, other = [inst for inst in gs.players['self'].support if inst]
        self.assertEqual(Combat(actions).heavy_armor(other), 0, '夹具前提：无原生重甲')
        with patched_board_auras({'keywords': ('heavyArmor1',)}, source):
            self.assertEqual(Combat(actions).heavy_armor(other), 1,
                             '关键词光环授出重甲 1（本 spec 未加筛选）')


class EvidenceTests(_Base):
    """③ 证据文件：结构、类别覆盖、spec 可复现。"""

    def test_evidence_file(self):
        self.assertTrue(EVIDENCE.exists(), '缺少证据文件 %s' % EVIDENCE)
        data = json.loads(EVIDENCE.read_text(encoding='utf-8'))
        self.assertEqual(data.get('task'), 'task-1')
        self.assertEqual(data.get('worker'), 'workerA')
        classes = data.get('classes') or {}
        for name in spec_layer.SPEC_CLASSES:
            rows = classes.get(name) or []
            self.assertGreaterEqual(len(rows), 3, '%s 至少 3 张真实卡' % name)
            for row in rows:
                self.assertTrue(row.get('card_id') and row.get('text'))
                self.assertTrue(row.get('实测'), row['card_id'])
        failed = data.get('failed') or []
        for row in failed:
            self.assertTrue(row.get('card_id') and row.get('reason'))

    def test_evidence_specs_reproduce(self):
        data = json.loads(EVIDENCE.read_text(encoding='utf-8'))
        for name, rows in (data.get('classes') or {}).items():
            for row in rows:
                with self.subTest(class_=name, card_id=row['card_id']):
                    hit = spec_layer.parse(self.text(row['card_id']),
                                           self.facts.get(row['card_id'])['type'])
                    self.assertIsNotNone(hit, row['card_id'])
                    self.assertEqual(hit['class'], name)
                    # JSON 会把 tuple 变 list ⇒ 归一后再比
                    normalized = json.loads(json.dumps(hit['spec'], ensure_ascii=False))
                    self.assertEqual(normalized, row['spec'],
                                     '%s 的 spec 与证据文件不一致（证据需重生成）'
                                     % row['card_id'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
