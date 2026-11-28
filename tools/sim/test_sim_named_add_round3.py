# -*- coding: utf-8 -*-
"""`named_add_round3` 的自测（共享任务 task-29）。

覆盖：4 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中／容量不足 ⇒ 零改动"；再钉住纪律：
  · 具名入场落点＝先前线后支援、容量不足整卡拒绝（不塞手牌）；
  · 「流亡」判定＝既有 `card_word_filters.matches_word`（R23：`exile` 字段）；
  · 「算作是海军」＝ `granted_keywords` 的 `naval`（既有 `naval_rules.is_naval_instance` 消费）；
  · `pzl_p_11` 已由既有 aura 实现 ⇒ 本层不重复扣费；
  · 代码里不得构造 `CardFacts()`（性能纪律，ast 断言）。

运行：`python -X utf8 tools/sim/test_sim_named_add_round3.py`
"""
import ast
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from deck import Deck  # noqa: E402
from facts import FRONTLINE, HAND, SUPPORT, CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import card_word_filters  # noqa: E402
import named_add_round3 as layer  # noqa: E402
import naval_rules  # noqa: E402
from named_add_round3 import (on_friendly_polish_air_destroyed,  # noqa: E402
                             run_pzl_p_11, run_semper_fi, run_uss_yorktown)

FACTS = CardFacts()
BUFFALO = 'brewster_f2a'
EXILE_CARD = next(card_id for card_id, raw in FACTS.catalog.cards.items()
                  if raw.get('exile'))
NON_EXILE_CARD = '1005th_rifles'
POLISH_AIR = 'hurricane_pl'          # Poland fighter
NON_POLISH_AIR = 'spitfire_mk_ia'    # Britain fighter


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
        if zone in (SUPPORT, FRONTLINE):
            gs.players[side].place(inst, zone)
        elif zone == HAND:
            gs.players[side].hand.append(inst)
        else:
            gs.players[side].discard.append(inst)
        return inst

    def log_lines(self, gs, kind=layer.LOG_KIND):
        return [row for row in gs.log if row and row[0] == kind]

    def snapshot(self, gs):
        out = {}
        for side, player in gs.players.items():
            out[side] = {
                'hand': [card.card_id for card in player.hand],
                'deck': [card.card_id for card in player.deck],
                'frontline': [unit.card_id if unit is not None else None
                              for unit in player.frontline],
                'support': [unit.card_id if unit is not None else None
                            for unit in player.support],
            }
        out['log'] = len(gs.log)
        return out


