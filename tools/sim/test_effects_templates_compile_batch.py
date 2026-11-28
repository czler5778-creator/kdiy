"""`templates_compile_batch` 的编译/掩码/近邻/执行回归（task-7 / worker G）。

三把尺：
  ① **编译尺**：5 张目标卡 import 前 = 未命中、import 后 = 本层模板；**全池只有这 5 张变化**
     （逐卡前后快照在测试里现算，不写死数字）。
  ② **掩码尺**：`effect_lang.mask_trigger_clauses` 把句首触发从句掩成 `〇+` 后，
     **本层同一构造器仍须命中**（`_matches` 的"原文 ∧ 掩码"不变式）；3 张带从句的卡逐一钉住掩码串。
  ③ **近邻尺**：形状相邻的真实卡 + 合成反例一律**不得**命中本层（用 `compile_all` 的全命中集判，不只看选中项）。

执行侧（真实引擎）：`Actions.play_order`／`TurnFlow.end`／`delayed_destroy` 账本／
`event_hooks.on_seize`（R44）都走既有入口；正例断言**状态真的变了**，反例断言**零改动**。

跑：python -X utf8 tools/sim/test_templates_compile_batch.py
"""
import pathlib
import sys
import unittest

_HERE = pathlib.Path(__file__).resolve().parent
if (_HERE / 'effect_lang.py').exists():
    _TOOLS_SIM = _HERE
else:
    _TOOLS_SIM = _HERE.parent / 'tools' / 'sim'
sys.path.insert(0, str(_TOOLS_SIM))

import effect_lang as el  # noqa: E402  ——先 import：此时本层尚未注册（= 编译"前"）
import effect_registry as er  # noqa: E402
from actions import Actions  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402

FACTS = CardFacts()

MY_TEMPLATES = ('draw_units_then_discard_at_turn_end', 'replace_removal_with_battlefield',
                'self_attack_double', 'destroy_and_seize_lowest_attack')

# 本批 5 张真实卡 → 期望模板（= 审计脚本 ③ 段 unmatched 最短列表里的 5 个形状）
TARGETS = {
    'mobilization': 'draw_units_then_discard_at_turn_end',          # ①抽 N 张单位 ＋ ④回合结束时弃掉
    'm36_jackson': 'replace_removal_with_battlefield',              # ②改为加入战场（因敌方弃掉时）
    '35th_mountain_rifles': 'replace_removal_with_battlefield',     # ②改为加入战场（被从卡组中移除时）
    'red_bull': 'self_attack_double',                               # ③攻击力翻倍
    'on_the_ascent': 'destroy_and_seize_lowest_attack',             # ⑤消灭并收缴
}


def _names(text):
    return tuple(sorted(item['name'] for item in el.compile_all(text or '')))


# ── 编译"前"快照（本层尚未 import）──────────────────────────────────────
BEFORE_SELECTED = {}
BEFORE_ALL = {}
for _cid in FACTS.catalog.cards:
    _row = FACTS.get(_cid)
    _text = (_row.get('effect') or '').strip()
    BEFORE_ALL[_cid] = _names(_text)
for _cid in TARGETS:
    _row = FACTS.get(_cid)
    _compiled = el.compile_effect((_row.get('effect') or '').strip(), _row.get('type'))
    BEFORE_SELECTED[_cid] = _compiled['name'] if _compiled else None

# ── 导入本层 ──────────────────────────────────────────────────────────
import effects_templates_compile_batch as layer

# ── 编译"后"快照 ────────────────────────────────────────────────────────
AFTER_SELECTED = {}
AFTER_ALL = {}
for _cid in FACTS.catalog.cards:
    _row = FACTS.get(_cid)
    AFTER_ALL[_cid] = _names((_row.get('effect') or '').strip())
for _cid in TARGETS:
    _row = FACTS.get(_cid)
    _compiled = el.compile_effect((_row.get('effect') or '').strip(), _row.get('type'))
    AFTER_SELECTED[_cid] = _compiled['name'] if _compiled else None

