"""轮 170 守卫：临时词条账本（W-08）＋ `burst_of_fire` 完整模板（R42「奋战」＝fury）。"""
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
import temporary_keywords

FIGHTER = 'a36_apache'
PLAIN = '101_infantry_regiment'


class TempKeywordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': ['102nd_rifles'] * 6,
                                               'hand': ['burst_of_fire'],
                                               'support': [FIGHTER, PLAIN]},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 6}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _unit(self, gs, card_id):
        return next(i for i in gs.players['self'].units_on_board() if i.card_id == card_id)

    def test_binds_to_full_template(self):
        text = (self.facts.get('burst_of_fire').get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertEqual(compiled['name'], 'temporary_buff_and_keyword',
                         '必须压过只做 +攻击 的 temporary_buff（否则「奋战」被静默丢弃）')
        self.assertTrue(compiled['requires_target'])

    def test_applies_buff_and_temp_keyword(self):
        gs, actions = self._setup()
        fighter = self._unit(gs, FIGHTER)
        base = self.facts.get(FIGHTER)['attack']
        result = actions.play_order('self', gs.players['self'].hand[0], target=fighter)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['keyword'], 'fury')
        self.assertEqual(fighter.current_stats(self.facts, gs)['attack'], base + 1)
        self.assertTrue(has_word(self.facts, fighter, '奋战'), 'R42：奋战＝fury')
        self.assertEqual(temporary_keywords.active(fighter), [(gs.turn, 'fury')])

    def test_refuses_non_fighter_target(self):
        gs, actions = self._setup()
        plain = self._unit(gs, PLAIN)
        result = actions.play_order('self', gs.players['self'].hand[0], target=plain)
        actions.drain_events()
        self.assertFalse(result.get('ok'), result)
        self.assertIn('战斗机', result.get('reason', ''))
        self.assertFalse(has_word(self.facts, plain, '奋战'), '拒绝路径零状态改动')

    def test_keyword_expires_at_turn_end(self):
        gs, actions = self._setup()
        fighter = self._unit(gs, FIGHTER)
        actions.play_order('self', gs.players['self'].hand[0], target=fighter)
        actions.drain_events()
        self.assertTrue(has_word(self.facts, fighter, '奋战'))
        fighter.expire_temporary_buffs(gs.turn)     # 回合切换的同一到期点
        self.assertFalse(has_word(self.facts, fighter, '奋战'), '「直到回合结束」⇒ 到期后词条消失')
        self.assertEqual(temporary_keywords.active(fighter), [])

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            fighter = self._unit(gs, FIGHTER)
            result = actions.play_order('self', gs.players['self'].hand[0], target=fighter)
            actions.drain_events()
            snaps.append((result.get('ok'), result.get('keyword'),
                          fighter.current_stats(self.facts, gs)['attack']))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
