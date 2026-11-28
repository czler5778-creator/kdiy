"""条件型「敌方回合结束时」历史谓词观察者回归（W-05 第四批，轮 127）。

真实卡：`fw_190_f9`「敌方回合结束时，若敌方没有部署单位，对其总部造成 4 点伤害。」

判据：真实入口 `TurnFlow.end('opp')`；条件读 `gs.deployed_by_turn`（`actions.deploy` 唯一成功写入点）
＋`gs.turn_ended`／`gs.turn_ended_side`（`turn_flow` 记录）；条件假零改动；`trigger_side='opp'` 不在友方
回合结束触发；只统计**敌方**部署。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import effect_lang  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import TurnFlow  # noqa: E402

CARD = 'fw_190_f9'
DECK = ['production_order'] * 5


def make():
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': 30, 'support': [CARD], 'deck': list(DECK)},
                             'opp': {'cp': 30, 'deck': list(DECK)}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    return gs, actions, TurnFlow(gs, actions)


def rows_for(result, template='turn_end_enemy_no_deploy_hq_damage'):
    return [row for row in result.get('turn_end_board_triggers', [])
            if row.get('template') == template]


def add_to_hand(gs, card_id, side):
    inst = gs.new_instance(card_id, side, 'hand')
    gs.players[side].hand.append(inst)
    return inst


class CompileTests(unittest.TestCase):
    def test_compiles_to_condition_aware_turn_end_template(self):
        facts = CardFacts()
        compiled = effect_lang.compile_effect(facts.get(CARD)['effect'],
                                              facts.get(CARD)['type'])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'turn_end_enemy_no_deploy_hq_damage')
        self.assertTrue(compiled['needs_turn_end_hook'])
        self.assertEqual(compiled['trigger_side'], 'opp')
        self.assertTrue(compiled['condition_modeled'])


class RuntimeTests(unittest.TestCase):
    def test_fires_when_enemy_deployed_nothing_that_turn(self):
        gs, actions, flow = make()
        result = flow.end('opp')
        rows = rows_for(result)
        self.assertEqual(len(rows), 1, result['turn_end_board_triggers'])
        self.assertTrue(rows[0]['result']['condition'], rows[0])
        self.assertEqual(rows[0]['result']['hq_damage'], 4)
        self.assertEqual(gs.players['opp'].hq, 16)

    def test_skips_when_enemy_deployed_a_unit(self):
        gs, actions, flow = make()
        inst = add_to_hand(gs, '102nd_rifles', 'opp')
        deployed = actions.deploy('opp', inst)
        self.assertTrue(deployed['ok'], deployed)
        result = flow.end('opp')
        rows = rows_for(result)
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]['result'].get('condition', True), rows[0])
        self.assertEqual(gs.players['opp'].hq, 20, '条件假 ⇒ 零损伤')

    def test_friendly_deploy_does_not_clear_condition(self):
        gs, actions, flow = make()
        inst = add_to_hand(gs, '102nd_rifles', 'self')
        self.assertTrue(actions.deploy('self', inst)['ok'])
        result = flow.end('opp')
        rows = rows_for(result)
        self.assertTrue(rows[0]['result']['condition'], '只统计敌方部署，友方部署不影响')
        self.assertEqual(gs.players['opp'].hq, 16)

    def test_does_not_fire_at_own_turn_end(self):
        gs, actions, flow = make()
        result = flow.end('self')
        self.assertEqual(rows_for(result), [])
        self.assertEqual(gs.players['self'].hq, 20)
        self.assertEqual(gs.players['opp'].hq, 20)

    def test_deterministic_two_runs(self):
        readings = []
        for _ in range(2):
            gs, actions, flow = make()
            flow.end('opp')
            readings.append((gs.players['opp'].hq, gs.turn))
        self.assertEqual(readings[0], readings[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
