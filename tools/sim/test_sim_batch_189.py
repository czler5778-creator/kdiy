"""轮 189 守卫：long_range_desert_group（授予击杀被动）／panzer_iiil（去重兵种计数光环）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state
from effect_lang import compile_effect
import card_rule_channels
import auras
from damage import damage_unit

LONG_RANGE = 'long_range_desert_group'
PANZER = 'panzer_iiil'
PLAIN = '101_infantry_regiment'
TANK = 'a34_comet'


class Batch189Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), support_self=(), support_opp=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_bindings(self):
        row = self.facts.get(LONG_RANGE)
        text = (row.get('effect') or '').strip()
        self.assertIsNone(compile_effect(text, row.get('type')))
        hit = card_rule_channels.recognized(text, row.get('type'))
        self.assertEqual(hit['channel'], 'grant_ability', '授予通道应认账（不再需要模板）')
        row = self.facts.get(PANZER)
        self.assertEqual(compile_effect((row.get('effect') or '').strip(), row.get('type'))['name'],
                         'self_attack_per_distinct_friendly_type')

    def test_long_range_grants_destroy_passive(self):
        gs, actions = self._setup(hand=[LONG_RANGE], support_self=[PLAIN], support_opp=[TANK])
        friendly = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        victim = next(i for i in gs.players['opp'].units_on_board() if i.card_id == TANK)
        result = actions.play_order('self', gs.players['self'].hand[0])
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        granted = getattr(friendly, 'granted_ability_text', None) or []
        self.assertTrue(any('消灭受到本单位伤害的单位' in part for part in granted), granted)
        damage_unit(actions, victim, 1, source='对战', source_inst=friendly)
        self.assertEqual(victim.zone, 'discard', '受击单位应被"授予的击杀被动"消灭')

    def test_long_range_before_play_no_destroy(self):
        gs, actions = self._setup(support_self=[PLAIN], support_opp=[TANK])
        friendly = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        victim = next(i for i in gs.players['opp'].units_on_board() if i.card_id == TANK)
        damage_unit(actions, victim, 1, source='对战', source_inst=friendly)
        self.assertNotEqual(victim.zone, 'discard', '反例：未打出前没有该被动')

    def test_panzer_iiil_scales_with_distinct_non_tank_types(self):
        gs, actions = self._setup(support_self=[PANZER, PLAIN, TANK])
        panzer = next(i for i in gs.players['self'].units_on_board() if i.card_id == PANZER)
        base = int(self.facts.get(PANZER).get('attack') or 0)
        self.assertEqual(panzer.current_stats(self.facts, gs)['attack'], base + 1,
                         '我方非坦克兵种去重＝{infantry} ⇒ +1（坦克被排除）')
        # 再加一个炮兵 ⇒ +2
        artillery_id = next(cid for cid in sorted(self.facts.catalog.cards)
                            if self.facts.get(cid).get('type') == 'artillery')
        artillery = gs.new_instance(artillery_id, 'self', SUPPORT)
        gs.players['self'].place(artillery, SUPPORT)
        self.assertEqual(panzer.current_stats(self.facts, gs)['attack'], base + 2,
                         '非坦克兵种去重＝{infantry, artillery} ⇒ +2')

    def test_panzer_iiil_baseline_with_only_tanks(self):
        gs, actions = self._setup(support_self=[PANZER, TANK])
        panzer = next(i for i in gs.players['self'].units_on_board() if i.card_id == PANZER)
        base = int(self.facts.get(PANZER).get('attack') or 0)
        self.assertEqual(panzer.current_stats(self.facts, gs)['attack'], base,
                         '反例：只有坦克 ⇒ 无加成')


if __name__ == '__main__':
    unittest.main(verbosity=2)
