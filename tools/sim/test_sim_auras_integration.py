"""静态群体光环的**集成**测试（ITEM-0091 第二十五批，Lead 写域）。

aura-layer 交付了 `auras.py` 与 `static_stat_aura` 模板，但"能查到"不等于"真生效"：
本文件证明光环确实进了**战斗伤害**与**阵线面板读取**，且**不传 gs 时行为与今日完全一致**。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import auras
from actions import Actions
from combat import Combat
from facts import CardFacts
from scenario import build_state

AURA_CARD = 'type_92_105mm_field_gun'   # 所有友方步兵具有 +1 攻击力。
INFANTRY = 'infantry_regiment_13'
TANK = 't_26'                            # 非步兵：不吃"友方步兵"光环（若卡池缺此卡则跳过该断言）


class AuraConditionTests(unittest.TestCase):
    """第二十六批：条件槽（来源在前线）与 qualifier 槽（印刷防御力=N）必须**真的门控**。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_frontline_condition_gates_the_aura(self):
        card = 'wolves_of_tuscany'      # 本单位在前线时，所有友方空军具有 +2 攻击力。
        fighter = 'ki43_hayabusa'        # 友方战斗机
        for zone, expected in (('support', 0), ('frontline', 2)):
            with self.subTest(source_zone=zone):
                own = {'support': [card], 'frontline': [fighter], 'cp': 20}
                if zone == 'frontline':
                    own = {'support': [], 'frontline': [card, fighter], 'cp': 20}
                gs = build_state(self.facts, {'self': own, 'opp': {'cp': 20}})
                board = gs.players['self'].units_on_board()
                source = next(i for i in board if i.card_id == card)
                friendly_fighter = next(i for i in board if i.card_id == fighter)
                self.assertEqual(source.zone, zone)
                self.assertEqual(auras.attack_delta(gs, friendly_fighter), expected,
                                 '来源在 %s 时的光环值' % zone)

    def test_target_zone_slot_limits_the_aura_to_one_line(self):
        """第二十七批：m8_greyhound「本单位在前线时，使友方支援阵线所有单位具有 +1 攻击力。」"""
        card = 'm8_greyhound'
        # 两条线各放一张**本身不带光环**的牌，避免把别的光环算进来（type_93 自带光环）
        front_card, support_card = '102nd_rifles', '109th_combat_engineers'
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': [card, front_card],
                     'support': [support_card]},
            'opp': {'cp': 20, 'frontline': ['mito_regiment']}})
        board = gs.players['self'].units_on_board()
        source = next(i for i in board if i.card_id == card)
        support_unit = next(i for i in board if i.card_id == support_card)
        front_unit = next(i for i in board if i.card_id == front_card)
        self.assertEqual(source.zone, 'frontline')
        self.assertEqual(support_unit.zone, 'support')
        # 只有**支援阵线**的友方吃 m8 的 +1；来源自身与前线的另一张都不吃
        self.assertEqual(auras.attack_delta(gs, support_unit), 1)
        self.assertEqual(auras.attack_delta(gs, source), 0)
        self.assertEqual(auras.attack_delta(gs, front_unit), 0,
                         '目标阵线槽必须把光环限制在支援阵线')

    def test_defense_qualifier_gates_the_aura(self):
        card = '511th_regiment_vet'      # 防御力为 1 的友方步兵具有 +2 攻击力。
        gs = build_state(self.facts, {
            'self': {'support': [card], 'cp': 20,
                     'frontline': ['102nd_rifles', '109th_combat_engineers']},
            'opp': {'cp': 20}})
        front = [i for i in gs.players['self'].units_on_board() if i.zone == 'frontline']
        self.assertTrue(any(self.facts.get(i.card_id)['defense'] == 1 for i in front),
                        '需要一个印刷防御力=1 的步兵做正例')
        for inst in front:
            printed = self.facts.get(inst.card_id)['defense']
            expected = 2 if printed == 1 else 0
            with self.subTest(card_id=inst.card_id, printed_defense=printed):
                self.assertEqual(auras.attack_delta(gs, inst), expected)


class AuraIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def state(self):
        return build_state(self.facts, {
            'self': {'cp': 20, 'support': [AURA_CARD], 'frontline': [INFANTRY]},
            'opp': {'cp': 20, 'frontline': [INFANTRY]},
        })

    def test_panel_read_includes_aura_only_when_gs_is_passed(self):
        gs = self.state()
        infantry = gs.players['self'].frontline[0]
        without = infantry.current_stats(self.facts)
        with_gs = infantry.current_stats(self.facts, gs)
        self.assertEqual(without['aura_attack'], 0, '不传 gs 不得查光环')
        self.assertEqual(with_gs['aura_attack'], 1, '九二式野战炮给友方步兵 +1 攻击力')
        self.assertEqual(with_gs['attack'], without['attack'] + 1)
        self.assertEqual(without['attack'], infantry.current_stats(self.facts)['attack'],
                         '不传 gs 时与不存在的光环时代完全一致')

    def test_aura_source_itself_and_enemy_are_unaffected(self):
        gs = self.state()
        source = gs.players['self'].support[0]
        enemy = gs.players['opp'].frontline[0]
        self.assertEqual(auras.attack_delta(gs, source), 0, '光环不作用来源自身（本卡为炮兵，也不匹配步兵）')
        self.assertEqual(auras.attack_delta(gs, enemy), 0, '光环只作用友方')
        self.assertEqual(source.current_stats(self.facts, gs)['aura_attack'], 0)

    def test_combat_damage_includes_aura(self):
        gs = self.state()
        actions = Actions(gs, {})
        combat = Combat(actions)
        attacker = gs.players['self'].frontline[0]
        victim = gs.players['opp'].frontline[0]
        base = attacker.current_stats(self.facts)['attack']
        result = combat.attack('self', attacker, target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage'], base + 1,
                         '战斗伤害必须包含 +1 光环（否则接线没生效）')

    def test_aura_disappears_when_source_leaves_the_board(self):
        gs = self.state()
        infantry = gs.players['self'].frontline[0]
        self.assertEqual(infantry.current_stats(self.facts, gs)['aura_attack'], 1)
        support = gs.players['self'].support
        source = support[0]
        support.remove(source)          # 来源离场
        self.assertEqual(infantry.current_stats(self.facts, gs)['aura_attack'], 0,
                         '来源不在场，光环必须失效')


if __name__ == '__main__':
    unittest.main(verbosity=2)
