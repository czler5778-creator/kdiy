"""轮 251 守卫：「友方回合结束时」7 张专用计划（真实 `TurnFlow.end` 派发）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow
from randomness import Rng

BASE = '102nd_rifles'
ENEMY = '102nd_rifles'


class Batch251Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _flow(self, spec, seed=7):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck.rng = Rng(seed)
        return gs, actions, TurnFlow(gs, actions)

    def _end(self, gs, actions, flow):
        flow.end('self')
        return getattr(gs, 'turn_end_observer_triggers', None) or []

    def test_1er_hussards_draws_only_when_no_enemy(self):
        gs, actions, flow = self._flow({'self': {'cp': 5, 'slots': 12, 'support': ['1er_hussards'],
                                                 'deck': [BASE] * 6},
                                        'opp': {'cp': 5, 'slots': 12}})
        hand_before = len(gs.players['self'].hand)
        self._end(gs, actions, flow)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)
        # 反例：敌方有单位 ⇒ 不抽
        gs2, actions2, flow2 = self._flow({'self': {'cp': 5, 'slots': 12, 'support': ['1er_hussards'],
                                                    'deck': [BASE] * 6},
                                           'opp': {'cp': 5, 'slots': 12, 'support': [ENEMY]}})
        hand2 = len(gs2.players['self'].hand)
        self._end(gs2, actions2, flow2)
        self.assertEqual(len(gs2.players['self'].hand), hand2)

    def test_22nd_infantry_regiment_draws_with_frontline(self):
        gs, actions, flow = self._flow({'self': {'cp': 5, 'slots': 12,
                                                 'support': ['22_infantry_regiment'],
                                                 'frontline': [BASE], 'deck': [BASE] * 6},
                                        'opp': {'cp': 5, 'slots': 12}})
        hand_before = len(gs.players['self'].hand)
        self._end(gs, actions, flow)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)

    def test_2e_rima_grants_mobilize_to_adjacent(self):
        gs, actions, flow = self._flow({'self': {'cp': 5, 'slots': 12,
                                                 'support': [BASE, '2e_rima', BASE]},
                                        'opp': {'cp': 5, 'slots': 12}})
        self._end(gs, actions, flow)
        flagged = [u for u in gs.players['self'].units_on_board()
                   if 'mobilize' in (getattr(u, 'granted_keywords', set()) or set())]
        self.assertEqual(len(flagged), 2, '相邻两个单位应获得动员（观察者自己不算）')

    def test_34th_draws_then_discards(self):
        gs, actions, flow = self._flow({'self': {'cp': 5, 'slots': 12,
                                                 'support': ['34th_infantry_regiment'],
                                                 'deck': [BASE] * 6},
                                        'opp': {'cp': 5, 'slots': 12}})
        hand_before = len(gs.players['self'].hand)
        discard_before = len(gs.players['self'].discard)
        self._end(gs, actions, flow)
        self.assertEqual(len(gs.players['self'].hand), hand_before, '抽 1 张又弃掉 ⇒ 手牌不变')
        self.assertEqual(len(gs.players['self'].discard), discard_before + 1, '弃牌区 +1')

    def test_507th_pir_random_friendly_infantry_attack(self):
        gs, actions, flow = self._flow({'self': {'cp': 5, 'slots': 12,
                                                 'support': ['507th_pir', BASE]},
                                        'opp': {'cp': 5, 'slots': 12}})
        self._end(gs, actions, flow)
        bumped = [u for u in gs.players['self'].units_on_board() if u.attack_delta == 2]
        self.assertEqual(len(bumped), 1, '随机 1 个友方步兵 +2 攻击力（正好一个）')

    def test_c47_skytrain_spawns_us_infantry_cost_one(self):
        gs, actions, flow = self._flow({'self': {'cp': 5, 'slots': 12, 'support': ['c47_skytrain']},
                                        'opp': {'cp': 5, 'slots': 12}})
        before = [u for u in gs.players['self'].units_on_board()]
        self._end(gs, actions, flow)
        after = [u for u in gs.players['self'].units_on_board()]
        self.assertEqual(len(after), len(before) + 1, '应随机加入 1 个单位到支援阵线')
        new = next(u for u in after if u not in before)
        row = self.facts.get(new.card_id)
        self.assertEqual(row.get('type'), 'infantry')
        self.assertEqual(row.get('cost'), 1)
        self.assertEqual(row.get('faction'), 'USA')

    def test_me_bf_110_buffs_self_with_frontline(self):
        gs, actions, flow = self._flow({'self': {'cp': 5, 'slots': 12, 'support': ['me_bf_110'],
                                                 'frontline': [BASE]},
                                        'opp': {'cp': 5, 'slots': 12}})
        observer = next(u for u in gs.players['self'].units_on_board() if u.card_id == 'me_bf_110')
        self._end(gs, actions, flow)
        self.assertEqual((observer.attack_delta, observer.defense_delta), (1, 1))


if __name__ == '__main__':
    unittest.main(verbosity=2)
