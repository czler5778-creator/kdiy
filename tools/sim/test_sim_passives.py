"""被动伤害修正接入战斗层的正反用例（ITEM-0091 第二十一批）。

被测物：`passives`（唯一消费者）＋ `combat.attack` 的两处接线。
每条用例都用**真实牌文**（按卡号从卡池取），并给出反例：不该生效时伤害必须不变。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import passives
from actions import Actions
from combat import Combat
from facts import FRONTLINE, CardFacts, SUPPORT
from scenario import build_state


class PassiveSpecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def arena(self, victim_id, attacker_id='infantry_regiment_13', side='opp'):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': [attacker_id]},
            'opp': {'cp': 20, 'frontline': [victim_id]},
        })
        actions = Actions(gs, {})
        attacker = gs.players['self'].frontline[0]
        victim = gs.players[side].frontline[0]
        return gs, actions, attacker, victim

    def test_real_card_texts_are_used(self):
        for card_id, tail in (('p39_airacobra', '受到的对战伤害 -2'),
                              ('2nd_california', '受到的对战伤害至多为 1'),
                              ('2nd_marines_battalion', '受到的对战伤害翻倍'),
                              ('593rd_jasco', '友方总部受到的伤害 -1')):
            with self.subTest(card_id=card_id):
                self.assertIn(tail, self.facts.get(card_id)['effect'])

    def test_combat_reduction_only_applies_versus_the_named_type(self):
        gs, actions, attacker, victim = self.arena('p39_airacobra')
        specs = passives.unit_specs(gs, victim)
        self.assertEqual([s['template'] for s in specs], ['unit_combat_damage_reduction'])
        reduced, steps = passives.combat_damage(gs, victim, 5, attacker=attacker)
        self.assertEqual(reduced, 3, 'P-39 对抗陆军时减 2（攻击者是步兵）')
        self.assertEqual(steps[0]['value'], -2, 'spec 的 value 带符号（减伤为负）')
        # 反例：换一个非陆军的攻击者（战斗机）→ 不减
        gs2, actions2, fighter, victim2 = self.arena('p39_airacobra',
                                                     attacker_id='ki43_hayabusa')
        kept, steps2 = passives.combat_damage(gs2, victim2, 5, attacker=fighter)
        self.assertEqual(kept, 5, '对抗空军不减伤')
        self.assertEqual(steps2[0]['skipped'], 'versus mismatch')

    def test_cap_and_multiplier_are_applied(self):
        gs, actions, attacker, cap_unit = self.arena('2nd_california')
        capped, _ = passives.combat_damage(gs, cap_unit, 6, attacker=attacker)
        self.assertEqual(capped, 1, '至多为 1')
        gs2, actions2, attacker2, doubled = self.arena('2nd_marines_battalion')
        got, _ = passives.combat_damage(gs2, doubled, 3, attacker=attacker2)
        self.assertEqual(got, 6, '受到的伤害翻倍')

    def test_units_without_passive_take_full_damage(self):
        gs, actions, attacker, plain = self.arena('mito_regiment')
        self.assertEqual(passives.unit_specs(gs, plain), [])
        kept, steps = passives.combat_damage(gs, plain, 4, attacker=attacker)
        self.assertEqual((kept, steps), (4, []))

    def test_hq_reduction_uses_on_board_source(self):
        gs = build_state(self.facts, {'self': {'support': ['593rd_jasco']},
                                      'opp': {'support': []}})
        value, steps = passives.hq_damage(gs, 'self', 3)
        self.assertEqual(value, 2)
        self.assertEqual(steps[0]['template'], 'hq_damage_reduction')
        # 反例：来源不在场（抑制后牌文为空）→ 不减
        inst = gs.players['self'].support[0]
        inst.inhibit()
        self.assertEqual(passives.hq_damage(gs, 'self', 3)[0], 3)

    def test_order_of_application_is_documented_and_reported(self):
        """多种修正并存时的顺序无官方条文：本实现 先倍率→再减伤→最后上限，并回报明细。"""
        gs, actions, attacker, victim = self.arena('mito_regiment')
        original = passives.unit_specs
        passives.unit_specs = lambda gs_, inst: [
            {'template': 'unit_combat_damage_multiplier', 'scope': 'self_combat', 'multiplier': 2},
            {'template': 'unit_combat_damage_reduction', 'scope': 'self_combat', 'value': -1},
            {'template': 'unit_combat_damage_cap', 'scope': 'self_combat', 'cap': 3},
        ]
        try:
            value, steps = passives.combat_damage(gs, victim, 4, attacker=attacker)
        finally:
            passives.unit_specs = original
        self.assertEqual(value, 3, '4×2=8 → 减 1 = 7 → 上限 3')
        self.assertEqual([s.get('after') for s in steps], [8, 7, 3])


class CombatWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_attack_uses_the_passive_pipeline(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['infantry_regiment_13']},
            'opp': {'cp': 20, 'frontline': ['2nd_california']},
        })
        actions = Actions(gs, {})
        combat = Combat(actions)
        attacker = gs.players['self'].frontline[0]
        victim = gs.players['opp'].frontline[0]
        result = combat.attack('self', attacker, target=victim)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['damage_dealt'], 1, '加州第 2 团受到的对战伤害至多为 1')
        self.assertEqual(victim.damage, 1)
        self.assertTrue(any(s['template'] == 'unit_combat_damage_cap'
                            for s in result['passive_steps']))

    def test_face_attack_uses_hq_reduction(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'frontline': ['infantry_regiment_13']},
            'opp': {'cp': 20, 'support': ['593rd_jasco']},
        })
        actions = Actions(gs, {})
        combat = Combat(actions)
        attacker = gs.players['self'].frontline[0]
        before = gs.players['opp'].hq
        result = combat.attack('self', attacker, face=True)
        self.assertTrue(result['ok'], result)
        self.assertEqual(gs.players['opp'].hq, before - max(0, result['damage']))
        self.assertTrue(any(s['template'] == 'hq_damage_reduction'
                            for s in result['passive_steps']))
        self.assertLess(result['damage'], attacker.current_stats(self.facts)['attack'])


class AttackerPassiveTests(unittest.TestCase):
    """第四十批：**攻击方**「对X造成的伤害 +N」终于有人消费（此前只登记不生效）。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _attack(self, attacker_id, defender_id=None, face=False):
        from triggers import RuleRegistry
        spec = {'self': {'cp': 20, 'frontline': [attacker_id]}, 'opp': {'cp': 20}}
        if defender_id:
            spec['opp']['frontline'] = [defender_id]
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].frontline[0]
        defender = gs.players['opp'].frontline[0] if defender_id else None
        before = gs.players['opp'].hq
        result = Combat(actions).attack('self', attacker, target=defender, face=face)
        return result, (before - gs.players['opp'].hq)

    def test_bonus_versus_hq(self):
        """185th_brigade「对总部造成的伤害 +3」——打总部 1+3=4。"""
        result, hq_loss = self._attack('185th_brigade', face=True)
        self.assertEqual(result['damage'], 4)
        self.assertEqual(hq_loss, 4)
        self.assertEqual(result['attacker_passive_steps'][0]['matched'], ['hq'])

    def test_bonus_versus_matching_unit_type(self):
        """dewoitine D.520「对空军造成的伤害 +2」——打战斗机 3+2=5。"""
        result, _ = self._attack('dewoitine_d_520', 'ki43_hayabusa')
        self.assertEqual(result['damage_dealt'], 5)
        self.assertEqual(result['attacker_passive_steps'][0]['value'], 2)

    def test_bonus_does_not_apply_to_a_non_matching_type(self):
        """反例：同一张牌打步兵不得加成。"""
        result, _ = self._attack('dewoitine_d_520', '102nd_rifles')
        self.assertEqual(result['damage_dealt'], 3, '对空军 +2 不该作用到步兵')
        self.assertEqual(result['attacker_passive_steps'], [])

    def test_bonus_versus_land_and_hq(self):
        """p40_warhawk「对陆军和总部造成的伤害 +3」——打步兵 2+3=5。"""
        result, _ = self._attack('p40_warhawk', '102nd_rifles')
        self.assertEqual(result['damage_dealt'], 5)


