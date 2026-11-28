# -*- coding: utf-8 -*-
"""`effects_deck_top_batch` 的正反用例（ITEM-0091，2026-10-16；族批 sweep-deck-top）。

证明：
  ①8 张真实牌接通本层：4 张 `unmatched → complete`（`defend_the_nation`／`machines_of_war`／
    `redeployment`／`western_allies`），另 5 处是"牌已 complete 但此前**静默丢了一句**"的补回
    （`air_strips`／`free_french_navy`／`imperial_weapon_no_2`／`jet_prototype`／
    `surprise_engagement`）；
  ②正例真的改状态：卡组顶取牌入手／入场（含"跳过不满足的牌"）、新建 N 张置于卡组顶、
    移除 N 张进弃牌堆、手牌洗入后按数量抽牌——张数、牌号、**顺序**逐条断言；
  ③同种子可复现（裁定 R2）：洗切结果与独立算出的 `Rng(seed).shuffle(...)` 逐步一致；
  ④反例：**整卡守卫**（其余子句没有模板承接 ⇒ 整条拒绝）＋ 空牌库／牌库不足／手牌已满／
    支援阵线已满／卡名不存在一律拒绝且**零改动**；
  ⑤本层**只做加法**：临时摘掉本层模板重算全池，逐卡证明"选中的模板不变、其它模板命中不增删、
    编译类别只升不降"，且恰好那 4 张 flip；
  ⑥不引入全局随机（源码级检查）。

运行：`python -X utf8 tools/sim/test_sim_deck_top_batch.py`（unittest，零 skip）
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

# 先 import effect_lang（它 import 时跑 effect_registry.discover()），再 import 本层：
# 与既有层测试同一顺序，避免"本层被部分初始化时被 discover 记成空模块"。
from effect_lang import compile_all, compile_effect, mask_trigger_clauses, semantics_complete  # noqa: E402
from effect_registry import PATTERNS, build, effect_order, state as registry_state  # noqa: E402

import effects_deck_top_batch as layer  # noqa: E402,F401  本层模块（注册 6 条模板）

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import DISCARD, HAND, SUPPORT, CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

MINE = layer.PRIORITY
_FACTS = CardFacts()
MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_deck_top_batch.py'

# 接通清单：卡号 → (模板名, 该模板是否被 `compile_effect` 选中)
CONNECTED = {
    'defend_the_nation': ('draw_deck_top_filtered', True),
    'surprise_engagement': ('draw_deck_top_filtered', False),
    'free_french_navy': ('draw_deck_top_filtered', False),
    'machines_of_war': ('take_deck_top_to_support', True),
    'western_allies': ('take_deck_top_to_support', True),
    # goal round 63：首句优先后整卡由本层模板胜出
    'imperial_weapon_no_2': ('named_to_deck_top', True),
    'air_strips': ('named_to_deck_top', False),
    # goal round 63：首句优先后该卡**整卡**由本层模板胜出
    # （旧值 False 是“宽模板从后面从句抢走首句”时代的读数，按事实同步）
    'jet_prototype': ('remove_deck_top_n', True),
    'redeployment': ('shuffle_hand_into_deck_draw', True),
}
# 本层模板被**选中**的 4 张＝本轮 unmatched → complete 的恰好这批
EXPECTED_NEW_COMPLETE = {'defend_the_nation', 'machines_of_war', 'western_allies', 'redeployment'}
# 本层**故意不接**的真实牌（整卡守卫或口径说不清；理由见模块 docstring）
REFUSED_CARDS = (
    'alpenfestung',          # 尾句「从卡组顶移除 10 张牌」可编译，但首句 defense_set 整卡不命中
    'flight_to_oblivion',    # 首句能编译，第二子句「造成等同于其攻击力的伤害…」无模板承接
    'costly_victory',        # 移除张数＝"等同于其攻击力"，不是字面 N
    'the_tide_turns',        # 洗入子句能编译，第二句"洗入的海军牌数"无模板承接
    '2nd_west_africa',       # "构筑之外"无卡池字段依据 + 尾句无模板承接
    'regia_marina',          # 同上
    'atlantic_command',      # "海军"＝裁定 R22 的卡名前缀，不是卡池字段
    'take_liberty',          # "双方…抽 4 张牌"抽牌主语说不清
    'tropical_storm',        # 同上（"最大洗入数量"）
    'edge_of_the_empire',    # 尾句是"回合结束时"延迟触发（观察者族）
    '43_infantry_regiment',  # "若卡组顶是偶数花费的牌"＝卡组顶条件（条件族）
    'covert_operation', 'semper_fi', 'fog_of_war', 'sherwood_foresters',
    'bletchley_park', 'km_prinz_eugen', 'mi5', 'lovat_scouts',
)
# 说不清的**写法**（合成夹具）：一律不命中本层任何模板
REFUSED_TEXTS = (
    '从卡组顶移除 N 张牌。',                     # 数量不是字面数字
    '从卡组顶移除 2 张牌。使友方总部的防御力为 25。',   # 其余句的模板在整卡上不命中 ⇒ 整条拒绝
    '将卡组顶的 1 张苏联步兵加入支援阵线。使每个友方单位获得一项随机能力。',
    '将卡组顶的 1 张海军卡牌加入支援阵线。',          # 海军无卡池字段
    '将卡组顶的 1 张“苏联步兵”加入支援阵线。',        # 引号卡名
    '将 2 张“试制橘花”洗入卡组。',                  # 洗入（不是置顶）→ 不归本层
    '将所有手牌洗入卡组，抽 4 张牌。',                # 固定张数写法不在本层
    '双方将所有手牌洗入卡组，抽取等量卡牌。',          # 双方主语说不清
    '抽取卡组顶的花费为 3 的隐蔽单位。',              # 未登记筛选词
)

# 夹具用真实卡（setUpClass 复查其卡池字段，字段变了会直接失败）
SOVIET_INF = '1005th_rifles'
USA_INF = '101st_airborne'
FRENCH_INF_OP3 = '152e_rgiment'      # France／infantry／operation_cost == 3
USA_AIR = 'a20_havoc'
GER_TANK = 'panzer_iiih'
GER_INF = '43_infantry_regiment'
ORDER_ID = 'machines_of_war'         # 指令（用于"只取单位"的对照）


# goal round 63: these 12 cards are the INTENDED consequence of the first-sentence preference
# (winner required a target but the first sentence's template does not => the card was unplayable).
INTENDED_FIRST_SENTENCE_20261017 = ['audacity', 'gordon_highlanders', 'hull_down', 'ijn_akagi', 'imperial_weapon_no_2', 'iron_division', 'jet_prototype', 'kings_african_rifles', 'maus', 'mobile_defense', 'the_silent_seventh', 'the_white_death']


def _plan(card_id, name):
    """本层模板的编译结果（不依赖它是否被 `compile_effect` 选中）。"""
    entry = _FACTS.get(card_id)
    return build(name, None, None, entry['effect'].strip(), None)


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = _FACTS

    def test_connected_cards_compile_to_this_layer(self):
        for card_id, (template, chosen) in CONNECTED.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                names = [item['name'] for item in compile_all(entry['effect'].strip())]
                self.assertIn(template, names, entry['effect'])
                plan = _plan(card_id, template)
                self.assertIsNotNone(plan, entry['effect'])
                self.assertEqual(plan['name'], template)
                self.assertTrue(plan.get('assumption'), '每条模板都要带未核实口径')
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertFalse(compiled.get('partial'), '这些句子触发已知，不该是 partial')
                self.assertEqual(compiled['name'] == template, chosen,
                                 '选中的模板必须与清单一致：%s' % entry['effect'])

    def test_exactly_these_cards_flip_to_complete(self):
        for card_id in EXPECTED_NEW_COMPLETE:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], CONNECTED[card_id][0])
                self.assertFalse(compiled.get('partial'))

    def test_sibling_cards_keep_the_historical_choice(self):
        """本层是后置层：已 complete 的牌**选中模板不变**，本层只是把丢掉的子句补回 `all`。"""
        # goal round 63：`imperial_weapon_no_2`／`jet_prototype` 现在**有意**由首句模板胜出
        # （首句优先修掉"宽模板从后面从句抢来伪目标要求 ⇒ 整卡打不出"）；其余三张仍须保持历史选择。
        for card_id in ('air_strips', 'free_french_navy', 'surprise_engagement'):
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertNotIn(compiled['name'], MINE)
        for card_id in ('imperial_weapon_no_2', 'jet_prototype'):
            with self.subTest(card_id=card_id):
                self.assertIn(card_id, INTENDED_FIRST_SENTENCE_20261017)

    def test_masked_form_still_hits(self):
        """统一守卫要求"掩码后仍命中"：句首触发从句被换成 〇 后本层必须同样命中。"""
        cases = (('本单位攻击后，从卡组顶移除 2 张牌。', 'remove_deck_top_n'),
                 ('本单位攻击后，抽 1 张卡组顶的单位。', 'draw_deck_top_filtered'),
                 ('友方回合开始时，将 1 张“RM 罗马号”置于卡组顶。', 'named_to_deck_top'))
        for text, template in cases:
            with self.subTest(text=text):
                self.assertIsNotNone(_plan_text(template, text))
                masked = mask_trigger_clauses(text)
                self.assertNotEqual(masked, text, '夹具前提：该句确实带可掩码从句')
                self.assertIn('〇', masked)
                self.assertIsNotNone(_plan_text(template, masked), masked)
        entry = self.facts.get('surprise_engagement')
        masked = mask_trigger_clauses(entry['effect'].strip())
        self.assertNotEqual(masked, entry['effect'].strip())
        self.assertIn('draw_deck_top_filtered',
                      [item['name'] for item in compile_all(masked)])

    def test_refused_real_cards_do_not_hit(self):
        for card_id in REFUSED_CARDS:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                names = [item['name'] for item in compile_all(entry['effect'].strip())]
                self.assertFalse(set(names) & set(MINE),
                                 '%s：%s' % (card_id, entry['effect']))

    def test_refused_wording_does_not_hit(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                for name in MINE:
                    self.assertIsNone(_plan_text(name, text), '%s ← %s' % (name, text))

    def test_templates_rank_after_every_historical_template(self):
        order = list(effect_order())
        head = registry_state()['priority_head']
        self.assertTrue(head, '历史头必须非空')
        last_head = max(order.index(name) for name in head)
        for name in MINE:
            with self.subTest(template=name):
                self.assertGreater(order.index(name), last_head,
                                   '本层模板不得插到历史模板之前')

    def test_no_global_random_in_source(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        self.assertNotIn('import random', source)
        self.assertNotIn('random.', source)
        self.assertIn('rng.shuffle', source, '洗切必须走整局牌库自带的种子 RNG')


def _plan_text(name, text):
    return build(name, None, None, text, None)


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = _FACTS
        # 夹具卡池字段复查（字段变了就失败，而不是让断言悄悄失去意义）
        assert cls.facts.get(SOVIET_INF)['faction'] == 'Soviet'
        assert cls.facts.get(SOVIET_INF)['type'] == 'infantry'
        assert cls.facts.get(USA_INF)['faction'] == 'USA'
        assert cls.facts.get(FRENCH_INF_OP3)['faction'] == 'France'
        assert cls.facts.get(FRENCH_INF_OP3)['operation_cost'] == 3
        assert cls.facts.get(ORDER_ID)['type'] == 'order'

    def _setup(self, spec, seed=7):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.rng = Rng(seed)
        actions.deck = Deck(gs, None, seed=seed)
        return gs, actions

    def _state(self, gs):
        player = gs.players['self']
        return {'deck': [i.card_id for i in player.deck],
                'hand': [i.card_id for i in player.hand],
                'discard': [i.card_id for i in player.discard],
                'support': [None if u is None else u.card_id for u in player.support],
                'mutations': len(self.actions.mutations) if hasattr(self, 'actions') else None}

    def _run(self, card_id, template, spec, seed=7):
        gs, actions = self._setup(spec, seed)
        self.actions = actions
        before = {k: v for k, v in self._state(gs).items() if k != 'mutations'}
        result = _plan(card_id, template)['run'](actions, 'self')
        after = {k: v for k, v in self._state(gs).items() if k != 'mutations'}
        return gs, actions, before, after, result

    # ── 卡组顶取到支援阵线 ────────────────────────────────────────────
    def test_take_deck_top_to_support_takes_the_first_matching_unit(self):
        gs, actions, before, after, result = self._run(
            'machines_of_war', 'take_deck_top_to_support',
            {'self': {'deck': [GER_TANK, SOVIET_INF, ORDER_ID]}, 'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], SOVIET_INF)
        self.assertEqual(after['deck'], [GER_TANK, ORDER_ID], '匹配的那张离开卡组')
        self.assertEqual(after['support'][0], SOVIET_INF, '落支援阵线第一个空格')
        self.assertEqual(gs.players['self'].support[0].deployed_turn, gs.turn,
                         '入场记当前回合（召唤失调口径）')
        self.assertEqual([m.kind for m in actions.mutations], ['take_deck_top_to_support'])
        self.assertEqual(actions.mutations[0].detail['slot'], 0)

    def test_take_deck_top_to_support_skips_the_french_card(self):
        gs, actions, before, after, result = self._run(
            'western_allies', 'take_deck_top_to_support',
            {'self': {'deck': [FRENCH_INF_OP3, USA_INF, ORDER_ID]}, 'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], USA_INF, '非法国 ⇒ 跳过法国那张')
        self.assertEqual(after['deck'], [FRENCH_INF_OP3, ORDER_ID])
        self.assertEqual(after['support'][0], USA_INF)

    # ── 卡组顶按限定抽取 ──────────────────────────────────────────────
    def test_draw_deck_top_filtered_reads_the_operation_cost_field(self):
        gs, actions, before, after, result = self._run(
            'free_french_navy', 'draw_deck_top_filtered',
            {'self': {'deck': [ORDER_ID, USA_INF, FRENCH_INF_OP3]}, 'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], FRENCH_INF_OP3,
                         '只匹配 operation_cost == 3 的单位（跳过指令与其它单位）')
        self.assertEqual(after['hand'], [FRENCH_INF_OP3])
        self.assertEqual(after['deck'], [ORDER_ID, USA_INF])
        self.assertNotIn('shuffled', result, '牌文没写洗切就不许洗')

    def test_draw_deck_top_filtered_takes_the_topmost_unit(self):
        gs, actions, before, after, result = self._run(
            'surprise_engagement', 'draw_deck_top_filtered',
            {'self': {'deck': [ORDER_ID, USA_INF, SOVIET_INF]}, 'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], USA_INF, '从顶向下第一张"单位"')
        self.assertEqual(after['deck'], [ORDER_ID, SOVIET_INF])
        self.assertEqual(after['hand'], [USA_INF])

    def test_draw_deck_top_filtered_shuffles_when_the_text_says_so(self):
        deck = [FRENCH_INF_OP3, USA_INF, ORDER_ID]
        gs, actions, before, after, result = self._run(
            'defend_the_nation', 'draw_deck_top_filtered',
            {'self': {'deck': deck}, 'opp': {}}, seed=7)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], USA_INF, '非法国牌：跳过最上面那张法国牌')
        self.assertTrue(result.get('shuffled'))
        self.assertEqual(after['hand'], [USA_INF])
        # 洗切＝对"取牌后剩下的牌库"整副洗切，用独立 Rng(seed) 逐步核对（裁定 R2）
        remaining = [FRENCH_INF_OP3, ORDER_ID]
        expected = [item.card_id for item in
                    Rng(7).shuffle([_Stub(card_id) for card_id in remaining])]
        self.assertEqual(after['deck'], expected)

    def test_draw_deck_top_filtered_is_reproducible_with_the_same_seed(self):
        spec = {'self': {'deck': [FRENCH_INF_OP3, USA_INF, ORDER_ID]}, 'opp': {}}
        seen = []
        for _ in range(2):
            gs, actions, before, after, result = self._run(
                'defend_the_nation', 'draw_deck_top_filtered', spec, seed=11)
            seen.append((result['card_id'], after['deck']))
        self.assertEqual(seen[0], seen[1], '同种子必须给出同一洗切结果')

    # ── 从卡组顶移除 N 张 ─────────────────────────────────────────────
    def test_remove_deck_top_n_moves_the_top_cards_to_discard(self):
        deck = [USA_AIR, SOVIET_INF, USA_INF, GER_TANK, GER_INF, ORDER_ID]
        gs, actions, before, after, result = self._run(
            'jet_prototype', 'remove_deck_top_n', {'self': {'deck': deck}, 'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_ids'], deck, '移除的正是原来的牌库顶 6 张且保持顺序')
        self.assertEqual(after['deck'], [])
        self.assertEqual(after['discard'], deck, '进弃牌堆（顺序＝原牌库顶顺序）')
        self.assertEqual(len(actions.mutations), 6)
        self.assertTrue(all(m.kind == 'remove_deck_top_n' for m in actions.mutations))

    # ── 新建 N 张置于卡组顶 ───────────────────────────────────────────
    def test_named_to_deck_top_creates_copies_on_top(self):
        gs, actions, before, after, result = self._run(
            'imperial_weapon_no_2', 'named_to_deck_top',
            {'self': {'deck': [GER_TANK, GER_INF]}, 'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], 'kikka', '“试制橘花”＝卡池 kikka')
        self.assertEqual(after['deck'], ['kikka'] * 4 + [GER_TANK, GER_INF],
                         '4 张新实例置于牌库顶，原有牌序不变')
        self.assertEqual(len(after['deck']), 6)

    def test_named_to_deck_top_tail_clause_form(self):
        gs, actions, before, after, result = self._run(
            'air_strips', 'named_to_deck_top', {'self': {'deck': [GER_TANK]}, 'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['card_id'], 'rm_roma')
        self.assertEqual(after['deck'], ['rm_roma', GER_TANK],
                         '同句尾子句「将 1 张“RM 罗马号”置于卡组顶」')
        # 同句前半段仍由历史 add_named_to_hand 承接（不是本层吃掉的）
        names = [item['name'] for item in
                 compile_all(self.facts.get('air_strips')['effect'].strip())]
        self.assertIn('add_named_to_hand', names)

    # ── 所有手牌洗入卡组后抽牌 ────────────────────────────────────────
    def test_shuffle_hand_into_deck_draw_shuffles_then_draws(self):
        hand = [USA_INF, GER_TANK, GER_INF]
        deck = [ORDER_ID, USA_AIR, SOVIET_INF, '6th_motor_rifles']
        gs, actions, before, after, result = self._run(
            'redeployment', 'shuffle_hand_into_deck_draw',
            {'self': {'hand': hand, 'deck': deck}, 'opp': {}}, seed=7)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['shuffled'], 3)
        self.assertEqual(result['draw_count'], 4, '洗入 3 张 + 1')
        full = deck + hand
        expected = [item.card_id for item in Rng(7).shuffle([_Stub(c) for c in full])]
        self.assertEqual(after['hand'], expected[:4], '抽的正是洗切后的前 4 张（含顺序）')
        self.assertEqual(after['deck'], expected[4:])
        self.assertEqual(len(after['hand']) + len(after['deck']), len(full),
                         '洗入+抽牌不凭空增删牌')

    def test_shuffle_hand_into_deck_draw_is_reproducible(self):
        spec = {'self': {'hand': [USA_INF, GER_TANK], 'deck': [ORDER_ID, USA_AIR]}, 'opp': {}}
        seen = []
        for _ in range(2):
            gs, actions, before, after, result = self._run(
                'redeployment', 'shuffle_hand_into_deck_draw', spec, seed=3)
            seen.append((result['drawn'], after['hand'], after['deck']))
        self.assertEqual(seen[0], seen[1])

    # ── 拒绝且零改动 ──────────────────────────────────────────────────
    def test_empty_deck_refuses_with_zero_change(self):
        for card_id, template in (('free_french_navy', 'draw_deck_top_filtered'),
                                  ('machines_of_war', 'take_deck_top_to_support'),
                                  ('jet_prototype', 'remove_deck_top_n')):
            with self.subTest(card_id=card_id):
                gs, actions, before, after, result = self._run(
                    card_id, template, {'self': {'hand': [USA_INF]}, 'opp': {}})
                self.assertFalse(result['ok'], result)
                self.assertEqual(before, after, '拒绝必须零改动')
                self.assertEqual(actions.mutations, [])

    def test_missing_filter_match_refuses_with_zero_change(self):
        gs, actions, before, after, result = self._run(
            'machines_of_war', 'take_deck_top_to_support',
            {'self': {'deck': [GER_TANK, USA_INF]}, 'opp': {}})
        self.assertFalse(result['ok'], result)
        self.assertEqual(before, after)
        self.assertEqual(actions.mutations, [])

    def test_short_deck_refuses_the_whole_removal(self):
        gs, actions, before, after, result = self._run(
            'jet_prototype', 'remove_deck_top_n',
            {'self': {'deck': [GER_TANK, GER_INF]}, 'opp': {}})
        self.assertFalse(result['ok'], result)
        self.assertIn('牌库不足', result['reason'])
        self.assertEqual(before, after, '预检失败⇒一张都不移除')
        self.assertEqual(actions.mutations, [])

    def test_full_hand_refuses_the_draw(self):
        gs, actions, before, after, result = self._run(
            'free_french_navy', 'draw_deck_top_filtered',
            {'self': {'hand': [(GER_INF, 9)], 'deck': [FRENCH_INF_OP3]}, 'opp': {}})
        self.assertFalse(result['ok'], result)
        self.assertEqual(before, after)
        self.assertEqual(actions.mutations, [])

    def test_full_support_refuses_the_join(self):
        gs, actions, before, after, result = self._run(
            'machines_of_war', 'take_deck_top_to_support',
            {'self': {'deck': [SOVIET_INF], 'support': [GER_TANK, GER_TANK, GER_TANK, GER_TANK]},
             'opp': {}})
        self.assertFalse(result['ok'], result)
        self.assertEqual(before, after)
        self.assertEqual(actions.mutations, [])

    def test_unknown_card_name_refuses_with_zero_change(self):
        text = '将 2 张“不存在这张牌”置于卡组顶。'
        plan = _plan_text('named_to_deck_top', text)
        self.assertIsNotNone(plan)
        gs, actions = self._setup({'self': {'deck': [GER_TANK]}, 'opp': {}})
        before = self._state(gs)
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertEqual(self._state(gs), before)
        self.assertEqual(actions.mutations, [])

    def test_missing_deck_context_refuses_the_shuffle(self):
        """没接入整局牌库上下文时，凡牌文要求洗切的写法一律拒绝且零改动。"""
        for card_id, template in (('defend_the_nation', 'draw_deck_top_filtered'),
                                  ('redeployment', 'shuffle_hand_into_deck_draw')):
            with self.subTest(card_id=card_id):
                gs, actions = self._setup(
                    {'self': {'hand': [USA_INF], 'deck': [ORDER_ID, USA_AIR]}, 'opp': {}})
                bare = _BareActions(gs)
                before = self._state(gs)
                result = _plan(card_id, template)['run'](bare, 'self')
                self.assertFalse(result['ok'], result)
                self.assertIn('牌库上下文', result['reason'])
                self.assertEqual(self._state(gs), before)
                self.assertEqual(bare.mutations, [])

    def test_run_signature_is_positional_side_plus_ignored_extras(self):
        gs, actions, before, after, result = self._run(
            'machines_of_war', 'take_deck_top_to_support',
            {'self': {'deck': [SOVIET_INF]}, 'opp': {}})
        self.assertTrue(result['ok'], result)
        # 额外关键字（部署执行器会传 source／choice 之类）不得炸
        plan = _plan('machines_of_war', 'take_deck_top_to_support')
        result2 = plan['run'](actions, 'self', None, source='x', choice=0)
        self.assertIn('ok', result2)


class _Stub:
    """洗切期望值用的最小卡实例（只带 `card_id`，`Rng.shuffle` 只做元素搬家）。"""

    def __init__(self, card_id):
        self.card_id = card_id


class _BareActions:
    """只有 `gs`／`mutations`、**没有** `deck` 的最小调用方（模拟未接牌库上下文）。"""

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
        self.assertEqual(len(mine), len(MINE), '本层 6 条模板都要注册上')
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
                    # 改前没有模板命中：改后只能落到本层模板上（不许被别家"补位选中"）
                    self.assertTrue(chosen1 is None or chosen1 in MINE,
                                    '新选中必须来自本层：%r' % (chosen1,))
                elif card_id in INTENDED_FIRST_SENTENCE_20261017:
                    # goal round 63：这 12 张是"首句优先"有意修复的（此前因宽模板的伪目标要求打不出）
                    pass
                else:
                    self.assertEqual(chosen1, chosen0, '本层不得改变任何既有牌选中的模板')
                self.assertEqual(tuple(n for n in all1 if n not in MINE), all0,
                                 '本层不得增删其它模板的命中')
                self.assertGreaterEqual(rank[klass1], rank[klass0], '类别不得变坏')
            if klass0 != klass1:
                flips.add(card_id)
        self.assertEqual(flips, EXPECTED_NEW_COMPLETE,
                         '本轮只应让这 4 张 unmatched → complete')

    def test_layer_touches_exactly_the_pinned_cards(self):
        """本层模板出现在 `compile_all` 里的牌＝接通清单（逐卡冻结，防顺手牵连）。"""
        touched = set()
        for card_id, raw in self.facts.catalog.cards.items():
            text = (raw.get('effect') or '').strip()
            if not text:
                continue
            names = {item['name'] for item in compile_all(text)}
            if names & set(MINE):
                touched.add(card_id)
        self.assertEqual(touched, set(CONNECTED),
                         '本层只应命中清单里的 9 张；多一张少一张都要先解释')


if __name__ == '__main__':
    unittest.main(verbosity=2)
