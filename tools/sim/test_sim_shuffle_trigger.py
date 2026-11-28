"""「友方洗切卡组时」触发面（goal 轮 79）：
`3rd_mixed_regiment`「一回合一次，友方洗切友方卡组时，对敌方总部造成 2 点伤害。」与
`sabae_regiment`（同面，正文＝按单位数随机分配伤害）。

此前：两卡的**整卡**都编译到正文模板（`damage_hq`／`damage_distribute_random_after_prefix`），
但没有任何东西观察"洗切卡组"这一时机 ⇒ 效果要么从不触发、要么在错误的时机触发。
本批在**游戏内洗切的生产点**（`effect_lang._shuffle_named`，"将 N 张…洗入卡组"）直接触发观察者，
限频复用 `gs.once_per_turn`。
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
import shuffle_trigger

WATCHER = '3rd_mixed_regiment'
SHUFFLE_ORDER = 'dug_in'          # 「将 1 张“X”洗入卡组，…」⇒ 走 _shuffle_named


class ShuffleTriggerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 8,
                                               'hand': [], 'support': list(support)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 8}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _shuffle(self, actions, side='self'):
        compiled = compile_effect('将 1 张“步兵第 97 团”洗入卡组。')
        self.assertIsNotNone(compiled, '生产句应可编译为 shuffle_named_into_deck')
        return compiled['run'](actions, side)

    def test_planner_reads_the_face(self):
        plan = shuffle_trigger.plan('一回合一次，友方洗切友方卡组时，对敌方总部造成 2 点伤害。')
        self.assertTrue(plan['once_per_turn'])
        self.assertEqual(plan['body'], '对敌方总部造成 2 点伤害。')
        self.assertIsNone(shuffle_trigger.plan('抽 1 张牌。'))

    def test_shuffle_triggers_the_damage(self):
        gs, actions = self._setup([WATCHER])
        hq_before = gs.players['opp'].hq
        out = self._shuffle(actions)
        self.assertTrue(out['ok'], out)
        receipts = out.get('shuffle_trigger') or []
        self.assertTrue(receipts, '洗切卡组后应观察到触发面')
        self.assertEqual(receipts[0]['template'], 'damage_hq')
        self.assertEqual(gs.players['opp'].hq, hq_before - 2, '「对敌方总部造成 2 点伤害」应真的生效')

    def test_once_per_turn_limits_the_face(self):
        gs, actions = self._setup([WATCHER])
        self._shuffle(actions)
        hq_after_first = gs.players['opp'].hq
        out2 = self._shuffle(actions)
        receipts = out2.get('shuffle_trigger') or []
        self.assertTrue(receipts)
        self.assertEqual(receipts[0].get('skipped'), 'once_per_turn', '同回合第二次应被限频（反例）')
        self.assertEqual(gs.players['opp'].hq, hq_after_first, '被限频时不得再造成伤害')

    def test_no_watcher_means_no_trigger(self):
        """反例：场上没有持该面的单位 ⇒ 洗切不触发任何东西。"""
        gs, actions = self._setup([])
        out = self._shuffle(actions)
        self.assertNotIn('shuffle_trigger', out)

    def test_enemy_shuffle_does_not_trigger_my_face(self):
        """反例：「**友方**洗切」——敌方洗切不触发我方观察者。"""
        gs, actions = self._setup([WATCHER])
        hq_before = gs.players['opp'].hq
        out = self._shuffle(actions, side='opp')
        self.assertNotIn('shuffle_trigger', out)
        self.assertEqual(gs.players['opp'].hq, hq_before, '敌方洗切不得触发我方"友方"面（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([WATCHER])
            out = self._shuffle(actions)
            snaps.append((len(out.get('shuffle_trigger') or []), gs.players['opp'].hq))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
