"""`bm13n_us6`（goal 轮 112）：EN「Retreat this unit before damage is applied when it is attacked.」
中「本单位被攻击时，在伤害造成前撤退。」

落点＝`combat.attack`：攻击成立（行动费已付）后、**伤害结算之前**，目标撤退并终止本次攻击
（**双方都不吃这次伤害**）。这是**触发型能力**（不是静态规则），故不改变编译尺归属，只改执行语义。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from combat import Combat
import static_rule_faces

CARD = 'bm13n_us6'
ATTACKER = 'stug_iiig'


class RetreatBeforeDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _battle(self, target_card):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              'frontline': [ATTACKER]},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 6,
                                              'support': [target_card]}})
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = next(i for i in gs.players['self'].units_on_board())
        target = next(i for i in gs.players['opp'].units_on_board())
        result = Combat(actions).attack('self', attacker, target=target)
        return gs, attacker, target, result

    def test_detector_reads_the_text(self):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 4,
                                               'support': [CARD]},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 4}})
        unit = next(i for i in gs.players['self'].units_on_board())
        self.assertTrue(static_rule_faces.retreats_before_damage(gs, unit))

    def test_target_retreats_without_any_damage(self):
        gs, attacker, target, result = self._battle(CARD)
        self.assertTrue(result['ok'], result)
        self.assertTrue(result.get('retreated_before_damage'))
        self.assertEqual(target.zone, 'hand', '目标应撤退回手牌')
        self.assertEqual(target.damage, 0, '目标不得受到伤害')
        self.assertEqual(attacker.damage, 0, '攻击方也不得吃反击伤害')

    def test_normal_target_takes_damage(self):
        """反例：普通单位作为目标 ⇒ 正常交战（目标掉血、攻击方吃反击）。"""
        gs, attacker, target, result = self._battle('101_infantry_regiment')
        self.assertTrue(result['ok'], result)
        self.assertNotIn('retreated_before_damage', result)
        self.assertEqual(target.zone, 'support')
        self.assertGreater(target.damage, 0, '普通目标应受伤')

    def test_attack_cost_still_paid(self):
        """攻击**已成立**（行动费已付）后才撤退——不是"攻击被拒"。"""
        gs, attacker, target, result = self._battle(CARD)
        self.assertTrue(result['ok'], '不是拒绝：攻击行动本身成立')
        self.assertEqual(attacker.attack_used, 1, '行动次数已消耗')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, attacker, target, result = self._battle(CARD)
            snaps.append((bool(result.get('retreated_before_damage')), target.zone,
                          target.damage, attacker.damage))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