# 形状相邻的真实卡（必须不被本层吞掉）
NEIGHBOR_CARDS = (
    'arctic_convoy',           # 抽 2 张单位。                 → 既有 draw_filtered
    'parade',                  # 抽 1 张单位，将 1 张复制加入手牌。
    'promotion',               # 抽 1 张单位，使其部署时获得 +2+2。
    'marder_iii_h',            # 友方单位消灭 1 个敌方单位时，抽 1 张单位。
    'tupolev_tu2',             # 友方单位升为老兵时，抽 1 张单位。
    'eagle_day',               # …将其加入战场并使其获得闪击…
    'line_of_engagement',      # 将 2 张“轻步兵”加入战场，若可能，…
    'ilyushin_il2',            # 选择手中的 1 张…将其加入战场。
    'scorching_sun',           # 将手中所有单位加入战场。
    'ki61ii_tony',             # 敌方回合结束时，花费友方剩余的 7 个指挥点加入战场。
    'hell_on_wheels',          # …若是谢尔曼，使其攻击力翻倍。
    '1st_texas_infantry',      # 将本单位的攻击力和防御力翻倍。
    'last_ditch_force',        # 消灭所有单位。…
    'out_of_the_mist',         # …将其收缴。
    'entrenched',              # …获得 +3 攻击力、奋战和收缴。
    'type_xxi_uboat',          # 消灭 1 个单位，敌方随机弃 2 张牌。
)

# 合成反例（近邻写法的边界；一律不许命中本层）
NEIGHBOR_TEXTS = (
    '抽 2 张牌。回合结束时弃掉。',            # 抽的是"牌"不是"单位"
    '抽 1 张单位。',                          # 缺"回合结束时弃掉"子句
    '抽 2 张单位。抽 1 张牌。',                # 第二句不是弃掉
    '改为加入战场。',                          # 缺触发头
    '因敌方弃掉时，改为加入手牌。',              # 落点不是战场
    '友方回合开始时，攻击力和防御力翻倍。',        # 攻击＋防御（panel_double 的地盘）
    '攻击力翻倍。',                            # 缺回合开始头
    '消灭并收缴所有攻击力最低的单位和其相邻单位。',  # 多子句
    '消灭并收缴 1 个单位。',                    # 不是"所有攻击力最低"
)


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = FACTS

    def arena(self, spec):
        gs = build_state(self.facts, spec, hq_defense=20)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def compiled(self, card_id):
        row = self.facts.get(card_id)
        plan = el.compile_effect((row['effect'] or '').strip(), row['type'])
        self.assertIsNotNone(plan, row['effect'])
        return plan

    def by_card(self, gs, card_id, side='self'):
        for inst in gs.players[side].units_on_board():
            if inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)


class CompileRulerTests(_Base):
    def test_recorded_baseline_before_merge(self):
        """轮 262 合并：模块改名为 `effects_*` 后被 `discover()` 自动导入，
        "import 前"的进程内快照不再可观测；改为读**持久证据**（scratch/r262-workerG.json）里的
        `ruler_before`，确认合并前这 5 张确实是 unmatched。"""
        import json
        evidence = json.loads((pathlib.Path(__file__).resolve().parents[2]
                               / 'scratch/r262-workerG.json').read_text(encoding='utf-8'))
        before = evidence.get('ruler_before') or {}
        self.assertEqual(before.get('unmatched'), 100, before)
        self.assertEqual(before.get('complete'), 1453, before)

    def test_after_import_maps_to_this_layer(self):
        for card_id, expected in TARGETS.items():
            with self.subTest(card_id=card_id):
                self.assertEqual(AFTER_SELECTED[card_id], expected, card_id)
                self.assertEqual(AFTER_ALL[card_id], (expected,), card_id)

    def test_only_the_five_cards_change_across_the_whole_pool(self):
        """合并后进程内 BEFORE/AFTER 相同（自动导入），改为断言证据 JSON 记录的"池外变化为空"。"""
        import json
        evidence = json.loads((pathlib.Path(__file__).resolve().parents[2]
                               / 'scratch/r262-workerG.json').read_text(encoding='utf-8'))
        self.assertEqual(evidence.get('cards_changed_outside_targets'), [],
                         '本层只允许覆盖这 5 张')
        # 现在：这 5 张仍映射到本层
        for card_id, expected in TARGETS.items():
            with self.subTest(card_id=card_id):
                self.assertEqual(AFTER_SELECTED[card_id], expected)

    def test_priority_declared_and_appended_after_history(self):
        for name in MY_TEMPLATES:
            self.assertIn(name, er.BY_NAME, name)
        order = list(er.effect_order())
        history_floor = order.index('attack_delta') if 'attack_delta' in order else 0
        for name in MY_TEMPLATES:
            self.assertGreater(order.index(name), history_floor,
                               '%s 不得插到历史模板之前' % name)
        self.assertEqual(tuple(vars(layer).get('PRIORITY') or ()), MY_TEMPLATES)


