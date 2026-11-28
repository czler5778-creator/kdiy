"""轮 249 守卫：总部事件观察者族（5 张真实卡）。

「友方总部获得防御力时，…」：73e_rgiment_dinfanterie（+1+1）／commandos_kieffer（随机敌方 1 伤）／
                          fiat_c_r_32（随机完全修复 1 个友方单位）。
「友方总部受到伤害时，…」：173rd_guard_rifles（+1 攻击）／456th_rifle_regiment（+1+1 和守护）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import damage
import event_hooks
from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from randomness import Rng

ENEMY = '102nd_rifles'


class Batch249Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, observer):
        gs = build_state(self.facts, {
            'self': {'cp': 10, 'slots': 12, 'support': [observer, '102nd_rifles'],
                     'deck': ['102nd_rifles'] * 5},
            'opp': {'cp': 10, 'slots': 12, 'support': [ENEMY], 'hq': 20}},
        )
        gs.active = 'self'
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck.rng = Rng(5)
        unit = next(i for i in gs.players['self'].units_on_board() if i.card_id == observer)
        return gs, actions, unit

    def test_73e_buffs_self_on_hq_defense_gain(self):
        gs, actions, unit = self._setup('73e_rgiment_dinfanterie')
        before = unit.current_stats(gs.facts, gs)
        event_hooks.on_hq_defense_gained(actions, 'self', 2)
        after = unit.current_stats(gs.facts, gs)
        self.assertEqual((after['attack'] - before['attack'], after['defense'] - before['defense']),
                         (1, 1), '「获得 +1+1」应加在观察者自己身上')

    def test_commandos_kieffer_random_enemy_damage(self):
        gs, actions, unit = self._setup('commandos_kieffer')
        enemy = next(i for i in gs.players['opp'].units_on_board() if i.card_id == ENEMY)
        before = enemy.damage
        event_hooks.on_hq_defense_gained(actions, 'self', 2)
        self.assertEqual(enemy.damage - before, 1, '随机敌方目标 1 点伤害（唯一敌方单位 ⇒ 确定）')

    def test_fiat_random_friendly_repair(self):
        gs, actions, unit = self._setup('fiat_c_r_32')
        # 两个友方都受伤，随机修复其中 1 个 ⇒ 总伤害减少 1（避免随机挑到未受伤者）
        units = list(gs.players['self'].units_on_board())
        for inst in units:
            inst.damage = 1
        total_before = sum(i.damage for i in units)
        event_hooks.on_hq_defense_gained(actions, 'self', 2)
        total_after = sum(i.damage for i in units)
        self.assertEqual(total_before - total_after, 1, '随机完全修复 1 个友方单位')

    def test_173rd_gains_attack_on_hq_damage(self):
        gs, actions, unit = self._setup('173rd_guard_rifles')
        event_hooks.on_hq_damaged(actions, 'self', 2)
        self.assertEqual(unit.attack_delta, 1, '「获得 +1 攻击力」加在观察者自身')

    def test_456th_gains_buff_and_guard(self):
        gs, actions, unit = self._setup('456th_rifle_regiment')
        event_hooks.on_hq_damaged(actions, 'self', 2)
        self.assertEqual((unit.attack_delta, unit.defense_delta), (1, 1))
        self.assertIn('guard', getattr(unit, 'granted_keywords', set()) or set())

    def test_damage_hq_is_the_real_producer(self):
        gs, actions, unit = self._setup('173rd_guard_rifles')
        damage.damage_hq(actions, 'self', 2)
        self.assertEqual(unit.attack_delta, 1, 'damage_hq 落地后应派发「友方总部受到伤害时」观察者')


if __name__ == '__main__':
    unittest.main(verbosity=2)
