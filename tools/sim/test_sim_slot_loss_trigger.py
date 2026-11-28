"""「友方失去指挥点槽时」触发面（goal 轮 78）：`murase_battalion`
「**一回合一次，友方失去指挥点槽时，获得 3 个指挥点。**」

生产者＝既有 `lose_cp_slot`（`effects_cp_slot_loss`）；此前**没有任何观察者** ⇒ 完全没接线。
本批新增 `tools/sim/slot_loss_trigger.py` 并挂在生产者的"槽位真的减少之后"，限频复用 `gs.once_per_turn`。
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
import slot_loss_trigger

WATCHER = 'murase_battalion'
LOSER = '40th_infantry_regiment'       # 一张会"失去指挥点槽"的指令（若不存在则测试内跳过该路）


class SlotLossTriggerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 8, 'deck': ['102nd_rifles'] * 5,
                                               'hand': [], 'support': [WATCHER]},
                                      'opp': {'cp': 20, 'slots': 8, 'deck': ['102nd_rifles'] * 5}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _lose(self, actions, side, amount=1):
        """用**既有生产者**制造"失去指挥点槽"（`lose_cp_slot` 的 run）。"""
        compiled = compile_effect('使友方失去 %d 个指挥点槽。' % amount)
        self.assertIsNotNone(compiled, '生产句应可编译为 lose_cp_slot')
        return compiled['run'](actions, side)

    def test_planner_reads_the_face(self):
        plan = slot_loss_trigger.plan('一回合一次，友方失去指挥点槽时，获得 3 个指挥点。')
        self.assertTrue(plan['once_per_turn'])
        self.assertEqual(plan['body'], '获得 3 个指挥点。')
        self.assertIsNone(slot_loss_trigger.plan('抽 1 张牌。'))

    def test_slot_loss_triggers_the_cp_gain(self):
        gs, actions = self._setup()
        cp_before = gs.players['self'].command_points
        out = self._lose(actions, 'self', 1)
        self.assertTrue(out['ok'], out)
        receipts = (out.get('slot_loss_trigger') or {}).get('self') or []
        self.assertTrue(receipts, '失去槽位后应观察到触发面')
        self.assertEqual(receipts[0]['template'], 'grant_cp')
        self.assertEqual(gs.players['self'].command_points, cp_before + 3, '「获得 3 个指挥点」应真的生效')

    def test_once_per_turn_limits_the_face(self):
        gs, actions = self._setup()
        self._lose(actions, 'self', 1)
        cp_after_first = gs.players['self'].command_points
        out2 = self._lose(actions, 'self', 1)
        receipts = (out2.get('slot_loss_trigger') or {}).get('self') or []
        self.assertTrue(receipts)
        self.assertEqual(receipts[0].get('skipped'), 'once_per_turn', '同回合第二次应被限频（反例）')
        # 第二次仍会扣槽，但**不再**加指挥点
        self.assertLessEqual(gs.players['self'].command_points, cp_after_first)

    def test_no_slot_lost_means_no_trigger(self):
        """反例：槽位**没有真的减少**（所有者 2026-10-17 口径：下限＝0）⇒ 不触发。

        旧夹具设 slots=1 再失 2（当时下限 1 ⇒ 没减少）；口径改为下限 0 后，
        该夹具会真的减少 1 ⇒ 反例改设 **slots=0**（再失也减不了），命题不变。
        """
        gs, actions = self._setup()
        gs.players['self'].slots = 0
        out = self._lose(actions, 'self', 2)
        self.assertEqual(out['lost']['self'], 0)
        self.assertFalse((out.get('slot_loss_trigger') or {}).get('self'))

    def test_enemy_slot_loss_does_not_trigger_my_face(self):
        """反例：**敌方**失去槽位不触发"**友方**失去"面。"""
        gs, actions = self._setup()
        out = self._lose(actions, 'opp', 1)
        self.assertTrue(out['lost']['opp'] > 0)
        self.assertFalse((out.get('slot_loss_trigger') or {}).get('self'))

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            out = self._lose(actions, 'self', 1)
            snaps.append((len((out.get('slot_loss_trigger') or {}).get('self') or []),
                          gs.players['self'].command_points))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