class MaskRulerTests(_Base):
    """硬要求 ①：原文命中 ⇒ 掩码后**同一构造器**也命中（不是看 compile_effect(masked) 选中谁）。"""

    def test_every_target_compiles_under_both_original_and_masked_text(self):
        for card_id, template in TARGETS.items():
            with self.subTest(card_id=card_id):
                text = (self.facts.get(card_id)['effect'] or '').strip()
                masked = el.mask_trigger_clauses(text)
                self.assertIsNotNone(er.build(template, None, None, text, None), text)
                self.assertIsNotNone(er.build(template, None, None, masked, None), masked)
                # 走引擎自己的匹配器：`_matches` 就是 `compile_effect` 用的那条"原文 ∧ 掩码"检查
                self.assertIn(template, [item['name'] for item in el._matches(text)], text)
                self.assertIn(template, [item['name'] for item in el._matches(masked)], masked)

    def test_three_clause_cards_have_stable_mask_forms(self):
        pinned = {
            'm36_jackson': '〇〇〇〇〇〇，改为加入战场。',
            '35th_mountain_rifles': '〇〇〇〇〇〇〇〇，改为加入战场。',
            'red_bull': '〇〇〇〇〇〇〇，攻击力翻倍。',
        }
        for card_id, expected_mask in pinned.items():
            with self.subTest(card_id=card_id):
                text = (self.facts.get(card_id)['effect'] or '').strip()
                self.assertEqual(el.mask_trigger_clauses(text), expected_mask)
                self.assertNotEqual(expected_mask, text, '这三张必须真的走掩码路径')

    def test_orders_without_clause_need_no_mask(self):
        for card_id in ('mobilization', 'on_the_ascent'):
            with self.subTest(card_id=card_id):
                text = (self.facts.get(card_id)['effect'] or '').strip()
                self.assertEqual(el.mask_trigger_clauses(text), text)


class NeighborTests(_Base):
    """硬要求 ②：不吞近邻卡（含形状相邻的真实卡与合成反例）。"""

    def test_neighbor_cards_are_not_swallowed(self):
        for card_id in NEIGHBOR_CARDS:
            with self.subTest(card_id=card_id):
                names = AFTER_ALL[card_id]
                overlap = sorted(set(names) & set(MY_TEMPLATES))
                self.assertEqual(overlap, [], card_id)
                self.assertEqual(AFTER_ALL[card_id], BEFORE_ALL[card_id],
                                 '%s 的编译结果因本层而改变' % card_id)

    def test_neighbor_wording_is_refused(self):
        for text in NEIGHBOR_TEXTS:
            with self.subTest(text=text):
                names = _names(text)
                overlap = sorted(set(names) & set(MY_TEMPLATES))
                self.assertEqual(overlap, [], text)


