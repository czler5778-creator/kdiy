"""「本回合，使所有友方的<类型>行动花费为 0。」族（goal 轮 154，半执行纠正）。

**缺陷**：`dawn_operations`「本回合，使所有友方的空军行动花费为 0。失去 1 个指挥点槽。」
整卡此前被**第二句** `lose_cp_slot` 认领 ⇒ 打出只失槽、**空军行动费没归零**（receipt 仍记已接线）。
**修法**：新层 `effects_group_action_cost_zero_batch` 整句锚定（`declare_combined`）：先按类型给
友方单位写**当回合**行动费 0（`action_cost_auras.mark_action_cost_zero`），再执行「失去 N 个指挥点槽」。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect
import action_cost_auras

CARD = 'dawn_operations'


class GroupActionCostZeroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, air='a6m221_zero', ground='101_infantry_regiment'):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 5,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [CARD],
                                               'frontline': ([air] if air else []),
                                               'support': ([ground] if ground else [])},
                                      'opp': {'cp': 20, 'slots': 5,
                                              'deck': ['102nd_rifles'] * 6}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_binds_to_the_compound_template(self):
        text = (self.facts.get(CARD).get('effect') or '').strip()
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'group_action_cost_zero_then_lose_slot')
        self.assertNotEqual(compiled['name'], 'lose_cp_slot', '不得再被第二句认领（半执行）')

    def test_clause_template_alone_binds(self):
        compiled = compile_effect('本回合，使所有友方的坦克行动花费为 0。', 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'group_action_cost_zero_by_type')

    def test_play_zeroes_air_action_cost_and_loses_one_slot(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        air = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'a6m221_zero')
        ground = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == '101_infantry_regiment')
        slots_before = gs.players['self'].slots
        result = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual([s['step'] for s in result['steps']],
                         ['mark_action_cost_zero', 'lose_cp_slots'])
        self.assertTrue(action_cost_auras.is_action_cost_zero(gs, air), '空军行动费应归零')
        self.assertFalse(action_cost_auras.is_action_cost_zero(gs, ground), '陆军不受影响（反例）')
        self.assertEqual(gs.players['self'].slots, slots_before - 1, '应失去 1 个指挥点槽')

    def test_expires_after_the_turn(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        air = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'a6m221_zero')
        actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(action_cost_auras.is_action_cost_zero(gs, air))
        gs.turn += 1
        self.assertFalse(action_cost_auras.is_action_cost_zero(gs, air), '「本回合」⇒ 下回合失效')

    def test_works_without_air_units(self):
        gs, actions = self._setup(air=None)
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        slots_before = gs.players['self'].slots
        result = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['self'].slots, slots_before - 1)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            air = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'a6m221_zero')
            result = actions.play_order('self', order)
            actions.drain_events()
            snaps.append((result['ok'], action_cost_auras.is_action_cost_zero(gs, air),
                          gs.players['self'].slots))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
