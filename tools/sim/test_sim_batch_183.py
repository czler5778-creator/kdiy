"""轮 183 守卫：sustained_pressure／13e_dragons／152e_rgiment（部署门）。"""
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
import turn_ledger

UNIT = '102nd_rifles'
PLAIN = '101_infantry_regiment'


class Batch183Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), support_self=(), support_opp=(), slots=12, cp=30):
        gs = build_state(self.facts, {'self': {'cp': cp, 'slots': slots,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _card(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    def test_bindings_and_channel(self):
        card = self.facts.get('sustained_pressure')
        self.assertEqual(compile_effect((card.get('effect') or '').strip(),
                                        card.get('type'))['name'], 'sustained_pressure_damage')
        for card_id in ('13e_dragons', '152e_rgiment'):
            with self.subTest(card=card_id):
                row = self.facts.get(card_id)
                text = (row.get('effect') or '').strip()
                self.assertIsNone(compile_effect(text, row.get('type')),
                                  '静态部署门无模板（通道差异）')
                hit = card_rule_channels.recognized(text, row.get('type'))
                self.assertIsNotNone(hit, card_id)
                self.assertEqual(hit['channel'], 'deploy_gate')

    def test_sustained_pressure_damage_equals_act_costs_this_turn(self):
        gs, actions = self._setup(hand=['sustained_pressure'], support_self=[UNIT],
                                  support_opp=[PLAIN])
        own = next(i for i in gs.players['self'].units_on_board() if i.card_id == UNIT)
        actions.act('self', own)
        actions.act('self', own)
        actions.drain_events()
        spent = turn_ledger.act_cost_this_turn(gs, 'self')
        self.assertGreater(spent, 0)
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == PLAIN)
        result = actions.play_order('self', self._card(gs, 'sustained_pressure'), target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['amount'], spent, '伤害＝本回合行动花费合计')

    def test_sustained_pressure_zero_when_no_acts(self):
        gs, actions = self._setup(hand=['sustained_pressure'], support_opp=[PLAIN])
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == PLAIN)
        result = actions.play_order('self', self._card(gs, 'sustained_pressure'), target=target)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['amount'], 0, '反例：本回合未行动 ⇒ 伤害 0')

    def test_13e_dragons_blocked_after_a_deploy_this_turn(self):
        gs, actions = self._setup(hand=[PLAIN, '13e_dragons'])
        first = actions.deploy('self', self._card(gs, PLAIN))
        self.assertTrue(first.get('ok'), first)
        blocked = actions.deploy('self', self._card(gs, '13e_dragons'))
        self.assertFalse(blocked.get('ok'), '本回合已部署过 ⇒ 应被部署门拒绝')
        self.assertIn('部署门', blocked.get('reason', ''))
        # 反例：换回合后可部署（账本按 turn 惰性归零）
        gs.turn += 1
        allowed = actions.deploy('self', self._card(gs, '13e_dragons'))
        self.assertTrue(allowed.get('ok'), allowed)

    def test_152e_rgiment_requires_six_slots(self):
        gs, actions = self._setup(hand=['152e_rgiment'], slots=5)
        blocked = actions.deploy('self', self._card(gs, '152e_rgiment'))
        self.assertFalse(blocked.get('ok'), '槽数 5 < 6 ⇒ 应被拒绝')
        self.assertIn('指挥点槽数', blocked.get('reason', ''))
        gs2, actions2 = self._setup(hand=['152e_rgiment'], slots=6)
        allowed = actions2.deploy('self', self._card(gs2, '152e_rgiment'))
        self.assertTrue(allowed.get('ok'), allowed)


if __name__ == '__main__':
    unittest.main(verbosity=2)
