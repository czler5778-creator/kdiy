"""按官方 EN 修正后的两张（goal 轮 106）。

  · `pzl_p_11` EN「Your Exile cards cost 1 less.」＝**静态光环**（手牌流亡牌 -1 花费）
    ⇒ 编译绑定走 `static_rule_passthrough`，实际效果由 `auras.word_hand_cost_aura` 在**费用计算处**施加；
  · `your_courage` EN「… Then your Bond units **everywhere** get +1+1.」⇒ 手牌/卡组/场上都 +1+1。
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
import auras

PZL = 'pzl_p_11'
COURAGE = 'your_courage'


class HandWordCostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.exile = next(cid for cid, raw in cls.facts.catalog.cards.items() if raw.get('exile'))
        cls.bond_unit = None
        for cid, raw in cls.facts.catalog.cards.items():
            attrs = [str(a) for a in (raw.get('attributes') or [])]
            if 'bond' in attrs and raw.get('type') in ('infantry', 'tank', 'artillery'):
                cls.bond_unit = cid
                break

    def _setup(self, hand, support=(), deck=None):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': list(deck) if deck else ['102nd_rifles'] * 6,
                                               'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_pzl_is_bound_as_a_static_rule(self):
        compiled = compile_effect((self.facts.get(PZL).get('effect') or '').strip(), 'fighter')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'static_rule_passthrough',
                         '官方 EN 是静态（无 Deployment 前缀）⇒ 不是主动效果模板')
        self.assertEqual(compiled['rule_owner'], PZL)

    def test_pzl_reduces_exile_hand_cost_while_on_board(self):
        base = self.facts.get(self.exile)['cost']
        gs, _actions = self._setup([self.exile], support=[PZL])
        card = next(i for i in gs.players['self'].hand if i.card_id == self.exile)
        self.assertEqual(card.current_cost(gs.facts, gs=gs), base - 1,
                         '在场时流亡手牌应 -1 花费')

    def test_pzl_absent_means_no_reduction(self):
        base = self.facts.get(self.exile)['cost']
        gs, _actions = self._setup([self.exile])
        card = next(i for i in gs.players['self'].hand if i.card_id == self.exile)
        self.assertEqual(card.current_cost(gs.facts, gs=gs), base, '不在场时无减费（反例）')

    def test_pzl_aura_only_affects_exiled_hand_cards(self):
        gs, _actions = self._setup(['102nd_rifles'], support=[PZL])
        card = next(i for i in gs.players['self'].hand if i.card_id == '102nd_rifles')
        base = self.facts.get('102nd_rifles')['cost']
        self.assertEqual(card.current_cost(gs.facts, gs=gs), base,
                         '非流亡手牌不受该光环影响（反例）')

    def test_courage_buffs_bond_units_everywhere(self):
        if self.bond_unit is None:
            self.skipTest('卡池没有协力单位')
        gs, actions = self._setup([COURAGE], support=['101_infantry_regiment'],
                                  deck=[self.bond_unit] + ['102nd_rifles'] * 5)
        order = next(i for i in gs.players['self'].hand if i.card_id == COURAGE)
        res = actions.play_order('self', order)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual([s['step'] for s in res['steps']], ['hand_cost', 'buff_board_units'])
        deck_bond = [i for i in gs.players['self'].deck if i.card_id == self.bond_unit]
        self.assertTrue(deck_bond, '夹具应有卡组里的协力单位')
        self.assertEqual((deck_bond[0].attack_delta, deck_bond[0].defense_delta), (1, 1),
                         'EN 是 units **everywhere** ⇒ 卡组里的协力单位也应 +1+1')

    def test_courage_does_not_buff_non_bond_units(self):
        gs, actions = self._setup([COURAGE], support=['101_infantry_regiment'])
        unit = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == COURAGE)
        actions.play_order('self', order)
        actions.drain_events()
        self.assertEqual((unit.attack_delta, unit.defense_delta), (0, 0))


if __name__ == '__main__':
    unittest.main(verbosity=2)