class DoubleDamageTests(unittest.TestCase):
    """第四十一批：ot34「对步兵和总部造成双倍伤害」——模板放宽后编译，并由战斗层乘以 2。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _attack(self, attacker_id, defender_id):
        from triggers import RuleRegistry
        gs = build_state(self.facts, {'self': {'cp': 20, 'frontline': [attacker_id]},
                                      'opp': {'cp': 20, 'frontline': [defender_id]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].frontline[0]
        defender = gs.players['opp'].frontline[0]
        result = Combat(actions).attack('self', attacker, target=defender)
        return result, attacker.current_stats(self.facts)['attack']

    def test_compiles_with_multi_target_types(self):
        from effect_lang import compile_effect
        compiled = compile_effect(self.facts.get('ot34')['effect'].strip(), 'tank')
        self.assertIsNotNone(compiled)
        # 第四十一批：多目标双倍伤害由**既有**模板 damage_multiplier_vs 承担
        # （我最初新开 double_damage_vs_type 抢了它，被 batch-6 的冻结测试当场抓住，已回退）
        self.assertEqual(compiled['name'], 'damage_multiplier_vs')
        self.assertEqual(compiled['types'], ['infantry', 'hq'])

    def test_doubles_damage_versus_infantry(self):
        result, base = self._attack('ot34', '102nd_rifles')
        self.assertEqual(result['damage_dealt'], base * 2, '对步兵应翻倍')
        self.assertTrue(any(step['template'] == 'damage_multiplier_vs'
                            for step in result['attacker_passive_steps']))

    def test_does_not_double_versus_a_tank(self):
        # 反例用**坦克**做目标：坦克不能攻击空军，空军不合法；坦克是合法目标但不在加成范围
        result, base = self._attack('ot34', '3_7cm_flak_37')
        self.assertEqual(result['damage_dealt'], base, '对坦克不得翻倍（只对步兵和总部）')
        self.assertEqual(result['attacker_passive_steps'], [])


class ConditionalDoubleDamageTests(unittest.TestCase):
    """第四十三批：「若<条件>，造成双倍伤害」——条件不满足**必须不翻倍**。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _attack(self, attacker_id, defender_id=None, slots=12, enemy_frontline=True,
                zone='frontline', own_extra_frontline=None):
        from triggers import RuleRegistry
        opp = {'cp': 20}
        if defender_id:
            opp['frontline'] = [defender_id]
        mine = {'cp': 20, 'slots': slots, zone: [attacker_id]}
        if own_extra_frontline and zone != 'frontline':
            mine['frontline'] = [own_extra_frontline]
        gs = build_state(self.facts, {'self': mine, 'opp': opp})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].units_on_board()[0]
        target = gs.players['opp'].frontline[0] if defender_id else None
        result = Combat(actions).attack('self', attacker, target=target,
                                        face=defender_id is None)
        return result, attacker.current_stats(self.facts)['attack']

    def test_cp_slots_condition_gates_doubling(self):
        """238th_regiment「若指挥点槽数不大于 3，造成双倍伤害。」"""
        doubled, base = self._attack('238th_regiment', '102nd_rifles', slots=3)
        self.assertEqual(doubled['damage_dealt'], base * 2, '槽数 3 ≤ 3 → 翻倍')
        plain, base2 = self._attack('238th_regiment', '102nd_rifles', slots=5)
        self.assertEqual(plain['damage_dealt'], base2, '槽数 5 > 3 → 不得翻倍')
        self.assertEqual(plain['attacker_passive_steps'], [])

    def test_frontline_empty_condition_gates_doubling(self):
        """blenheim_mk_i「若前线没有单位，造成双倍伤害。」

        **第五十九批按官方语义修正**（取证 task-25 ①b）：官方英文 "if **the** frontline is empty"，
        所有者词条写明"前线是双方之间单一战线，同一时间只允许一方占领"——
        因此**任一方占线即非空**。原实现只看**对方**前线，会导致"本方占线也翻倍"的错误。
        """
        # ① 双方前线皆空（攻击者站支援线）→ 翻倍
        doubled, base = self._attack('blenheim_mk_i', zone='support')
        self.assertEqual(doubled['damage'], base * 2, '前线无人 → 打总部翻倍')
        # ② 本方前线有单位（攻击者在支援线）→ 不得翻倍
        plain_own, base2 = self._attack('blenheim_mk_i', zone='support',
                                        own_extra_frontline='102nd_rifles')
        self.assertEqual(plain_own['damage'], base2, '本方占线 → 不得翻倍')
        # ③ 攻击者自己站前线 → 前线已被占 → 不得翻倍（原实现会错翻倍）
        plain_self, base3 = self._attack('blenheim_mk_i')
        self.assertEqual(plain_self['damage'], base3, '攻方自身占线 → 不得翻倍')

    def test_unverifiable_condition_is_refused(self):
        """**判不出来的条件仍必须整条拒绝**。

        轮 186：`22nd_marines_vet`「若卡组顶是海军牌」已可判（`naval_rules.is_naval_instance`）⇒
        不再是反例；这里改用**仍未建模**的条件形状守住 fail-closed。
        """
        from effect_lang import compile_effect
        compiled = compile_effect('若敌方总部具有免疫，造成双倍伤害。', 'infantry')
        self.assertIsNone(compiled, '判不出来的条件必须拒绝，不得无条件翻倍')


