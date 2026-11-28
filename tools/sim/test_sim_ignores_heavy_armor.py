"""`stug_iiig`「Damage from this unit ignores Heavy Armor.」（goal 轮 93）。

规则：**该单位造成的**对战伤害跳过重甲减免（只影响它造成的伤害，不影响它受到的）。
实现：`static_rule_faces.ignores_heavy_armor` 按**伤害来源**判定；`combat.py` 的主攻击与反击/伏击两处减免点各加一次判定。
正反例：同一重甲目标（`a34_comet` heavyArmor1）被 `stug_iiig` 攻击 ⇒ 全额；被普通单位攻击 ⇒ 减 1。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
from effect_lang import compile_effect
import static_rule_faces

ATTACKER = 'stug_iiig'
PLAIN = '101_infantry_regiment'
ARMORED = 'a34_comet'          # heavyArmor1


class IgnoresHeavyArmorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _battle(self, attacker_id, attacker_attack=None):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 4,
                                               'frontline': [attacker_id]},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 4,
                                              'frontline': [ARMORED]}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == attacker_id)
        if attacker_attack is not None:
            attacker.attack_delta = attacker_attack
        defender = next(i for i in gs.players['opp'].units_on_board()
                        if i.card_id == ARMORED)
        result = Combat(actions).attack('self', attacker, target=defender)
        return gs, attacker, defender, result

    def test_card_compiles_to_the_static_rule_binding(self):
        compiled = compile_effect('本单位的伤害无视重甲。', 'tank')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'static_rule_passthrough')
        self.assertEqual(compiled['rule_owner'], ATTACKER)

    def test_helper_reads_the_source(self):
        gs, attacker, defender, _res = self._battle(ATTACKER)
        self.assertTrue(static_rule_faces.ignores_heavy_armor(gs, attacker))
        self.assertFalse(static_rule_faces.ignores_heavy_armor(gs, defender))

    def test_stug_ignores_armor_on_attack(self):
        """正例：stug_iiig（3 攻）打重甲 1 的目标 ⇒ 全额 3 点，且回执记 `armor_ignored_by`。"""
        gs, attacker, defender, result = self._battle(ATTACKER)
        self.assertTrue(result['ok'], result)
        self.assertEqual(defender.damage, attacker.current_stats(gs.facts)['attack'],
                         '重甲应被无视（否则会少 1 点）')
        self.assertEqual(result.get('armor_ignored_by'), attacker.inst)

    def test_plain_unit_has_armor_applied(self):
        """反例：普通单位打同一目标 ⇒ 伤害被重甲减 1。"""
        gs, attacker, defender, result = self._battle(PLAIN)
        self.assertTrue(result['ok'], result)
        self.assertEqual(defender.damage, attacker.current_stats(gs.facts)['attack'] - 1,
                         '普通单位的伤害应被重甲减 1')
        self.assertNotIn('armor_ignored_by', result)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, attacker, defender, result = self._battle(ATTACKER)
            snaps.append((defender.damage, result.get('armor_ignored_by')))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
