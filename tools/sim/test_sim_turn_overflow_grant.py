"""「本回合授予」溢出能力回归（W-03 溢出伤害族余量第二批，轮 133）。

两名指令：
  · `turning_point`「本回合，使所有友方 T-34 的行动花费为 0，其攻击造成的溢出伤害转移到敌方总部。」
  · `ura`「本回合，使所有友方苏联单位具有 +3 攻击力，溢出的伤害会转移到敌方总部。」

判据：真实入口 `Actions.play_order`（无目标）；授予经 `action_cost_auras`／临时增益账本／
`overkill_rule.grant_overflow` 三处真实消费者生效；回合结束全部到期（回合号自键）；
攻击消灭的溢出通过 `combat.attack` → `overkill_rule.on_attack_kill` 落到敌方总部。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
# 注意：`action_cost_auras` 顶部 `from effect_lang import TYPE_WORDS`，必须**先**导入 effect_lang，
# 否则会与其层模块 `effects_action_cost_aura` 形成循环导入（本轮实测踩到）。
import action_cost_auras  # noqa: E402
import overkill_rule  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402

T34 = 't34_1942'
SOVIET_INF = '102nd_rifles'
NON_SOVIET = '101st_airborne'
WEAK = '102nd_rifles'
TEMPLATES = {'turning_point': 'turn_cost_zero_and_overflow_grant',
             'ura': 'turn_soviet_attack_and_overflow_grant'}


def setup(order_card, *, self_units, opp_support=(WEAK,)):
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': [order_card], 'deck': ['production_order'] * 6,
                 'frontline': list(self_units.get('frontline', [])),
                 'support': list(self_units.get('support', []))},
        'opp': {'cp': 10, 'deck': ['production_order'] * 6,
                'support': list(opp_support)}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    order = gs.players['self'].hand[0]
    result = actions.play_order('self', order)
    return gs, actions, result


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.rows = {row['card_id']: row for row in rec.audit(cls.facts)['rows']}

    def test_two_orders_compile_to_grant_templates(self):
        for card_id, template in TEMPLATES.items():
            with self.subTest(card=card_id):
                card = self.facts.get(card_id)
                compiled = effect_lang.compile_effect(card['effect'], card['type'])
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], template)
                self.assertFalse(compiled.get('requires_target'))

    def test_receipt_marks_them_grant_wired(self):
        for card_id in TEMPLATES:
            self.assertEqual(self.rows[card_id]['state'], '溢出授予已接线', card_id)


class TurningPointTests(unittest.TestCase):
    def test_only_t34_gets_cost_zero_and_overflow(self):
        gs, actions, result = setup('turning_point',
                                   self_units={'frontline': [T34], 'support': [SOVIET_INF]})
        self.assertTrue(result['ok'], result)
        t34 = gs.players['self'].frontline[0]
        rifle = gs.players['self'].support[0]
        self.assertTrue(action_cost_auras.is_action_cost_zero(gs, t34))
        self.assertFalse(action_cost_auras.is_action_cost_zero(gs, rifle))
        self.assertTrue(overkill_rule.has_overkill(gs.facts, t34, gs))
        self.assertFalse(overkill_rule.has_overkill(gs.facts, rifle, gs))

    def test_attack_overflow_hits_enemy_hq(self):
        gs, actions, result = setup('turning_point',
                                   self_units={'frontline': [T34], 'support': [SOVIET_INF]})
        t34 = gs.players['self'].frontline[0]
        enemy = gs.players['opp'].support[0]
        attack = Combat(actions).attack('self', t34, target=enemy)
        self.assertTrue(attack['ok'], attack)
        self.assertEqual(attack['overkill']['excess'], 4)
        self.assertEqual(attack['overkill']['hq_damage'], 4)
        self.assertEqual(gs.players['opp'].hq, 16)

    def test_effects_expire_at_turn_end(self):
        gs, actions, result = setup('turning_point',
                                   self_units={'frontline': [T34], 'support': [SOVIET_INF]})
        t34 = gs.players['self'].frontline[0]
        TurnFlow(gs, actions).end('self')
        self.assertFalse(action_cost_auras.is_action_cost_zero(gs, t34))
        self.assertFalse(overkill_rule.has_overkill(gs.facts, t34, gs))


class UraTests(unittest.TestCase):
    def test_soviet_units_get_attack_and_overflow_only(self):
        gs, actions, result = setup('ura',
                                   self_units={'frontline': [T34],
                                               'support': [SOVIET_INF, NON_SOVIET]})
        self.assertTrue(result['ok'], result)
        units = {unit.card_id: unit for unit in gs.players['self'].units_on_board()}
        self.assertEqual(units[T34].current_stats(gs.facts, gs)['attack'], 8)
        self.assertEqual(units[SOVIET_INF].current_stats(gs.facts, gs)['attack'], 4)
        self.assertEqual(units[NON_SOVIET].current_stats(gs.facts, gs)['attack'],
                         gs.facts.get(NON_SOVIET)['attack'], '非苏联单位不受影响')
        for card_id in (T34, SOVIET_INF):
            self.assertTrue(overkill_rule.has_overkill(gs.facts, units[card_id], gs), card_id)
        self.assertFalse(overkill_rule.has_overkill(gs.facts, units[NON_SOVIET], gs))

    def test_attack_buff_and_overflow_expire_at_turn_end(self):
        gs, actions, result = setup('ura',
                                   self_units={'frontline': [T34],
                                               'support': [SOVIET_INF, NON_SOVIET]})
        t34 = gs.players['self'].frontline[0]
        TurnFlow(gs, actions).end('self')
        self.assertEqual(t34.current_stats(gs.facts, gs)['attack'],
                         gs.facts.get(T34)['attack'])
        self.assertFalse(overkill_rule.has_overkill(gs.facts, t34, gs))


class EdgeTests(unittest.TestCase):
    def test_no_matching_units_is_a_noop(self):
        gs, actions, result = setup('turning_point',
                                   self_units={'support': [NON_SOVIET]})
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['units'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
