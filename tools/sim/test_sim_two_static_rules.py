"""两张静态规则（goal 轮 110）。

  · `m26_pershing`「本单位在前线时，友方总部的防御力无法降为 1 以下。」
    （EN「While in the frontline, your HQ cannot be reduced below 1 defense.」）
    ⇒ 落点＝`damage_hq`（总部伤害唯一入口）：把伤害压到"至少剩 1"；
  · `no_3_commando`「攻击力不小于 4 的单位无法攻击。」
    （EN「Units with 4 or more attack cannot attack.」）
    ⇒ 落点＝`combat.attack`（进入伤害结算前拒绝，零状态改动）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
from damage import damage_hq
from effect_lang import compile_effect


class TwoStaticRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, frontline=(), support=(), opp_frontline=(), opp_support=()):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'frontline': list(frontline),
                                               'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              'frontline': list(opp_frontline),
                                              'support': list(opp_support)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ① m26_pershing
    def test_hq_cannot_drop_below_one_while_frontline(self):
        gs, actions = self._setup(frontline=['m26_pershing'])
        gs.players['self'].hq = 5
        damage_hq(actions, 'self', 8)
        self.assertEqual(gs.players['self'].hq, 1, '总部应被下限保护在 1')

    def test_hq_takes_full_damage_without_the_unit(self):
        gs, actions = self._setup()
        gs.players['self'].hq = 5
        damage_hq(actions, 'self', 8)
        self.assertEqual(gs.players['self'].hq, -3, '无该单位时按原样扣（反例）')

    def test_hq_floor_requires_frontline_position(self):
        """反例：该单位在**支援阵线**时不生效（牌文写「在前线时」）。"""
        gs, actions = self._setup(support=['m26_pershing'])
        gs.players['self'].hq = 5
        damage_hq(actions, 'self', 8)
        self.assertEqual(gs.players['self'].hq, -3, '支援阵线不触发下限')

    def test_small_damage_passes_through_floor(self):
        """边界：伤害不足以打到 1 以下时，原样扣除。"""
        gs, actions = self._setup(frontline=['m26_pershing'])
        gs.players['self'].hq = 5
        damage_hq(actions, 'self', 2)
        self.assertEqual(gs.players['self'].hq, 3)

    # ② no_3_commando
    def test_unit_with_four_attack_cannot_attack(self):
        gs, actions = self._setup(frontline=['stug_iiig'], support=['no_3_commando'],
                                  opp_frontline=['a34_comet'])
        attacker = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == 'stug_iiig')
        attacker.attack_delta = 1                     # 3+1=4 攻
        defender = next(i for i in gs.players['opp'].units_on_board())
        res = Combat(actions).attack('self', attacker, target=defender)
        self.assertFalse(res.get('ok'), res)
        self.assertIn('攻击力不小于 4', res.get('reason', ''))

    def test_lower_attack_still_attacks(self):
        """反例：攻击力 <4 的单位不受影响。"""
        gs, actions = self._setup(frontline=['stug_iiig'], support=['no_3_commando'],
                                  opp_frontline=['a34_comet'])
        attacker = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == 'stug_iiig')
        defender = next(i for i in gs.players['opp'].units_on_board())
        res = Combat(actions).attack('self', attacker, target=defender)
        self.assertTrue(res.get('ok'), res)

    def test_attack_allowed_without_the_rule(self):
        gs, actions = self._setup(frontline=['stug_iiig'], opp_frontline=['a34_comet'])
        attacker = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == 'stug_iiig')
        attacker.attack_delta = 1
        defender = next(i for i in gs.players['opp'].units_on_board())
        self.assertTrue(Combat(actions).attack('self', attacker, target=defender).get('ok'))

    def test_both_cards_compile_to_the_static_binding(self):
        for card_id, rule_owner in (('m26_pershing', 'm26_pershing'),
                                    ('no_3_commando', 'no_3_commando')):
            with self.subTest(card=card_id):
                text = (self.facts.get(card_id).get('effect') or '').strip()
                compiled = compile_effect(text, self.facts.get(card_id).get('type'))
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], 'static_rule_passthrough')
                self.assertEqual(compiled['rule_owner'], rule_owner)


if __name__ == '__main__':
    unittest.main(verbosity=2)