class UssYorktownTests(unittest.TestCase):
    """uss_yorktown：4 个 F2A 水牛加入战场，尽量前线。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_all_frontline_when_space(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        receipt = run_uss_yorktown(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['card'], BUFFALO, '按卡名查得 F2A 水牛')
        self.assertEqual(receipt['count'], 4)
        self.assertEqual(receipt['frontline'], 4, '前线有空 ⇒ 4 个都进前线')
        self.assertEqual(receipt['support'], 0)
        units = [unit for unit in gs.players['self'].frontline if unit is not None]
        self.assertEqual([unit.card_id for unit in units], [BUFFALO] * 4)
        self.assertTrue(all(unit.deployed_turn == gs.turn for unit in units))
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_spills_to_support(self):
        gs, actions = self.h.setup({'self': {'cp': 3,
                                             'frontline': ['1005th_rifles',
                                                           '102_grenadier',
                                                           '116th_infantry_regiment']},
                                    'opp': {}})
        receipt = run_uss_yorktown(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['frontline'], 2, '前线只剩 2 格')
        self.assertEqual(receipt['support'], 2, '溢出 2 个进支援阵线')

    def test_negative_capacity_insufficient(self):
        gs, actions = self.h.setup({'self': {'cp': 3,
                                             'frontline': ['1005th_rifles',
                                                           '102_grenadier',
                                                           '116th_infantry_regiment'],
                                             'support': ['1005th_rifles',
                                                         '102_grenadier',
                                                         '116th_infantry_regiment']},
                                    'opp': {}})
        before = self.h.snapshot(gs)
        receipt = run_uss_yorktown(actions, 'self')
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'capacity_insufficient')
        self.assertEqual(receipt['needed'], 4)
        self.assertEqual(receipt['free_frontline'] + receipt['free_support'], 3)
        self.assertEqual(self.h.snapshot(gs), before, '容量不足整卡拒绝、零改动')
        self.assertEqual(self.h.log_lines(gs), [])


class SemperFiTests(unittest.TestCase):
    """semper_fi：卡组顶 8 张里随机 4 张改卡号为第 22 陆战团并算作海军。"""

    def setUp(self):
        self.h = Harness()

    def _state(self, deck_size=8):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        for _ in range(deck_size):
            inst = gs.new_instance(NON_EXILE_CARD, 'self', 'deck')
            gs.players['self'].deck.append(inst)
        return gs, actions

    def test_positive_converts_four_and_grants_naval(self):
        gs, actions = self._state()
        receipt = run_semper_fi(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['count'], 4)
        self.assertEqual(receipt['to'], '22nd_marines')
        converted_ids = [row['inst'] for row in receipt['converted']]
        self.assertEqual(len(set(converted_ids)), 4, '4 张互不相同')
        by_inst = {inst.inst: inst for inst in gs.players['self'].deck}
        for inst_id in converted_ids:
            inst = by_inst[inst_id]
            self.assertEqual(inst.card_id, '22nd_marines', '原地改卡号')
            self.assertIn('naval', inst.granted_keywords, '算作是海军（granted_keywords）')
            self.assertTrue(naval_rules.is_naval_instance(gs, inst),
                            '既有 naval_rules 消费者读得到')
        self.assertEqual([card.card_id for card in gs.players['self'].deck].count(
            '22nd_marines'), 4, '卡组里 4 张被转换')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_positive_deterministic_pick(self):
        def picked():
            gs, actions = self._state()
            receipt = run_semper_fi(actions, 'self')
            return sorted(row['inst'] for row in receipt['converted'])
        self.assertEqual(picked(), picked(), '同种子 ⇒ 同一批被转换（引擎 RNG）')

    def test_negative_deck_too_small(self):
        gs, actions = self._state(deck_size=3)
        before = self.h.snapshot(gs)
        receipt = run_semper_fi(actions, 'self')
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'deck_too_small')
        self.assertEqual(receipt['have'], 3)
        self.assertEqual(self.h.snapshot(gs), before, '零改动')
        self.assertEqual(self.h.log_lines(gs), [])


class PzlP11Tests(unittest.TestCase):
    """pzl_p_11：手牌流亡牌 -1 花费（既有 aura 已实现，本层只门控＋读数）。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_aura_already_consumed(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['pzl_p_11']}, 'opp': {}})
        exile = self.h.put(gs, 'self', EXILE_CARD, HAND)
        other = self.h.put(gs, 'self', NON_EXILE_CARD, HAND)
        base = FACTS.get(EXILE_CARD)['cost']
        self.assertEqual(exile.current_cost(FACTS, gs=gs), base - 1,
                         '既有 aura 已把流亡手牌减 1 费')
        self.assertEqual(other.current_cost(FACTS, gs=gs), FACTS.get(NON_EXILE_CARD)['cost'],
                         '非流亡牌不受影响')
        receipt = run_pzl_p_11(actions, 'self')
        self.assertTrue(receipt['ok'], receipt)
        self.assertEqual(receipt['mode'], 'aura_already_consumed')
        self.assertEqual(receipt['count'], 1)
        self.assertEqual(receipt['affected'][0]['inst'], exile.inst)
        self.assertEqual(receipt['affected'][0]['current_cost'], base - 1)
        self.assertEqual(exile.current_cost(FACTS, gs=gs), base - 1,
                         '本层不重复扣费')
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_observer_not_on_board(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        card = self.h.put(gs, 'self', EXILE_CARD, HAND)
        before = card.current_cost(FACTS, gs=gs)
        receipt = run_pzl_p_11(actions, 'self')
        self.assertFalse(receipt['ok'])
        self.assertEqual(receipt['reason'], 'observer_not_on_board')
        self.assertEqual(card.current_cost(FACTS, gs=gs), before, '零改动')
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_no_exile_in_hand(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['pzl_p_11']}, 'opp': {}})
        self.h.put(gs, 'self', NON_EXILE_CARD, HAND)
        receipt = run_pzl_p_11(actions, 'self')
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['affected'], [], '没有流亡手牌 ⇒ 空清单')


