"""轮 169 守卫：亡计条件 `enemy_hand_has_revealed`（R44 明牌账本）＋ `7th_recon` 运行时。

`7th_recon`「亡计：若敌方手中有明牌，抽 1 张牌。」此前条件被丢弃（半执行）；本轮给
`condition_slot` 新增条件种类 `enemy_hand_has_revealed`（求值读 `revealed_intel_bridge` = R44 账本），
并放行到亡计分发层（`death_clause.MODELED_DEATH_CONDITIONS`）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from damage import damage_unit
from facts import CardFacts
from scenario import build_state
import condition_slot
import death_clause
import revealed_state


class DeathConditionRevealedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 8,
                                               'support': ['7th_recon']},
                                      'opp': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 8,
                                              'hand': ['radar', 'sincerely_yours']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_condition_parses_and_is_allowed_in_death(self):
        condition = condition_slot.parse_condition('若敌方手中有明牌')
        self.assertIsNotNone(condition)
        self.assertEqual(condition.kind, 'enemy_hand_has_revealed')
        self.assertIn('enemy_hand_has_revealed', death_clause.MODELED_DEATH_CONDITIONS)
        plan = death_clause.death_plan('7th_recon', (self.facts.get('7th_recon').get('effect') or '').strip())
        self.assertTrue(plan['supported'], plan)
        self.assertEqual(plan['steps'][0]['condition'].kind, 'enemy_hand_has_revealed')

    def test_deathrattle_draws_when_enemy_holds_revealed_card(self):
        gs, actions = self._setup()
        revealed_state.reveal(gs, gs.players['opp'].hand[0])
        recon = next(i for i in gs.players['self'].units_on_board() if i.card_id == '7th_recon')
        deck_before = len(gs.players['self'].deck)
        damage_unit(actions, recon, 99, source='测试')
        actions.drain_events()
        self.assertEqual(len(gs.players['self'].deck), deck_before - 1, '有明牌 ⇒ 抽 1 张')
        self.assertTrue(any(row[0] == 'death_effect' for row in gs.log if len(row) > 2),
                        '亡计效果应有 death_effect 回执行')

    def test_deathrattle_does_not_draw_without_revealed(self):
        gs, actions = self._setup()
        recon = next(i for i in gs.players['self'].units_on_board() if i.card_id == '7th_recon')
        deck_before = len(gs.players['self'].deck)
        damage_unit(actions, recon, 99, source='测试')
        actions.drain_events()
        self.assertEqual(len(gs.players['self'].deck), deck_before, '无明牌 ⇒ 不抽（反例）')
        self.assertTrue(any(row[0] == 'death_clause_condition_false' for row in gs.log[-6:]),
                        '条件为假应入日志（可核验）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            revealed_state.reveal(gs, gs.players['opp'].hand[0])
            recon = next(i for i in gs.players['self'].units_on_board() if i.card_id == '7th_recon')
            deck_before = len(gs.players['self'].deck)
            damage_unit(actions, recon, 99, source='测试')
            actions.drain_events()
            snaps.append(deck_before - len(gs.players['self'].deck))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
