# -*- coding: utf-8 -*-
"""`trigger_family_round3` 的自测（共享任务 task-15）。

覆盖：5 张卡 × 1 正例 + 1 反例；另加 ≥2 条"未命中 ⇒ 零改动"；再钉住两条纪律：
  · **观察者自行门控**（该卡不在场时入口返回 None 且零改动——上一批缺门控造成集成回归的教训）；
  · **命中才写一行 gs.log**、未命中不写 log、不 play 牌（本测试直接调函数）。

运行：`python -X utf8 tools/sim/test_sim_trigger_family_round3.py`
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

import trigger_family_round3 as layer  # noqa: E402
from trigger_family_round3 import (on_card_discarded, on_damage_dealt,  # noqa: E402
                                   on_enemy_unit_pinned, on_order_used,
                                   on_turn_end, on_weather_used)
import weather_cards  # noqa: E402

FACTS = CardFacts()
BRITISH_ORDER = 'air_power'            # type=order, faction=Britain
JAPAN_ORDER = 'blade_of_the_samurai'   # type=order, faction=Japan
RAIN_CARD = next(card['id'] for card in weather_cards.all_weather_cards()
                 if card['direction'] == 'mist')
GALE_CARD = next(card['id'] for card in weather_cards.all_weather_cards()
                 if card['direction'] == 'gale')
BLUE_SKY_CARD = next(card['id'] for card in weather_cards.all_weather_cards()
                     if card['direction'] == 'blue_sky')


class Harness:
    def __init__(self, seed=7):
        self.seed = seed

    def setup(self, spec):
        gs = build_state(FACTS, spec)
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
            if inst is not None and inst.card_id == card_id:
                return inst
        raise AssertionError('场上没有 %s' % card_id)

    def attack(self, gs, inst):
        stats = inst.current_stats(FACTS, gs)
        return stats['attack'] if isinstance(stats, dict) else stats[0]

    def hand_ids(self, gs, side):
        return [card.card_id for card in gs.players[side].hand]

    def log_lines(self, gs, kind=layer.LOG_KIND):
        return [row for row in gs.log if row and row[0] == kind]

    def snapshot(self, gs):
        """粗粒度局面指纹：手牌／面板／压制/抑制／伤害／log 条数。"""
        out = {}
        for side, player in gs.players.items():
            out[side] = {
                'hand': [card.card_id for card in player.hand],
                'board': [(unit.card_id, self.attack(gs, unit), unit.suppressed,
                           unit.inhibited, unit.damage) if unit is not None else None
                          for unit in list(player.frontline) + list(player.support)],
                'hq': player.hq,
            }
        out['log'] = len(gs.log)
        out['marks'] = dict(getattr(gs, layer.MARK_ATTR, {}) or {})
        return out


class OrderUsedTests(unittest.TestCase):
    """crusader_mk_ii：友方使用英国指令时抽 1 张。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_draws_one(self):
        gs, actions = self.h.setup({'self': {'support': ['crusader_mk_ii'],
                                            'deck': ['1005th_rifles'] * 3}, 'opp': {}})
        order = self.h.put(gs, 'self', BRITISH_ORDER, DISCARD)
        before = len(gs.players['self'].hand)
        receipt = on_order_used(actions, 'self', order)
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['fired'])
        self.assertEqual(len(gs.players['self'].hand), before + 1, '抽 1 张牌')
        self.assertEqual(len(self.h.log_lines(gs)), 1, '命中只写一行 log')
        self.assertIn('order_used', self.h.log_lines(gs)[0])

    def test_negative_non_british_order(self):
        gs, actions = self.h.setup({'self': {'support': ['crusader_mk_ii'],
                                            'deck': ['1005th_rifles'] * 3}, 'opp': {}})
        order = self.h.put(gs, 'self', JAPAN_ORDER, DISCARD)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_order_used(actions, 'self', order))
        self.assertEqual(self.h.snapshot(gs), before, '非英国指令 ⇒ 零改动')

    def test_negative_order_owned_by_enemy(self):
        gs, actions = self.h.setup({'self': {'support': ['crusader_mk_ii'],
                                            'deck': ['1005th_rifles'] * 3}, 'opp': {}})
        order = self.h.put(gs, 'opp', BRITISH_ORDER, DISCARD)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_order_used(actions, 'self', order))
        self.assertEqual(self.h.snapshot(gs), before, '敌方使用的指令不触发（友方使用才触发）')

    def test_no_observer_zero_change(self):
        gs, actions = self.h.setup({'self': {'support': ['1005th_rifles'],
                                            'deck': ['102_grenadier'] * 3}, 'opp': {}})
        order = self.h.put(gs, 'self', BRITISH_ORDER, DISCARD)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_order_used(actions, 'self', order),
                          '观察者不在场 ⇒ None（自行门控，不依赖调用方）')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(self.h.log_lines(gs), [], '未命中不写 log')


