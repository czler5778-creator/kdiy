"""`volunteer_corps` 的端到端用例（goal 第 37 批）。

完成判据：①真卡编译到 `remove_target_until_turn_end`；②真实 `play_order(target=…)` 后目标**离场**
（进 `removals` 台账，`removal_rules.is_removed` 为真）；③**回合结束时真的归还**（由本轮新增的
`turn_flow.end` → `removal_rules.on_turn_end` 生产者触发）；④反例：不给目标 ⇒ 如实拒绝；
⑤同种子回放一致。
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
from turn_flow import TurnFlow

import removal_rules


class RemoveUntilTurnEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand=('volunteer_corps',)):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': list(hand), 'support': ['102nd_rifles']},
                                      'opp': {'cp': 30, 'support': ['irish_guards']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def test_compiles_to_the_removal_template(self):
        row = self.facts.get('volunteer_corps')
        compiled = compile_effect(row['effect'].strip(), row.get('type'))
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'remove_target_until_turn_end')
        self.assertTrue(compiled.get('requires_target'))

    def test_play_order_removes_the_target(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == 'volunteer_corps')
        victim = next(i for i in gs.players['opp'].units_on_board() if i.card_id == 'irish_guards')
        result = actions.play_order('self', order, target=victim)
        self.assertTrue(result['ok'], result)
        self.assertTrue(removal_rules.is_removed(victim),
                        '被「移除…直到回合结束」的目标应进入移除台账')
        self.assertNotIn(victim.zone, ('support', 'frontline'))

    def test_target_returns_at_turn_end(self):
        """回合结束时必须归还；**归还是新实例**（`removal_rules` 的既有口径 R27／R28），
        旧实例对象留在移除区，因此只在"台账记录 + 场上重新出现同名单位"上断言。"""
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == 'volunteer_corps')
        victim = next(i for i in gs.players['opp'].units_on_board() if i.card_id == 'irish_guards')
        actions.play_order('self', order, target=victim)
        self.assertTrue(removal_rules.is_removed(victim))
        self.assertTrue(removal_rules.removals(gs), '移除台账里应有该记录')
        TurnFlow(gs, actions).end('opp')          # 记录所有者＝'opp'
        self.assertFalse(removal_rules.removals(gs),
                         '回合结束时记录必须被消费（本轮新增的生产者）')
        on_board = [i.card_id for i in gs.players['opp'].units_on_board()]
        self.assertIn('irish_guards', on_board, '归还后场上应重新出现该单位（新实例）')

    def test_requires_a_target(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == 'volunteer_corps')
        result = actions.play_order('self', order)
        self.assertFalse(result['ok'], result)
        self.assertIn('目标', result['reason'])

    def test_same_seed_replay_is_identical(self):
        snapshots = []
        for _ in range(2):
            gs, actions = self._setup()
            order = next(i for i in gs.players['self'].hand if i.card_id == 'volunteer_corps')
            victim = next(i for i in gs.players['opp'].units_on_board()
                          if i.card_id == 'irish_guards')
            actions.play_order('self', order, target=victim)
            TurnFlow(gs, actions).end('opp')
            snapshots.append(tuple(sorted((i.card_id, i.zone)
                                          for i in gs.players['opp'].units_on_board())))
        self.assertEqual(snapshots[0], snapshots[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