class Pzl37OTests(unittest.TestCase):
    """pzl_37_o：友方波兰空军被消灭 ⇒ 随机 1 张波兰流亡牌加入手牌。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_adds_polish_exile_card(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        self.h.put(gs, 'self', 'pzl_37_o', SUPPORT)          # 观察者在本方场上
        victim = self.h.put(gs, 'self', POLISH_AIR, SUPPORT)  # 友方波兰空军
        self.assertEqual(FACTS.get(victim.card_id)['faction'], 'Poland')
        gs.players['self'].remove_from_board(victim)         # 死亡：已离场
        receipt = on_friendly_polish_air_destroyed(actions, 'self', victim)
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['ok'], receipt)
        added = receipt['added']
        self.assertEqual(FACTS.get(added)['faction'], 'Poland', '加的是波兰牌')
        self.assertTrue(FACTS.catalog.cards[added].get('exile'), '加的是流亡牌')
        self.assertEqual([card.card_id for card in gs.players['self'].hand], [added])
        self.assertEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_non_polish_or_non_air_victim(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['pzl_37_o']}, 'opp': {}})
        for card_id in (NON_POLISH_AIR, NON_EXILE_CARD):
            with self.subTest(victim=card_id):
                victim = gs.new_instance(card_id, 'self', 'discard')
                before = self.h.snapshot(gs)
                self.assertIsNone(on_friendly_polish_air_destroyed(actions, 'self', victim),
                                  '非波兰空军 ⇒ 不触发')
                self.assertEqual(self.h.snapshot(gs), before)

    def test_negative_no_observer_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 3}, 'opp': {}})
        victim = gs.new_instance(POLISH_AIR, 'self', 'discard')
        before = self.h.snapshot(gs)
        self.assertIsNone(on_friendly_polish_air_destroyed(actions, 'self', victim),
                          '观察者不在场 ⇒ None（自行门控）')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(self.h.log_lines(gs), [])


class DisciplineTests(unittest.TestCase):
    """跨界纪律：零 CardFacts、非法 side 零改动、流亡池缓存与既有口径一致。"""

    def setUp(self):
        self.h = Harness()

    def test_never_constructs_cardfacts(self):
        tree = ast.parse(pathlib.Path(layer.__file__).read_text(encoding='utf-8'))
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'CardFacts']
        self.assertEqual(calls, [], '不得构造 CardFacts（性能纪律）')

    def test_polish_exile_pool_uses_existing_word_judgement(self):
        pool = layer.polish_exile_pool(FACTS)
        self.assertTrue(pool, '卡池里有波兰流亡牌')
        for card_id in pool:
            self.assertEqual(FACTS.get(card_id)['faction'], 'Poland')
            self.assertTrue(card_word_filters.matches_word(FACTS, card_id, '流亡'))
        self.assertIs(pool, layer.polish_exile_pool(FACTS), '池子有模块级缓存')

    def test_invalid_side_zero_change(self):
        gs, actions = self.h.setup({'self': {'cp': 3, 'support': ['pzl_p_11']}, 'opp': {}})
        before = self.h.snapshot(gs)
        for entry, args in ((run_uss_yorktown, ('nobody',)),
                            (run_semper_fi, ('nobody',)),
                            (run_pzl_p_11, ('nobody',))):
            with self.subTest(entry=entry.__name__):
                receipt = entry(actions, *args)
                self.assertFalse(receipt['ok'])
                self.assertEqual(receipt['reason'], 'invalid_side_or_state')
        self.assertIsNone(on_friendly_polish_air_destroyed(actions, 'nobody', None))
        self.assertEqual(self.h.snapshot(gs), before)
        self.assertEqual(self.h.log_lines(gs), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
