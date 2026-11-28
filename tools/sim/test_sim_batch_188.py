"""轮 188 守卫：f1m2_pete／1st_grenadier_regiment／2nd_infantry_regiment。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE, SUPPORT
from scenario import build_state
from effect_lang import compile_effect
from combat import Combat
from damage import damage_unit
import card_rule_channels
import combat_keywords

PETE = 'f1m2_pete'
GRENADIER = '1st_grenadier_regiment'
REGIMENT = '2nd_infantry_regiment'
PLAIN = '101_infantry_regiment'
TANK = 'a34_comet'


def _first_unit_with_keyword(facts):
    for card_id in sorted(facts.catalog.cards):
        row = facts.get(card_id)
        if row.get('type') not in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
            continue
        attrs = list(row.get('attributes') or ())
        if any(combat_keywords.base_attribute(attr) in combat_keywords.KEYWORDS for attr in attrs):
            return card_id
    return None


class Batch188Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.keyword_unit = _first_unit_with_keyword(cls.facts)
        cls.air_attacker = next(card_id for card_id in sorted(cls.facts.catalog.cards)
                                if cls.facts.get(card_id).get('type') in ('fighter', 'bomber')
                                and int(cls.facts.get(card_id).get('attack') or 0) > 0)

    def _setup(self, hand=(), support_self=(), support_opp=(), frontline_self=(), frontline_opp=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support_self),
                                               'frontline': list(frontline_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(support_opp),
                                              'frontline': list(frontline_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_bindings(self):
        for card_id in (PETE, GRENADIER):
            with self.subTest(card=card_id):
                row = self.facts.get(card_id)
                text = (row.get('effect') or '').strip()
                self.assertIsNone(compile_effect(text, row.get('type')))
                hit = card_rule_channels.recognized(text, row.get('type'))
                self.assertEqual(hit['channel'], 'static_combat_rule')
        row = self.facts.get(REGIMENT)
        self.assertEqual(compile_effect((row.get('effect') or '').strip(), row.get('type'))['name'],
                         'copy_combat_keywords')

    def test_pete_blocks_ground_attack_but_not_air(self):
        gs, actions = self._setup(support_opp=[PETE, PLAIN], frontline_self=[PLAIN])
        attacker = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        pete = next(i for i in gs.players['opp'].units_on_board() if i.card_id == PETE)
        result = Combat(actions).attack('self', attacker, target=pete)
        self.assertFalse(result.get('ok'), '陆军不能攻击支援阵线的 f1m2_pete（%s）' % result)
        self.assertIn('无法被陆军攻击', result.get('reason', ''))

    def test_pete_allows_attack_when_in_frontline(self):
        # f1m2_pete 是空军 ⇒ 步兵不能攻击空军；用空军做攻击方验证"在前线时可被攻击"。
        gs, actions = self._setup(frontline_opp=[PETE], frontline_self=[self.air_attacker])
        attacker = gs.players['self'].frontline[0]
        pete = next(i for i in gs.players['opp'].units_on_board() if i.card_id == PETE)
        result = Combat(actions).attack('self', attacker, target=pete)
        self.assertTrue(result.get('ok'), '反例：在前线时可被攻击（%s）' % result)

    def test_grenadier_punishes_enemy_damager(self):
        gs, actions = self._setup(support_opp=[GRENADIER, PLAIN], support_self=[TANK])
        rule = next(i for i in gs.players['opp'].units_on_board() if i.card_id == GRENADIER)
        enemy_attacker = next(i for i in gs.players['self'].units_on_board() if i.card_id == TANK)
        victim = next(i for i in gs.players['opp'].units_on_board() if i.card_id == PLAIN)
        damage_unit(actions, victim, 1, source='对战', source_inst=enemy_attacker)
        self.assertIn(enemy_attacker.zone, ('discard',), '造成伤害的敌方单位应被消灭')
        self.assertIsNotNone(rule)

    def test_grenadier_does_not_punish_damage_to_itself(self):
        gs, actions = self._setup(support_opp=[GRENADIER], support_self=[TANK])
        rule = next(i for i in gs.players['opp'].units_on_board() if i.card_id == GRENADIER)
        enemy_attacker = next(i for i in gs.players['self'].units_on_board() if i.card_id == TANK)
        damage_unit(actions, rule, 1, source='对战', source_inst=enemy_attacker)
        self.assertNotEqual(enemy_attacker.zone, 'discard', '反例：打的是本单位本身 ⇒ 不惩罚')
        self.assertIsNotNone(enemy_attacker)

    def test_regiment_copies_combat_keywords_on_deploy(self):
        self.assertTrue(self.keyword_unit, '卡池应存在带对战词条的单位')
        gs, actions = self._setup(hand=[REGIMENT], support_self=[self.keyword_unit])
        target = next(i for i in gs.players['self'].units_on_board() if i.card_id == self.keyword_unit)
        source_keywords = [attr for attr in (self.facts.effective_attributes(target) or ())
                           if combat_keywords.base_attribute(attr) in combat_keywords.KEYWORDS]
        result = actions.deploy('self', next(i for i in gs.players['self'].hand
                                             if i.card_id == REGIMENT), target=target)
        actions.drain_events(result.get('event'))
        self.assertTrue(result.get('ok'), result)
        records = [row for row in (getattr(gs, 'deploy_triggers', None) or [])
                   if row.get('template') == 'copy_combat_keywords']
        self.assertTrue(records, records)
        self.assertTrue(records[-1]['result']['ok'], records[-1]['result'])
        self.assertEqual(sorted(records[-1]['result']['keywords']), sorted(source_keywords))


if __name__ == '__main__':
    unittest.main(verbosity=2)
