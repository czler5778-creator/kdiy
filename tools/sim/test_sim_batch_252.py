"""轮 252 守卫：「已实现通道未认账」6 张——**逐卡运行验证**后才认账。

覆盖：`110_panzergrenadier`（攻击力≥4 友方陆军造成伤害 +3）、`13e_dragons`／`152e_rgiment`（部署门）、
`bm13n_us6`（被攻击时伤害造成前撤退）、`f1m2_pete`（支援阵线时无法被陆军攻击）、
`kv1s`（其他友方每有 1 个对战词条 +1 攻击）。
**反例**（本轮实测不成立、故不认账）：`1st_grenadier_regiment`、`black_prince`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import damage
from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE
from scenario import build_state
from combat import Combat
from movement import Movement
import receipt_execution_coverage as receipt

ENEMY = '102nd_rifles'


class Batch252Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.report = receipt.audit(cls.facts)
        cls.states = {row['card_id']: row['state'] for row in cls.report['rows']}

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    # ── 运行验证 ────────────────────────────────────────────
    def test_panzergrenadier_adds_three_damage(self):
        gs, actions = self._setup({
            'self': {'cp': 20, 'slots': 12, 'support': ['110_panzergrenadier', ENEMY]},
            'opp': {'cp': 10, 'slots': 12, 'support': [ENEMY]}})
        dealer = next(u for u in gs.players['self'].units_on_board() if u.card_id == ENEMY)
        dealer.attack_delta += 4
        enemy = gs.players['opp'].units_on_board()[0]
        before = enemy.damage
        damage.damage_unit(actions, enemy, 2, source='效果:测试', source_inst=dealer)
        self.assertEqual(enemy.damage - before, 5, '2 点基础伤害 +3（攻击力≥4 友方陆军）')

    def test_deploy_gates(self):
        gs, actions = self._setup({'self': {'cp': 30, 'slots': 12,
                                            'hand': [ENEMY, '13e_dragons']},
                                   'opp': {'cp': 10, 'slots': 12}})
        self.assertTrue(actions.deploy('self', gs.players['self'].hand[0]).get('ok'))
        gate = next(c for c in gs.players['self'].hand if c.card_id == '13e_dragons')
        result = actions.deploy('self', gate)
        self.assertFalse(result.get('ok'))
        self.assertIn('部署门', result.get('reason') or '')

        gs2, actions2 = self._setup({'self': {'cp': 20, 'slots': 4, 'hand': ['152e_rgiment']},
                                     'opp': {'cp': 10, 'slots': 12}})
        result2 = actions2.deploy('self', gs2.players['self'].hand[0])
        self.assertFalse(result2.get('ok'))
        self.assertIn('部署门', result2.get('reason') or '')

    def test_bm13n_retreats_before_damage(self):
        gs, actions = self._setup({'self': {'cp': 20, 'slots': 12, 'support': ['bm13n_us6']},
                                   'opp': {'cp': 10, 'slots': 12, 'frontline': [ENEMY]}})
        victim = gs.players['self'].units_on_board()[0]
        attacker = gs.players['opp'].units_on_board()[0]
        Combat(actions).attack('opp', attacker, target=victim)
        self.assertNotEqual(victim.zone, 'support', '被攻击时应在伤害前撤退')
        self.assertEqual(victim.damage, 0, '撤退先于伤害 ⇒ 不受伤')

    def test_f1m2_pete_cannot_be_attacked_by_land(self):
        gs, actions = self._setup({'self': {'cp': 20, 'slots': 12, 'support': ['f1m2_pete']},
                                   'opp': {'cp': 10, 'slots': 12, 'frontline': [ENEMY]}})
        victim = gs.players['self'].units_on_board()[0]
        attacker = gs.players['opp'].units_on_board()[0]
        result = Combat(actions).attack('opp', attacker, target=victim)
        self.assertFalse(result.get('ok'))
        self.assertIn('无法被陆军攻击', result.get('reason') or '')
        self.assertEqual(victim.damage, 0)

    def test_kv1s_scales_with_keywords(self):
        gs, actions = self._setup({'self': {'cp': 20, 'slots': 12, 'support': ['kv1s', ENEMY]},
                                   'opp': {'cp': 10, 'slots': 12}})
        other = next(u for u in gs.players['self'].units_on_board() if u.card_id == ENEMY)
        base = other.current_stats(gs.facts, gs)['attack']
        other.granted_keywords = {'blitz', 'guard'}
        self.assertEqual(other.current_stats(gs.facts, gs)['attack'], base + 2,
                         '每有 1 个对战词条 +1 攻击力')

    # ── 回执口径 ────────────────────────────────────────────
    def test_receipt_states(self):
        expected = {
            '110_panzergrenadier': '静态规则已接线',
            '13e_dragons': '部署门已接线',
            '152e_rgiment': '部署门已接线',
            'bm13n_us6': '静态规则已接线',
            'f1m2_pete': '静态规则已接线',
            'kv1s': '光环已接线',
            # 反例：运行验证不成立 ⇒ 必须留在缺口
            'black_prince': '触发派发已接线',  # 轮 315：部署撤退 + 前线上限均已接线
            # 轮 267：`1st_grenadier_regiment` 经真实战斗复测成立（攻击者被消灭）⇒ 改判已接线。
            '1st_grenadier_regiment': '静态规则已接线',
        }
        for card_id, state in expected.items():
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), state)


if __name__ == '__main__':
    unittest.main(verbosity=2)
