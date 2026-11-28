"""「友方回合中消灭敌方单位时」触发面（goal 轮 81）：`158_nachschub`
「**一回合一次，友方回合中消灭敌方单位时，获得 2 个指挥点。**」

生产点＝`damage.destroy_unit`（所有消灭的唯一漏斗）。此前没有观察者 ⇒ 完全没接线。
本批新增 `tools/sim/enemy_kill_face.py` 并挂在销毁完成之后：只在该面拥有者的**回合**、
且被消灭的是**敌方**单位时触发；限频复用 `gs.once_per_turn`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from damage import destroy_unit
import enemy_kill_face

WATCHER = '158_nachschub'
ENEMY = '101_infantry_regiment'
FRIEND = '102nd_rifles'


class EnemyKillFaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, active='self', support=None, opp_support=None):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 8, 'deck': ['102nd_rifles'] * 6,
                                               'support': list(support or [WATCHER])},
                                      'opp': {'cp': 20, 'slots': 8, 'deck': ['102nd_rifles'] * 6,
                                              'support': list(opp_support or [ENEMY])}})
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_reads_the_face(self):
        plan = enemy_kill_face.plan('一回合一次，友方回合中消灭敌方单位时，获得 2 个指挥点。')
        self.assertTrue(plan['once_per_turn'])
        self.assertEqual(plan['body'], '获得 2 个指挥点。')
        self.assertIsNone(enemy_kill_face.plan('抽 1 张牌。'))

    def test_killing_an_enemy_during_my_turn_gains_cp(self):
        gs, actions = self._setup()
        enemy = next(i for i in gs.players['opp'].units_on_board())
        cp_before = gs.players['self'].command_points
        destroy_unit(actions, enemy, killer=next(i for i in gs.players['self']
                                                 .units_on_board() if i.card_id == WATCHER))
        self.assertEqual(gs.players['self'].command_points, cp_before + 2,
                         '「获得 2 个指挥点」应真的生效')

    def test_kill_during_enemy_turn_does_not_trigger(self):
        """反例：「**友方回合中**」——不是该面拥有者的回合不触发。"""
        gs, actions = self._setup(active='opp')
        enemy = next(i for i in gs.players['opp'].units_on_board())
        cp_before = gs.players['self'].command_points
        destroy_unit(actions, enemy)
        self.assertEqual(gs.players['self'].command_points, cp_before,
                         '敌方回合中消灭不得触发"友方回合中"面（反例）')

    def test_killing_my_own_unit_does_not_trigger(self):
        """反例：被消灭的是**己方**单位 ⇒ 不触发（必须是敌方单位）。"""
        gs, actions = self._setup(support=[WATCHER, FRIEND])
        own = next(i for i in gs.players['self'].units_on_board() if i.card_id == FRIEND)
        cp_before = gs.players['self'].command_points
        destroy_unit(actions, own)
        self.assertEqual(gs.players['self'].command_points, cp_before,
                         '消灭己方单位不得触发（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            enemy = next(i for i in gs.players['opp'].units_on_board())
            destroy_unit(actions, enemy)
            snaps.append(gs.players['self'].command_points)
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
