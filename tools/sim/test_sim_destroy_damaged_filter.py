"""被动消灭形状的筛选（goal 轮 46）：`m10_wolverine`「消灭受到本单位伤害的**敌方坦克**。」。

链条：编译侧 `effects_suppress_shapes.DESTROY_DAMAGED_RE`（放宽 side＋筛选）
   → 消费侧 `suppress_passives.on_damage`（`_destroy_filter_ok`：side 看 `owner`，筛选词委托
   `card_word_filters.matches_word`，否则按兵种词；**判不出 ⇒ 不杀**）。
真实入口：`damage.damage_unit(actions, victim, 1, source_inst=source)`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state
from damage import damage_unit

SOURCE = 'm10_wolverine'          # 坦克：消灭受到本单位伤害的敌方坦克
ENEMY_TANK = 'tiger_ih'           # 高防 ⇒ 1 点伤害不会致死，"离场"只能来自被动
ENEMY_INFANTRY = '101_infantry_regiment'   # 高防步兵（5）⇒ 1 点伤害不死，才能证明确实没被被动杀
FRIENDLY_TANK = 'bt7'


class DestroyDamagedFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': [SOURCE, FRIENDLY_TANK]},
                                      'opp': {'cp': 30, 'support': [ENEMY_TANK, ENEMY_INFANTRY]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        source = next(i for i in gs.players['self'].units_on_board() if i.card_id == SOURCE)
        return gs, actions, source

    def _unit(self, gs, cid):
        return next(i for i in (gs.players['self'].units_on_board()
                                + gs.players['opp'].units_on_board()) if i.card_id == cid)

    def test_compiles_to_the_passive_marker(self):
        row = self.facts.get(SOURCE)
        compiled = compile_effect(row['effect'].strip(), row['type'])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'destroy_damaged_by_self')

    def test_enemy_tank_is_destroyed(self):
        gs, actions, source = self._setup()
        victim = self._unit(gs, ENEMY_TANK)
        damage_unit(actions, victim, 1, source='被动测试', source_inst=source)
        actions.drain_events()
        self.assertNotIn(victim.zone, ('support', 'frontline'),
                         '敌方坦克应被被动消灭（正例）')

    def test_enemy_infantry_is_not_destroyed(self):
        gs, actions, source = self._setup()
        victim = self._unit(gs, ENEMY_INFANTRY)
        damage_unit(actions, victim, 1, source='被动测试', source_inst=source)
        actions.drain_events()
        self.assertIn(victim.zone, ('support', 'frontline'),
                      '敌方步兵不得被消灭（筛选词「坦克」必须生效）')
        self.assertEqual(victim.damage, 1, '伤害确实落地（它没死不是因为没被打到）')

    def test_friendly_tank_is_not_destroyed(self):
        gs, actions, source = self._setup()
        victim = self._unit(gs, FRIENDLY_TANK)
        damage_unit(actions, victim, 1, source='被动测试', source_inst=source)
        actions.drain_events()
        self.assertIn(victim.zone, ('support', 'frontline'),
                      '友方坦克不得被消灭（side 筛选"敌方"必须生效）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions, source = self._setup()
            victim = self._unit(gs, ENEMY_TANK)
            damage_unit(actions, victim, 1, source='被动测试', source_inst=source)
            actions.drain_events()
            snaps.append(tuple(sorted((i.card_id, i.zone)
                                      for i in gs.players['opp'].units_on_board())))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
