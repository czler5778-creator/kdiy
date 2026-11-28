"""指挥点槽指令族：官方全集、逐卡裁决、行为与审计状态。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
import effect_lang
from facts import CardFacts
import receipt_execution_coverage as execution_coverage
import resource_slot_orders
from scenario import build_state
from triggers import RuleRegistry


class ResourceSlotOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _family_from_classifier(self):
        out = []
        for card_id in self.facts.catalog.cards:
            row = self.facts.get(card_id)
            known, basis = effect_lang.trigger_known(row.get('effect') or '', row.get('type'))
            if known and basis == '分类器:获得额外资源时':
                out.append(card_id)
        return tuple(sorted(out))

    def _play(self, card_id):
        row = self.facts.get(card_id)
        gs = build_state(self.facts, {'self': {'slots': 5, 'cp': 20, 'hand': [card_id]},
                                      'opp': {'slots': 5, 'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.play_order('self', gs.players['self'].hand[0])
        return gs, actions, result, row

    def test_official_family_and_per_card_adjudication_are_complete(self):
        expected = tuple(sorted(resource_slot_orders.FAMILY))
        self.assertEqual(self._family_from_classifier(), expected)
        self.assertEqual(resource_slot_orders.executable_card_ids(self.facts),
                         ('depth_charges', 'in_hour_of_need', 'the_war_machine'))
        for card_id in expected:
            decision = resource_slot_orders.adjudicate(self.facts, card_id)
            self.assertIn(decision['state'], ('executable', 'blocked'))
            if decision['state'] == 'blocked':
                self.assertTrue(decision['reason'])

    def test_simple_slot_orders_use_the_shared_play_order_path(self):
        for card_id, gain in (('in_hour_of_need', 2), ('the_war_machine', 1)):
            with self.subTest(card_id=card_id):
                gs, actions, result, _ = self._play(card_id)
                self.assertTrue(result['ok'], result)
                self.assertEqual(gs.players['self'].slots, 5 + gain)
                self.assertEqual(result['template'], 'grant_cp_slot')
                self.assertEqual([inst.card_id for inst in gs.players['self'].discard], [card_id])
                self.assertEqual(actions.mutations[-1].kind, 'play_order')

    def test_depth_charges_runs_slot_and_hq_smoke_as_one_plan(self):
        gs, _, result, _ = self._play('depth_charges')
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].slots, 6)
        self.assertEqual(result['template'], 'depth_charges_slot_and_hq_smoke')
        self.assertIn('smokescreen', gs.hq_keywords['self'])

    def test_execution_audit_moves_only_the_three_complete_cards(self):
        rows = {row['card_id']: row for row in execution_coverage.audit(self.facts)['rows']}
        complete = set(resource_slot_orders.executable_card_ids(self.facts))
        for card_id in resource_slot_orders.FAMILY:
            if card_id in complete:
                self.assertEqual(rows[card_id]['state'], '指挥点槽指令已接线', card_id)
            elif card_id in ('dawn_operations', 'retribution_i', 'america_at_war',
                             'southern_plan', 'war_bonds',
                             # 轮 331：`asw_patrol` 已接线（+3 槽 + 美国盟国随机消灭）。
                             'asw_patrol'):
                # 轮 264/266：真实 play_order 认账；两条通道会给出两种已接线标签（均合法）。
                self.assertIn(rows[card_id]['state'],
                              ('触发派发已接线', '打出即结算'), card_id)
            else:
                self.assertEqual(rows[card_id]['state'], '触发已归类但未接线', card_id)


if __name__ == '__main__':
    unittest.main(verbosity=2)
