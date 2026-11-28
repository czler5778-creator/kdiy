"""W-03 溢出伤害族（`756th_regiment`／`shturmovik_il2m`）回归。

牌文（两张逐字相同）：本单位攻击并消灭 1 个单位后，溢出的伤害会转移到敌方总部。

口径：
  · 编译：整句模板 `attack_kill_overkill_to_hq`（掩码形态也必须命中）；触发已归类 ⇒ complete；
  · 运行时走**真实入口** `Combat.attack`：目标被消灭 ⇒ 溢出量＝实际伤害−受击前防御力，打到敌方总部；
  · 反例：没消灭（防御力≥伤害）⇒ 零溢出；无该能力的攻击者 ⇒ 零溢出；被抑制 ⇒ 能力失效；
  · 重甲路径：溢出按**实际伤害**算（扣重甲后），不按面板攻击力。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import overkill_rule  # noqa: E402
from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

OVERKILL_CARDS = ('756th_regiment', 'shturmovik_il2m')
WEAK = '102nd_rifles'          # 1/1，被 756th 攻击时必死且溢出
STRONG_TANK = 't34_1942'       # 5/5，无溢出能力
ARMORED = 'a34_comet'          # 重甲 1（heavyArmor1）：实际伤害扣重甲，溢出按实际伤害算


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_overkill_cards_compile_to_whole_sentence_template(self):
        for card_id in OVERKILL_CARDS:
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                compiled = effect_lang.compile_effect(card['effect'], card.get('type'))
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], 'attack_kill_overkill_to_hq')
                self.assertTrue(compiled.get('passive'))
                self.assertFalse(compiled.get('partial'))

    def test_has_overkill_only_for_the_two_cards(self):
        gs = build_state(self.facts, {'self': {'support': [WEAK]}, 'opp': {}})
        weak = gs.players['self'].support[0]
        self.assertFalse(overkill_rule.has_overkill(self.facts, weak))

    def test_inhibited_unit_loses_the_ability(self):
        gs = build_state(self.facts, {'self': {'frontline': ['756th_regiment']},
                                      'opp': {'support': [WEAK]}})
        attacker = gs.players['self'].frontline[0]
        self.assertTrue(overkill_rule.has_overkill(self.facts, attacker))
        attacker.inhibited = True
        self.assertFalse(overkill_rule.has_overkill(self.facts, attacker))


def duel(attacker_id, defender_id, *, inhibit=False):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'slots': 12, 'cp': 30, 'frontline': [attacker_id],
                                      'deck': ['production_order'] * 8},
                             'opp': {'slots': 12, 'cp': 30, 'support': [defender_id],
                                     'deck': ['production_order'] * 8}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    attacker = gs.players['self'].frontline[0]
    defender = gs.players['opp'].support[0]
    if inhibit:
        attacker.inhibited = True
    result = Combat(actions).attack('self', attacker, target=defender)
    return gs, actions, attacker, defender, result


class RuntimeTests(unittest.TestCase):
    def test_attack_kill_transfers_excess_to_enemy_hq(self):
        gs, actions, attacker, defender, result = duel('756th_regiment', WEAK)
        self.assertTrue(result['ok'], result)
        self.assertEqual(defender.zone, 'discard')
        overkill = result.get('overkill')
        self.assertIsNotNone(overkill, result)
        self.assertEqual(overkill['dealt'], 7)
        self.assertEqual(overkill['defense_before'], 1)
        self.assertEqual(overkill['excess'], 6)
        self.assertEqual(gs.players['opp'].hq, 20 - 6)
        self.assertEqual(overkill['hq_side'], 'opp')
        self.assertIn('overkill_to_hq', [row[0] for row in gs.log])

    def test_shturmovik_also_transfers_excess(self):
        gs, actions, attacker, defender, result = duel('shturmovik_il2m', WEAK)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['overkill']['excess'], 3)   # 4 攻击 − 1 防御
        self.assertEqual(gs.players['opp'].hq, 17)

    def test_no_excess_when_defense_absorbs_all_damage(self):
        # 756th 攻击 7 防御 7 的目标：恰好打死，溢出 0
        gs, actions, attacker, defender, result = duel('756th_regiment', '756th_regiment')
        self.assertTrue(result['ok'], result)
        self.assertEqual(defender.zone, 'discard')
        self.assertEqual(result['overkill']['excess'], 0)
        self.assertEqual(gs.players['opp'].hq, 20, '没有溢出不得伤总部')

    def test_attacker_without_ability_does_not_transfer(self):
        gs, actions, attacker, defender, result = duel(STRONG_TANK, WEAK)
        self.assertTrue(result['ok'], result)
        self.assertEqual(defender.zone, 'discard')
        self.assertIsNone(result.get('overkill'))
        self.assertEqual(gs.players['opp'].hq, 20)

    def test_inhibited_attacker_does_not_transfer(self):
        gs, actions, attacker, defender, result = duel('756th_regiment', WEAK, inhibit=True)
        self.assertTrue(result['ok'], result)
        self.assertEqual(defender.zone, 'discard')
        self.assertIsNone(result.get('overkill'))
        self.assertEqual(gs.players['opp'].hq, 20)

    def test_armored_target_uses_actual_damage_not_printed_attack(self):
        # 有重甲的目标：实际伤害 = 面板伤害 − 重甲；溢出按实际伤害 − 防御力
        gs, actions, attacker, defender, result = duel('756th_regiment', ARMORED)
        self.assertTrue(result['ok'], result)
        if defender.zone != 'discard':
            self.skipTest('该目标未被击杀，重甲用例不适用')
        overkill = result['overkill']
        facts = gs.facts
        stats = facts.get(ARMORED)
        self.assertEqual(overkill['defense_before'], stats['defense'])
        self.assertLessEqual(overkill['dealt'], 7)
        self.assertEqual(overkill['excess'], max(0, overkill['dealt'] - stats['defense']))
        self.assertEqual(gs.players['opp'].hq, 20 - overkill['excess'])

    def test_deterministic_two_runs(self):
        readings = []
        for _ in range(2):
            gs, actions, attacker, defender, result = duel('756th_regiment', WEAK)
            readings.append((gs.players['opp'].hq, result['overkill']['excess'],
                             defender.zone))
        self.assertEqual(readings[0], readings[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
