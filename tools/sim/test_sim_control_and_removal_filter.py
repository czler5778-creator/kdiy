"""`effects_control` 与移除族阵营词的用例（ITEM-0091，goal 第 19 批）。

证明：①两张真卡编译到 `control_unit`（`confusion` 带「直到回合结束」）；②控制真的把敌方单位
移到我方同一战线并改归属；③「花费不大于 N」限定词生效（超限目标拒绝）；④**临时控制在回合结束时归还**；
⑤我方战线满员时拒绝；⑥`ki67_peggy`「部署：移除 1 个攻击力不大于 3 的敌方单位。」编译成 `remove_unit`，
攻击力达标者被移除、超限者拒绝。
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

CARDS = {'39th_rifle_regiment': False, 'confusion': True}


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile(self):
        for cid, temporary in CARDS.items():
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], 'control_unit')
                self.assertEqual(compiled['temporary'], temporary)

    def test_removal_with_side_word_and_threshold_compiles(self):
        entry = self.facts.get('ki67_peggy')
        compiled = compile_effect(entry['effect'].strip(), entry['type'])
        self.assertIsNotNone(compiled, entry['effect'])
        self.assertEqual(compiled['name'], 'remove_unit')


class ControlBehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def _cheap_enemy(self):
        # `554th_rifle_regiment` 花费 0（≤2），可被 39th／confusion 接管
        return '554th_rifle_regiment'

    def test_control_moves_the_unit_to_my_side(self):
        gs, actions = self._setup({'self': {'cp': 30}, 'opp': {'cp': 30, 'support': [self._cheap_enemy()]}})
        target = gs.players['opp'].units_on_board()[0]
        result = self._plan('39th_rifle_regiment')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.owner, 'self', '控制后归属应为己方')
        self.assertIn(target, gs.players['self'].lane(target.zone))
        self.assertNotIn(target, gs.players['opp'].lane(target.zone))
        self.assertFalse(result['temporary'])

    def test_control_respects_the_cost_threshold(self):
        gs, actions = self._setup({'self': {'cp': 30}, 'opp': {'cp': 30, 'support': ['tiger_ih']}})
        target = gs.players['opp'].units_on_board()[0]
        result = self._plan('39th_rifle_regiment')['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'], '花费超限的目标必须拒绝')
        self.assertEqual(target.owner, 'opp')

    def test_temporary_control_returns_at_turn_end(self):
        gs, actions = self._setup({'self': {'cp': 30}, 'opp': {'cp': 30, 'support': [self._cheap_enemy()]}})
        target = gs.players['opp'].units_on_board()[0]
        result = self._plan('confusion')['run'](actions, 'self', target=target)
        self.assertTrue(result['ok'], result)
        self.assertEqual(target.owner, 'self')
        import effects_control
        gs.turn += 1
        restored = effects_control.expire_controlled(gs)
        self.assertEqual(restored, [target.inst], '回合结束应归还')
        self.assertEqual(target.owner, 'opp')

    def test_full_lane_refuses_control(self):
        # 支援阵线上限 4（`facts.LANE_CAPACITY`）⇒ 放满 4 个
        spec = {'self': {'cp': 30, 'support': ['554th_rifle_regiment', '102_grenadier',
                                               '102_grenadier_vet', '109th_combat_engineers']},
                'opp': {'cp': 30, 'support': [self._cheap_enemy()]}}
        gs, actions = self._setup(spec)
        target = gs.players['opp'].units_on_board()[0]
        result = self._plan('39th_rifle_regiment')['run'](actions, 'self', target=target)
        self.assertFalse(result['ok'], '我方战线满员时应拒绝')
        self.assertIn('满', result['reason'])

    def test_removal_with_attack_threshold(self):
        gs, actions = self._setup({'self': {'cp': 30}, 'opp': {'cp': 30, 'support': ['102nd_rifles']}})
        weak = gs.players['opp'].units_on_board()[0]
        plan = self._plan('ki67_peggy')
        result = plan['run'](actions, 'self', target=weak)
        self.assertTrue(result['ok'], result)
        self.assertEqual(weak.zone, 'removed', '攻击力达标的敌方单位应被移除')
        gs2, actions2 = self._setup({'self': {'cp': 30}, 'opp': {'cp': 30, 'support': ['tiger_ih']}})
        strong = gs2.players['opp'].units_on_board()[0]
        refused = plan['run'](actions2, 'self', target=strong)
        self.assertFalse(refused['ok'], '攻击力超限的目标必须拒绝')


if __name__ == '__main__':
    unittest.main(verbosity=2)
