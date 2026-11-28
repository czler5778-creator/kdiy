# -*- coding: utf-8 -*-
"""`effects_zone_modifier_batch` 的正反用例（ITEM-0091，2026-10-16；族批 sweep-zone-modifier）。

证明：
  ①7 张真实牌接通本层，且**每一张本层模板都是 `compile_effect` 的选中模板**（＝既有两条执行路径
    真的会跑到本层代码），恰好 7 张 `unmatched → complete`；
  ②正例真的改状态：手牌／卡组的**花费与行动花费**写入（非对应卡种不动）、
    卡组单位防御力写入、`Deck.draw` 补齐手牌数（双方／与敌方相同）、
    敌方随机弃牌按花费筛选、双方手牌最高花费单位入各自支援阵线、抵抗加入**敌方**卡组；
  ③同种子可复现（裁定 R2，`Rng`）；
  ④反例：本层**不接**的写法一律不命中（亡计/钳击前缀、句首从句、无阵营词的手牌写法、
    已由既有模板承接的牌、区间说不清…），且拒绝路径**零改动**；
  ⑤本层只做加法：临时摘掉本层模板重算全池，逐卡证明"既有选中模板不变、类别只升不降"。

运行：`python -X utf8 tools/sim/test_sim_zone_modifier_batch.py`（unittest，零 skip）
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

# 先 import effect_lang（它 import 时跑 discover()），再 import 本层：与既有层测试同一顺序
from effect_lang import compile_all, compile_effect, mask_trigger_clauses, semantics_complete  # noqa: E402
from effect_registry import PATTERNS, build, effect_order, state as registry_state  # noqa: E402

import effects_zone_modifier_batch as layer  # noqa: E402,F401  本层模块（注册 5 条模板）

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import DECK, DISCARD, SUPPORT, CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

MINE = layer.PRIORITY
_FACTS = CardFacts()
MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_zone_modifier_batch.py'

# 接通清单：卡号 → 模板名（本层模板**必然**是选中模板：整段文本上没有别的模板命中）
CONNECTED = {
    'standard_ammo': 'zone_modifier_batch',
    'national_service': 'zone_modifier_batch',
    'phoney_war': 'draw_until_hand_size',
    'enigma': 'draw_until_hand_size',
    'u375': 'enemy_hand_discard_by_cost',
    'gambit': 'hand_best_cost_to_support',
    'expeditionary_corps': 'named_into_enemy_deck',
    # goal 第 28 批（Lead 集成）：亡计正文的区位修饰——白名单已加
    # `death_clause.DEATH_TEMPLATE_GUARDS['zone_modifier_batch']`，死亡路径可执行
    '175th_motorized': 'zone_modifier_batch',
}
# 本层**故意不接**的真实牌（理由见模块 docstring；这里逐卡冻结"不许命中"）
REFUSED_CARDS = (
    # 已由既有模板承接 ⇒ 本层抢不到选中位（多条子句只跑一条）
    'special_delivery', 'kettenkrad', '116th_infantry_regiment', 'last_ditch_force',
    '40th_cavalry_regiment',
    # 触发/条件从句型（缺观察者/条件槽消费者）
    'm3_lee', '3rd_kure_snlf', '27_fsiliers', '4th_guards_rifles', '4th_brigade_nz',
    # 常驻/被动但没有读取方（手牌花费光环）
    'pzl_p_11', 'big_red_one',
    # 说不清／别的族
    'finnish_boys', 'colonial_dreams', 'monsoon_rain', 'bletchley_park', 'your_courage',
    'front_and_homeland', 'swift_victory', 'corps_command', 'victory_garden',
    'way_of_subjects', 'ijn_yamato', 'royal_scots', '43_infantry_regiment',
    'liberation', 'vive_la_resistance', 'arming_the_resistance',
)
# 说不清的**写法**（合成夹具）：本层任何模板都不得命中
REFUSED_TEXTS = (
        # 亡计前缀（白名单在共享文件）
    '钳击：使卡组中的所有单位获得 +1 攻击力。',                # 钳击前缀（门控在别处）
    '使手牌中所有法国牌获得 -1 花费。',                       # 纯手牌、无阵营词 ⇒ 与被动光环不可分
    '使卡组中所有海军单位获得 -1 花费。',                     # 海军＝R22 卡名前缀，无字段
    '使敌方卡组中的所有单位获得 +3 攻击力。',                  # 敌方区间不在本层
    '使双方卡组中的单位获得 +3 攻击力。',                     # 双方区间不在本层
    '使卡组中所有单位获得 +1 攻击力。抽 1 张牌。',              # 另有句子 ⇒ 不半编译
    '若手牌数小于 3，抽牌直至手牌数为 3。',                    # 句首条件从句（条件槽未建模）
    '本单位攻击后，使手牌和卡组中的所有友方单位获得 -1 花费。',      # 句首触发从句（缺观察者）
    '将 2 张“抵抗”洗入敌方卡组。',                           # 洗入不是加入
    '弃掉手牌中所有花费不大于 2 的牌，抽 2 张牌。',              # 多子句（本层不半编译）
)

# 夹具（setUpClass 复查卡池字段，字段变了直接失败）
SOVIET_INF = '1005th_rifles'
GERMAN_INF = '102_grenadier'
BRITISH_INF = '10th_para_battalion'
BRITISH_ORDER = 'active_sonar'
BRITISH_COUNTER = 'aerial_reconnaissance'
CHEAP_ORDER = 'a_few_good_men'          # 花费 2
PRICEY_ORDER = 'act_on_the_intel'       # 花费 ≥ 6
RESISTANCE = 'resistance_b'             # 卡名「抵抗」


def _plan(card_id, name):
    entry = _FACTS.get(card_id)
    return build(name, None, None, entry['effect'].strip(), None)


def _plan_text(name, text):
    return build(name, None, None, text, None)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = _FACTS

    def test_connected_cards_compile_and_are_the_chosen_template(self):
        for card_id, template in CONNECTED.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                text = entry['effect'].strip()
                plan = _plan(card_id, template)
                self.assertIsNotNone(plan, text)
                self.assertEqual(plan['name'], template)
                self.assertTrue(plan.get('assumption'), '每条模板都要带未核实口径')
                self.assertEqual([item['name'] for item in compile_all(text)], [template],
                                 '整段文本上只应有本层这一条模板命中：%s' % text)
                compiled = compile_effect(text, entry['type'])
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], template,
                                 '必须是选中模板，否则执行路径不会跑到本层')
                self.assertFalse(compiled.get('partial'), text)

    def test_layer_touches_exactly_the_pinned_cards(self):
        touched = set()
        for card_id, raw in self.facts.catalog.cards.items():
            text = (raw.get('effect') or '').strip()
            if not text:
                continue
            names = {item['name'] for item in compile_all(text)}
            if names & set(MINE):
                touched.add(card_id)
        self.assertEqual(touched, set(CONNECTED),
                         '本层只应命中清单里的 7 张；多一张少一张都要先解释')

    def test_refused_real_cards_do_not_hit(self):
        for card_id in REFUSED_CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                names = {item['name'] for item in compile_all(entry['effect'].strip())}
                self.assertFalse(names & set(MINE),
                                 '%s：%s' % (card_id, entry['effect']))

    def test_refused_wording_does_not_hit(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                for name in MINE:
                    self.assertIsNone(_plan_text(name, text), '%s ← %s' % (name, text))

    def test_masked_form_invariant(self):
        """`_matches` 要求"原文命中 ⇒ 掩码后也命中"；本层 7 张牌都不带句首从句。"""
        for card_id in CONNECTED:
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect'].strip()
                masked = mask_trigger_clauses(text)
                self.assertEqual(masked, text, '夹具前提：这批牌文没有可掩码的句首从句')
                self.assertIn(CONNECTED[card_id],
                              [item['name'] for item in compile_all(masked)])

    def test_templates_rank_after_every_historical_template(self):
        order = list(effect_order())
        head = registry_state()['priority_head']
        last_head = max(order.index(name) for name in head)
        for name in MINE:
            with self.subTest(template=name):
                self.assertGreater(order.index(name), last_head)

    def test_no_global_random_in_source(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*import random\s*$', source, re.M))
        self.assertNotIn('random.random', source)
        self.assertIn('effect_rng', source, '随机必须走引擎 RNG（裁定 R2）')

    def test_every_template_declares_no_target(self):
        for card_id, template in CONNECTED.items():
            with self.subTest(card_id=card_id):
                self.assertFalse(_plan(card_id, template).get('requires_target'))


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = _FACTS
        assert cls.facts.get(SOVIET_INF)['faction'] == 'Soviet'
        assert cls.facts.is_unit(SOVIET_INF)
        assert cls.facts.get(BRITISH_INF)['faction'] == 'Britain'
        assert cls.facts.get(BRITISH_ORDER)['type'] == 'order'
        assert cls.facts.get(BRITISH_COUNTER)['type'] == 'countermeasure'
        assert cls.facts.get(CHEAP_ORDER)['cost'] == 2
        assert (cls.facts.get(PRICEY_ORDER)['cost'] or 0) >= 6
        assert cls.facts.get(RESISTANCE)['name'] == '抵抗'

    def _setup(self, spec, seed=7):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(seed)
        actions.deck = Deck(gs, None, seed=seed)
        return gs, actions

    def _run(self, card_id, template, spec, seed=7):
        gs, actions = self._setup(spec, seed)
        result = _plan(card_id, template)['run'](actions, 'self')
        return gs, actions, result

    def _snapshot(self, gs):
        out = {}
        for side in ('self', 'opp'):
            player = gs.players[side]
            out[side] = {'hand': [i.card_id for i in player.hand],
                         'deck': [i.card_id for i in player.deck],
                         'discard': [i.card_id for i in player.discard],
                         'support': [None if u is None else u.card_id for u in player.support]}
        return out

    # ── zone_modifier_batch ───────────────────────────────────────────
    def test_zone_modifier_writes_cost_and_action_cost_to_hand_and_deck(self):
        gs, actions, result = self._run(
            'standard_ammo', 'zone_modifier_batch',
            {'self': {'hand': [SOVIET_INF, GERMAN_INF, BRITISH_ORDER],
                      'deck': [SOVIET_INF, BRITISH_ORDER]},
             'opp': {'hand': [SOVIET_INF], 'deck': [SOVIET_INF]}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 3, '手牌 2 个单位 ＋ 卡组 1 个单位')
        for inst in list(gs.players['self'].hand) + list(gs.players['self'].deck):
            with self.subTest(card_id=inst.card_id):
                unit = self.facts.is_unit(inst.card_id)
                self.assertEqual(inst.cost_delta, -1 if unit else 0,
                                 '只有"友方单位"（＝自己手牌/卡组里的单位卡）降费')
                self.assertEqual(inst.action_cost_delta, -1 if unit else 0)
        self.assertEqual(gs.players['opp'].hand[0].cost_delta, 0, '敌方区间不参与')
        self.assertEqual(gs.players['opp'].deck[0].cost_delta, 0)
        self.assertEqual(len(actions.mutations), 3)

    def test_zone_modifier_applies_both_clauses_of_national_service(self):
        gs, actions, result = self._run(
            'national_service', 'zone_modifier_batch',
            {'self': {'deck': [BRITISH_INF, BRITISH_ORDER, BRITISH_COUNTER, GERMAN_INF]},
             'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['clauses_applied'], 2, '两句都要落地')
        by_id = {inst.card_id: inst for inst in gs.players['self'].deck}
        self.assertEqual(by_id[BRITISH_INF].defense_delta, 2, '英国单位 +2 防御力')
        self.assertEqual(by_id[BRITISH_INF].cost_delta, 0)
        self.assertEqual(by_id[BRITISH_ORDER].cost_delta, -1, '英国指令 -1 花费')
        self.assertEqual(by_id[BRITISH_COUNTER].cost_delta, -1, '英国反制 -1 花费')
        self.assertEqual(by_id[GERMAN_INF].defense_delta + by_id[GERMAN_INF].cost_delta, 0,
                         '非英国牌不动')

    def test_zone_modifier_accumulates_per_call(self):
        gs, actions = self._setup({'self': {'hand': [SOVIET_INF]}, 'opp': {}})
        plan = _plan('standard_ammo', 'zone_modifier_batch')
        plan['run'](actions, 'self')
        plan['run'](actions, 'self')
        self.assertEqual(gs.players['self'].hand[0].cost_delta, -2)
        self.assertEqual(gs.players['self'].hand[0].action_cost_delta, -2)

    # ── draw_until_hand_size ──────────────────────────────────────────
    def test_draw_until_fills_both_hands_to_the_target(self):
        deck = [SOVIET_INF, GERMAN_INF, BRITISH_INF, BRITISH_ORDER, BRITISH_COUNTER,
                SOVIET_INF, GERMAN_INF]
        gs, actions, result = self._run(
            'phoney_war', 'draw_until_hand_size',
            {'self': {'hand': [SOVIET_INF, GERMAN_INF], 'deck': deck},
             'opp': {'hand': [BRITISH_INF], 'deck': [SOVIET_INF] * 8}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(gs.players['self'].hand), 8)
        self.assertEqual(len(gs.players['opp'].hand), 8)
        self.assertEqual(result['sides']['self']['count'], 6)
        self.assertEqual(result['sides']['opp']['count'], 7)
        self.assertEqual(len(gs.players['self'].deck), len(deck) - 6)
        self.assertEqual([i.card_id for i in gs.players['self'].hand][:2],
                         [SOVIET_INF, GERMAN_INF],
                         '原有手牌不动，抽到的接在后面')

    def test_draw_until_equal_to_enemy_hand_size(self):
        gs, actions, result = self._run(
            'enigma', 'draw_until_hand_size',
            {'self': {'hand': [SOVIET_INF], 'deck': [GERMAN_INF] * 6},
             'opp': {'hand': [BRITISH_INF] * 4}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['sides']['self']['target'], 4)
        self.assertEqual(len(gs.players['self'].hand), 4)
        # 己方手牌已经不少于敌方 ⇒ 零改动
        gs2, actions2, result2 = self._run(
            'enigma', 'draw_until_hand_size',
            {'self': {'hand': [SOVIET_INF] * 5, 'deck': [GERMAN_INF] * 3},
             'opp': {'hand': [BRITISH_INF] * 2}})
        self.assertTrue(result2['ok'])
        self.assertEqual(result2['sides']['self']['count'], 0)
        self.assertEqual(result2['drawn'], [])
        self.assertEqual(len(gs2.players['self'].hand), 5)

    def test_draw_until_reuses_deck_draw_fatigue(self):
        """牌库空时按官方疲劳口径（复用 `Deck.draw`），不静默停止。"""
        gs, actions, result = self._run(
            'enigma', 'draw_until_hand_size',
            {'self': {'hand': [], 'deck': []}, 'opp': {'hand': [BRITISH_INF] * 2}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['sides']['self']['count'], 0)
        self.assertEqual(result['sides']['self']['fatigue_damage'], 1 + 2)
        self.assertEqual(gs.players['self'].hq, 20 - 3)

    def test_draw_until_is_reproducible_and_requires_the_deck_context(self):
        spec = {'self': {'hand': [SOVIET_INF], 'deck': [GERMAN_INF] * 6},
                'opp': {'hand': [BRITISH_INF] * 4}}
        seen = []
        for _ in range(2):
            gs, actions, result = self._run('enigma', 'draw_until_hand_size', spec, seed=3)
            seen.append([i.card_id for i in gs.players['self'].hand])
        self.assertEqual(seen[0], seen[1])
        gs, actions = self._setup(spec)
        bare = _BareActions(gs)
        result = _plan('enigma', 'draw_until_hand_size')['run'](bare, 'self')
        self.assertFalse(result['ok'])
        self.assertIn('牌库上下文', result['reason'])
        self.assertEqual(len(gs.players['self'].hand), 1)

    # ── enemy_hand_discard_by_cost ────────────────────────────────────
    def test_enemy_random_discard_respects_the_cost_filter(self):
        gs, actions, result = self._run(
            'u375', 'enemy_hand_discard_by_cost',
            {'self': {}, 'opp': {'hand': [CHEAP_ORDER, PRICEY_ORDER, CHEAP_ORDER]}},
            seed=5)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['pool_size'], 2, '只有花费不大于 5 的牌进候选')
        self.assertEqual(result['discarded'], [result['discarded'][0]])
        self.assertEqual(result['card_ids'], [CHEAP_ORDER])
        self.assertEqual([i.card_id for i in gs.players['opp'].discard], [CHEAP_ORDER])
        self.assertEqual(len(gs.players['opp'].hand), 2)
        self.assertEqual(gs.players['opp'].hand[0].zone, 'hand')
        self.assertEqual([m.kind for m in actions.mutations], ['enemy_hand_discard_by_cost'])

    def test_enemy_random_discard_is_reproducible_with_the_same_seed(self):
        spec = {'self': {}, 'opp': {'hand': [CHEAP_ORDER, PRICEY_ORDER, CHEAP_ORDER]}}
        picked = []
        for _ in range(2):
            gs, actions, result = self._run('u375', 'enemy_hand_discard_by_cost', spec, seed=9)
            picked.append(result['card_ids'])
        self.assertEqual(picked[0], picked[1], '同种子必须弃同一张（裁定 R2）')

    def test_enemy_random_discard_without_candidates_is_zero_change(self):
        gs, actions, result = self._run(
            'u375', 'enemy_hand_discard_by_cost',
            {'self': {}, 'opp': {'hand': [PRICEY_ORDER]}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['discarded'], [])
        self.assertEqual([i.card_id for i in gs.players['opp'].hand], [PRICEY_ORDER])
        self.assertEqual(actions.mutations, [])

    # ── hand_best_cost_to_support ────────────────────────────────────
    def test_gambit_places_each_sides_best_unit_in_its_own_support(self):
        gs, actions, result = self._run(
            'gambit', 'hand_best_cost_to_support',
            {'self': {'hand': [SOVIET_INF, PRICEY_ORDER, BRITISH_INF]},
             'opp': {'hand': [GERMAN_INF, CHEAP_ORDER]}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].support[0].card_id, SOVIET_INF,
                         '花费最高的**单位**（指令不算）')
        self.assertEqual(gs.players['opp'].support[0].card_id, GERMAN_INF)
        self.assertEqual([i.card_id for i in gs.players['self'].hand],
                         [PRICEY_ORDER, BRITISH_INF], '只把手牌里的单位搬走')
        self.assertEqual(gs.players['self'].support[0].deployed_turn, gs.turn)

    def test_gambit_skips_a_full_support_line_without_touching_it(self):
        gs, actions, result = self._run(
            'gambit', 'hand_best_cost_to_support',
            {'self': {'hand': [SOVIET_INF],
                      'support': [GERMAN_INF, GERMAN_INF, GERMAN_INF, GERMAN_INF]},
             'opp': {'hand': []}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['sides']['self']['placed'], [])
        self.assertIn('已满', result['sides']['self']['reason'])
        self.assertEqual([i.card_id for i in gs.players['self'].hand], [SOVIET_INF],
                         '支援阵线满 ⇒ 该方零改动')
        self.assertEqual(actions.mutations, [])

    # ── named_into_enemy_deck ────────────────────────────────────────
    def test_named_cards_go_into_the_enemy_deck_only(self):
        gs, actions, result = self._run(
            'expeditionary_corps', 'named_into_enemy_deck',
            {'self': {'deck': [SOVIET_INF]}, 'opp': {'deck': [GERMAN_INF]}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], RESISTANCE)
        self.assertEqual([i.card_id for i in gs.players['opp'].deck],
                         [GERMAN_INF, RESISTANCE], '加入敌方卡组（牌库底、不洗切）')
        self.assertEqual([i.card_id for i in gs.players['self'].deck], [SOVIET_INF])
        self.assertEqual(gs.players['opp'].deck[-1].zone, DECK)
        self.assertEqual([m.kind for m in actions.mutations], ['named_into_enemy_deck'])

    def test_named_into_enemy_deck_unknown_name_is_zero_change(self):
        text = '将 2 张“不存在这张牌”加入敌方卡组。'
        plan = _plan_text('named_into_enemy_deck', text)
        self.assertIsNotNone(plan)
        gs, actions = self._setup({'self': {'deck': [SOVIET_INF]},
                                   'opp': {'deck': [GERMAN_INF]}})
        before = self._snapshot(gs)
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertEqual(self._snapshot(gs), before)
        self.assertEqual(actions.mutations, [])

    def test_run_signature_is_positional_side_plus_ignored_extras(self):
        gs, actions = self._setup({'self': {'hand': [SOVIET_INF]}, 'opp': {}})
        result = _plan('standard_ammo', 'zone_modifier_batch')['run'](
            actions, 'self', None, source='x', choice=0)
        self.assertTrue(result['ok'], result)


class _BareActions:
    """只有 `gs`／`mutations`、**没有** `deck` 的最小调用方。"""

    def __init__(self, gs):
        self.gs = gs
        self.mutations = []


class DriftTests(unittest.TestCase):
    """本层只做加法：临时摘掉本层模板重算全池，逐卡对比。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = _FACTS

    def _classes(self):
        out = {}
        for card_id, raw in self.facts.catalog.cards.items():
            text = (raw.get('effect') or '').strip()
            if not text:
                continue
            card_type = self.facts.get(card_id).get('type')
            found = compile_all(text)
            if not found or all(item['name'] == 'choice' and not item['branches']
                                for item in found):
                klass = 'unmatched'
            elif semantics_complete(text, card_type):
                klass = 'complete'
            else:
                klass = 'partial'
            compiled = compile_effect(text, card_type)
            out[card_id] = (klass, compiled['name'] if compiled else None,
                            tuple(item['name'] for item in found))
        return out

    def test_layer_is_additive_only(self):
        kept = [item for item in PATTERNS if item[0] not in MINE]
        mine = [item for item in PATTERNS if item[0] in MINE]
        self.assertEqual(len(mine), len(MINE), '本层 5 条模板都要注册上')
        PATTERNS[:] = kept
        try:
            before = self._classes()
        finally:
            PATTERNS[:] = kept + mine
        after = self._classes()
        self.assertEqual(set(before), set(after))
        rank = {'unmatched': 0, 'partial': 1, 'complete': 2}
        flips = set()
        for card_id, (klass0, chosen0, all0) in before.items():
            klass1, chosen1, all1 = after[card_id]
            with self.subTest(card_id=card_id):
                if chosen0 is None:
                    self.assertTrue(chosen1 is None or chosen1 in MINE,
                                    '新选中必须来自本层：%r' % (chosen1,))
                else:
                    self.assertEqual(chosen1, chosen0, '本层不得改变既有选中模板')
                self.assertEqual(tuple(n for n in all1 if n not in MINE), all0,
                                 '本层不得增删其它模板的命中')
                self.assertGreaterEqual(rank[klass1], rank[klass0], '类别不得变坏')
            if klass0 != klass1:
                flips.add(card_id)
        self.assertEqual(flips, set(CONNECTED), '本轮只应让这 7 张 unmatched → complete')


if __name__ == '__main__':
    unittest.main(verbosity=2)
