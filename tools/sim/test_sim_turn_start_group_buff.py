"""Official 2e RMT turn-start gain versus the former permanent aura."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import auras
import effect_lang
from actions import Actions
from facts import CardFacts
from scenario import build_state
from triggers import RuleRegistry
from turn_flow import TurnFlow


class TurnStartGroupBuffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.text = cls.facts.get('2e_rmt')['effect']

    def arena(self, source_side='self'):
        ours = ['m6', '1er_bcp']
        theirs = ['m6']
        if source_side == 'self':
            ours.insert(0, '2e_rmt')
        else:
            theirs.insert(0, '2e_rmt')
        gs = build_state(self.facts, {'self': {'support': ours},
                                      'opp': {'support': theirs}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions, TurnFlow(gs, actions)

    def stats(self, gs, unit):
        row = unit.current_stats(self.facts, gs)
        return row['attack'], row['defense']

    def test_exact_text_compiles_as_trigger_and_not_as_aura(self):
        names = [plan['name'] for plan in effect_lang.compile_all(self.text)]
        self.assertEqual(names, ['turn_start_group_buff_non_french'])
        self.assertFalse(auras._compiled_auras(self.text))
        self.assertEqual(effect_lang.compile_effect(self.text, 'infantry')['name'],
                         'turn_start_group_buff_non_french')
        # The effect-level diagnostic strips terminal punctuation before
        # compiling individual clauses; it must still see the live landing.
        self.assertEqual(effect_lang.compile_effect(self.text.rstrip('。'), 'infantry')['name'],
                         'turn_start_group_buff_non_french')
        for text in ('使所有友方非法国单位获得 +1+1。',
                     '敌方回合开始时，使所有友方非法国单位获得 +1+1。',
                     '友方回合开始时，使所有友方非法国单位获得 +2+2。'):
            with self.subTest(text=text):
                self.assertNotIn('turn_start_group_buff_non_french',
                                 [plan['name'] for plan in effect_lang.compile_all(text)])

    def test_no_early_gain_then_only_friendly_non_french_gains(self):
        gs, _, flow = self.arena()
        own = gs.players['self'].support
        enemy = gs.players['opp'].support[0]
        self.assertEqual(self.stats(gs, own[1]), (7, 7), '回合开始前不能先当光环加成')
        self.assertEqual(self.stats(gs, own[2]), (3, 5))
        self.assertEqual(self.stats(gs, enemy), (7, 7))
        result = flow.begin('self', draw=False)
        self.assertEqual(self.stats(gs, own[1]), (8, 8))
        self.assertEqual(self.stats(gs, own[2]), (3, 5), '法国友方单位不能获得')
        self.assertEqual(self.stats(gs, enemy), (7, 7), '敌方单位不能获得')
        self.assertEqual(result['turn_start_board_triggers'][0]['template'],
                         'turn_start_group_buff_non_french')
        self.assertEqual(result['turn_start_board_triggers'][0]['result']['affected'],
                         [own[1].inst])

    def test_gain_stacks_and_survives_source_leaving(self):
        gs, _, flow = self.arena()
        source, target = gs.players['self'].support[:2]
        flow.begin('self', draw=False)
        flow.begin('self', draw=False)
        self.assertEqual(self.stats(gs, target), (9, 9), '每次回合开始各获得 +1+1')
        gs.players['self'].remove_from_board(source)
        source.move_to('discard')
        self.assertEqual(self.stats(gs, target), (9, 9), '已获得的数值不随来源离场消失')
        flow.begin('self', draw=False)
        self.assertEqual(self.stats(gs, target), (9, 9), '来源离场后不再触发')

    def test_enemy_source_only_acts_on_its_own_turn(self):
        gs, _, flow = self.arena(source_side='opp')
        ours = gs.players['self'].support[0]
        theirs = gs.players['opp'].support[1]
        flow.begin('self', draw=False)
        self.assertEqual(self.stats(gs, ours), (7, 7))
        self.assertEqual(self.stats(gs, theirs), (7, 7))
        flow.begin('opp', draw=False)
        self.assertEqual(self.stats(gs, ours), (7, 7))
        self.assertEqual(self.stats(gs, theirs), (8, 8))

    def test_same_initial_state_replays_identically(self):
        def play():
            gs, actions, flow = self.arena()
            first = flow.begin('self', draw=False)
            second = flow.begin('self', draw=False)
            target = gs.players['self'].support[1]
            return (self.stats(gs, target),
                    [(row['template'], row['result'])
                     for outcome in (first, second)
                     for row in outcome['turn_start_board_triggers']
                     if row['card_id'] == '2e_rmt'],
                    [(m.kind, getattr(m.inst, 'inst', None)) for m in actions.mutations
                     if m.kind == 'stat_delta'])
        self.assertEqual(play(), play())


if __name__ == '__main__':
    unittest.main()
