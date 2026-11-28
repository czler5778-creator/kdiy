"""轮 171 守卫：`hudson_mk_iii`——杀伤触发 + 临时词条（W-08 收尾，R42）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
from keywords import has_word
import event_hooks
import temporary_keywords

HUDSON = 'hudson_mk_iii'
PLAIN = '101_infantry_regiment'


class KillTempKeywordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, attacker_card):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                               'support': [attacker_card]},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': ['101_infantry_regiment']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_binds_to_kill_temp_template(self):
        text = (self.facts.get(HUDSON).get('effect') or '').strip()
        compiled = compile_effect(text, 'bomber')
        self.assertEqual(compiled['name'], 'kill_then_temporary_keyword')
        self.assertFalse(compiled['requires_target'], 'R41：自指（施放者自身），不是玩家选靶')

    def test_kill_grants_fury_until_turn_end(self):
        gs, actions = self._setup(HUDSON)
        attacker = next(i for i in gs.players['self'].units_on_board() if i.card_id == HUDSON)
        victim = next(i for i in gs.players['opp'].units_on_board())
        records = event_hooks.on_unit_killed(actions, attacker, victim)
        self.assertTrue(records, '杀伤触发应有记录')
        self.assertEqual(records[0]['template'], 'kill_then_temporary_keyword')
        self.assertTrue(records[0]['result']['ok'])
        self.assertTrue(has_word(self.facts, attacker, '奋战'), 'R42：奋战＝fury')
        self.assertEqual(temporary_keywords.active(attacker), [(gs.turn, 'fury')])
        attacker.expire_temporary_buffs(gs.turn)
        self.assertFalse(has_word(self.facts, attacker, '奋战'), '「直到回合结束」⇒ 到期消失')

    def test_unit_without_kill_clause_triggers_nothing(self):
        gs, actions = self._setup(PLAIN)
        attacker = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        victim = next(i for i in gs.players['opp'].units_on_board())
        records = event_hooks.on_unit_killed(actions, attacker, victim)
        self.assertEqual(records, [], '无杀伤触发牌文的单位不得触发（反例）')
        self.assertFalse(has_word(self.facts, attacker, '奋战'))

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(HUDSON)
            attacker = next(i for i in gs.players['self'].units_on_board() if i.card_id == HUDSON)
            victim = next(i for i in gs.players['opp'].units_on_board())
            event_hooks.on_unit_killed(actions, attacker, victim)
            snaps.append((has_word(self.facts, attacker, '奋战'),
                          tuple(temporary_keywords.active(attacker))))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
