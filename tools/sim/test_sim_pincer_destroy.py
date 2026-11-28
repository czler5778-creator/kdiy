"""`2nd_para_c`「钳击：消灭受到本单位对战伤害的单位。」的正反用例（ITEM-0091，goal 第 29 批）。

机制：编译成包装模板 `pincer_ability_marker`（内层 `destroy_damaged_by_self`）；
消费点＝`suppress_passives.on_damage`（与「压制受到本单位伤害的单位。」同一点），
**钳击未生效时不消费**（`_source_text` 对包装要求 `pincer_rules.active`）。

证明：①**配对生效**时，被本单位造成对战伤害的单位被**消灭**（高防目标只吃 1 点却离场）；
②**未配对**时同一目标只掉 1 点、**留在场上**（门控真的生效，不是无条件消灭）；
③被抑制的单位不消费（与既有被动同口径）；④编译侧是带门控的包装且内层正确。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state
from damage import damage_unit

import pincer_rules

SOURCE = '2nd_para_c'
PARTNER = 'irish_guards'
# 高防目标：1 点伤害不会因数值致死 ⇒ "离场"只能来自被动消灭
TOUGH = 'tiger_ih'


class PincerDestroyDamagedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': [SOURCE, PARTNER]},
                                      'opp': {'cp': 30, 'support': [TOUGH, '554th_rifle_regiment']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        source = next(i for i in gs.players['self'].units_on_board() if i.card_id == SOURCE)
        partner = next(i for i in gs.players['self'].units_on_board() if i.card_id == PARTNER)
        victim = next(i for i in gs.players['opp'].units_on_board() if i.card_id == TOUGH)
        return gs, actions, source, partner, victim

    def test_compiles_to_a_gated_wrapper_with_the_inner_template(self):
        row = self.facts.get(SOURCE)
        compiled = compile_effect(row['effect'].strip(), row['type'])
        self.assertEqual(compiled['name'], 'pincer_ability_marker')
        self.assertEqual(compiled['inner'], 'destroy_damaged_by_self')
        self.assertTrue(compiled['pincer_gated'])

    def test_linked_pincer_destroys_the_damaged_unit(self):
        gs, actions, source, partner, victim = self._setup()
        ok, why = pincer_rules.link(gs, source, partner)
        self.assertTrue(ok, why)
        self.assertTrue(pincer_rules.active(gs, source))
        damage_unit(actions, victim, 1, source_inst=source)
        self.assertNotIn(victim.zone, ('support', 'frontline'),
                         '配对生效时，被本单位伤害的单位应被消灭')

    def test_without_link_the_victim_survives(self):
        gs, actions, source, _partner, victim = self._setup()
        self.assertFalse(pincer_rules.active(gs, source))
        damage_unit(actions, victim, 1, source_inst=source)
        self.assertIn(victim.zone, ('support', 'frontline'),
                      '钳击未生效 ⇒ 不得消灭（只掉 1 点）')
        self.assertEqual(victim.damage, 1)

    def test_inhibited_source_does_not_consume(self):
        gs, actions, source, partner, victim = self._setup()
        pincer_rules.link(gs, source, partner)
        source.inhibited = True
        damage_unit(actions, victim, 1, source_inst=source)
        self.assertIn(victim.zone, ('support', 'frontline'),
                      '被抑制的被动一律不消费（与既有被动同口径）')


if __name__ == '__main__':
    unittest.main(verbosity=2)
