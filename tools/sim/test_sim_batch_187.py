"""轮 187 守卫：fortunes_of_war（触发亡计）。"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, SUPPORT
from scenario import build_state
from effect_lang import compile_effect

CARD = 'fortunes_of_war'


def _deathrattle_unit(facts):
    """找一个"亡计从句可编译且不需要目标"的单位（测试夹具，避免硬编码）。"""
    head = re.compile(r'亡计\s*[：:]\s*')
    for card_id in sorted(facts.catalog.cards):
        row = facts.get(card_id)
        if row.get('type') not in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
            continue
        text = (row.get('effect') or '')
        match = head.search(text)
        if not match:
            continue
        body = text[match.end():].strip()
        body = body.split('。')[0] if '。' in body else body
        compiled = compile_effect(body, row.get('type'))
        if compiled is not None and not compiled.get('requires_target'):
            return card_id, body
    return None, None


class Batch187Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.rattle_card, cls.rattle_body = _deathrattle_unit(cls.facts)

    def _setup(self, hand=(CARD,), support_opp=(), support_self=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 10,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 10,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_binding(self):
        row = self.facts.get(CARD)
        self.assertEqual(compile_effect((row.get('effect') or '').strip(), row.get('type'))['name'],
                         'trigger_deathrattle_as_caster')

    def test_triggers_enemy_deathrattle_and_removes_it(self):
        self.assertTrue(self.rattle_card, '卡池应存在可编译的非指向亡计单位')
        gs, actions = self._setup(support_opp=[self.rattle_card])
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == self.rattle_card)
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['inner'], self.rattle_body)
        self.assertTrue(result['deathrattle_removed'], '敌方单位触发后失去亡计')
        self.assertTrue(target.lost_deathrattle)

    def test_friendly_target_keeps_deathrattle(self):
        self.assertTrue(self.rattle_card)
        gs, actions = self._setup(support_self=[self.rattle_card])
        target = next(i for i in gs.players['self'].units_on_board() if i.card_id == self.rattle_card)
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['deathrattle_removed'], '反例：友方单位不失去亡计')
        self.assertFalse(target.lost_deathrattle)

    def test_target_without_deathrattle_is_refused(self):
        gs, actions = self._setup(hand=[CARD], support_opp=['101_infantry_regiment'])
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == '101_infantry_regiment')
        result = actions.play_order('self', gs.players['self'].hand[0], target=target)
        actions.drain_events()
        self.assertFalse(result.get('ok'), '反例：无亡计 ⇒ 拒绝且零改动')
        self.assertFalse(target.lost_deathrattle)


if __name__ == '__main__':
    unittest.main(verbosity=2)
