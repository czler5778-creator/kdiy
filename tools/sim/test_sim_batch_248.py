"""轮 248 守卫：「友方单位升为老兵时」触发面（5 张真实卡）。

覆盖：`heinkel_he_59`（抽 1 张牌＋获得 1 个指挥点）、`maori_battalion`（本单位 +2+2）、
`panzer_iic`（使其＝晋升单位 +2+1）、`6th_brigade_nz_vet`（随机 1 个敌方目标 1 点伤害）、
`tupolev_tu2`（抽 1 张单位）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from promotion import Promotion
from randomness import Rng

PROMOTABLE = '12th_guards_mechanised'
ENEMY = '102nd_rifles'


class Batch248Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.promotable = None
        raw = getattr(cls.facts, 'raw_attributes', {}) or {}
        for cid in sorted(cls.facts.catalog.cards):
            attrs = raw.get(cid) or []
            if any(str(a).startswith('BecomesVeteran') for a in attrs):
                cls.promotable = cid
                break

    def _setup(self, observer, deck=None):
        self.assertTrue(self.promotable, '卡池需有可晋升单位')
        gs = build_state(self.facts, {
            'self': {'cp': 10, 'slots': 12, 'support': [observer, self.promotable],
                     'deck': list(deck or ['102nd_rifles'] * 6)},
            'opp': {'cp': 10, 'slots': 12, 'support': [ENEMY]}},
        )
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck.rng = Rng(3)
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == self.promotable)
        return gs, actions, unit

    def _promote(self, gs, unit):
        result = Promotion(gs).promote(unit)
        self.assertTrue(result.get('ok'), result)
        return result

    def test_heinkel_draws_and_gains_cp(self):
        gs, actions, unit = self._setup('heinkel_he_59')
        hand_before = len(gs.players['self'].hand)
        cp_before = gs.players['self'].command_points
        result = self._promote(gs, unit)
        self.assertTrue(result.get('promote_face'), '晋升触发面应有回执')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '抽 1 张牌')
        self.assertEqual(gs.players['self'].command_points, cp_before + 1, '获得 1 个指挥点')

    def test_maori_buffs_itself(self):
        gs, actions, unit = self._setup('maori_battalion')
        observer = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'maori_battalion')
        before = observer.current_stats(gs.facts, gs)
        self._promote(gs, unit)
        after = observer.current_stats(gs.facts, gs)
        self.assertEqual((after['attack'] - before['attack'], after['defense'] - before['defense']),
                         (2, 2), '「本单位获得 +2+2」应加在观察者自己身上（R41）')

    def test_panzer_iic_buffs_promoted_unit(self):
        gs, actions, unit = self._setup('panzer_iic')
        # 晋升会把卡面换成老兵卡（基础值可能变化）⇒ 只看**修正值** delta。
        self._promote(gs, unit)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (2, 1),
                         '「使其获得 +2+1」＝加在晋升单位上')

    def test_6th_brigade_damages_random_enemy(self):
        gs, actions, unit = self._setup('6th_brigade_nz_vet')
        enemy = next(i for i in gs.players['opp'].units_on_board() if i.card_id == ENEMY)
        before = enemy.damage
        self._promote(gs, unit)
        self.assertEqual(enemy.damage - before, 1,
                         '随机敌方目标 1 点伤害（敌方只有 1 个单位 ⇒ 确定）')

    def test_tupolev_draws_a_unit(self):
        gs, actions, unit = self._setup('tupolev_tu2', deck=['102nd_rifles'] * 6)
        hand_before = len(gs.players['self'].hand)
        self._promote(gs, unit)
        hand = gs.players['self'].hand
        self.assertEqual(len(hand), hand_before + 1, '抽 1 张单位')
        self.assertEqual(self.facts.get(hand[-1].card_id).get('type') in
                         ('infantry', 'tank', 'artillery', 'fighter', 'bomber'), True,
                         '抽到的应是单位')


if __name__ == '__main__':
    unittest.main(verbosity=2)
