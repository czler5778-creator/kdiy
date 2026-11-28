"""总部关键词（烟幕）的生产者／消费方／时限回归（第二十九批）。

**依据**：所有者 A2 客户端读数（2026-10-10）——总部**能**有烟幕，且**完全不能被攻击**（实际掉血 0）。
**未核实**：时限「直到下个友方回合开始」的清除时点（读数为覆盖），按最保守解释实现并在台账标注。
"""
import sys
import pathlib as _pathlib
import unittest

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                   # noqa: E402
from scenario import build_state                             # noqa: E402
from actions import Actions                                  # noqa: E402
from triggers import RuleRegistry                            # noqa: E402
from movement import Movement                                # noqa: E402
from combat import Combat                                    # noqa: E402
from turn_flow import TurnFlow                               # noqa: E402


def _setup():
    facts = CardFacts()
    # 2026-10-13：对方改为**支援阵线**——前线是双方之间的单一战线，对方占线时本方的
    # 1st_marines 根本无法移入前线（`state.preferred_slots`／`claim_frontline`），
    # 旧夹具的"双方同在前线"在真实规则下不可达。攻击总部不要求攻击者在哪条战线。
    gs = build_state(facts, {'self': {'cp': 20, 'support': ['1st_marines']},
                             'opp': {'cp': 20, 'support': ['102nd_rifles']}})
    actions = Actions(gs, RuleRegistry().as_actions_rules())
    mover = [u for u in gs.players['self'].units_on_board() if u.card_id == '1st_marines'][0]
    Movement(actions).move('self', mover, 'frontline', as_action=False)
    return facts, gs, actions


class HqKeywordTests(unittest.TestCase):
    def test_depth_charges_grants_slot_and_hq_smoke_until_next_own_begin(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 20}, 'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        order = gs.new_instance('depth_charges', 'self', 'hand')
        gs.players['self'].hand.append(order)
        before = gs.players['self'].slots
        played = actions.play_order('self', order)
        self.assertTrue(played['ok'], played)
        self.assertEqual(gs.players['self'].slots, before + 1)
        self.assertIn('smokescreen', gs.hq_keywords['self'])
        TurnFlow(gs, Actions(gs, {})).begin('self', draw=False)
        self.assertNotIn('smokescreen', gs.hq_keywords.get('self', set()))

    def test_move_grants_hq_smokescreen(self):
        facts, gs, _ = _setup()
        self.assertIn('smokescreen', (getattr(gs, 'hq_keywords', {}) or {}).get('self', set()))

    def test_hq_with_smokescreen_cannot_be_attacked(self):
        facts, gs, _ = _setup()
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = next(u for u in gs.players['opp'].units_on_board() if u.card_id == '102nd_rifles')
        before = gs.players['self'].hq
        result = Combat(actions).attack('opp', attacker, face=True)
        self.assertFalse(result['ok'], '总部具有烟幕时不能被攻击（所有者 A2 读数）')
        self.assertEqual(gs.players['self'].hq, before, '实际掉血必须为 0')

    def test_smokescreen_clears_at_own_next_turn_start(self):
        facts, gs, actions = _setup()
        TurnFlow(gs, actions).begin('self')
        self.assertNotIn('smokescreen', (getattr(gs, 'hq_keywords', {}) or {}).get('self', set()),
                         '下个友方回合开始时清除（时限，未核实口径）')

    def test_control_hq_without_smokescreen_can_be_attacked(self):
        facts = CardFacts()
        gs = build_state(facts, {'self': {'cp': 20, 'frontline': ['102nd_rifles']}, 'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = next(u for u in gs.players['self'].frontline if u is not None)
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertTrue(result['ok'], '无烟幕的总部照常可被攻击')


if __name__ == '__main__':
    unittest.main(verbosity=2)
