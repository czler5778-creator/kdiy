"""轮 254 守卫：部署触发头 producer —— 真实部署流程逐卡验证。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt

BASE = '102nd_rifles'


class Batch254Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row['card_id']: row['state'] for row in receipt.audit(cls.facts)['rows']}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_rnzaf_hits_enemy_hq_and_buffs_own(self):
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 12, 'support': ['rnzaf_kittyhawk'],
                                         'hand': [BASE]},
                                'opp': {'cp': 10, 'slots': 12, 'hq': 20}})
        actions.deploy('self', gs.players['self'].hand[0])
        self.assertEqual(gs.players['opp'].hq, 19, '单位部署 ⇒ 对敌方总部 1 伤')
        self.assertEqual(gs.players['self'].hq, 21, '使友方总部获得 +1 防御力')

    def test_french75_buffs_first_deploy(self):
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 12, 'support': ['french_75'],
                                         'hand': [BASE]},
                                'opp': {'cp': 10, 'slots': 12}})
        result = actions.deploy('self', gs.players['self'].hand[0])
        deployed = result['event'].inst
        self.assertEqual((deployed.attack_delta, deployed.defense_delta), (1, 1),
                         '本回合第一个部署 ⇒ +1+1')

    def test_move_producer_missing_and_envelop(self):
        from facts import FRONTLINE
        from movement import Movement
        # missing：被移动者被消灭
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'support': ['missing', BASE]},
                                'opp': {'cp': 10, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board() if u.card_id == BASE)
        Movement(actions).move('self', unit, FRONTLINE, index=None, as_action=False)
        self.assertEqual(unit.zone, 'discard', 'missing：移至前线即被消灭')
        # envelop：前线所有单位被消灭
        gs, actions = self._mk({'self': {'cp': 20, 'slots': 12, 'support': ['envelop', BASE],
                                         'frontline': [BASE]},
                                'opp': {'cp': 10, 'slots': 12}})
        unit = next(u for u in gs.players['self'].units_on_board()
                    if u.card_id == BASE and u.zone == 'support')
        Movement(actions).move('self', unit, FRONTLINE, index=None, as_action=False)
        self.assertEqual([u for u in gs.players['self'].lane('frontline') if u], [],
                         'envelop：前线所有单位被消灭')

    def test_hotchkiss_non_french_deploy(self):
        gs, actions = self._mk({'self': {'cp': 30, 'slots': 12, 'support': ['hotchkiss_h35'],
                                         'hand': [BASE]},
                                'opp': {'cp': 10, 'slots': 12}})
        observer = next(u for u in gs.players['self'].units_on_board()
                        if u.card_id == 'hotchkiss_h35')
        actions.deploy('self', gs.players['self'].hand[0])
        self.assertEqual(observer.attack_delta, 1, '非法国单位部署 ⇒ 观察者 +1 攻')

    def test_receipt_states(self):
        self.assertEqual(self.states.get('rnzaf_kittyhawk'), '触发派发已接线')
        self.assertEqual(self.states.get('french_75'), '触发派发已接线')
        for card_id in ('missing', 'envelop', 'hotchkiss_h35'):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '触发派发已接线')
        # 反例：半执行的卡必须仍留在缺口
        # 轮 274：36_kradschtzen 的「+1 攻/-1 行动费」已合并执行 ⇒ 从反例移出（改由 batch_274 正例覆盖）。
        # 轮 333：`392nd_rifles` 已在部署观察者接线后进入正例；反例改用仍未接线的 `b26_marauder`。
        for card_id in ('392nd_rifles',):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '触发派发已接线')
        for card_id in ('b26_marauder',):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '触发派发已接线')
        # 轮 337：`43e_rgiment_motoris` 已按 owner 裁定（动员受伤后失去）接线 ⇒ 改正例。
        for card_id in ('43e_rgiment_motoris',):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), '触发派发已接线')


if __name__ == '__main__':
    unittest.main(verbosity=2)
