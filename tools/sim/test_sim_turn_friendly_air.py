"""「本回合所有友方空军 +N 攻击力和闪击」回归（W-05 观察者/静态余量，轮 145）：admiral_yamamoto。

`admiral_yamamoto`「本回合，所有友方空军具有 +1 攻击力和闪击。」
  · 空军类型在引擎里是 `fighter`/`bomber`（`air.AIR_TYPES`）；
  · +N 走**实例临时账** `temporary_buffs`（回合结束 `expire_temporary_buffs` 回收）；
  · 闪击写 `granted_keywords` 并登记 `gs.turn_granted_keywords`，回合结束移除（印刷已有闪击者不登记）。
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
from turn_flow import TurnFlow  # noqa: E402


def pick_air(facts):
    for cid, card in facts.catalog.cards.items():
        if card.get('type') == 'fighter' and 'blitz' not in {
                str(a).split(':')[0] for a in (card.get('attributes') or [])}:
            return cid
    raise AssertionError('no fighter without blitz')


class YamamatoTests(unittest.TestCase):
    def _build(self):
        facts = CardFacts()
        air = pick_air(facts)
        gs = build_state(facts, {
            'self': {'cp': 30, 'hand': ['admiral_yamamoto'],
                     'support': [air, '102nd_rifles'], 'deck': ['production_order'] * 8},
            'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return facts, gs, actions

    def test_compile_and_receipt(self):
        facts = CardFacts()
        compiled = effect_lang.compile_effect(facts.get('admiral_yamamoto')['effect'], 'order')
        self.assertEqual(compiled['name'], 'turn_friendly_air_attack_and_blitz')
        rows = {row['card_id']: row for row in rec.audit(facts)['rows']}
        self.assertEqual(rows['admiral_yamamoto']['state'], '回合友方空军已接线')

    def test_air_units_get_attack_and_blitz(self):
        facts, gs, actions = self._build()
        air, infantry = gs.players['self'].support[0], gs.players['self'].support[1]
        before = air.current_stats(facts, gs)['attack']
        self.assertNotIn('blitz', facts.effective_attributes(air))
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result['ok'], result)
        self.assertEqual(air.current_stats(facts, gs)['attack'], before + 1)
        self.assertIn('blitz', facts.effective_attributes(air))
        self.assertEqual(infantry.current_stats(facts, gs)['attack'],
                         facts.get('102nd_rifles')['attack'], '非空军不受影响')

    def test_turn_end_restores_attack_and_removes_blitz(self):
        facts, gs, actions = self._build()
        air = gs.players['self'].support[0]
        before = air.current_stats(facts, gs)['attack']
        actions.play_order('self', gs.players['self'].hand[0])
        TurnFlow(gs, actions).end('self')
        self.assertEqual(air.current_stats(facts, gs)['attack'], before)
        self.assertNotIn('blitz', facts.effective_attributes(air))

    def test_no_aircraft_is_zero_change(self):
        facts = CardFacts()
        gs = build_state(facts, {
            'self': {'cp': 30, 'hand': ['admiral_yamamoto'], 'support': ['102nd_rifles'],
                     'deck': ['production_order'] * 8},
            'opp': {'cp': 10, 'deck': ['production_order'] * 6}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = actions.play_order('self', gs.players['self'].hand[0])
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['buffed'], [])
        self.assertEqual(gs.players['self'].support[0].current_stats(facts, gs)['attack'],
                         facts.get('102nd_rifles')['attack'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