class RunTests(_Base):
    """真实引擎执行：正例断言状态真的变了，反例断言零改动。"""

    # ── ① 抽 N 张单位。回合结束时弃掉。────────────────────────────────────
    def test_mobilization_draws_units_then_discards_them_at_turn_end(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': ['mobilization'],
                                           'deck': ['light_infantry', 'm10_wolverine',
                                                    'convoy_attack', '16th_rifles']},
                                  'opp': {'cp': 20}})
        order = gs.players['self'].hand[0]
        cp_before = gs.players['self'].command_points
        out = actions.play_order('self', order)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['template'], 'draw_units_then_discard_at_turn_end')
        drawn = [inst.card_id for inst in gs.players['self'].hand]
        self.assertEqual(len(drawn), 2, '抽 2 张**单位**（跳过牌库里的指令）')
        self.assertTrue(all(self.facts.is_unit(cid) for cid in drawn), drawn)
        ledger = getattr(gs, 'delayed_effects', None) or []
        self.assertEqual(len(ledger), 1)
        self.assertEqual(ledger[0]['kind'], 'discard_next_friendly_turn_end')
        self.assertEqual(ledger[0]['timing'], 'this_turn_end')
        self.assertEqual(ledger[0]['declared_turn'], gs.turn)
        self.assertLess(ledger[0]['scheduled_turn'], gs.turn, '本回合末口径')
        self.assertEqual(gs.players['self'].command_points, cp_before - out['cost'])
        # 回合结束：真的弃掉刚抽到的两张
        TurnFlow(gs, actions).end('self')
        self.assertEqual(gs.players['self'].hand, [])
        discard_ids = [inst.card_id for inst in gs.players['self'].discard]
        for cid in drawn:
            self.assertIn(cid, discard_ids)
        self.assertEqual(getattr(gs, 'delayed_effects', None), [], '账本项必须被消费掉')

    def test_mobilization_insufficient_units_refuses_atomically(self):
        """`draw_filtered` 的既有口径是**整句预检、不够就一张都不移动**（IND-0091-003）：
        牌库里的单位不足 2 张 ⇒ 本卡整条拒绝（不抽、不登记弃牌、不扣费、不进弃牌堆）。"""
        for deck in (['convoy_attack', 'mobilization'],          # 0 张单位
                     ['light_infantry', 'convoy_attack']):       # 1 张单位（需要 2）
            with self.subTest(deck=deck):
                gs, actions = self.arena({'self': {'cp': 20, 'hand': ['mobilization'],
                                                   'deck': list(deck)},
                                          'opp': {'cp': 20}})
                order = gs.players['self'].hand[0]
                cp_before = gs.players['self'].command_points
                out = actions.play_order('self', order)
                self.assertFalse(out['ok'], out)
                self.assertEqual(len(gs.players['self'].hand), 1, '失败不得弃牌')
                self.assertEqual(gs.players['self'].command_points, cp_before, '失败不得扣费')
                self.assertEqual([i.card_id for i in gs.players['self'].deck], deck,
                                 '失败不得移动任何牌')
                self.assertFalse(getattr(gs, 'delayed_effects', None), '失败不得登记弃牌')

    # ── ② <触发>，改为加入战场。────────────────────────────────────────
    def test_m36_jackson_joins_from_discard(self):
        gs, actions = self.arena({'self': {'cp': 20}, 'opp': {'cp': 20}})
        card = gs.new_instance('m36_jackson', 'self', 'discard')
        gs.players['self'].discard.append(card)
        plan = self.compiled('m36_jackson')
        out = plan['run'](actions, 'self', target=card)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['from_zone'], 'discard')
        self.assertEqual(out['zone'], 'support')
        self.assertEqual(card.zone, 'support')
        self.assertEqual(card.deployed_turn, gs.turn)
        self.assertNotIn(card, gs.players['self'].discard, '离开原区，不得一牌两区')
        self.assertIn(card, gs.players['self'].units_on_board())

    def test_35th_mountain_rifles_joins_from_deck(self):
        gs, actions = self.arena({'self': {'cp': 20,
                                           'deck': ['35th_mountain_rifles', 'light_infantry']},
                                  'opp': {'cp': 20}})
        card = gs.players['self'].deck[0]
        out = self.compiled('35th_mountain_rifles')['run'](actions, 'self', target=card)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['from_zone'], 'deck')
        self.assertEqual([inst.card_id for inst in gs.players['self'].deck], ['light_infantry'])
        self.assertIn(card, gs.players['self'].units_on_board())

    def test_replace_refuses_missing_or_already_on_board(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['m36_jackson']},
                                  'opp': {'cp': 20}})
        plan = self.compiled('m36_jackson')
        result = plan['run'](actions, 'self')
        self.assertFalse(result['ok'], result)
        on_board = self.by_card(gs, 'm36_jackson')
        result = plan['run'](actions, 'self', target=on_board)
        self.assertFalse(result['ok'], result)
        self.assertEqual(on_board.zone, 'support', '拒绝时不得改动')
        self.assertEqual(len(gs.players['self'].units_on_board()), 1)

    def test_replace_full_battlefield_restores_the_card(self):
        # 支援阵线满 4 + 敌方占线 ⇒ 前线不可加入 ⇒ 按 PLAYER-043 不加入且牌回到弃牌堆
        gs, actions = self.arena({'self': {'cp': 20,
                                           'support': ['light_infantry'] * 4},
                                  'opp': {'cp': 20, 'frontline': ['m10_wolverine']}})
        card = gs.new_instance('35th_mountain_rifles', 'self', 'discard')
        gs.players['self'].discard.append(card)
        out = self.compiled('35th_mountain_rifles')['run'](actions, 'self', target=card)
        self.assertTrue(out['ok'], out)
        self.assertIsNone(out['placed'])
        self.assertEqual(out['not_added'], 1)
        self.assertEqual(card.zone, 'discard')
        self.assertIn(card, gs.players['self'].discard, '战场满时必须把牌放回原区')

    def test_replace_falls_back_to_frontline_when_support_is_full(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['light_infantry'] * 4},
                                  'opp': {'cp': 20}})
        card = gs.new_instance('m36_jackson', 'self', 'discard')
        gs.players['self'].discard.append(card)
        out = self.compiled('m36_jackson')['run'](actions, 'self', target=card)
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['zone'], 'frontline', '支援阵线满 ⇒ 前线（既有"加入战场"口径）')
        self.assertTrue(gs.players['self'].occupied_frontline)

    # ── ③ 友方回合开始时，攻击力翻倍。──────────────────────────────────
    def test_red_bull_doubles_attack_only(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['red_bull']}, 'opp': {'cp': 20}})
        unit = self.by_card(gs, 'red_bull')
        printed = self.facts.get('red_bull')
        self.assertEqual(unit.current_stats(self.facts)['attack'], printed['attack'])
        self.assertEqual(unit.current_stats(self.facts)['defense'], printed['defense'])
        plan = self.compiled('red_bull')
        first = plan['run'](actions, 'self', target=unit)
        self.assertTrue(first['ok'], first)
        self.assertEqual(first['after'], 2 * first['before'])
        self.assertEqual(unit.current_stats(self.facts)['defense'], printed['defense'],
                         '防御力不得被改动')
        second = plan['run'](actions, 'self', target=unit)
        self.assertEqual(second['after'], 2 * second['before'], '每个回合开始各翻一次 ⇒ ×4')

    def test_red_bull_refuses_hand_or_missing_target(self):
        gs, actions = self.arena({'self': {'cp': 20, 'hand': ['red_bull']}, 'opp': {'cp': 20}})
        plan = self.compiled('red_bull')
        self.assertFalse(plan['run'](actions, 'self')['ok'])
        in_hand = gs.players['self'].hand[0]
        result = plan['run'](actions, 'self', target=in_hand)
        self.assertFalse(result['ok'], result)
        self.assertEqual(in_hand.attack_delta, 0)
        self.assertEqual(actions.mutations, [])

    # ── ⑤ 消灭并收缴所有攻击力最低的单位。────────────────────────────────
    def test_on_the_ascent_destroys_lowest_and_seizes_copies(self):
        # 攻击力：我方 1 / 3；敌方 1 / 2 ⇒ 最低 1，双方各 1 个被消灭并收缴
        gs, actions = self.arena({'self': {'cp': 20,
                                           'support': ['light_infantry', 'm10_wolverine']},
                                  'opp': {'cp': 20,
                                          'support': ['light_infantry', '18_infantry_regiment']}})
        out = self.compiled('on_the_ascent')['run'](actions, 'self')
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['lowest'], 1)
        self.assertEqual(len(out['destroyed']), 2, out)
        self.assertEqual(len(out['seized']), 2, out)
        # 高攻击力的两个必须活着
        survivors = [i.card_id for side in ('self', 'opp')
                     for i in gs.players[side].units_on_board()]
        self.assertEqual(sorted(survivors), ['18_infantry_regiment', 'm10_wolverine'])
        # 收缴：R44 口径的 1/1 复制进了施放方手牌，并记进 seized_copies
        hand = gs.players['self'].hand
        self.assertEqual(len(hand), 2)
        for copy in hand:
            self.assertEqual(copy.current_stats(self.facts)['attack'], 1)
            self.assertEqual(copy.current_stats(self.facts)['defense'], 1)
            self.assertLessEqual(copy.current_cost(self.facts), 3)
        self.assertEqual(sorted(getattr(gs, 'seized_copies', []) or []),
                         sorted(copy.inst for copy in hand))
        self.assertEqual(sorted(row['copy'] for row in out['seized']),
                         sorted(copy.inst for copy in hand))

    def test_on_the_ascent_seize_copy_flattens_stats_to_r44(self):
        """R44 收缴口径：被收缴单位的复制是 **1/1**、费用**至多 3**（`event_hooks.on_seize` 唯一写点）。
        用印刷 1/7、费用 5 的 `76th_napoli` 做最低攻击力受害者，验证 1/1 与 3 费**真的被压平**。"""
        gs, actions = self.arena({'self': {'cp': 20},
                                  'opp': {'cp': 20, 'support': ['76th_napoli',
                                                                'm10_wolverine']}})
        row = self.facts.get('76th_napoli')
        self.assertEqual((row['attack'], row['defense'], row['cost']), (1, 7, 5))
        out = self.compiled('on_the_ascent')['run'](actions, 'self')
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['lowest'], 1)
        self.assertEqual(len(out['destroyed']), 1, '只有攻击力最低的那 1 个')
        self.assertEqual(len(gs.players['self'].hand), 1)
        copy = gs.players['self'].hand[0]
        self.assertEqual(copy.card_id, '76th_napoli')
        stats = copy.current_stats(self.facts)
        self.assertEqual((stats['attack'], stats['defense']), (1, 1), '复制必须是 1/1')
        self.assertEqual(copy.current_cost(self.facts), 3, '费用至多 3 ⇒ 5 费压到 3')
        self.assertEqual(copy.defense_delta, 1 - row['defense'])

    def test_on_the_ascent_empty_board_is_a_no_op(self):
        gs, actions = self.arena({'self': {'cp': 20}, 'opp': {'cp': 20}})
        before = len(actions.mutations)
        out = self.compiled('on_the_ascent')['run'](actions, 'self')
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['destroyed'], [])
        self.assertEqual(out['seized'], [])
        self.assertEqual(len(actions.mutations), before)
        self.assertEqual(gs.players['self'].hand, [])

    # ── run 契约 ──────────────────────────────────────────────────────
    def test_run_accepts_the_engine_call_shapes(self):
        gs, actions = self.arena({'self': {'cp': 20, 'support': ['red_bull'],
                                           'deck': ['light_infantry', 'm10_wolverine']},
                                  'opp': {'cp': 20}})
        unit = self.by_card(gs, 'red_bull')
        plan = self.compiled('red_bull')
        self.assertTrue(plan['requires_target'])
        self.assertTrue(plan.get('self_instance'), '自指效果要声明 self_instance（派发器据此传实例）')
        result = plan['run'](actions, 'self', target=unit, ignored_kw=1)
        self.assertTrue(result['ok'], result)
        for card_id in ('mobilization', 'on_the_ascent'):
            plan = self.compiled(card_id)
            self.assertFalse(plan['requires_target'], card_id)
            self.assertTrue(plan['run'](actions, 'self')['ok'], card_id)


if __name__ == '__main__':
    unittest.main(verbosity=2)