class AttackerPassiveOrderTests(unittest.TestCase):
    """第十九批：攻击方「固定加成 vs 倍率」的**先后**已由所有者客户端观测确定。

    观测 ①（2026-10-07，所有者提供）：结果符合 **2(A+N)**，即**先加固定加成、再乘倍率**。
    此前实现为 2A+N（先乘后加），据此**否证并修正**。卡池里没有单卡兼具两种效果，
    因此本用例采用「结构断言（源码顺序）＋行为断言（回报字段）」双证，而不是伪造单卡。
    """

    def test_combat_applies_bonus_before_multiplier(self):
        import pathlib as _p
        src = (_p.Path(__file__).resolve().parent / 'combat.py').read_text(encoding='utf-8')
        self.assertEqual(src.count('passives.attacker_bonus'), 2, '两处（总部/单位）都应先算加成')
        self.assertEqual(src.count('passives.attacker_multiplier'), 2)
        for bonus_call in [m for m in range(len(src)) if src.startswith('passives.attacker_bonus', m)]:
            later = src.find('passives.attacker_multiplier', bonus_call)
            self.assertNotEqual(later, -1, '加成之后必须紧跟倍率计算')
            self.assertLess(bonus_call, later, '顺序必须是 加成 → 倍率（观测①：2(A+N)）')

    def test_attack_reports_the_documented_order(self):
        from triggers import RuleRegistry
        gs = build_state(CardFacts(), {'self': {'cp': 20, 'slots': 12, 'frontline': ['185th_brigade']},
                                       'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].units_on_board()[0]
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertEqual(result.get('attacker_passive_order'), '加成→倍率（依据所有者观测 ①）')


class VictimOrderTests(unittest.TestCase):
    """受害者三段结算顺序：**按所有者指令确定为 倍率 → 固定减伤 → 伤害上限**（2026-10-09）。

    **性质声明**：这是所有者给出的**设计决策**，不是官方条文核实；`officially_verified` 仍为 false。
    本用例用**源码顺序**锁住该口径，防止后续改动悄悄调换。
    """

    def test_victim_pipeline_order_is_multiplier_reduction_cap(self):
        import pathlib as _p
        src = (_p.Path(__file__).resolve().parent / 'passives.py').read_text(encoding='utf-8')
        i_mult = src.index("'unit_combat_damage_multiplier'", src.index('def '))
        i_red = src.index("'unit_combat_damage_reduction'", i_mult)
        i_cap = src.index("'unit_combat_damage_cap'", i_red)
        self.assertLess(i_mult, i_red, '倍率必须在固定减伤之前')
        self.assertLess(i_red, i_cap, '固定减伤必须在伤害上限之前')


class VictimOrderEnforcedTests(unittest.TestCase):
    """IND-0091-011：受害者三段顺序必须**由实现强制**，而非随 spec 列表顺序变化。

    背景：独立验证（batch-48）实测——同一组修正用相反顺序注入，结果 8 vs 10。
    修法：passives.combat_damage 先按所有者口径排序（倍率→减伤→上限）再应用。
    本用例用测试内替换 unit_specs 的方式直接注入两种相反顺序，断言结果一致且等于所有者口径。
    """

    MULT = {'template': 'unit_combat_damage_multiplier', 'scope': 'self_combat', 'multiplier': 2}
    RED = {'template': 'unit_combat_damage_reduction', 'scope': 'self_combat', 'value': -3}
    CAP = {'template': 'unit_combat_damage_cap', 'scope': 'self_combat', 'cap': 8}

    def _damage(self, specs):
        import passives
        original = passives.unit_specs
        passives.unit_specs = lambda gs, victim: list(specs)
        try:
            gs = build_state(CardFacts(), {'self': {'cp': 20, 'frontline': ['102nd_rifles']},
                                           'opp': {'cp': 20}})
            victim = gs.players['self'].units_on_board()[0]
            value, steps = passives.combat_damage(gs, victim, 10, None)
            return value, [s['template'] for s in steps]
        finally:
            passives.unit_specs = original

    def test_owner_order_regardless_of_spec_order(self):
        forward = self._damage([self.MULT, self.RED, self.CAP])
        reverse = self._damage([self.CAP, self.RED, self.MULT])
        self.assertEqual(forward[0], 8, '所有者口径：10×2−3=17 → 上限 8')
        self.assertEqual(reverse[0], forward[0], '注入顺序不同也必须同结果（顺序由实现强制）')
        self.assertEqual(forward[1], ['unit_combat_damage_multiplier',
                                      'unit_combat_damage_reduction',
                                      'unit_combat_damage_cap'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
