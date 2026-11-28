"""协力条件分支（goal 轮 84）：`kings_african_rifles`
「部署：选择手中的 1 张单位。**若其具有协力**，使其获得 +3+3，**否则**，使其获得 +1+1 和协力。」

此前：部署层见到 `若/否则` 直接 fail-closed（轮 83 的守卫钉住的现状）⇒ 效果从不执行。
本轮在 fail-closed **之前**接管该形状：按所选手牌是否具有协力（卡池 `bond` 属性或已授予）走两支。
**无合法选择时仍如实拒绝**（不半执行、零改动）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import bond_choice_clause

CARD = 'kings_african_rifles'


class BondChoiceClauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        # 找一张**有协力**的单位 与 一张**无协力**的单位（都要求能在手牌里被选）
        cls.bond_unit = None
        cls.plain_unit = None
        for cid in cls.facts.catalog.cards:
            card = cls.facts.get(cid)
            if card.get('type') not in ('infantry', 'tank', 'artillery'):
                continue
            attrs = [str(a) for a in (card.get('attributes') or [])]
            if cls.bond_unit is None and 'bond' in attrs:
                cls.bond_unit = cid
            if cls.plain_unit is None and 'bond' not in attrs and 'OnlySpawnable' not in attrs:
                cls.plain_unit = cid

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'support': ['irish_guards'],
                                              'deck': ['102nd_rifles'] * 8}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_reads_the_branch(self):
        plan = bond_choice_clause.plan(
            '部署：选择手中的 1 张单位。若其具有协力，使其获得 +3+3，否则，使其获得 +1+1 和协力。')
        self.assertEqual(plan['with_bond'], (3, 3))
        self.assertEqual(plan['without_bond'], (1, 1))
        self.assertIsNone(bond_choice_clause.plan('抽 1 张牌。'))

    def test_card_with_bond_gets_three_three(self):
        if self.bond_unit is None:
            self.skipTest('卡池里没有带协力的单位')
        gs, actions = self._setup([CARD, self.bond_unit])
        card = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        chosen = next(i for i in gs.players['self'].hand if i.card_id == self.bond_unit)
        self.assertTrue(bond_choice_clause.has_bond(gs, chosen), '夹具：该卡应有协力')
        res = actions.deploy('self', card, choice=chosen)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        record = (getattr(gs, 'deploy_triggers', None) or [{}])[-1]
        inner = record.get('result') or {}
        self.assertTrue(inner.get('ok'), inner)
        self.assertEqual(record.get('template'), 'bond_choice_branch')
        branch = inner.get('bond_branch') or {}
        self.assertTrue(branch.get('had_bond'))
        self.assertEqual((chosen.attack_delta, chosen.defense_delta), (3, 3), '有协力 ⇒ +3+3')

    def test_card_without_bond_gets_one_one_and_bond(self):
        if self.plain_unit is None:
            self.skipTest('卡池里没有无协力的单位')
        gs, actions = self._setup([CARD, self.plain_unit])
        card = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        chosen = next(i for i in gs.players['self'].hand if i.card_id == self.plain_unit)
        self.assertFalse(bond_choice_clause.has_bond(gs, chosen), '夹具：该卡应无协力')
        res = actions.deploy('self', card, choice=chosen)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        record = (getattr(gs, 'deploy_triggers', None) or [{}])[-1]
        inner = record.get('result') or {}
        self.assertTrue(inner.get('ok'), inner)
        self.assertEqual((chosen.attack_delta, chosen.defense_delta), (1, 1), '无协力 ⇒ +1+1')
        self.assertTrue(bond_choice_clause.has_bond(gs, chosen), '「否则」支必须真的授予协力')

    def test_without_a_choice_stays_fail_closed(self):
        """反例：没有合法选择 ⇒ 仍 fail-closed、零状态改动（不半执行）。"""
        gs, actions = self._setup([CARD, '101_infantry_regiment'])
        card = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        target = next(i for i in gs.players['self'].hand if i.card_id == '101_infantry_regiment')
        before = (target.attack_delta, target.defense_delta)
        res = actions.deploy('self', card)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        record = (getattr(gs, 'deploy_triggers', None) or [{}])[-1]
        inner = record.get('result') or {}
        self.assertFalse(inner.get('ok', True), '无选择时不得执行')
        self.assertIn('未建模条件', inner.get('reason', ''))
        self.assertEqual((target.attack_delta, target.defense_delta), before, '零状态改动（反例）')

    def test_same_seed_replay_is_identical(self):
        if self.plain_unit is None:
            self.skipTest('卡池里没有无协力的单位')
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([CARD, self.plain_unit])
            card = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            chosen = next(i for i in gs.players['self'].hand if i.card_id == self.plain_unit)
            actions.deploy('self', card, choice=chosen)
            actions.drain_events()
            snaps.append((chosen.attack_delta, chosen.defense_delta,
                          bond_choice_clause.has_bond(gs, chosen)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