class CardDiscardedTests(unittest.TestCase):
    """b5n_kate：友方弃 1 张牌时，对所有敌方目标造成 1 点伤害。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_damages_enemies(self):
        gs, actions = self.h.setup({'self': {'support': ['b5n_kate']},
                                    'opp': {'support': ['1005th_rifles', '102_grenadier']}})
        discarded = self.h.put(gs, 'self', '1005th_rifles', HAND)
        gs.players['self'].hand.remove(discarded)
        gs.players['self'].discard.append(discarded)
        receipt = on_card_discarded(actions, 'self', discarded)
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['fired'])
        self.assertEqual([unit.damage for unit in gs.players['opp'].support if unit],
                         [1, 1], '所有敌方单位各 1 点伤害')
        self.assertGreaterEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_enemy_card_discarded(self):
        gs, actions = self.h.setup({'self': {'support': ['b5n_kate']},
                                    'opp': {'support': ['1005th_rifles']}})
        enemy_card = self.h.put(gs, 'opp', '102_grenadier', DISCARD)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_card_discarded(actions, 'self', enemy_card))
        self.assertEqual(self.h.snapshot(gs), before, '敌方弃牌不触发（友方弃牌才触发）')

    def test_no_observer_zero_change(self):
        gs, actions = self.h.setup({'self': {'support': ['1005th_rifles']},
                                    'opp': {'support': ['102_grenadier']}})
        discarded = self.h.put(gs, 'self', '102_grenadier', DISCARD)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_card_discarded(actions, 'self', discarded))
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(gs.players['opp'].support[0].damage, 0)


class DamageDealtTests(unittest.TestCase):
    """b4_203mm_howitzer：受到本单位伤害的单位 -3 攻击力，直到回合结束。"""

    def setUp(self):
        self.h = Harness()

    def _state(self):
        gs, actions = self.h.setup({'self': {'support': ['b4_203mm_howitzer']},
                                    'opp': {'support': ['1005th_rifles']}})
        return gs, actions, self.h.unit(gs, 'self', 'b4_203mm_howitzer'), \
            self.h.unit(gs, 'opp', '1005th_rifles')

    def test_positive_minus_three_until_turn_end(self):
        gs, actions, source, victim = self._state()
        base = self.h.attack(gs, victim)
        receipt = on_damage_dealt(actions, source, victim, 2)
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['fired'])
        self.assertEqual(victim.attack_delta, -3)
        self.assertEqual(self.h.attack(gs, victim), base - 3, '面板攻击力 -3')
        # 同一回合重复命中：不叠加，只刷新到期
        repeat = on_damage_dealt(actions, source, victim, 1)
        self.assertTrue(repeat['repeated'])
        self.assertEqual(victim.attack_delta, -3, '同回合不叠加')
        # 回合结束撤回
        reverted = on_turn_end(actions)
        self.assertEqual(len(reverted), 1)
        self.assertEqual(victim.attack_delta, 0)
        self.assertEqual(self.h.attack(gs, victim), base, '到期恢复原面板')

    def test_negative_damage_from_other_source(self):
        gs, actions = self.h.setup({'self': {'support': ['b4_203mm_howitzer',
                                                         '1005th_rifles']},
                                    'opp': {'support': ['102_grenadier']}})
        other = self.h.unit(gs, 'self', '1005th_rifles')
        victim = self.h.unit(gs, 'opp', '102_grenadier')
        before = self.h.snapshot(gs)
        self.assertIsNone(on_damage_dealt(actions, other, victim, 2),
                          '只要「本单位」造成的伤害，别的来源不触发')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')

    def test_negative_friendly_victim_or_zero_amount(self):
        gs, actions, source, victim = self._state()
        friendly = source
        self.assertIsNone(on_damage_dealt(actions, source, friendly, 2), '友方不触发')
        self.assertIsNone(on_damage_dealt(actions, source, victim, 0), 'amount=0 不触发')
        self.assertEqual(victim.attack_delta, 0)
        self.assertEqual(self.h.log_lines(gs), [])

    def test_negative_source_not_on_board(self):
        gs, actions, source, victim = self._state()
        gs.players['self'].remove_from_board(source)
        self.assertIsNone(on_damage_dealt(actions, source, victim, 2),
                          '本体离场 ⇒ 不触发（自行门控）')
        self.assertEqual(victim.attack_delta, 0)


class WeatherUsedTests(unittest.TestCase):
    """16th_infantry_brigade_vet：友方使用降雨/风暴牌后，所有友方单位 +2+2。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_rain_and_gale(self):
        for weather_card in (RAIN_CARD, GALE_CARD):
            with self.subTest(weather=weather_card):
                gs, actions = self.h.setup({'self': {'support': ['16th_infantry_brigade_vet',
                                                                 '1005th_rifles']}, 'opp': {}})
                weather = self.h.put(gs, 'self', weather_card, HAND)
                watcher = self.h.unit(gs, 'self', '16th_infantry_brigade_vet')
                peer = self.h.unit(gs, 'self', '1005th_rifles')
                before = (watcher.attack_delta, watcher.defense_delta,
                          peer.attack_delta, peer.defense_delta)
                receipt = on_weather_used(actions, 'self', weather)
                self.assertIsNotNone(receipt)
                self.assertTrue(receipt['fired'])
                self.assertIn(receipt['direction'], ('mist', 'gale'))
                self.assertEqual(watcher.attack_delta, before[0] + 2)
                self.assertEqual(watcher.defense_delta, before[1] + 2)
                self.assertEqual(peer.attack_delta, before[2] + 2)
                self.assertEqual(peer.defense_delta, before[3] + 2)
                self.assertGreaterEqual(len(self.h.log_lines(gs)), 1)

    def test_negative_clear_sky_weather(self):
        gs, actions = self.h.setup({'self': {'support': ['16th_infantry_brigade_vet']},
                                    'opp': {}})
        weather = self.h.put(gs, 'self', BLUE_SKY_CARD, HAND)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_weather_used(actions, 'self', weather),
                          '晴天牌不触发（只有降雨/风暴）')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')

    def test_negative_non_weather_card(self):
        gs, actions = self.h.setup({'self': {'support': ['16th_infantry_brigade_vet']},
                                    'opp': {}})
        plain = self.h.put(gs, 'self', '1005th_rifles', HAND)
        self.assertIsNone(on_weather_used(actions, 'self', plain))
        self.assertEqual(self.h.log_lines(gs), [])


