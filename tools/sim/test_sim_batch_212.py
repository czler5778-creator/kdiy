"""轮 212 守卫：亡计族 2 张（bryansk_irregulars／ilyushin_il10）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import damage
import effect_lang

BRYANSK = 'bryansk_irregulars'
ILYUSHIN = 'ilyushin_il10'
FILLER = '101_infantry_regiment'


class Batch212Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, support_self=(), support_opp=()):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'support': list(support_self)},
                                      'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'support': list(support_opp)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def kill(self, actions, inst, side='self'):
        # 既有惯例：用「消灭 1 个单位」的编译产物触发死亡派发（恰好一次）
        return effect_lang.compile_effect('消灭 1 个单位')['run'](actions, side, inst)

    def test_bryansk_damages_this_turn_damagers(self):
        gs, actions = self._setup(support_self=[BRYANSK])
        bryansk = next(u for u in gs.players['self'].units_on_board() if u.card_id == BRYANSK)
        attacker = gs.new_instance(FILLER, 'self', 'support')
        gs.players['self'].support.append(attacker)
        # 用 damage_unit 记录"攻击者伤害过 bryansk"（走 damaged_by_turn 账本）
        damage.damage_unit(actions, bryansk, 1, source='测试', source_inst=attacker)
        attacker_before = attacker.damage
        self.kill(actions, bryansk)
        self.assertEqual(bryansk.zone, 'discard')
        self.assertEqual(attacker.damage, attacker_before + 3,
                         '亡计：对本回合伤害过本单位者造成 3 点伤害')

    def test_bryansk_no_damagers_no_effect(self):
        gs, actions = self._setup(support_self=[BRYANSK])
        bryansk = next(u for u in gs.players['self'].units_on_board() if u.card_id == BRYANSK)
        bystander = gs.new_instance(FILLER, 'self', 'support')
        gs.players['self'].support.append(bystander)
        self.kill(actions, bryansk)
        self.assertEqual(bystander.damage, 0, '反例：没伤害过本单位者不受影响')

    def test_ilyushin_joins_last_destroyed_friendly_ground(self):
        gs, actions = self._setup(support_self=[ILYUSHIN, FILLER])
        units = [u for u in gs.players['self'].units_on_board()]
        ground = next(u for u in units if u.card_id == FILLER)
        fighter = next(u for u in units if u.card_id == ILYUSHIN)
        self.kill(actions, ground)
        self.kill(actions, fighter)
        after_support = [u.card_id for u in gs.players['self'].units_on_board()]
        self.assertIn(FILLER, after_support, '亡计：把上 1 个被消灭的友方陆军加入支援阵线')

    def test_ilyushin_without_prior_ground_loss(self):
        gs, actions = self._setup(support_self=[ILYUSHIN])
        fighter = next(u for u in gs.players['self'].units_on_board() if u.card_id == ILYUSHIN)
        before_support = [u.card_id for u in gs.players['self'].units_on_board()]
        self.kill(actions, fighter)
        after_support = [u.card_id for u in gs.players['self'].units_on_board()]
        self.assertEqual(after_support, [], '反例：没有被消灭的友方陆军 ⇒ 不加入')
        self.assertEqual(len(before_support), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
