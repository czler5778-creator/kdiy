"""攻击时三类「伤害修正／追加」回归（W-05 第三批，轮 126）。

三张真实卡：`katyusha`（额外 0-1 伤害）／`panther_d`（伤害也施加敌方总部）／
`3_7_inch_mountain_howitzer`（被攻击目标左侧所有敌方目标各吃等量伤害）。
判据：真实入口 `Combat.attack` 结算；0-1 走种子化 RNG（裁定 R2，同种子可复现）；量＝对主目标**实际伤害**；
被抑制失效；普通单位不受影响。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from randomness import Rng  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

CARDS = {
    'attack_extra_damage_roll': 'katyusha',
    'attack_damage_also_to_enemy_hq': 'panther_d',
    'attack_left_targets_splash': '3_7_inch_mountain_howitzer',
}
TANK = 't34_1942'          # 5/5
WEAK = '102nd_rifles'      # 1/1
TANK2 = 't34_1942'


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_three_cards_compile_to_attack_time_markers(self):
        for template, card_id in CARDS.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                compiled = effect_lang.compile_effect(card['effect'], card.get('type'))
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], template)
                self.assertTrue(compiled.get('passive'))
                self.assertFalse(compiled.get('partial'))


def make(attacker_card, opp_support=(TANK,), *, bonus=0, target_index=0,
         target_defense_bonus=0, inhibit=False, seed=0):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': 30, 'frontline': [attacker_card],
                                      'deck': ['production_order'] * 6},
                             'opp': {'cp': 30, 'support': list(opp_support),
                                     'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    actions.deck.rng = Rng(seed)
    attacker = gs.players['self'].frontline[0]
    if bonus:
        attacker.attack_delta += bonus
    if inhibit:
        attacker.inhibited = True
    target = gs.players['opp'].support[target_index]
    if target_defense_bonus:
        target.defense_delta += target_defense_bonus
    result = Combat(actions).attack('self', attacker, target=target)
    return gs, actions, attacker, target, result


class KatyushaTests(unittest.TestCase):
    def test_extra_damage_is_zero_or_one_and_reported(self):
        for seed in (0, 1, 2, 3):
            with self.subTest(seed=seed):
                gs, actions, attacker, target, result = make('katyusha', bonus=2, seed=seed)
                self.assertTrue(result['ok'], result)
                self.assertIn('extra_attack_damage', result)
                rolled = result['extra_attack_damage']['rolled']
                self.assertIn(rolled, (0, 1))
                self.assertEqual(result['damage'],
                                 attacker.current_stats(gs.facts, gs)['attack'],
                                 '基础伤害仍是面板攻击力')
                self.assertEqual(result['damage_dealt'], 3 + rolled,
                                 '对主目标实际伤害＝基础 3 ＋ 额外 0/1')

    def test_same_seed_replays_identically(self):
        readings = []
        for _ in range(2):
            gs, actions, attacker, target, result = make('katyusha', bonus=2, seed=7)
            readings.append((result['extra_attack_damage']['rolled'],
                             result['damage_dealt']))
        self.assertEqual(readings[0], readings[1])

    def test_inhibited_attacker_has_no_extra(self):
        gs, actions, attacker, target, result = make('katyusha', bonus=2, inhibit=True)
        self.assertTrue(result['ok'], result)
        self.assertNotIn('extra_attack_damage', result)


class PantherDTests(unittest.TestCase):
    def test_damage_also_hits_enemy_hq(self):
        gs, actions, attacker, target, result = make('panther_d')
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.zone, 'discard')
        self.assertEqual(result['hq_splash']['hq_damage'], result['damage_dealt'])
        self.assertEqual(gs.players['opp'].hq, 20 - result['damage_dealt'])

    def test_extra_hq_damage_matches_actual_not_printed(self):
        # 目标防御 9（基础 5 + 4）：本次攻击 7 点、目标存活 ⇒ 总部仍吃**实际 7**（不是面板之外的猜测）
        gs, actions, attacker, target, result = make('panther_d',
                                                    target_defense_bonus=4)
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.zone, 'support', '7 < 9 ⇒ 目标存活，用于核对"实际伤害"口径')
        self.assertEqual(result['damage_dealt'], 7)
        self.assertEqual(result['hq_splash']['hq_damage'], 7)
        self.assertEqual(gs.players['opp'].hq, 13)


class HowitzerTests(unittest.TestCase):
    def test_left_enemy_units_take_equal_damage(self):
        gs, actions, attacker, target, result = make(
            '3_7_inch_mountain_howitzer',
            opp_support=(WEAK, TANK, WEAK), bonus=3, target_index=1)
        self.assertTrue(result['ok'], result)
        splash = result.get('left_splash')
        self.assertIsNotNone(splash, result)
        self.assertEqual(splash['index'], 1)
        self.assertEqual(len(splash['hits']), 1, '索引 1 左侧只有索引 0 一个目标')
        left = gs.find(splash['hits'][0]['target'])
        self.assertEqual(left.zone, 'discard', '左侧 1/1 单位应被等量伤害消灭')
        right = gs.players['opp'].support[2]
        self.assertEqual(right.damage, 0, '右侧目标不受影响')
        self.assertEqual(splash['hits'][0]['damage'], result['damage_dealt'])

    def test_no_left_target_yields_empty_hits(self):
        gs, actions, attacker, target, result = make(
            '3_7_inch_mountain_howitzer', opp_support=(TANK,), bonus=3)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result.get('left_splash')['hits'], [])


class ControlTests(unittest.TestCase):
    def test_plain_unit_gets_no_attack_time_faces(self):
        gs, actions, attacker, target, result = make(TANK2)
        self.assertTrue(result['ok'], result)
        for key in ('extra_attack_damage', 'hq_splash', 'left_splash'):
            self.assertNotIn(key, result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
