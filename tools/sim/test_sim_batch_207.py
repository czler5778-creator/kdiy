"""轮 207 守卫：a_bridge_too_far 两分支（已实现，本轮补口径）＋ bp43「无法攻击」＋回合结束加入。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
from turn_flow import TurnFlow
from combat import Combat

BRIDGE = 'a_bridge_too_far'
BP43 = 'bp43_armored_train'
ENEMY = '101_infantry_regiment'


class Batch207Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, self_hand=(), self_cp=20, opp_cp=20):
        gs = build_state(self.facts, {'self': {'cp': self_cp, 'slots': 8, 'deck': ['102nd_rifles'] * 10,
                                               'hand': list(self_hand)},
                                      'opp': {'cp': opp_cp, 'slots': 8, 'deck': ['102nd_rifles'] * 10}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _activate_bridge(self, gs, side='self'):
        counter = gs.new_instance(BRIDGE, side, 'hand')
        counter.counter_activated = True
        counter.counter_paid = 3
        gs.players[side].hand.append(counter)
        return counter

    def test_bridge_joins_panzer_when_frontline_clear(self):
        gs, actions = self._setup()
        self._activate_bridge(gs)
        TurnFlow(gs, actions).end('opp')
        board = [u.card_id for u in gs.players['self'].units_on_board()]
        self.assertIn('panzer_iiij', board, '前线可加入 ⇒ 放三号坦克 J 型')

    def test_bridge_destroys_frontline_when_occupied(self):
        gs, actions = self._setup()
        self._activate_bridge(gs)
        # 结束方（opp）前线有单位 ⇒ can_join=False ⇒ 消灭前线所有单位
        blocker = gs.new_instance(ENEMY, 'opp', FRONTLINE)
        gs.players['opp'].place(blocker, FRONTLINE)
        TurnFlow(gs, actions).end('opp')
        self.assertEqual(blocker.zone, 'discard', '否则段：前线所有单位被消灭')

    def test_bp43_cannot_attack(self):
        gs, actions = self._setup(self_hand=[BP43])
        inst = gs.players['self'].hand[0]
        deploy = actions.deploy('self', inst)
        self.assertTrue(deploy.get('ok'), deploy)
        result = Combat(actions).attack('self', inst, target_side='opp')
        self.assertFalse(result.get('ok'), result)
        self.assertIn('无法攻击', str(result.get('reason')))

    def test_other_unit_can_attack(self):
        gs, actions = self._setup(self_hand=[ENEMY])
        inst = gs.players['self'].hand[0]
        deploy = actions.deploy('self', inst, zone=FRONTLINE)
        self.assertTrue(deploy.get('ok'), deploy)
        inst.deployed_turn = -1   # 视为上一回合已入场（本测试只关心攻击守卫）
        # 对总部攻击（正例：普通单位未被「无法攻击」拦截）
        result = Combat(actions).attack('self', inst, face=True)
        self.assertTrue(result.get('ok'), result)

    def test_bp43_adds_light_infantry_at_turn_end(self):
        gs, actions = self._setup(self_hand=[BP43])
        inst = gs.players['self'].hand[0]
        actions.deploy('self', inst)
        TurnFlow(gs, actions).end('self')
        board = [u.card_id for u in gs.players['self'].units_on_board()]
        self.assertIn('light_infantry', board, '友方回合结束 ⇒ 同一阵线加入「轻步兵」')


if __name__ == '__main__':
    unittest.main(verbosity=2)