class EnemyUnitPinnedTests(unittest.TestCase):
    """cromwell_mk_iv：敌方单位被压制时，将其抑制。"""

    def setUp(self):
        self.h = Harness()

    def test_positive_inhibits_pinned_enemy(self):
        gs, actions = self.h.setup({'self': {'support': ['cromwell_mk_iv']},
                                    'opp': {'support': ['1005th_rifles']}})
        victim = self.h.unit(gs, 'opp', '1005th_rifles')
        victim.pin(gs)
        self.assertTrue(victim.suppressed, '夹具：敌方单位已被压制')
        # 轮 323 集成：`facts.Instance.pin` 已接生产派发点 ⇒ pin 之后可能已经自动抑制过一次。
        # 本用例仍验证"手动调用"的入口语义（fired/inhibited），不假设未触发。
        receipt = on_enemy_unit_pinned(actions, 'self', victim)
        self.assertIsNotNone(receipt)
        self.assertTrue(receipt['fired'])
        self.assertTrue(victim.inhibited, '被抑制')
        self.assertTrue(receipt['inhibited'])
        # 集成后：pin 自动派发 + 本用例手动调用 ⇒ 至少 2 行
        self.assertGreaterEqual(len(self.h.log_lines(gs)), 2)

    def test_negative_unpinned_enemy(self):
        gs, actions = self.h.setup({'self': {'support': ['cromwell_mk_iv']},
                                    'opp': {'support': ['1005th_rifles']}})
        victim = self.h.unit(gs, 'opp', '1005th_rifles')
        before = self.h.snapshot(gs)
        self.assertIsNone(on_enemy_unit_pinned(actions, 'self', victim),
                          '没被压制 ⇒ 不触发')
        self.assertFalse(victim.inhibited)
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')

    def test_negative_friendly_pinned_unit(self):
        gs, actions = self.h.setup({'self': {'support': ['cromwell_mk_iv',
                                                         '1005th_rifles']}, 'opp': {}})
        friendly = self.h.unit(gs, 'self', '1005th_rifles')
        friendly.pin(gs)
        self.assertIsNone(on_enemy_unit_pinned(actions, 'self', friendly),
                          '只对敌方单位')
        self.assertFalse(friendly.inhibited)

    def test_no_observer_zero_change(self):
        gs, actions = self.h.setup({'self': {'support': ['1005th_rifles']},
                                    'opp': {'support': ['102_grenadier']}})
        victim = self.h.unit(gs, 'opp', '102_grenadier')
        victim.pin(gs)
        before = self.h.snapshot(gs)
        self.assertIsNone(on_enemy_unit_pinned(actions, 'self', victim))
        self.assertFalse(victim.inhibited, '没有 cromwell 在场 ⇒ 不抑制')
        self.assertEqual(self.h.snapshot(gs), before, '未命中零改动')
        self.assertEqual(self.h.log_lines(gs), [])


