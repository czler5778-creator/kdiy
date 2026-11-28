"""「友方单位升为老兵时」／「友方部署其他攻击力不小于 4 的单位时」两条触发面（goal 轮 80）。

`heinkel_he_59`：「一回合一次，友方单位升为老兵时，抽 1 张牌，获得 1 个指挥点。」
`feldherrnhalle_rifles`：「一回合一次，友方部署其他攻击力不小于 4 的单位时，获得 2 个指挥点。」

两处生产点都已存在（`promotion.Promotion.promote` 是所有晋升路径的唯一出口；`actions.deploy` 成功占位之后），
本批与轮 74/75/78/79 同法直接在生产点触发观察者，限频复用 `gs.once_per_turn`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from promotion import Promotion
import promote_deploy_face

PROMOTE_WATCHER = 'heinkel_he_59'
DEPLOY_WATCHER = 'feldherrnhalle_rifles'
PROMOTE_TARGET = '50_infantry_regiment'      # 有老兵版本（`50_infantry_regiment_vet`）
STRONG_UNIT = '1005th_rifles'                # 攻击力 ≥4 的单位（轮 73 已确认花费>3）
WEAK_UNIT = 'irish_guards'                   # 攻击力较低的单位（反例）


class PromoteDeployFaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, self_support, hand=None):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 8,
                                               'hand': list(hand or []), 'support': list(self_support)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 8}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planners_read_both_faces(self):
        promote = promote_deploy_face.plan_promote('一回合一次，友方单位升为老兵时，抽 1 张牌，获得 1 个指挥点。')
        self.assertTrue(promote['once_per_turn'])
        self.assertEqual(promote['body'], '抽 1 张牌，获得 1 个指挥点。')
        deploy = promote_deploy_face.plan_deploy_stat('一回合一次，友方部署其他攻击力不小于 4 的单位时，获得 2 个指挥点。')
        self.assertEqual(deploy['attack_min'], 4)
        self.assertIsNone(promote_deploy_face.plan_promote('抽 1 张牌。'))

    def test_promotion_triggers_the_face(self):
        gs, actions = self._setup([PROMOTE_WATCHER, PROMOTE_TARGET])
        target = next(i for i in gs.players['self'].units_on_board()
                      if i.card_id == PROMOTE_TARGET)
        hand_before = len(gs.players['self'].hand)
        cp_before = gs.players['self'].command_points
        out = Promotion(gs).promote(target)
        self.assertTrue(out['ok'], out)
        receipts = out.get('promote_face') or []
        self.assertTrue(receipts, '晋升后应观察到该面')
        self.assertEqual(receipts[0]['card_id'], PROMOTE_WATCHER)
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1, '「抽 1 张牌」应真的抽到')
        self.assertEqual(gs.players['self'].command_points, cp_before + 1, '「获得 1 个指挥点」应真的生效')

    def test_deploy_of_strong_unit_triggers_the_face(self):
        gs, actions = self._setup([DEPLOY_WATCHER], hand=[STRONG_UNIT])
        unit = next(i for i in gs.players['self'].hand if i.card_id == STRONG_UNIT)
        cp_before = gs.players['self'].command_points
        res = actions.deploy('self', unit)
        self.assertTrue(res['ok'], res)
        receipts = res.get('deploy_stat_face') or []
        self.assertTrue(receipts, '部署攻击力≥4 的单位后应观察到该面')
        self.assertIn('grant_cp', receipts[0]['templates'], '部署面正文应执行到 grant_cp')
        expected = cp_before - res['cost'] + 2      # 部署要付费用，再 +2 指挥点
        self.assertEqual(gs.players['self'].command_points, expected,
                         '「获得 2 个指挥点」应真的生效（计入部署费）')

    def test_deploy_of_weak_unit_does_not_trigger(self):
        """反例：部署攻击力 <4 的单位不触发。"""
        gs, actions = self._setup([DEPLOY_WATCHER], hand=[WEAK_UNIT])
        attack = gs.facts.get(WEAK_UNIT)['attack'] or 0
        if attack >= 4:
            self.skipTest('夹具单位攻击力不小于 4，无法作为反例')
        unit = next(i for i in gs.players['self'].hand if i.card_id == WEAK_UNIT)
        res = actions.deploy('self', unit)
        self.assertTrue(res['ok'], res)
        self.assertNotIn('deploy_stat_face', res, '攻击力不足不得触发（反例）')

    def test_observer_itself_deploying_does_not_trigger_other_filter(self):
        """反例：「部署**其他**…」——观察者自己部署不算"其他"。"""
        gs, actions = self._setup([], hand=[DEPLOY_WATCHER])
        unit = next(i for i in gs.players['self'].hand if i.card_id == DEPLOY_WATCHER)
        res = actions.deploy('self', unit)
        self.assertTrue(res['ok'], res)
        self.assertNotIn('deploy_stat_face', res, '自己部署不得触发"部署其他单位"（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, _actions = self._setup([PROMOTE_WATCHER, PROMOTE_TARGET])
            target = next(i for i in gs.players['self'].units_on_board()
                          if i.card_id == PROMOTE_TARGET)
            out = Promotion(gs).promote(target)
            snaps.append((len(out.get('promote_face') or []), len(gs.players['self'].hand)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
