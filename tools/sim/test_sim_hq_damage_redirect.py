"""「友方总部受伤」转移/反制回归（W-05 第五批，轮 128）。

真实卡：
  · `royal_ulster_rifles`「友方总部受到伤害时，改为由本单位承受。」（本轮新接：damage_hq 入口转移）
  · 总部受伤反制 5 张（`sisu`／`retaliation`／`hms_talbot`／`heartland_defense`／`national_fire_service`）
    ——既有实现，本轮**认账**（通道 `hq_damage_counter`，消费点＝damage.damage_hq 的
    HQ_DAMAGE_COUNTER_TEXT 分支）。

判据：真实入口 `damage.damage_hq`；转移后总部零伤害/不记账本/不触发"受伤后"反制；被抑制不转移；
致死剩余伤害不溢出；单位转移优先于反制；反制需先激活才消费。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import card_rule_channels as channels  # noqa: E402
import damage  # noqa: E402
import effect_lang  # noqa: E402
import receipt_execution_coverage as rec  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

REDIRECT_CARD = 'royal_ulster_rifles'
COUNTER_CARD = 'sisu'


def make(units=(), hand=(), cp=30):
    facts = CardFacts()
    gs = build_state(facts, {'self': {'cp': cp, 'support': list(units),
                                      'deck': ['production_order'] * 5},
                             'opp': {'cp': cp, 'deck': ['production_order'] * 5}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    for card_id in hand:
        inst = gs.new_instance(card_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
    return gs, actions


class ChannelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_redirect_card_compiles_and_is_marked_wired(self):
        card = self.facts.get(REDIRECT_CARD)
        compiled = effect_lang.compile_effect(card['effect'], card['type'])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'hq_damage_redirect_to_self')
        self.assertTrue(compiled.get('passive'))
        report = rec.audit(self.facts)
        rows = {row['card_id']: row for row in report['rows']}
        self.assertEqual(rows[REDIRECT_CARD]['state'], '总部受伤转移已接线')

    def test_hq_damage_counters_are_recognised_and_wired(self):
        for counter in ('sisu', 'retaliation', 'hms_talbot', 'heartland_defense'):
            with self.subTest(counter=counter):
                text = self.facts.get(counter)['effect']
                recognised = channels.recognized(text)
                self.assertIsNotNone(recognised)
                self.assertEqual(recognised['channel'], 'hq_damage_counter')
        report = rec.audit(self.facts)
        rows = {row['card_id']: row for row in report['rows']}
        for counter in ('sisu', 'retaliation', 'hms_talbot', 'heartland_defense'):
            self.assertEqual(rows[counter]['state'], '总部受伤反制已接线', counter)


class RedirectRuntimeTests(unittest.TestCase):
    def test_damage_transfers_to_unit_and_hq_is_untouched(self):
        gs, actions = make(units=[REDIRECT_CARD])
        unit = gs.players['self'].support[0]
        returned = damage.damage_hq(actions, 'self', 5, source='probe')
        self.assertEqual(unit.damage, 5)
        self.assertEqual(gs.players['self'].hq, 20)
        self.assertEqual(returned, 0, '返回净总部伤害＝0（与 sisu 同一口径）')
        self.assertIn(('hq_damage_redirected', 'self', unit.inst, 5, 5, 'probe'),
                      [row for row in gs.log if row[0] == 'hq_damage_redirected'])

    def test_lethal_damage_kills_unit_without_spill_to_hq(self):
        gs, actions = make(units=[REDIRECT_CARD])
        unit = gs.players['self'].support[0]
        damage.damage_hq(actions, 'self', 999, source='probe')
        self.assertEqual(unit.zone, 'discard')
        self.assertEqual(gs.players['self'].hq, 20, '致死剩余伤害不溢出、不回总部')

    def test_inhibited_unit_does_not_redirect(self):
        gs, actions = make(units=[REDIRECT_CARD])
        unit = gs.players['self'].support[0]
        unit.inhibited = True
        returned = damage.damage_hq(actions, 'self', 5, source='probe')
        self.assertEqual(gs.players['self'].hq, 15)
        self.assertEqual(unit.damage, 0)
        self.assertEqual(returned, 5)

    def test_without_redirector_behavior_unchanged(self):
        gs, actions = make()
        returned = damage.damage_hq(actions, 'self', 4)
        self.assertEqual(gs.players['self'].hq, 16)
        self.assertEqual(returned, 4)

    def test_sisu_counter_redirect_still_works(self):
        gs, actions = make(hand=[COUNTER_CARD])
        counter = gs.players['self'].hand[0]
        counter.counter_activated = True
        damage.damage_hq(actions, 'self', 4, source='probe')
        self.assertEqual(gs.players['self'].hq, 20, '反制把伤害转到敌方总部')
        self.assertEqual(gs.players['opp'].hq, 16)
        self.assertEqual(counter.zone, 'discard', '反制触发后进入弃牌堆')

    def test_unit_redirect_takes_precedence_over_counter(self):
        gs, actions = make(units=[REDIRECT_CARD], hand=[COUNTER_CARD])
        unit = gs.players['self'].support[0]
        counter = gs.players['self'].hand[0]
        counter.counter_activated = True
        damage.damage_hq(actions, 'self', 3, source='probe')
        self.assertEqual(unit.damage, 3, '单位承受优先')
        self.assertEqual(gs.players['opp'].hq, 20, '反制未被消费')
        self.assertEqual(counter.zone, 'hand')
        self.assertTrue(counter.counter_activated)

    def test_deterministic_two_runs(self):
        readings = []
        for _ in range(2):
            gs, actions = make(units=[REDIRECT_CARD])
            unit = gs.players['self'].support[0]
            damage.damage_hq(actions, 'self', 7, source='probe')
            readings.append((unit.damage, gs.players['self'].hq))
        self.assertEqual(readings[0], readings[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
