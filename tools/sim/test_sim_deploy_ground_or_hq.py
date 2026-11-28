"""「部署：对 1 个敌方陆军或总部造成 N 点伤害」回归（W-01 余量，轮 148）：p40_kittyhawk。

选靶约定：总部目标＝引擎既有 `'HQ'` 哨兵（与 combat 的 target=HQ 同口径）；单位目标限**敌方陆军**
（infantry/tank/artillery，空军不算）；未给目标⇒如实拒绝且零状态改动。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

CARD = 'p40_kittyhawk'


def build(opp_support=('t34_1942', 'a36_apache')):
    facts = CardFacts()
    gs = build_state(facts, {
        'self': {'cp': 30, 'hand': [CARD], 'deck': ['production_order'] * 8},
        'opp': {'cp': 10, 'support': list(opp_support),
                'deck': ['production_order'] * 6}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return facts, gs, actions


def deploy(gs, actions, target):
    inst = gs.players['self'].hand[0]
    result = actions.deploy('self', inst, target=target)
    actions.drain_events(result['event'])
    return inst, result


class CompileTests(unittest.TestCase):
    def test_template_compiles(self):
        facts = CardFacts()
        compiled = effect_lang.compile_effect(facts.get(CARD)['effect'], 'fighter')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'damage_ground_or_hq')
        self.assertTrue(compiled.get('player_target'))


class RuntimeTests(unittest.TestCase):
    def test_hq_target_damages_enemy_hq(self):
        facts, gs, actions = build()
        before = gs.players['opp'].hq
        deploy(gs, actions, 'HQ')
        self.assertEqual(gs.players['opp'].hq, before - 2)

    def test_ground_unit_target_takes_damage(self):
        facts, gs, actions = build()
        tank = gs.players['opp'].support[0]
        deploy(gs, actions, tank)
        self.assertEqual(tank.damage, 2)

    def test_aircraft_target_refused(self):
        facts, gs, actions = build()
        aircraft = gs.players['opp'].support[1]
        before = aircraft.damage
        _inst, result = deploy(gs, actions, aircraft)
        records = [row for row in getattr(gs, 'deploy_triggers', [])
                   if row.get('card_id') == CARD]
        self.assertEqual(aircraft.damage, before, '空军不算陆军，不得造成伤害')
        self.assertFalse(records[-1]['result']['ok'], records[-1])

    def test_missing_target_refuses_without_state_change(self):
        facts, gs, actions = build()
        before = {'hq': gs.players['opp'].hq,
                  'damage': [u.damage for u in gs.players['opp'].units_on_board()]}
        deploy(gs, actions, None)
        records = [row for row in getattr(gs, 'deploy_triggers', [])
                   if row.get('card_id') == CARD]
        self.assertFalse(records[-1]['result']['ok'])
        self.assertEqual(gs.players['opp'].hq, before['hq'])
        self.assertEqual([u.damage for u in gs.players['opp'].units_on_board()],
                         before['damage'])

    def test_receipt_state(self):
        facts = CardFacts()
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows[CARD]['state'], '部署已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
