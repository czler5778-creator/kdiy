# -*- coding: utf-8 -*-
"""`effects_static_batch` 的正反用例（轮 268 workerH / 共享任务 task-8）。

证明四件事：
  ①**解析**：5 类静态句式的真实卡逐卡 pin（`PARSE_PINS`）；判不出的（无消费者的禁制／数值词条／
    歧义筛选词／计数型／非静态机制）一律 `None`（`PARSE_REFUSED`，每条带原因）；
  ②**真实引擎可观察**：每卡 `apply` 前后**同一局**读既有消费者——`current_stats`（面板）、
    `effective_attributes`（关键词）、`current_cost`／`Actions.act`（费用）、`has_restriction`（禁制）；
  ③**反例**：条件不满足（本单位不在前线）／筛选不满足（非目标兵种/阵营/词条/攻击力门槛）⇒
    `ok=False` 或目标零改动；
  ④**契约**：回执写 `gs.static_batch_applied`、`parse=None` 时零改动、重复 apply 会叠加（一次性快照口径）、
    `unhandled_sentences` 不静默丢后半张牌、`recognized()` 形状可供 Lead 一行接入。

运行：`python -X utf8 tools/sim/test_effects_static_batch.py`（unittest，零 skip）
本测试**只读**：不写台账/pin/JSON（`scratch/r268-workerH.json` 由同一套夹具另行导出）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import DISCARD, FRONTLINE, HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effects_restriction_conjunction as restrictions  # noqa: E402
import effects_static_batch as batch  # noqa: E402
from effects_static_batch import apply, parse, recognized  # noqa: E402

FACTS = CardFacts()

# 逐卡 pin：卡号 → (类, 断言用关键字段)
PARSE_PINS = {
    'wolves_of_tuscany': ('frontline_condition', {'targets': 'friendly',
                                                 'condition': 'source_on_frontline',
                                                 'types': ('fighter', 'bomber'),
                                                 'attack': 2}),
    'm8_greyhound': ('frontline_condition', {'targets': 'friendly',
                                             'condition': 'source_on_frontline',
                                             'zones': (SUPPORT,), 'attack': 1}),
    '39_panzergrenadier': ('frontline_condition', {'targets': 'self',
                                                   'condition': 'source_on_frontline',
                                                   'attack': 2}),
    'brewster_f2a': ('frontline_condition', {'targets': 'self',
                                             'condition': 'source_on_frontline',
                                             'attack': 1}),
    'royal_west_kents': ('panel_aura', {'scope': 'other', 'attribute': 'guard',
                                        'attack': 2, 'keywords': ('blitz',)}),
    '5th_medical_battalion': ('panel_aura', {'scope': 'other', 'attack': 1}),
    'panzer_ivh_vet': ('panel_aura', {'scope': 'all', 'attack_min': 4,
                                      'keywords': ('blitz',)}),
    '252nd_rifles_vet': ('restriction', {'flags': ('无法被压制', '无法被抑制')}),
    'm4a1': ('restriction', {'flags': ('无法被敌方指令指向',)}),
    'for_the_emperor': ('cost_modifier', {'factions': ('Japan',), 'attack': 1,
                                          'op_cost': -1, 'until_turn_end': True}),
    'campaign_trail': ('cost_modifier', {'scope': 'all', 'op_cost': -2,
                                         'until_turn_end': True}),
    'out_of_the_sun': ('cost_modifier', {'types': ('fighter', 'bomber'), 'op_cost': -1}),
}
# 真实卡但本层**明确不接**（每条附原因；测试钉住"不接"本身）
PARSE_REFUSED = (
    ('190th_guard_rifles', '「无法攻击或移动」无消费者（引擎没有读取方）'),
    ('38th_independent', '「无法攻击或移动」无消费者'),
    ('t3485_1945', '「无法被抑制或失去冲击」中的"失去冲击"无消费者 ⇒ 整条拒绝'),
    ('511th_regiment', '「防御力无法降为 1 以下」无消费者'),
    ('214th_amur', '「+1 重甲」是**数值词条**，keywords 只有集合通道、没有数量通道'),
    ('l4_grasshopper', '「友方谢尔曼」是卡名中缀（非前缀），卡池无字段可判'),
    ('raf_ground_crew', '「友方喷火」歧义（喷火坦克／喷火战斗机）⇒ 不作牌名前缀'),
    ('layforce', '「友方非英国卡牌具有 +1 花费」作用于手牌/卡组里的"牌"，不是场上单位'),
    ('raf_mustang', '「友方非英国卡牌具有 +2 花费」同上'),
    ('sdf', '「每有 1 个友方守护单位，其他友方单位具有 +1 攻击力」＝计数型，一次性 apply 会锁死计数值'),
    ('barrage', '抉择（本回合 -4 攻击力 或 2 点伤害）＝非静态族'),
    ('lost_convoy', '部署反制（敌方单位部署时 -2 攻击力）＝部署反制层已接线'),
    ('scatter_tactics', '攻击时反制（单位攻击时全体 -2 攻击力）＝攻击时反制层已接线'),
)
# ③「敌方单位 -N 攻击力」：池内**没有**静态/无触发头的真实卡（上面 3 张属别的机制）；
#    机制本身用真实卡 `scatter_tactics` 的**从句原文**验证
SHAPE3_CLAUSE = '使所有敌方单位获得 -2 攻击力，直到回合结束。'


class Harness:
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

    def unit(self, gs, side, card_id):
        for inst in gs.players[side].units_on_board():
            if inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)

    def attack(self, gs, inst):
        stats = inst.current_stats(self.facts, gs)
        return stats['attack'] if isinstance(stats, dict) else stats[0]

    def defense(self, gs, inst):
        stats = inst.current_stats(self.facts, gs)
        return stats['defense'] if isinstance(stats, dict) else stats[1]

    def attributes(self, gs, inst):
        return sorted(self.facts.effective_attributes(inst))

    def guard_card(self):
        for card_id, raw in self.facts.catalog.cards.items():
            if 'guard' in (raw.get('attributes') or ()):
                return card_id
        raise AssertionError('卡池里没有固有"守护"单位')

    def unit_with_operation_cost(self, minimum=2):
        for card_id in ('102_grenadier', '1005th_rifles', 't34_1942', '25_panzergrenadier'):
            if (self.facts.get(card_id)['operation_cost'] or 0) >= minimum:
                return card_id
        raise AssertionError('找不到行动费 >= %d 的单位' % minimum)


class ParseTests(unittest.TestCase):
    def test_five_classes_and_contract(self):
        self.assertEqual(len(batch.STATIC_CLASSES), 5)
        for cls in batch.STATIC_CLASSES:
            self.assertTrue(any(parser for name, parser in batch._PARSERS if name == cls))
        self.assertEqual(parse(''), None)
        self.assertIsNone(parse('对 1 个目标造成 3 点伤害。'))

    def test_every_pinned_card_parses_into_its_class(self):
        for card_id, (cls, expect) in PARSE_PINS.items():
            with self.subTest(card_id=card_id):
                hit = parse(FACTS.get(card_id)['effect'])
                self.assertIsNotNone(hit, card_id)
                self.assertEqual(hit['class'], cls, card_id)
                for key, value in expect.items():
                    if key in ('attack', 'defense', 'cost', 'op_cost'):
                        self.assertEqual(hit['mods'][key], value,
                                         '%s.mods.%s' % (card_id, key))
                    elif key == 'keywords':
                        self.assertEqual(tuple(hit['mods']['keywords']), tuple(value),
                                         '%s.mods.keywords' % card_id)
                    elif key == 'until_turn_end':
                        self.assertEqual(hit['mods']['until_turn_end'], value, card_id)
                    elif key in ('types', 'factions'):
                        self.assertEqual(tuple(hit['filter'][key]), tuple(value),
                                         '%s.filter.%s' % (card_id, key))
                    elif key in ('attack_min', 'attribute'):
                        self.assertEqual(hit['filter'][key], value,
                                         '%s.filter.%s' % (card_id, key))
                    else:
                        self.assertEqual(hit[key], value, '%s.%s' % (card_id, key))
                self.assertTrue(hit['assumption'])
                self.assertTrue(hit['consumer'])

    def test_refusals_are_explicit(self):
        for card_id, reason in PARSE_REFUSED:
            with self.subTest(card_id=card_id):
                self.assertIsNone(parse(FACTS.get(card_id)['effect']),
                                  '%s 不该被本层承接：%s' % (card_id, reason))

    def test_unhandled_sentences_are_not_silently_dropped(self):
        hit = parse(FACTS.get('39_panzergrenadier')['effect'])
        self.assertEqual(hit['unhandled_sentences'], ['部署：与 1 个友方单位交换位置'])
        hit = parse(FACTS.get('5th_medical_battalion')['effect'])
        self.assertIn('将其完全修复', ' '.join(hit['unhandled_sentences']))
        hit = parse(FACTS.get('out_of_the_sun')['effect'])
        self.assertIn('若本回合使用过晴天牌', ' '.join(hit['unhandled_sentences']))
        hit = parse(FACTS.get('252nd_rifles_vet')['effect'])
        self.assertIn('受到的对战伤害 -1', ' '.join(hit['unhandled_sentences']))

    def test_recognized_shape_for_card_rule_channels(self):
        hit = recognized(FACTS.get('wolves_of_tuscany')['effect'])
        self.assertEqual(hit['channel'], 'static_batch')
        self.assertEqual(hit['class'], 'frontline_condition')
        self.assertIn('planner', hit)
        self.assertTrue(hit['planner'], 'planner 要写明既有消费者')
        self.assertIn('spec', hit)
        self.assertIsNone(recognized('对 1 个目标造成 3 点伤害。'))


class ApplyObservableTests(unittest.TestCase):
    """每卡真实引擎读数（apply 前 → apply 后）。"""

    def setUp(self):
        self.h = Harness()

    def test_frontline_condition_wolves_of_tuscany(self):
        gs, actions = self.h.setup({'self': {'frontline': ['wolves_of_tuscany'],
                                             'support': ['katalina', '1005th_rifles']},
                                    'opp': {}})
        source = self.h.unit(gs, 'self', 'wolves_of_tuscany')
        air = self.h.unit(gs, 'self', 'katalina')          # bomber ＝空军
        ground = self.h.unit(gs, 'self', '1005th_rifles')
        air_before, ground_before = self.h.attack(gs, air), self.h.attack(gs, ground)
        receipt = apply(actions, 'self', source)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(self.h.attack(gs, air), air_before + 2, '友方空军 +2 攻击力')
        self.assertEqual(self.h.attack(gs, ground), ground_before, '非空军不变（筛选反例）')
        # 反例：本单位不在前线 ⇒ 条件不成立、零改动
        gs, actions = self.h.setup({'self': {'support': ['wolves_of_tuscany', 'katalina']},
                                    'opp': {}})
        source = self.h.unit(gs, 'self', 'wolves_of_tuscany')
        air = self.h.unit(gs, 'self', 'katalina')
        before = self.h.attack(gs, air)
        receipt = apply(actions, 'self', source)
        self.assertFalse(receipt['ok'])
        self.assertIn('condition_not_met', receipt['skipped'])
        self.assertEqual(self.h.attack(gs, air), before)
        self.assertEqual(receipt['applied'], [])

    def test_frontline_condition_m8_greyhound_zone(self):
        gs, actions = self.h.setup({'self': {'frontline': ['m8_greyhound', '1005th_rifles'],
                                             'support': ['102_grenadier']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'm8_greyhound')
        support_unit = self.h.unit(gs, 'self', '102_grenadier')
        frontline_unit = self.h.unit(gs, 'self', '1005th_rifles')
        sup_before, front_before = (self.h.attack(gs, support_unit),
                                    self.h.attack(gs, frontline_unit))
        receipt = apply(actions, 'self', source)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(self.h.attack(gs, support_unit), sup_before + 1,
                         '「友方支援阵线所有单位」+1')
        self.assertIn(support_unit.inst, [row['inst'] for row in receipt['applied']])
        # 前线单位不在「支援阵线」口径内 ⇒ 面板不变；来源自己也在前线 ⇒ 不在候选
        self.assertEqual(self.h.attack(gs, frontline_unit), front_before)
        self.assertNotIn(frontline_unit.inst, [row['inst'] for row in receipt['applied']])

    def test_frontline_condition_self_cards(self):
        for card_id, gain in (('39_panzergrenadier', 2), ('brewster_f2a', 1)):
            with self.subTest(card_id=card_id):
                gs, actions = self.h.setup({'self': {'frontline': [card_id]}, 'opp': {}})
                source = self.h.unit(gs, 'self', card_id)
                before = self.h.attack(gs, source)
                receipt = apply(actions, 'self', source)
                self.assertTrue(receipt['ok'], receipt)
                self.assertEqual(self.h.attack(gs, source), before + gain)
                # 反例：挪到支援阵线 ⇒ 条件不成立
                gs, actions = self.h.setup({'self': {'support': [card_id]}, 'opp': {}})
                source = self.h.unit(gs, 'self', card_id)
                before = self.h.attack(gs, source)
                receipt = apply(actions, 'self', source)
                self.assertFalse(receipt['ok'])
                self.assertEqual(self.h.attack(gs, source), before)

    def test_panel_aura_royal_west_kents_filter(self):
        guard_card = self.h.guard_card()
        gs, actions = self.h.setup({'self': {'support': ['royal_west_kents', guard_card,
                                                         '1005th_rifles']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'royal_west_kents')
        guard_unit = self.h.unit(gs, 'self', guard_card)
        non_guard = self.h.unit(gs, 'self', '1005th_rifles')
        begin = (self.h.attack(gs, guard_unit), self.h.attributes(gs, guard_unit),
                 self.h.attack(gs, source), self.h.attack(gs, non_guard))
        receipt = apply(actions, 'self', source)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(self.h.attack(gs, guard_unit), begin[0] + 2, '守护单位 +2 攻击力')
        self.assertIn('blitz', self.h.attributes(gs, guard_unit), '并获闪击')
        self.assertEqual(self.h.attack(gs, non_guard), begin[3],
                         '非守护单位不变（筛选反例）')
        self.assertEqual(self.h.attack(gs, source), begin[2], '「其他」排除来源自身')
        self.assertNotIn(source.inst, [row['inst'] for row in receipt['applied']])

    def test_panel_aura_5th_medical_battalion(self):
        gs, actions = self.h.setup({'self': {'support': ['5th_medical_battalion',
                                                         '1005th_rifles']}, 'opp': {}})
        source = self.h.unit(gs, 'self', '5th_medical_battalion')
        peer = self.h.unit(gs, 'self', '1005th_rifles')
        peer_before, source_before = self.h.attack(gs, peer), self.h.attack(gs, source)
        receipt = apply(actions, 'self', source)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(self.h.attack(gs, peer), peer_before + 1, '其他友方单位 +1 攻击力')
        self.assertEqual(self.h.attack(gs, source), source_before)
        self.assertEqual(receipt['unhandled_sentences'], ['友方回合结束时', '将其完全修复'],
                         '第二句如实列出（不静默丢）')

    def test_panel_aura_panzer_ivh_vet_attack_threshold(self):
        gs, actions = self.h.setup({'self': {'support': ['panzer_ivh_vet', '14th_guard_rifles',
                                                         '102_grenadier']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'panzer_ivh_vet')
        strong = self.h.unit(gs, 'self', '14th_guard_rifles')    # 攻击力 5
        weak = self.h.unit(gs, 'self', '102_grenadier')          # 攻击力 1
        self.assertGreaterEqual(self.h.attack(gs, strong), 4)
        self.assertLess(self.h.attack(gs, weak), 4)
        receipt = apply(actions, 'self', source)
        self.assertTrue(receipt['ok'], receipt)
        self.assertIn('blitz', self.h.attributes(gs, strong), '攻击力≥4 的友方陆军获闪击')
        self.assertNotIn('blitz', self.h.attributes(gs, weak), '攻击力<4 不变（筛选反例）')

    def test_enemy_attack_down_mechanism_with_real_clause(self):
        """③ 池内无静态真实卡；用 `scatter_tactics` 的真实从句验证机制。"""
        spec = parse(SHAPE3_CLAUSE)
        self.assertIsNotNone(spec, SHAPE3_CLAUSE)
        self.assertEqual(spec['class'], 'enemy_attack_down')
        self.assertEqual(spec['mods']['attack'], -2)
        self.assertTrue(spec['mods']['until_turn_end'])
        gs, actions = self.h.setup({'self': {'support': ['1005th_rifles']},
                                    'opp': {'support': ['1005th_rifles', '102_grenadier']}})
        source = self.h.unit(gs, 'self', '1005th_rifles')
        enemies = [unit for unit in gs.players['opp'].support if unit is not None]
        friendly = source
        before = ([self.h.attack(gs, unit) for unit in enemies], self.h.attack(gs, friendly))
        receipt = apply(actions, 'self', source, spec=spec)
        self.assertTrue(receipt['ok'], receipt)
        after = [self.h.attack(gs, unit) for unit in enemies]
        self.assertEqual(after, [max(0, value - 2) for value in before[0]],
                         '所有敌方单位攻击力 -2（最低 0）')
        self.assertEqual(self.h.attack(gs, friendly), before[1], '友方单位不受影响（反例）')

    def test_restriction_flags_and_text_fallback(self):
        for card_id, flags in (('252nd_rifles_vet', ('无法被压制', '无法被抑制')),
                               ('m4a1', ('无法被敌方指令指向',))):
            with self.subTest(card_id=card_id):
                gs, actions = self.h.setup({'self': {'support': [card_id, '1005th_rifles']},
                                            'opp': {}})
                source = self.h.unit(gs, 'self', card_id)
                peer = self.h.unit(gs, 'self', '1005th_rifles')
                # 牌文回退：消费者本来就按牌文判定 ⇒ apply 前 source 已 True、peer False
                self.assertTrue(all(restrictions.has_restriction(gs, source, flag)
                                    for flag in flags))
                self.assertFalse(any(restrictions.has_restriction(gs, peer, flag)
                                     for flag in flags), '同场景其他单位不受限（反例）')
                receipt = apply(actions, 'self', source)
                self.assertTrue(receipt['ok'], receipt)
                self.assertEqual(sorted(set(flags) - set(source.protect_flags)), [],
                                 'apply 写显式标志')
                self.assertTrue(all(restrictions.has_restriction(gs, source, flag)
                                    for flag in flags))
                self.assertEqual(receipt['applied'][0]['flags'], sorted(flags))

    def test_cost_modifier_for_the_emperor_faction_filter(self):
        gs, actions = self.h.setup({'self': {'support': ['e13a_jake', '1005th_rifles']},
                                    'opp': {}})
        order = self.h.put(gs, 'self', 'for_the_emperor', HAND)
        japanese = self.h.unit(gs, 'self', 'e13a_jake')
        other = self.h.unit(gs, 'self', '1005th_rifles')
        begin = (self.h.attack(gs, japanese), japanese.action_cost_delta,
                 self.h.attack(gs, other), other.action_cost_delta)
        receipt = apply(actions, 'self', order, text=FACTS.get('for_the_emperor')['effect'])
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(self.h.attack(gs, japanese), begin[0] + 1, '友方日本单位 +1 攻击力')
        self.assertEqual(japanese.action_cost_delta, begin[1] - 1, '并 -1 行动花费')
        self.assertEqual((self.h.attack(gs, other), other.action_cost_delta),
                         (begin[2], begin[3]), '非日本单位不变（筛选反例）')

    def test_cost_modifier_campaign_trail_via_actions_act(self):
        unit_card = self.h.unit_with_operation_cost(2)
        gs, actions = self.h.setup({'self': {'cp': 10, 'support': [unit_card]}, 'opp': {}})
        order = self.h.put(gs, 'self', 'campaign_trail', HAND)
        unit = self.h.unit(gs, 'self', unit_card)
        before = actions.act('self', unit)
        self.assertTrue(before['ok'], before)
        receipt = apply(actions, 'self', order)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(unit.action_cost_delta, -2)
        after = actions.act('self', unit)
        self.assertTrue(after['ok'], after)
        self.assertEqual(after['cost'], max(0, before['cost'] - 2),
                         '行动费真实下降（Actions.act 读数 %s→%s）' % (before['cost'],
                                                                    after['cost']))
        self.assertEqual(receipt['unhandled_sentences'], ['回合结束时', '将其完全修复'])

    def test_cost_modifier_out_of_the_sun_type_filter(self):
        gs, actions = self.h.setup({'self': {'support': ['katalina', '1005th_rifles']},
                                    'opp': {}})
        order = self.h.put(gs, 'self', 'out_of_the_sun', HAND)
        air = self.h.unit(gs, 'self', 'katalina')
        ground = self.h.unit(gs, 'self', '1005th_rifles')
        receipt = apply(actions, 'self', order)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(air.action_cost_delta, -1, '友方空军 -1 行动花费')
        self.assertEqual(ground.action_cost_delta, 0, '非空军不变（筛选反例）')


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.h = Harness()

    def test_receipts_go_to_gs_static_batch_applied(self):
        gs, actions = self.h.setup({'self': {'support': ['brewster_f2a']}, 'opp': {}})
        self.assertFalse(hasattr(gs, 'static_batch_applied'))
        receipt = apply(actions, 'self', self.h.unit(gs, 'self', 'brewster_f2a'))
        store = gs.static_batch_applied
        self.assertEqual(len(store), 1)
        self.assertIs(store[0], receipt)
        for key in ('class', 'card_id', 'source', 'owner', 'side', 'applied', 'ok', 'assumption'):
            self.assertIn(key, receipt)
        self.assertEqual(receipt['class'], 'frontline_condition')

    def test_parse_none_applies_nothing(self):
        gs, actions = self.h.setup({'self': {'support': ['1005th_rifles']}, 'opp': {}})
        unit = self.h.unit(gs, 'self', '1005th_rifles')
        before = (self.h.attack(gs, unit), self.h.defense(gs, unit), unit.action_cost_delta,
                  unit.protect_flags)
        receipt = apply(actions, 'self', unit, text='对 1 个目标造成 3 点伤害。')
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['skipped'], 'parse_none')
        self.assertEqual((self.h.attack(gs, unit), self.h.defense(gs, unit),
                          unit.action_cost_delta, unit.protect_flags), before)

    def test_apply_is_a_one_shot_snapshot_and_stacks(self):
        """一次性快照口径：条件在 apply 时刻判定；重复调用会叠加（调用方负责只调一次）。"""
        gs, actions = self.h.setup({'self': {'frontline': ['brewster_f2a']}, 'opp': {}})
        source = self.h.unit(gs, 'self', 'brewster_f2a')
        first = apply(actions, 'self', source)
        second = apply(actions, 'self', source)
        self.assertTrue(first['ok'] and second['ok'])
        self.assertEqual(self.h.attack(gs, source), 1 + 1 + 1, '两次 apply 叠加（已记录口径）')
        self.assertEqual(len(gs.static_batch_applied), 2)

    def test_deterministic_readings(self):
        def once():
            gs, actions = self.h.setup({'self': {'support': ['royal_west_kents',
                                                             self.h.guard_card()]},
                                        'opp': {'support': ['1005th_rifles']}})
            receipt = apply(actions, 'self', self.h.unit(gs, 'self', 'royal_west_kents'))
            guard = self.h.unit(gs, 'self', self.h.guard_card())
            enemy = self.h.unit(gs, 'opp', '1005th_rifles')
            return ([row['inst'] for row in receipt['applied']],
                    self.h.attack(gs, guard), self.h.attack(gs, enemy),
                    self.h.attributes(gs, guard))
        self.assertEqual(once(), once())

    def test_side_flags_in_receipt(self):
        gs, actions = self.h.setup({'self': {'support': ['1005th_rifles']},
                                    'opp': {'support': ['102_grenadier']}})
        source = self.h.unit(gs, 'self', '1005th_rifles')
        receipt = apply(actions, 'self', source, spec=parse(SHAPE3_CLAUSE))
        self.assertEqual(receipt['owner'], 'self')
        self.assertEqual(receipt['side'], 'self')
        self.assertEqual(len(receipt['applied']), 1, '只打敌方单位')


if __name__ == '__main__':
    unittest.main(verbosity=2)
