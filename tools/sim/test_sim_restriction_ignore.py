"""限制的**否定光环**（goal 轮 54）：`nara_regiment`「所有友方单位忽略“无法攻击敌方总部”。」。

此前：编译 `None`（无模板）＋无消费者 ⇒ 两把尺都不动。本批：模板 `ignore_restriction_aura`
（旗标必须命中既有旗标名表，否则如实拒绝）＋消费者 `restriction_ignore.ignored_flags`
（扫本方场上来源、复用 `auras._matches`）＋`has_restriction` 扣除被忽略旗标。

真实入口：`Combat.attack(..., face=True)`（第 104 行按 `has_restriction` 判定）。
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
import effects_restriction_conjunction as restrictions
import restriction_ignore

SOURCE = 'nara_regiment'
BLOCKED = '28cm_coastal_howitzer'      # 牌文含「无法攻击敌方总部。」
OTHER = '102nd_rifles'


class RestrictionIgnoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, with_source=True):
        support = [OTHER, BLOCKED] if with_source else [BLOCKED, OTHER]
        if with_source:
            support = [SOURCE, BLOCKED, OTHER]
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': support},
                                      'opp': {'cp': 30, 'support': ['irish_guards']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def test_compiles_to_the_ignore_template(self):
        compiled = compile_effect('所有友方单位忽略“无法攻击敌方总部”。', 'infantry')
        self.assertIsNotNone(compiled, '此前编译为 None（两把尺都不动）')
        self.assertEqual(compiled['name'], 'ignore_restriction_aura')
        self.assertEqual(compiled['aura']['ignored_flag'], '无法攻击敌方总部')
        # 反面：旗标名不在既有旗标表里 ⇒ 如实拒绝
        self.assertIsNone(compile_effect('所有友方单位忽略“无法做某事”。', 'infantry'))

    def test_ignored_flag_needs_the_source(self):
        gs, _actions = self._setup(with_source=True)
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == BLOCKED)
        self.assertIn('无法攻击敌方总部', restriction_ignore.ignored_flags(gs, unit),
                      '来源在场时该旗标应被忽略')
        self.assertFalse(restrictions.has_restriction(gs, unit, '无法攻击敌方总部'))
        gs2, _a2 = self._setup(with_source=False)
        unit2 = next(i for i in gs2.players['self'].units_on_board() if i.card_id == BLOCKED)
        self.assertNotIn('无法攻击敌方总部', restriction_ignore.ignored_flags(gs2, unit2))
        self.assertTrue(restrictions.has_restriction(gs2, unit2, '无法攻击敌方总部'),
                        '无来源时应恢复限制（反例）')

    def test_enemy_units_are_not_helped(self):
        gs, _actions = self._setup(with_source=True)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        self.assertNotIn('无法攻击敌方总部', restriction_ignore.ignored_flags(gs, enemy),
                         '否定光环只作用于本方（反例）')

    def test_real_face_attack_is_allowed_with_the_source(self):
        gs, actions = self._setup(with_source=True)
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == BLOCKED)
        from combat import Combat
        result = Combat(actions).attack('self', unit, None, face=True)
        self.assertTrue(result['ok'], '有 `nara_regiment` 时该单位应能攻击敌方总部：%s' % result)

    def test_real_face_attack_is_blocked_without_the_source(self):
        gs, actions = self._setup(with_source=False)
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == BLOCKED)
        from combat import Combat
        result = Combat(actions).attack('self', unit, None, face=True)
        self.assertFalse(result['ok'], '无来源时仍应被限制挡住')
        self.assertIn('无法攻击敌方总部', result.get('reason', ''))

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(with_source=True)
            unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == BLOCKED)
            Combat = __import__('combat').Combat
            Combat(actions).attack('self', unit, None, face=True)
            snaps.append((gs.players['opp'].hq, unit.attack_used))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