class DisciplineTests(unittest.TestCase):
    """跨界纪律：多份观察者各自触发、不回写别家字段、到期撤回只动自己的量。"""

    def setUp(self):
        self.h = Harness()

    def test_two_copies_each_trigger(self):
        gs, actions = self.h.setup({'self': {'support': ['crusader_mk_ii',
                                                         'crusader_mk_ii'],
                                            'deck': ['1005th_rifles'] * 4}, 'opp': {}})
        order = self.h.put(gs, 'self', BRITISH_ORDER, DISCARD)
        before = len(gs.players['self'].hand)
        receipt = on_order_used(actions, 'self', order)
        self.assertEqual(len(receipt['observers']), 2)
        self.assertEqual(len(gs.players['self'].hand), before + 2, '两份各抽 1')
        self.assertEqual(len(self.h.log_lines(gs)), 2)

    def test_b4_expire_only_reverts_own_marks(self):
        gs, actions = self.h.setup({'self': {'support': ['b4_203mm_howitzer']},
                                    'opp': {'support': ['1005th_rifles']}})
        source = self.h.unit(gs, 'self', 'b4_203mm_howitzer')
        victim = self.h.unit(gs, 'opp', '1005th_rifles')
        victim.attack_delta += 1                     # 别的层给的 +1，不许被撤掉
        on_damage_dealt(actions, source, victim, 3)
        self.assertEqual(victim.attack_delta, -2)
        reverted = on_turn_end(actions)
        self.assertEqual(reverted[0]['reverted'], -3)
        self.assertEqual(victim.attack_delta, 1, '只撤回本层写的 -3')
        self.assertEqual(on_turn_end(actions), [], '重复调用无到期项 ⇒ 空')


if __name__ == '__main__':
    unittest.main(verbosity=2)
