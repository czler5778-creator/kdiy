"""`creeping_barrage`（goal 轮 97）：
EN「Pin target unit. When the Pin is removed, Retreat it.」／中「压制 1 个单位。压制移除时，使其撤退。」

修复前（轮 95/96 两次实测）：整卡被单句模板 `retreat_target` 吃掉 ⇒ **压制句被丢**，且"压制移除时才撤退"的
**时序**也没建模（旧模板会立刻撤退，语义相反）。
现在：整卡编译到 `pin_then_retreat_on_unpin`（`declare_combined` 整句锚定）——
打出 ⇒ 压制 + 登记待办、**不立即撤退**；解除压制 ⇒ **撤退**。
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
from effects_conditional_combined import _unpin
import effects_pin_retreat_batch

CARD = 'creeping_barrage'
TEXT = '压制 1 个单位。压制移除时，使其撤退。'


class PinRetreatClauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 6,
                                               'hand': [CARD]},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': ['1005th_rifles']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_card_compiles_to_the_anchored_template(self):
        compiled = compile_effect(TEXT, 'order')
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'pin_then_retreat_on_unpin',
                         '旧行为是 retreat_target（丢压制句且立即撤退）')
        self.assertTrue(compiled['requires_target'])

    def test_play_pins_target_and_registers_pending_retreat(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        target = next(i for i in gs.players['opp'].units_on_board())
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertTrue(getattr(target, 'suppressed', False), '压制句必须真的执行（旧缺陷是丢掉）')
        self.assertIn(target.inst, getattr(gs, 'retreat_when_unpinned', set()), '待办必须登记')
        self.assertNotEqual(target.zone, 'hand', '打出时**不得**立刻撤退（时序是"压制移除时"）')

    def test_unpin_triggers_retreat(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        target = next(i for i in gs.players['opp'].units_on_board())
        actions.play_order('self', order, target=target)
        actions.drain_events()
        out = _unpin(actions, target)
        self.assertIn('retreat_on_unpin', out, '解除压制时应结算待办')
        self.assertEqual(target.zone, 'hand', '解除压制后应撤退回手牌')

    def test_unrelated_unpin_does_not_retreat(self):
        """反例：不在待办账本里的单位解除压制 ⇒ 不撤退。"""
        gs, actions = self._setup()
        unit = next(i for i in gs.players['opp'].units_on_board())
        unit.suppressed = True
        out = _unpin(actions, unit)
        self.assertNotIn('retreat_on_unpin', out)
        self.assertNotEqual(unit.zone, 'hand')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            target = next(i for i in gs.players['opp'].units_on_board())
            actions.play_order('self', order, target=target)
            actions.drain_events()
            snapped = (getattr(target, 'suppressed', False), target.zone)
            _unpin(actions, target)
            snaps.append((snapped, target.zone))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
