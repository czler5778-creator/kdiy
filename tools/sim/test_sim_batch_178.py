"""轮 178 守卫：67th_baranovichi（词条光环）／savoia_cavalleria（静态改兵种通道）／elusive_force＋mud（限时限制）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
import card_rule_channels
import timed_restriction

LIGHT_INFANTRY = 'light_infantry'
PLAIN = '101_infantry_regiment'
GROUND = '101_infantry_regiment'
AIR = 'a36_apache'


class Batch178Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=(), support_self=(), support_opp=(), opp_hand=()):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand), 'support': list(support_self)},
                                      'opp': {'cp': 30, 'slots': 12,
                                              'deck': ['102nd_rifles'] * 8,
                                              'hand': list(opp_hand),
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _order(self, gs, card_id):
        return next(i for i in gs.players['self'].hand if i.card_id == card_id)

    def test_bindings(self):
        cases = {'67th_baranovichi': 'aura_light_infantry_alpine',
                 'elusive_force': 'timed_no_orders',
                 'mud': 'timed_no_ground_attack'}
        for card_id, template in cases.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                self.assertEqual(compile_effect((card.get('effect') or '').strip(),
                                                card.get('type'))['name'], template)

    def test_savoia_recognized_by_static_type_channel(self):
        card = self.facts.get('savoia_cavalleria')
        text = (card.get('effect') or '').strip()
        self.assertIsNone(compile_effect(text, card.get('type')),
                          '静态改兵种没有模板（通道差异）')
        hit = card_rule_channels.recognized(text, card.get('type'))
        self.assertIsNotNone(hit)
        self.assertEqual(hit['channel'], 'static_type_rewrite')

    def test_light_infantry_gets_alpine_aura(self):
        gs, actions = self._setup(support_self=['67th_baranovichi', LIGHT_INFANTRY, PLAIN])
        combat = Combat(actions)
        light = next(i for i in gs.players['self'].units_on_board() if i.card_id == LIGHT_INFANTRY)
        plain = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        self.assertIn('alpine', combat.keywords(light), '轻步兵应获得山地（光环）')
        self.assertNotIn('alpine', combat.keywords(plain), '反例：其它单位不获得')

    def test_elusive_force_blocks_orders_for_target_side(self):
        gs, actions = self._setup(hand=['elusive_force'], opp_hand=['radar'])
        result = actions.play_order('self', self._order(gs, 'elusive_force'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        # 限制目标是对手；窗口＝登记回合之后的目标方回合
        gs.turn += 1
        gs.active = 'opp'
        self.assertTrue(timed_restriction.active(gs, 'opp', 'no_orders'))
        blocked = actions.play_order('opp', next(i for i in gs.players['opp'].hand
                                                 if i.card_id == 'radar'))
        self.assertFalse(blocked.get('ok'), blocked)
        self.assertIn('限制使用指令', blocked.get('reason', ''))
        # 反例：轮到自己时不受限（同一账本按目标方判定）
        self.assertFalse(timed_restriction.active(gs, 'self', 'no_orders'))

    def test_mud_blocks_ground_attacks_only(self):
        gs, actions = self._setup(hand=['mud'], support_opp=[GROUND, AIR])
        result = actions.play_order('self', self._order(gs, 'mud'))
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        gs.turn += 1
        gs.active = 'opp'
        self.assertTrue(timed_restriction.active(gs, 'opp', 'no_ground_attack'))
        combat = Combat(actions)
        ground = next(i for i in gs.players['opp'].units_on_board() if i.card_id == GROUND)
        air = next(i for i in gs.players['opp'].units_on_board() if i.card_id == AIR)
        blocked = combat.attack('opp', ground, face=True)
        self.assertFalse(blocked.get('ok'), '陆军攻击应被限')
        self.assertIn('陆军被限制攻击', blocked.get('reason', ''))
        allowed = combat.attack('opp', air, face=True)
        self.assertTrue(allowed.get('ok', False) or '陆军被限制攻击' not in (allowed.get('reason') or ''),
                        '反例：空军不受限（%s）' % (allowed.get('reason')))


if __name__ == '__main__':
    unittest.main(verbosity=2)
