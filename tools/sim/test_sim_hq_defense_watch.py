"""「总部获得防御力时」观察者的行为测试（ITEM-0091 第四十四批，Lead 写域）。

两张真实牌：
  · 111th_indian_brigade「友方总部获得防御力时，额外获得 1 点。」
  · 51st_recon「敌方总部获得防御力时，本单位获得等量攻击力。」
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from effect_lang import compile_effect
from facts import CardFacts
import receipt_execution_coverage as execution_coverage
from scenario import build_state
from triggers import RuleRegistry


class HqDefenseWatcherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _state(self, board):
        spec = {'self': {'cp': 20}, 'opp': {'cp': 20}}
        spec['self'].update(board.get('self', {}))
        spec['opp'].update(board.get('opp', {}))
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_compiles_both_real_cards(self):
        for card_id, kind in (('111th_indian_brigade', 'friendly_hq_extra'),
                              ('51st_recon', 'enemy_hq_to_attack')):
            with self.subTest(card_id=card_id):
                compiled = compile_effect(self.facts.get(card_id)['effect'].strip(),
                                          self.facts.get(card_id)['type'])
                self.assertIsNotNone(compiled, card_id)
                self.assertEqual(compiled['name'], 'hq_defense_gain_watch')
                self.assertEqual(compiled['kind'], kind)

    def test_execution_audit_recognizes_the_complete_family(self):
        rows = {row['card_id']: row for row in execution_coverage.audit(self.facts)['rows']}
        for card_id in ('111th_indian_brigade', '51st_recon'):
            with self.subTest(card_id=card_id):
                self.assertEqual(rows[card_id]['state'], '总部防御观察者已接线')

    def test_friendly_gain_grants_one_extra(self):
        """111th：友方总部获得 2 点 → 实际 +3（基础 2 ＋ 额外 1）。"""
        gs, actions = self._state({'self': {'support': ['111th_indian_brigade']}})
        before = gs.players['self'].hq
        gain = compile_effect('使友方总部获得 +2 防御力。')
        result = gain['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].hq, before + 3, '基础 +2 与观察者 +1 都要生效')
        self.assertEqual(gs.hq_defense_triggers[0]['template'], 'hq_defense_gain_watch')

    def test_enemy_gain_grants_equal_attack_to_the_watcher(self):
        """51st：敌方总部获得 3 点 → 本单位获得等量攻击力（+3）。"""
        gs, actions = self._state({'self': {'support': ['51st_recon']}})
        watcher = gs.players['self'].support[0]
        before_attack = watcher.current_stats(self.facts)['attack']
        gain = compile_effect('使敌方总部获得 +3 防御力。')
        self.assertIsNotNone(gain)
        gain['run'](actions, 'opp')
        self.assertEqual(watcher.current_stats(self.facts)['attack'], before_attack + 3)
        self.assertEqual(watcher.attack_delta, 3)

    def test_without_watcher_only_the_base_gain_happens(self):
        """反例：场上没有观察者时，总部只获得基础防御力。"""
        gs, actions = self._state({})
        before = gs.players['self'].hq
        compile_effect('使友方总部获得 +2 防御力。')['run'](actions, 'self')
        self.assertEqual(gs.players['self'].hq, before + 2)
        self.assertFalse(getattr(gs, 'hq_defense_triggers', None))

    def test_watcher_ignores_the_other_side(self):
        """反例：111th 只认**友方**总部获得；敌方总部获得时它不触发。"""
        gs, actions = self._state({'self': {'support': ['111th_indian_brigade']}})
        before = gs.players['self'].hq
        compile_effect('使敌方总部获得 +2 防御力。')['run'](actions, 'opp')
        self.assertEqual(gs.players['self'].hq, before, '友方总部没有被加成，观察者不该触发')


if __name__ == '__main__':
    unittest.main(verbosity=2)
