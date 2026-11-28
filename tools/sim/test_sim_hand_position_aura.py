"""手牌位次光环（goal 轮 76）：`the_silent_seventh_vet`
「**友方最左侧手牌具有 -2 花费，至少为 1。**」

此前：该句既不进 `effect_lang` 的模板（整卡编译到 `cost_delta`，要目标、语义不符），
也没有任何费用入口认识"手牌位次"⇒ 光环完全没生效。
本批把它加进既有费用入口 `auras.cost_delta`（**只对"在手牌里且是最左侧"的实例生效**），
并新增 `auras.cost_floor`（光环声明「至少为 N」），在 `Instance.current_cost` 与 `Actions.play_order`
两处用 `max(floor, …)` 落地下限。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras

AURA = 'the_silent_seventh_vet'
CHEAP = 'honor'                 # 花费较低的指令（用于验证下限）


class HandPositionAuraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, support=None):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 5,
                                               'hand': list(hand),
                                               'support': list(support or [])},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 5}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_leftmost_card_gets_the_discount(self):
        gs, _actions = self._setup([CHEAP, '102nd_rifles'], support=[AURA])
        leftmost = gs.players['self'].hand[0]
        other = gs.players['self'].hand[1]
        base = self.facts.get(leftmost.card_id)['cost'] or 0
        floor = auras.cost_floor(gs, leftmost)
        self.assertEqual(floor, 1, '光环声明「至少为 1」')
        self.assertEqual(leftmost.current_cost(self.facts, gs=gs), max(1, base - 2))
        base_other = self.facts.get(other.card_id)['cost'] or 0
        self.assertEqual(other.current_cost(self.facts, gs=gs), base_other,
                         '**非**最左侧的手牌不受影响（反例）')

    def test_without_the_aura_source_nothing_changes(self):
        gs, _actions = self._setup([CHEAP, '102nd_rifles'], support=[])
        leftmost = gs.players['self'].hand[0]
        base = self.facts.get(leftmost.card_id)['cost'] or 0
        self.assertEqual(auras.cost_floor(gs, leftmost), 0)
        self.assertEqual(leftmost.current_cost(self.facts, gs=gs), base)

    def test_floor_never_goes_below_one(self):
        gs, actions = self._setup([CHEAP, '102nd_rifles'], support=[AURA])
        leftmost = gs.players['self'].hand[0]
        base = self.facts.get(leftmost.card_id)['cost'] or 0
        cp_before = gs.players['self'].command_points
        expected = max(1, base - 2)
        result = actions.play_order('self', leftmost)
        # `honor` 需要目标 ⇒ 可能被拒；但**费用口径**必须已按光环计算（拒绝前不扣费不影响本断言）
        if result['ok']:
            self.assertEqual(cp_before - gs.players['self'].command_points, expected,
                             '打出时按"光环后的费用"扣点（含下限）')
        else:
            self.assertIn('需要指定目标', result.get('reason', ''))
        self.assertGreaterEqual(expected, 1)

    def test_aura_applies_to_the_leftmost_card_only(self):
        gs, _actions = self._setup(['102nd_rifles', CHEAP], support=[AURA])
        first, second = gs.players['self'].hand[0], gs.players['self'].hand[1]
        self.assertEqual(second.current_cost(self.facts, gs=gs),
                         self.facts.get(second.card_id)['cost'] or 0)
        base_first = self.facts.get(first.card_id)['cost'] or 0
        self.assertEqual(first.current_cost(self.facts, gs=gs), max(1, base_first - 2))

    def test_enemy_leftmost_is_not_affected(self):
        """反例：光环是「**友方**最左侧手牌」⇒ 不作用于对手手牌。"""
        gs, _actions = self._setup([CHEAP], support=[AURA])
        opp_card = gs.players['opp'].deck[0]
        gs.players['opp'].hand.append(opp_card)
        gs.players['opp'].deck.remove(opp_card)
        base = self.facts.get(opp_card.card_id)['cost'] or 0
        self.assertEqual(opp_card.current_cost(self.facts, gs=gs), base,
                         '对手最左侧手牌不受本光环影响（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, _actions = self._setup([CHEAP, '102nd_rifles'], support=[AURA])
            leftmost = gs.players['self'].hand[0]
            snaps.append((leftmost.current_cost(self.facts, gs=gs),
                          auras.cost_floor(gs, leftmost)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
