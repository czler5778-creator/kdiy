"""指令路径的溢出伤害回归（W-03 余量第一批，轮 132）。

三张真实卡此前被单句 `damage_any_unit` 模板吃掉 ⇒ **溢出子句静默丢失**（battery／arming_the_resistance
还被计数成"打出即结算"）。本轮整句模板接管：
  · `battery`「对 1 个单位造成 4 点伤害，溢出伤害转移到敌方总部。」
  · `arming_the_resistance`「对 1 个单位造成 5 点伤害。将等同于溢出伤害的“抵抗”加入敌方卡组。」
  · `firebomb`「对 1 个单位造成 5 点伤害，若剩余指挥点数不小于 2，随机将溢出的伤害分配至所有敌方目标。」

判据：真实入口 `Actions.play_order(target=...)`；溢出＝实际伤害 − 目标伤害前剩余防御力；溢出 0 时后置子句
不执行；firebomb 的"剩余指挥点数"＝当前指挥点 − 应付费用（扣费在 run 之后）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

CARDS = {'battery': 'order_damage_overflow_hq',
         'arming_the_resistance': 'order_damage_overflow_resistance',
         'firebomb': 'order_damage_overflow_random'}
WEAK = '102nd_rifles'      # 1/1
TANK = 't34_1942'          # 5/5


def play(card_id, *, target_defense_bonus=0, cp=30, seed=3):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': cp, 'hand': [card_id],
                                      'deck': ['production_order'] * 6},
                             'opp': {'cp': 10, 'support': [WEAK, WEAK],
                                     'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    actions.deck.rng = Rng(seed)
    target = gs.players['opp'].support[0]
    if target_defense_bonus:
        target.defense_delta += target_defense_bonus
    order = gs.players['self'].hand[0]
    result = actions.play_order('self', order, target=target)
    return gs, actions, target, result


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_three_cards_compile_to_overflow_templates(self):
        for card_id, template in CARDS.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                compiled = effect_lang.compile_effect(card['effect'], card['type'])
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], template)
                self.assertTrue(compiled.get('requires_target'))

    def test_receipt_marks_them_overflow_wired(self):
        report = rec.audit(self.facts)
        rows = {row['card_id']: row for row in report['rows']}
        for card_id in CARDS:
            self.assertEqual(rows[card_id]['state'], '溢出伤害已接线', card_id)


class BatteryTests(unittest.TestCase):
    def test_overflow_goes_to_enemy_hq(self):
        gs, actions, target, result = play('battery')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['defense_before'], 1)
        self.assertEqual(result['damage_dealt'], 4)
        self.assertEqual(result['overflow'], 3)
        self.assertEqual(result['hq_damage'], 3)
        self.assertEqual(gs.players['opp'].hq, 17)
        self.assertEqual(target.zone, 'discard')

    def test_no_overflow_when_target_survives(self):
        gs, actions, target, result = play('battery', target_defense_bonus=8)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['defense_before'], 9)
        self.assertEqual(result['overflow'], 0)
        self.assertNotIn('hq_damage', result)
        self.assertEqual(gs.players['opp'].hq, 20)
        self.assertEqual(target.damage, 4, '基础伤害照常结算')


class ResistanceTests(unittest.TestCase):
    def test_adds_resistance_cards_equal_to_overflow(self):
        gs, actions, target, result = play('arming_the_resistance')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['overflow'], 4)
        added = result['added']
        self.assertEqual(len(added['added']), 4, added)
        self.assertIs(added['ok'], True)
        names = [card.card_id for card in gs.players['opp'].deck]
        self.assertEqual(names.count('resistance_b'), 4, names)
        self.assertEqual(gs.players['opp'].hq, 20, '无总部伤害（本卡不转总部）')


class FirebombTests(unittest.TestCase):
    def test_random_distribution_when_enough_cp(self):
        gs, actions, target, result = play('firebomb', cp=30)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['remaining_cp'], 26, '当前 30 − 应付 4')
        self.assertTrue(result['condition'])
        self.assertEqual(result['overflow'], 4)
        distribution = result.get('random_distribution')
        self.assertIsNotNone(distribution, result)
        self.assertEqual(distribution['damage'], 4)
        self.assertEqual(distribution['assigned'] + distribution['unassigned'], 4)

    def test_no_distribution_when_cp_below_floor(self):
        gs, actions, target, result = play('firebomb', cp=5)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['remaining_cp'], 1, '当前 5 − 应付 4 = 1 < 2')
        self.assertFalse(result['condition'])
        self.assertNotIn('random_distribution', result)
        self.assertIn('overflow', result)

    def test_same_seed_replays_identically(self):
        readings = []
        for _ in range(2):
            gs, actions, target, result = play('firebomb', cp=30, seed=11)
            distribution = result.get('random_distribution') or {}
            readings.append((distribution.get('assigned'), distribution.get('sequence')))
        self.assertEqual(readings[0], readings[1])


class EdgeTests(unittest.TestCase):
    def test_missing_target_is_refused(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 30, 'hand': ['battery'],
                                          'deck': ['production_order'] * 6},
                                 'opp': {'cp': 10, 'support': [WEAK],
                                         'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        order = gs.players['self'].hand[0]
        result = actions.play_order('self', order)
        self.assertFalse(result['ok'])
        self.assertIn('目标', result['reason'])
        self.assertEqual(gs.players['self'].command_points, 30, '拒绝路径零改动（不扣费）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
