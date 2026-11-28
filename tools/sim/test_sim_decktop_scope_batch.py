# -*- coding: utf-8 -*-
"""`effects_decktop_scope_batch` 的正反用例（ITEM-0091，2026-10-17；族批 sweep-decktop-scope）。

证明：
  ①**端到端**正例：6 张真实牌全部走真实入口 `Actions.play_order`（＝会话层与机器策略共用的
    引擎路径），断言卡组顶／手牌／弃牌堆／总部**真的按牌文变化**，且**不抛异常**
    （上一批 `redeployment` 的教训：结算中的那张指令仍在手牌里，模板挪走它会让
    `play_order` 的 `hand.remove` 抛 ValueError——本层用"排除与本次牌文相同的实例"修掉）；
  ②反例：牌库不足／手牌只有结算中的这张／无字段筛选词／卡名不在卡池／未接牌库上下文
    ⇒ **零改动**拒绝或编译期 `None`；
  ③同种子回放一致（本层不涉及随机，两次同种子结算逐字相同；源码级检查"不消费引擎 RNG"）；
  ④`REFUSED`：本簇里**达不到完成判据**的牌逐条给出原因（不是"没时间"）。

运行：`python -X utf8 tools/sim/test_sim_decktop_scope_batch.py`（unittest，零 skip）
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

# 先 import effect_lang（它 import 时跑 discover()），再 import 本层：与既有层测试同一顺序
from effect_lang import compile_all, compile_effect, mask_trigger_clauses  # noqa: E402
from effect_registry import (PATTERNS, combined_claimed, effect_order,  # noqa: E402
                             state as registry_state)

import effects_decktop_scope_batch as layer  # noqa: E402,F401  本层模块（注册 6 条模板）

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

MINE = layer.TEMPLATES
_FACTS = CardFacts()
MODULE_PATH = pathlib.Path(__file__).resolve().parent / 'effects_decktop_scope_batch.py'

# 接通清单：卡号 → (模板名, 需要目标)
CONNECTED = {
    'alpenfestung': ('hq_defense_set_and_remove_deck_top', False),
    'costly_victory': ('destroy_target_and_remove_deck_top_by_attack', True),
    'bletchley_park': ('return_enemy_hand_and_board_to_deck_top', False),
    'forward_base': ('discard_leftmost_then_damage_equal_cost', True),
    'special_delivery': ('discard_hand_by_cost_then_draw', False),
    'iron_victory': ('discard_all_hand_then_add_named_per_card', False),
}
# 本簇里**达不到完成判据**的牌：卡号 → 原因（一条一句；测试逐条钉住"本层不许命中"）
REFUSED = (
    ('jet_prototype', '整句模板可做，但 declare_combined 会丢掉 remove_deck_top_n 的命中，'
                      '而 tools/sim/test_sim_deck_top_batch.py（上一批既有文件）把该卡冻结为'
                      '"非选中但必须在 compile_all 里" ⇒ 需 Lead 先同步该 pin'),
    ('43_infantry_regiment', '回合结束观察者由 event_program.BODY_SHAPES 白名单规划，'
                             '"若卡组顶是偶数花费的牌"条件片段在该规划器无表达位（共享文件）'),
    ('4th_brigade_nz', 'condition_slot 没有"手牌数小于 N"谓词 ⇒ play_order fail-closed（共享文件）'),
    ('me_bf_109_g_fi', '"从敌方卡组抽 1 张＋回合结束时弃掉那一张"需要抽到的牌账本与回合结束回收点'),
    ('act_on_the_intel', '"敌方明牌"是隐藏信息，卡池无字段（与本仓各层同一拒绝口径）'),
    ('infiltrate', '同上（明牌数）'),
    ('orp_orze', '同上（明牌）'),
    ('punish', '同上（明牌）'),
    ('agency_africa', '同上（明牌复制）'),
    ('lysander_pl', '同上（敌方使用明牌时）'),
    ('7th_recon', '同上（敌方手中有明牌）'),
    ('1st_san_marco', '"海军"＝裁定 R22 的卡名前缀，不是卡池字段'),
    ('22nd_marines_vet', '同上（海军）'),
    ('blockade', '同上（海军）'),
    ('u16', '同上（海军）'),
    ('uss_fitch', '同上（海军）'),
    ('uss_archerfish', '同上（海军）'),
    ('lovat_scouts', '同上（海军）'),
    ('betasom', '同上（海军）'),
    ('rm_roma', '同上（海军）'),
    ('atlantic_command', '同上（海军）'),
    ('hms_belfast', '同上（海军）＋历史 put_on_deck_top 已承接前半句'),
    ('finnish_boys', '"手牌无法被弃掉"没有弃牌豁免消费者'),
    ('sakura_regiment', '"若友方手牌数小于敌方，具有 +2 攻击力"的条件面板被动没有消费者'),
    ('pzl_p_11', '手牌花费光环没有 auras 读取方（effects_aura 同口径拒绝）'),
    ('big_red_one', '同上手牌花费光环（"友方手牌花费为 4"）'),
    ('your_courage', '第一句"使手中的协力牌获得 -1 花费"无阵营/区间词且是光环口径'),
    ('colonial_dreams', '"手牌中单位数最多的玩家"并列口径未核实'),
    ('monsoon_rain', '"双方移除手中和/或场上 2 张花费最高的卡牌"＝二选一，说不清'),
    ('irregular_recruits', '"随机将总计 2 张…和/或…"分配口径未核实'),
    ('seac', '"构筑之外"无卡池字段（本仓各层同一拒绝口径）'),
    ('uncle_sam', '复制没写落点'),
    ('semper_fi', '"转换为“第 22 陆战团”"＝身份改写'),
    ('carrier_battle', '"造成 3 点伤害"没有目标位'),
    ('repel_the_attack', '"若不是最右侧手牌，结束回合"需要结束回合的消费者与手牌位判定'),
    ('flight_to_oblivion', '"随机分配至所有敌方目标"＝basis.random_distribution（细则未核实）'),
    ('hmas_warramunga', '"选择 1 张手牌＋移至最左侧"由 effects_hand.select_from_hand 承接，'
                        '抢它会打破 test_sim_effects_hand 的 POSITIVES pin'),
    ('women_at_work', '同上（select_from_hand 已承接通道；后果半句需共享文件）'),
    ('7th_brigade', 'promote 观察者＋部署弃牌两句无法整句吃下（且 promote 已被既有模板承接）'),
    ('covert_operation', '卡组顶隐蔽单位＋复制'),
    ('fog_of_war', '复制置顶（复制族）'),
    ('sherwood_foresters', '复制返回卡组顶'),
    ('meteor', '复制加入卡组（复制族）'),
    ('rescue_mission', '复制加入手牌（复制族）'),
    ('pzl_37_o', '随机流亡牌加入手牌（流亡无卡池字段＋触发器未建模）'),
    ('retribution_j', '授予他方引号能力（strip_granted_abilities 会剥掉）'),
    ('ijn_yamato', '授予他方引号能力'),
    ('victory_garden', '授予他方引号能力'),
    ('way_of_subjects', '授予他方引号能力'),
    ('corps_command', '授予手牌"使用时…"能力'),
)
# 说不清的**写法**（合成夹具）：本层任何模板都不得命中
REFUSED_TEXTS = (
    '使友方总部的防御力为 25。抽 1 张牌。',                     # 第二句不是"从卡组顶移除"
    '使友方总部的防御力为 25。从卡组顶移除 10 张牌，然后抽 1 张牌。',   # 同句逗号续写（本层只认整句）
    '从卡组顶移除 10 张牌。',                                 # 只有移除半句
    '消灭 1 个单位，从卡组顶移除 3 张牌。',                     # 张数是字面 N，不是"等同于其攻击力"
    '消灭 1 个单位，从卡组顶移除等同于其攻击力的卡牌！',            # 句读不符
    '将敌方手中和场上所有海军卡牌返回其卡组顶。',                 # 无字段筛选词
    '将友方手中和场上所有花费不大于 5 的卡牌返回其卡组顶。',        # 不是敌方
    '弃掉最左侧手牌。对 1 个单位造成 3 点伤害。',                 # 伤害不是"等同于其花费"
    '弃掉手牌中所有花费不大于 2 的牌。',                        # 缺少抽牌子句
    '弃掉手牌中所有花费不小于 2 的牌，抽 2 张牌。',               # 没建模的"不小于"
    '弃掉全部手牌。将 1 张“T-34 1942”加入手牌，使其行动花费为 1。',  # 缺"每弃 1 张"
    '本单位攻击后，弃掉最左侧手牌。对 1 个单位造成等同于其花费的伤害。',  # 句首触发从句（缺观察者）
)

# 夹具（setUpClass 复查卡池字段，字段变了直接失败）
SOVIET_INF = '1005th_rifles'          # 花费 4
GERMAN_INF = '102_grenadier'          # 花费 1／攻击 1
T34 = 't34_1942'                      # 花费 5／行动花费 2／攻击 5（卡名「T-34 1942」）
CHEAP_ORDER = 'a_few_good_men'        # 花费 2


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = _FACTS

    def test_connected_cards_are_wholly_claimed_by_this_layer(self):
        for card_id, (template, needs_target) in CONNECTED.items():
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                text = entry['effect'].strip()
                self.assertEqual([item['name'] for item in compile_all(text)], [template],
                                 '整句锚定＋declare_combined ⇒ 只应有本层这一条：%s' % text)
                compiled = compile_effect(text, entry['type'])
                self.assertIsNotNone(compiled, text)
                self.assertEqual(compiled['name'], template)
                self.assertTrue(compiled.get('assumption'), '每条模板都要带未核实口径')
                self.assertFalse(compiled.get('partial'), text)
                self.assertEqual(bool(compiled.get('requires_target')), needs_target, text)

    def test_layer_touches_exactly_the_pinned_cards(self):
        touched = set()
        for card_id, raw in self.facts.catalog.cards.items():
            text = (raw.get('effect') or '').strip()
            if not text:
                continue
            if {item['name'] for item in compile_all(text)} & set(MINE):
                touched.add(card_id)
        self.assertEqual(touched, set(CONNECTED),
                         '本层只应命中清单里的 6 张；多一张少一张都要先解释')

    def test_all_templates_are_declared_combined(self):
        claimed = combined_claimed()
        for name in MINE:
            with self.subTest(template=name):
                self.assertIn(name, claimed, '多子句牌必须整句锚定（declare_combined）')

    def test_refused_real_cards_do_not_hit(self):
        for card_id, reason in REFUSED:
            with self.subTest(card_id=card_id):
                entry = self.facts.get(card_id)
                names = {item['name'] for item in compile_all(entry['effect'].strip())}
                self.assertFalse(names & set(MINE), '%s（%s）：%s'
                                 % (card_id, reason, entry['effect']))

    def test_refused_wording_does_not_hit(self):
        for text in REFUSED_TEXTS:
            with self.subTest(text=text):
                for name in MINE:
                    self.assertIsNone(build_plan(name, text), '%s ← %s' % (name, text))

    def test_masked_form_invariant(self):
        """`_matches` 要求"原文命中 ⇒ 掩码后也命中"；这 6 张都不带句首从句，掩码恒等。"""
        for card_id, (template, _) in CONNECTED.items():
            with self.subTest(card_id=card_id):
                text = self.facts.get(card_id)['effect'].strip()
                masked = mask_trigger_clauses(text)
                self.assertEqual(masked, text, '夹具前提：这批牌文没有可掩码的句首从句')
                self.assertIn(template, [item['name'] for item in compile_all(masked)])
        # 带句首触发从句的写法：原文与掩码**都不命中**（缺观察者 ⇒ fail-closed，不半接）
        trigger_form = '本单位攻击后，弃掉最左侧手牌。对 1 个单位造成等同于其花费的伤害。'
        self.assertIsNone(build_plan('discard_leftmost_then_damage_equal_cost', trigger_form))
        self.assertIsNone(build_plan('discard_leftmost_then_damage_equal_cost',
                                     mask_trigger_clauses(trigger_form)))

    def test_templates_rank_after_every_historical_template(self):
        order = list(effect_order())
        head = registry_state()['priority_head']
        last_head = max(order.index(name) for name in head)
        for name in MINE:
            with self.subTest(template=name):
                self.assertGreater(order.index(name), last_head)

    def test_layer_consumes_no_randomness(self):
        source = MODULE_PATH.read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*import random\s*$', source, re.M))
        self.assertNotIn('effect_rng', source, '本层不涉及随机，不得消费引擎 RNG')
        self.assertNotIn('random.random', source)


def build_plan(name, text):
    from effect_registry import build
    return build(name, None, None, text, None)


class EndToEndTests(unittest.TestCase):
    """真实入口：`Actions.play_order`（＝会话层／机器策略共用的引擎路径）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = _FACTS
        assert cls.facts.get(SOVIET_INF)['cost'] == 4
        assert cls.facts.get(SOVIET_INF)['type'] == 'infantry'
        assert cls.facts.get(GERMAN_INF)['cost'] == 1
        assert cls.facts.get(T34)['attack'] == 5
        assert cls.facts.get(T34)['operation_cost'] == 2
        assert cls.facts.get(CHEAP_ORDER)['cost'] == 2
        assert cls.facts.get('alpenfestung')['cost'] == 7

    def _play(self, card_id, spec, target_card=None, seed=7):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=seed)
        inst = next(i for i in gs.players['self'].hand if i.card_id == card_id)
        target = None
        if target_card is not None:
            target = next(u for u in gs.players['opp'].units_on_board()
                          if u.card_id == target_card)
        result = actions.play_order('self', inst, target=target)
        return gs, actions, result

    # ── 正例（端到端）────────────────────────────────────────────────
    def test_alpenfestung_sets_hq_and_removes_deck_top(self):
        gs, actions, result = self._play(
            'alpenfestung',
            {'self': {'hand': ['alpenfestung'], 'cp': 12, 'deck': [SOVIET_INF] * 12},
             'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['template'], 'hq_defense_set_and_remove_deck_top')
        self.assertEqual(gs.players['self'].hq, 25, '总部防御力=25（绝对设定）')
        self.assertEqual(len(gs.players['self'].deck), 2, '牌库顶 10 张被移除')
        self.assertEqual(len(gs.players['self'].discard), 11, '10 张进弃牌堆 ＋ 指令本身')
        self.assertEqual([c.card_id for c in gs.players['self'].hand], [])
        self.assertEqual(gs.players['self'].command_points, 5, '12 − 7')
        self.assertEqual([m.kind for m in actions.mutations][0],
                         'hq_defense_set_and_remove_deck_top')

    def test_costly_victory_destroys_then_removes_by_attack(self):
        gs, actions, result = self._play(
            'costly_victory',
            {'self': {'hand': ['costly_victory'], 'cp': 12, 'deck': [SOVIET_INF] * 6},
             'opp': {'support': [T34]}},
            target_card=T34)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['template'], 'destroy_target_and_remove_deck_top_by_attack')
        self.assertEqual(len(gs.players['self'].deck), 1, '攻击力 5 ⇒ 移除 5 张')
        self.assertEqual([u for u in gs.players['opp'].support if u], [],
                         '目标被消灭')
        self.assertEqual([c.card_id for c in gs.players['opp'].discard], [T34])
        self.assertEqual(gs.players['opp'].hq, 20, '不涉及总部')

    def test_bletchley_park_returns_enemy_hand_and_board_to_their_deck(self):
        gs, actions, result = self._play(
            'bletchley_park',
            {'self': {'hand': ['bletchley_park'], 'cp': 20},
             'opp': {'hand': [GERMAN_INF, SOVIET_INF], 'support': [GERMAN_INF],
                     'deck': [SOVIET_INF]}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 3, '手牌 2 张 ＋ 场上 1 个（花费都不大于 5）')
        self.assertEqual(len(gs.players['opp'].hand), 0)
        self.assertEqual([u for u in gs.players['opp'].support if u], [])
        self.assertEqual([c.card_id for c in gs.players['opp'].deck],
                         [GERMAN_INF, SOVIET_INF, GERMAN_INF, SOVIET_INF],
                         '回到**其所有者**的卡组顶（逐个 insert(0) 的顺序）')
        self.assertEqual(len(gs.players['self'].hand), 0)

    def test_forward_base_discards_leftmost_and_damages_by_its_cost(self):
        gs, actions, result = self._play(
            'forward_base',
            {'self': {'hand': [CHEAP_ORDER, 'forward_base'], 'cp': 12},
             'opp': {'support': [GERMAN_INF]}},
            target_card=GERMAN_INF)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['discarded'], result['discarded'])
        self.assertEqual(result['cost'], 2, '最左手的 a_few_good_men 花费 2')
        self.assertEqual(result['damage'], 2)
        self.assertEqual(gs.players['opp'].support[0].damage, 2, '目标真的受伤')
        self.assertEqual([c.card_id for c in gs.players['self'].discard],
                         [CHEAP_ORDER, 'forward_base'])

    def test_special_delivery_discards_cheap_cards_then_draws(self):
        gs, actions, result = self._play(
            'special_delivery',
            {'self': {'hand': [CHEAP_ORDER, SOVIET_INF, 'special_delivery'], 'cp': 12,
                      'deck': [GERMAN_INF] * 6},
             'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['discarded_cards'], [CHEAP_ORDER],
                         '只有花费不大于 2 的那张被弃（结算中的指令本身不动）')
        self.assertEqual(len(result['drawn']), 2, '抽 2 张')
        self.assertEqual([c.card_id for c in gs.players['self'].hand],
                         [SOVIET_INF, GERMAN_INF, GERMAN_INF])
        self.assertEqual(len(gs.players['self'].deck), 4)

    def test_iron_victory_discards_all_then_adds_one_per_discard(self):
        gs, actions, result = self._play(
            'iron_victory',
            {'self': {'hand': [CHEAP_ORDER, SOVIET_INF, 'iron_victory'], 'cp': 12},
             'opp': {}})
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(result['discarded']), 2, '手牌里除结算中的指令外有 2 张')
        self.assertEqual(len(result['added']), 2, '"每弃 1 张"加 1 张')
        self.assertEqual(result['card_id'], T34, '卡名「T-34 1942」')
        hand = gs.players['self'].hand
        self.assertEqual([c.card_id for c in hand], [T34, T34])
        for inst in hand:
            with self.subTest(inst=inst.inst):
                self.assertEqual(inst.action_cost_delta, 1 - 2,
                                 '行动花费为 1 ⇒ delta = 1 − operation_cost')
                self.assertEqual(max(0, 2 + inst.action_cost_delta), 1)
        self.assertEqual([c.card_id for c in gs.players['self'].discard],
                         [CHEAP_ORDER, SOVIET_INF, 'iron_victory'])

    # ── 反例（零改动／拒绝）──────────────────────────────────────────
    def _snapshot(self, gs):
        out = {}
        for side in ('self', 'opp'):
            player = gs.players[side]
            out[side] = {'hq': player.hq, 'cp': player.command_points,
                         'hand': [i.card_id for i in player.hand],
                         'deck': [i.card_id for i in player.deck],
                         'discard': [i.card_id for i in player.discard],
                         'support': [None if u is None else u.card_id for u in player.support],
                         'damage': [None if u is None else u.damage for u in player.support]}
        return out

    def test_short_deck_refuses_with_zero_change(self):
        """牌文要求 10 张，牌库只有 3 张 ⇒ 整条拒绝：总部不得被设成 25。"""
        spec = {'self': {'hand': ['alpenfestung'], 'cp': 12, 'deck': [SOVIET_INF] * 3},
                'opp': {}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        before = self._snapshot(gs)
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertFalse(result['ok'], result)
        self.assertEqual(self._snapshot(gs), before, '拒绝必须零改动（含总部）')
        self.assertEqual(actions.mutations, [])

    def test_costly_victory_with_short_deck_does_not_destroy(self):
        """预检在前：牌库不够 ⇒ **目标也不能被消灭**（不产生半截状态）。"""
        spec = {'self': {'hand': ['costly_victory'], 'cp': 12, 'deck': [SOVIET_INF] * 2},
                'opp': {'support': [T34]}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        target = gs.players['opp'].support[0]
        before = self._snapshot(gs)
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        self.assertFalse(result['ok'], result)
        self.assertIn('牌库不足', result['reason'])
        self.assertEqual(self._snapshot(gs), before)
        self.assertIn(gs.players['opp'].support[0].card_id, (T34,))

    def test_costly_victory_without_target_is_refused_by_the_engine(self):
        spec = {'self': {'hand': ['costly_victory'], 'cp': 12, 'deck': [SOVIET_INF] * 6},
                'opp': {'support': [T34]}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        before = self._snapshot(gs)
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], '该指令需要指定目标')
        self.assertEqual(self._snapshot(gs), before)

    def test_forward_base_without_other_hand_cards_refuses_with_zero_change(self):
        spec = {'self': {'hand': ['forward_base'], 'cp': 12}, 'opp': {'support': [GERMAN_INF]}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        target = gs.players['opp'].support[0]
        before = self._snapshot(gs)
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        self.assertFalse(result['ok'], result)
        self.assertIn('手牌为空', result['reason'])
        self.assertEqual(self._snapshot(gs), before)

    def test_special_delivery_without_cheap_cards_only_draws(self):
        spec = {'self': {'hand': [SOVIET_INF, 'special_delivery'], 'cp': 12,
                         'deck': [GERMAN_INF] * 4},
                'opp': {}}
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        result = actions.play_order('self', gs.players['self'].hand[1])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['discarded'], [], '没有满足花费限定的牌可弃')
        self.assertEqual([c.card_id for c in gs.players['self'].hand],
                         [SOVIET_INF, GERMAN_INF, GERMAN_INF])

    def test_bletchley_park_leaves_expensive_cards_alone(self):
        expensive = 'act_on_the_intel'          # 花费 ≥ 6
        gs = build_state(self.facts, {'self': {'hand': ['bletchley_park'], 'cp': 20},
                                      'opp': {'hand': [expensive], 'deck': [SOVIET_INF]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['count'], 0)
        self.assertEqual([c.card_id for c in gs.players['opp'].hand], [expensive])
        self.assertEqual([c.card_id for c in gs.players['opp'].deck], [SOVIET_INF])

    def test_iron_victory_with_unknown_card_name_refuses(self):
        text = '弃掉全部手牌。每弃 1 张，将 1 张“不存在这张牌”加入手牌，使其行动花费为 1。'
        plan = build_plan('discard_all_hand_then_add_named_per_card', text)
        self.assertIsNotNone(plan)
        gs = build_state(self.facts, {'self': {'hand': [CHEAP_ORDER, SOVIET_INF]}, 'opp': {}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        before = self._snapshot(gs)
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        self.assertEqual(self._snapshot(gs), before)
        self.assertEqual(actions.mutations, [])

    def test_special_delivery_without_deck_context_refuses_with_zero_change(self):
        gs = build_state(self.facts, {'self': {'hand': [CHEAP_ORDER]}, 'opp': {}})
        bare = _BareActions(gs)
        text = self.facts.get('special_delivery')['effect'].strip()
        before = self._snapshot(gs)
        result = build_plan('discard_hand_by_cost_then_draw', text)['run'](bare, 'self')
        self.assertFalse(result['ok'], result)
        self.assertIn('牌库上下文', result['reason'])
        self.assertEqual(self._snapshot(gs), before)
        self.assertEqual(bare.mutations, [])

    # ── 同种子回放一致 ────────────────────────────────────────────────
    def test_same_seed_replay_is_identical(self):
        spec = {'self': {'hand': [CHEAP_ORDER, SOVIET_INF, 'special_delivery'], 'cp': 12,
                         'deck': [GERMAN_INF] * 6, 'support': [T34]},
                'opp': {}}
        runs = []
        for _ in range(2):
            gs, actions, result = self._play('special_delivery', spec, seed=11)
            self.assertTrue(result['ok'], result)
            runs.append((self._snapshot(gs), [m.kind for m in actions.mutations],
                         [row[0] for row in gs.log if row[0] == 'play_order']))
        self.assertEqual(runs[0], runs[1], '同种子必须逐字一致（本层不涉及随机）')
        self.assertEqual(runs[0][1].count('play_order'), 1, 'play_order 记账只有一条')

    def test_end_to_end_never_raises_for_any_connected_card(self):
        """回归上一批的 `redeployment` 缺陷：结算中的指令仍在手牌里，本层不得挪走它。"""
        spec = {'self': {'hand': ['alpenfestung', 'costly_victory', 'forward_base',
                                  'special_delivery', 'iron_victory', 'bletchley_park',
                                  CHEAP_ORDER, SOVIET_INF],
                         'cp': 40, 'deck': [SOVIET_INF] * 12},
                'opp': {'support': [T34], 'hand': [GERMAN_INF], 'deck': [SOVIET_INF]}}
        for card_id, (_, needs_target) in CONNECTED.items():
            with self.subTest(card_id=card_id):
                gs = build_state(self.facts, spec)
                actions = Actions(gs, RuleRegistry().as_actions_rules())
                actions.deck = Deck(gs, None, seed=7)
                inst = next(i for i in gs.players['self'].hand if i.card_id == card_id)
                target = gs.players['opp'].support[0] if needs_target else None
                try:
                    result = actions.play_order('self', inst, target=target)
                except Exception as exc:                      # noqa: BLE001
                    self.fail('%s 走 play_order 抛异常：%s: %s' % (card_id, type(exc).__name__, exc))
                self.assertIn('ok', result)
                self.assertTrue(inst not in gs.players['self'].hand,
                                '结算完成后指令必须离开手牌')


class _BareActions:
    """只有 `gs`／`mutations`、**没有** `deck` 的最小调用方。"""

    def __init__(self, gs):
        self.gs = gs
        self.mutations = []


class DriftTests(unittest.TestCase):
    """本层只做加法（除"整句接手＝修掉半句"之外，不改任何既有选中）。"""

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
            from effect_lang import semantics_complete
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

    def test_layer_is_additive_and_fixes_three_half_compiles(self):
        kept = [item for item in PATTERNS if item[0] not in MINE]
        mine = [item for item in PATTERNS if item[0] in MINE]
        self.assertEqual(len(mine), len(MINE), '本层 6 条模板都要注册上')
        PATTERNS[:] = kept
        try:
            before = self._classes()
        finally:
            PATTERNS[:] = kept + mine
        after = self._classes()
        rank = {'unmatched': 0, 'partial': 1, 'complete': 2}
        flips, retaken = set(), set()
        for card_id, (klass0, chosen0, all0) in before.items():
            klass1, chosen1, all1 = after[card_id]
            kept_hits = tuple(n for n in all1 if n not in MINE)
            with self.subTest(card_id=card_id):
                if chosen1 == chosen0:
                    self.assertEqual(kept_hits, all0, '未接手时不得增删其它模板的命中')
                else:
                    self.assertIn(chosen1, MINE, '选中变化只允许来自本层：%s' % card_id)
                    if chosen0 is not None:
                        self.assertIn(chosen0, all0, '被接手的必须是改前的选中模板')
                        retaken.add(card_id)
                self.assertGreaterEqual(rank[klass1], rank[klass0], '类别不得变坏')
            if klass0 != klass1:
                flips.add(card_id)
        self.assertEqual(flips, {'alpenfestung', 'bletchley_park', 'forward_base'},
                         '恰好这 3 张 unmatched → complete')
        self.assertEqual(retaken, {'costly_victory', 'special_delivery', 'iron_victory'},
                         '恰好这 3 张"改前只结算半句"的牌改由整句模板接手')


if __name__ == '__main__':
    unittest.main(verbosity=2)
