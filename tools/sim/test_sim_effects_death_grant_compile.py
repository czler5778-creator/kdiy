# -*- coding: utf-8 -*-
"""`effects_death_grant_compile` 的自测（共享任务 task-42）。

覆盖：
  ① 10 张卡：`compile_all(text)` 非空、`semantics_complete(text, type)` 为 True、
     `compile_effect` 选中的就是**本层模板**（且不带 `partial`）；
  ② 模板名唯一、无 `choice_` 前缀、已由 `discover()` 注册；
  ③ **窄匹配**：全池扫描每个模板只命中它自己那张卡；近邻卡（亡计/移除/授予同形）不被吞；
  ④ 每模板 `run` 可调用且返回 `{'ok': …}`；若干张卡在真实局面下跑出可观察读数；
  ⑤ 代码里不得构造 `CardFacts()`（性能纪律，ast 断言）。

运行：`python -X utf8 tools/sim/test_sim_effects_death_grant_compile.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang as el  # noqa: E402  （先加载：触发 discover()）
from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import DISCARD, HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import effect_registry  # noqa: E402
import effects_death_grant_compile as layer  # noqa: E402
import naval_rules  # noqa: E402

FACTS = CardFacts()
CARD_TEMPLATES = {
    '40_royal_marine': 'death_grant_royal_marine',
    't3476d': 'death_grant_t3476d',
    'kokuras_sword': 'death_grant_kokuras_sword',
    'jungle_warfare': 'death_grant_jungle_warfare',
    'persian_corridor': 'death_grant_persian_corridor',
    'victory_garden': 'death_grant_victory_garden',
    'way_of_subjects': 'death_grant_way_of_subjects',
    'second_front': 'death_grant_second_front',
    'g4m1_betty': 'death_grant_g4m1_betty',
    '75th_rifle_regiment': 'death_grant_75th_rifle_regiment',
}
NEIGHBOUR_TEXTS = (
    '亡计：抽 1 张牌。',
    '亡计：对敌方总部造成 2 点伤害。',
    '部署：随机弃 1 张牌。',
    '被弃掉时，对所有敌方目标造成 1 点伤害。部署：对所有敌方目标造成 1 点伤害。',
    '移除 1 个德国陆军。',
    '使 1 个单位获得：“亡计：抽 1 张牌。”',
    '使卡组中的所有美国单位获得 +1+1。',
    '将 1 个复制加入友方总部相邻处。',
    '友方抽 1 张牌时，使友方总部获得 +1 防御力。',
)


def _builder(template_name):
    builder = effect_registry.BY_NAME.get(template_name)
    if builder is None:
        raise AssertionError('模板未注册：%s' % template_name)
    return builder


def _text(card_id):
    return FACTS.get(card_id)['effect'] or ''


class Harness:
    def __init__(self, seed=7):
        self.seed = seed

    def setup(self, spec):
        gs = build_state(FACTS, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=self.seed)
        return gs, actions

    def put(self, gs, side, card_id, zone=SUPPORT):
        inst = gs.new_instance(card_id, side, zone)
        if zone in (SUPPORT, 'frontline'):
            gs.players[side].place(inst, zone)
        elif zone == HAND:
            gs.players[side].hand.append(inst)
        elif zone == 'deck':
            gs.players[side].deck.append(inst)
        else:
            gs.players[side].discard.append(inst)
        return inst

    def run_plan(self, actions, side, card_id, target=None):
        plan = el.compile_effect(_text(card_id), FACTS.get(card_id)['type'])
        return plan['run'](actions, side, target=target)


class CompileTests(unittest.TestCase):
    def test_all_ten_cards_compile_to_this_layer(self):
        for card_id, template in CARD_TEMPLATES.items():
            with self.subTest(card_id=card_id):
                text = _text(card_id)
                card_type = FACTS.get(card_id)['type']
                plans = el.compile_all(text)
                self.assertTrue(plans, '%s：compile_all 为空' % card_id)
                names = [plan.get('name') for plan in plans]
                self.assertIn(template, names)
                self.assertTrue(el.semantics_complete(text, card_type),
                                '%s：semantics_complete 为假' % card_id)
                chosen = el.compile_effect(text, card_type)
                self.assertIsNotNone(chosen, card_id)
                self.assertEqual(chosen['name'], template,
                                 '%s 被 %s 抢走' % (card_id, chosen['name']))
                self.assertFalse(chosen.get('partial'), '%s 不完整' % card_id)

    def test_template_names_unique_and_not_choice_prefixed(self):
        registered = [name for name in CARD_TEMPLATES.values()
                      if name in effect_registry.BY_NAME]
        self.assertEqual(sorted(registered), sorted(CARD_TEMPLATES.values()),
                         '10 个模板都要注册')
        for name in CARD_TEMPLATES.values():
            self.assertFalse(name.startswith('choice_'), name)
            count = sum(1 for pattern_name, _builder in effect_registry.PATTERNS
                        if pattern_name == name)
            self.assertEqual(count, 1, '%s 注册了 %d 次' % (name, count))
        state = effect_registry.state()
        self.assertIn('effects_death_grant_compile', state['discovered_modules'])
        self.assertGreaterEqual(state['templates'], 10)

    def test_builders_expose_run_and_assumption(self):
        for template in CARD_TEMPLATES.values():
            with self.subTest(template=template):
                card_id = next(cid for cid, name in CARD_TEMPLATES.items()
                               if name == template)
                # 授予族四条模板匹配的是 strip_granted_abilities 之后的残留句
                # （compile_all 也先剥离再匹配），因此这里同样喂剥离后的文本。
                plan = _builder(template)(None, None,
                                          el.strip_granted_abilities(_text(card_id)),
                                          card_id)
                self.assertIsNotNone(plan)
                self.assertEqual(plan['name'], template)
                self.assertTrue(callable(plan.get('run')), template)
                self.assertTrue(plan.get('assumption'), template)

    def test_narrowness_full_pool_scan(self):
        names = set(CARD_TEMPLATES.values())
        hits = {}
        for card_id in FACTS.catalog.cards:
            text = FACTS.catalog.cards[card_id].get('effect') or ''
            if not text:
                continue
            for plan in el.compile_all(text):
                if plan.get('name') in names:
                    hits.setdefault(plan['name'], []).append(card_id)
        for template in names:
            expected = next(cid for cid, name in CARD_TEMPLATES.items()
                            if name == template)
            self.assertEqual(hits.get(template), [expected],
                             '%s 命中了 %s' % (template, hits.get(template)))

    def test_neighbour_texts_not_swallowed(self):
        for template in CARD_TEMPLATES.values():
            builder = _builder(template)
            for text in NEIGHBOUR_TEXTS:
                with self.subTest(template=template, text=text):
                    self.assertIsNone(builder(None, None, text, None),
                                      '%s 吞了近邻文本' % template)


class RunTests(unittest.TestCase):
    """若干张卡在真实局面下的可观察读数（run 返回 {'ok': …}）。"""

    def setUp(self):
        self.h = Harness()

    def test_t3476d_draws_t34_and_discounts(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'deck': ['t34_1942', '1005th_rifles']},
                                    'opp': {}})
        receipt = self.h.run_plan(actions, 'self', 't3476d')
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['drawn'], 't34_1942')
        drawn = [card for card in gs.players['self'].hand if card.card_id == 't34_1942']
        self.assertTrue(drawn)
        self.assertEqual(drawn[0].cost_delta, -2)
        # 反例：卡组里没有 T-34
        gs2, actions2 = self.h.setup({'self': {'cp': 3, 'deck': ['1005th_rifles']}, 'opp': {}})
        self.assertFalse(self.h.run_plan(actions2, 'self', 't3476d')['ok'])

    def test_rifle75_places_copy(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        source = self.h.put(gs, 'self', '75th_rifle_regiment', SUPPORT)
        receipt = self.h.run_plan(actions, 'self', '75th_rifle_regiment', target=source)
        self.assertTrue(receipt['ok'], receipt)
        copies = [card.card_id for card in gs.players['self'].support if card is not None]
        self.assertEqual(copies.count('75th_rifle_regiment'), 2, '本体 + 1 个复制')
        # 反例：支援阵线满
        gs2, actions2 = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        for _ in range(4):
            self.h.put(gs2, 'self', '1005th_rifles', SUPPORT)
        self.assertFalse(self.h.run_plan(actions2, 'self', '75th_rifle_regiment')['ok'])

    def test_second_front_removes_german_ground(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        victim = self.h.put(gs, 'opp', '102_grenadier', SUPPORT)
        self.assertEqual(FACTS.get('102_grenadier')['faction'], 'Germany')
        receipt = self.h.run_plan(actions, 'self', 'second_front', target=victim)
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['removed'], '102_grenadier')
        self.assertIn('102_grenadier', [card.card_id for card in gs.players['opp'].discard])
        self.assertTrue(getattr(gs, layer.LEDGER_KEY))
        # 反例：非德国单位
        gs2, actions2 = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        other = self.h.put(gs2, 'opp', '1005th_rifles', SUPPORT)
        self.assertFalse(self.h.run_plan(actions2, 'self', 'second_front',
                                         target=other)['ok'])

    def test_victory_garden_grants_deathrattle_to_usa_deck_units(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        usa = self.h.put(gs, 'self', '1005th_rifles', 'deck')   # Soviet ⇒ 不该被授予
        for card_id in FACTS.catalog.cards:
            if FACTS.get(card_id)['faction'] == 'USA' and FACTS.get(card_id)['type'] == 'infantry':
                target = self.h.put(gs, 'self', card_id, 'deck')
                break
        else:
            self.skipTest('卡池里没有美国步兵')
        receipt = self.h.run_plan(actions, 'self', 'victory_garden')
        self.assertTrue(receipt['ok'], receipt)
        self.assertGreaterEqual(receipt['count'], 1)
        store = getattr(gs, 'granted_deathrattles', {})
        self.assertIn(target.inst, store, '美国单位被挂上亡计')
        self.assertNotIn(usa.inst, store, '苏联单位不挂')

    def test_royal_marine_returns_to_deck_and_counts_as_naval(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        unit = self.h.put(gs, 'self', '40_royal_marine', SUPPORT)
        self.assertFalse(naval_rules.is_naval_card(gs.facts, '40_royal_marine'),
                         '夹具：本体本来不是海军')
        receipt = self.h.run_plan(actions, 'self', '40_royal_marine', target=unit)
        self.assertTrue(receipt['ok'], receipt)
        self.assertTrue(naval_rules.is_naval_instance(gs, unit), '算作是海军')
        self.assertIn(unit, gs.players['self'].deck)
        self.assertIs(gs.players['self'].deck[0], unit, '回到卡组顶')

    def test_grant_shapes_write_granted_deathrattles(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        target = self.h.put(gs, 'self', '1005th_rifles', SUPPORT)
        receipt = self.h.run_plan(actions, 'self', 'jungle_warfare', target=target)
        self.assertTrue(receipt['ok'], receipt)
        store = getattr(gs, 'granted_deathrattles', {})
        self.assertIn(target.inst, store, 'jungle_warfare 把引文亡计挂到目标上')
        self.assertTrue(store[target.inst])

    def test_every_run_returns_ok_dict(self):
        for card_id in CARD_TEMPLATES:
            with self.subTest(card_id=card_id):
                gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
                plan = el.compile_effect(_text(card_id), FACTS.get(card_id)['type'])
                receipt = plan['run'](actions, 'self')
                self.assertIsInstance(receipt, dict)
                self.assertIn('ok', receipt)


class DisciplineTests(unittest.TestCase):
    def test_never_constructs_cardfacts(self):
        tree = ast.parse(pathlib.Path(layer.__file__).read_text(encoding='utf-8'))
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'CardFacts']
        self.assertEqual(calls, [], '不得构造 CardFacts（性能纪律）')

    def test_no_play_of_cards(self):
        source = pathlib.Path(layer.__file__).read_text(encoding='utf-8')
        for forbidden in ('play_order(', 'play_counter(', 'actions.play('):
            self.assertNotIn(forbidden, source, '本层不得 play 牌：%s' % forbidden)


if __name__ == '__main__':
    unittest.main(verbosity=2)
