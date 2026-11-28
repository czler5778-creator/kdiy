"""`action_cost_auras` 的正反用例（ITEM-0091，goal 第 10 批）。

证明：①四张真实牌编译到本层两个模板；②**己方兵种光环**真的改行动费（坦克 −0、非坦克不受影响）；  # pin_sync 自动同步（1→0）
③**敌方光环**给对手空军 +2；④「其他友方」**排除光环自身**；⑤临时光环**只在当回合**有效（回合号自键）；
⑥标记模板**不做任何状态改动**；⑦说不清的筛选词不命中。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_all, compile_effect
from facts import CardFacts
from scenario import build_state

CARDS = {'269th_rifles_vet': 'action_cost_aura_marker',
         'greif': 'action_cost_aura_marker',
         '37_mm_antiaircraft_gun': 'action_cost_aura_marker',
         'a20_havoc': 'action_cost_aura_temporary'}
REFUSED = ('友方火星单位具有 -1 行动花费。',
           '友方坦克具有 -1 花费，直到回合结束。')


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile(self):
        for cid, template in CARDS.items():
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], template, entry['effect'])

    def test_anchor_refuses_other_wording(self):
        for text in REFUSED:
            with self.subTest(text=text):
                names = [item['name'] for item in compile_all(text)]
                for template in CARDS.values():
                    self.assertNotIn(template, names, text)

    def test_marker_run_changes_nothing(self):
        gs = build_state(self.facts, {'self': {'cp': 20, 'support': ['269th_rifles_vet']},
                                      'opp': {'cp': 20}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        plan = compile_effect(self.facts.get('269th_rifles_vet')['effect'].strip(), 'infantry')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertFalse(result['state_changed'])
        self.assertEqual(actions.mutations, [])


def _base_cost(facts, card_id):
    return facts.get(card_id)['operation_cost']


class BehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _act_cost(self, spec, side, card_id):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = next(i for i in gs.players[side].units_on_board() if i.card_id == card_id)
        before = gs.players[side].command_points
        result = actions.act(side, inst)
        self.assertTrue(result.get('ok'), result)
        return before - gs.players[side].command_points

    def test_friendly_tank_aura_discounts_only_tanks(self):
        tank_base = _base_cost(self.facts, 'greif')
        infantry_base = _base_cost(self.facts, '102nd_rifles')
        # 269th 在己方场上时：坦克行动便宜 1；步兵不受影响
        charged_tank = self._act_cost({'self': {'cp': 30, 'support': ['269th_rifles_vet', 'greif']},
                                       'opp': {'cp': 30}}, 'self', 'greif')
        self.assertEqual(charged_tank, max(0, tank_base - 1), '己方坦克应享 -1 行动花费光环')
        charged_infantry = self._act_cost({'self': {'cp': 30, 'support': ['269th_rifles_vet',
                                                                         '102nd_rifles']},
                                           'opp': {'cp': 30}}, 'self', '102nd_rifles')
        self.assertEqual(charged_infantry, infantry_base, '步兵不应享受坦克光环')

    def test_other_friendly_aura_excludes_the_aura_source_itself(self):
        base = _base_cost(self.facts, 'greif')
        charged = self._act_cost({'self': {'cp': 30, 'support': ['greif']}, 'opp': {'cp': 30}},
                                 'self', 'greif')
        self.assertEqual(charged, base, '「其他友方」不得给光环自身打折')

    def test_enemy_aura_increases_the_opponents_fighter_cost(self):
        # 37mm 在 self 场上 ⇒ 对手空军行动 +2
        charged = self._act_cost({'self': {'cp': 30, 'support': ['37_mm_antiaircraft_gun']},
                                  'opp': {'cp': 30, 'support': ['p47d_thunderbolt']}},
                                 'opp', 'p47d_thunderbolt')
        base = _base_cost(self.facts, 'p47d_thunderbolt')
        self.assertEqual(charged, base + 2, '敌方防空光环应让对手空军多付 2')

    def test_temporary_aura_expires_next_turn(self):
        base = _base_cost(self.facts, 'a20b')
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': ['a20_havoc', 'a20b']},
                                      'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        plan = compile_effect(self.facts.get('a20_havoc')['effect'].strip(), 'bomber')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'], result)
        bomber = next(i for i in gs.players['self'].units_on_board() if i.card_id == 'a20b')
        from action_cost_auras import delta_for
        same_turn, _ = delta_for(gs, bomber)
        self.assertEqual(same_turn, -2, '当回合轰炸机应享 -2 行动花费')
        gs.turn += 1
        next_turn, _ = delta_for(gs, bomber)
        self.assertEqual(next_turn, 0, '临时光环只在当回合有效（回合号自键）')
        self.assertEqual(max(0, base - 2), base - 2)

class ZeroCostAndSignTests(unittest.TestCase):
    """goal 第 11 批：`获得 +N 行动花费` 的符号修复 ＋「本回合（其）行动花费为 0」。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _act_cost(self, gs, actions, card_id, side='self'):
        inst = next(i for i in gs.players[side].units_on_board() if i.card_id == card_id)
        before = gs.players[side].command_points
        result = actions.act(side, inst)
        self.assertTrue(result.get('ok'), result)
        return before - gs.players[side].command_points, inst

    def test_plus_sign_action_cost_delta_compiles(self):
        for cid in ('bf_110_c_zerstrer', 'panzer_ivj'):
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], 'action_cost_delta')
                self.assertEqual(compiled['value'], 1)

    def test_attack_after_adds_one_action_cost(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': ['bf_110_c_zerstrer']},
                                      'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        attacker = gs.players['self'].units_on_board()[0]
        from combat import Combat
        Combat(actions).attack('self', attacker, face=True)
        self.assertEqual(attacker.action_cost_delta, 1, '攻击后应获得 +1 行动花费')
        base = _base_cost(self.facts, 'bf_110_c_zerstrer')
        charged, _ = self._act_cost(gs, actions, 'bf_110_c_zerstrer')
        self.assertEqual(charged, base + 1)

    def test_deploy_zero_cost_last_this_turn_only(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': ['6th_infantry_brigade']},
                                      'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].hand[0]
        result = actions.deploy('self', inst)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        charged, _ = self._act_cost(gs, actions, '6th_infantry_brigade')
        self.assertEqual(charged, 0, '本回合行动花费应为 0')
        gs.turn += 1
        base = _base_cost(self.facts, '6th_infantry_brigade')
        charged_next, _ = self._act_cost(gs, actions, '6th_infantry_brigade')
        self.assertEqual(charged_next, base, '下一回合恢复原行动花费（回合号自键）')

    def test_target_zero_cost_needs_target_and_applies_to_it(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': ['1st_infantry_regiment',
                                                                    '102nd_rifles']},
                                      'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        plan = compile_effect(self.facts.get('1st_infantry_regiment')['effect'].strip(), 'infantry')
        infantry = next(i for i in gs.players['self'].units_on_board() if i.card_id == '102nd_rifles')
        refused = plan['run'](actions, 'self')
        self.assertFalse(refused['ok'], '没有目标时必须拒绝')
        applied = plan['run'](actions, 'self', target=infantry)
        self.assertTrue(applied['ok'], applied)
        from action_cost_auras import is_action_cost_zero
        self.assertTrue(is_action_cost_zero(gs, infantry))
        charged, _ = self._act_cost(gs, actions, '102nd_rifles')
        self.assertEqual(charged, 0, '被指定的单位本回合行动花费为 0')

class DeployObserverTests(unittest.TestCase):
    """goal 第 12 批：部署观察者把「行动花费」类效果落到**被部署的那个单位**上。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _deploy(self, spec, card_id, side='self'):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = next(c for c in gs.players[side].hand if c.card_id == card_id)
        result = actions.deploy(side, inst)
        self.assertTrue(result.get('ok'), result)
        actions.drain_events(result['event'])
        return gs, actions, inst

    def test_friendly_infantry_deploy_sets_its_action_cost_zero(self):
        gs, actions, deployed = self._deploy(
            {'self': {'cp': 30, 'support': ['1st_infantry_regiment'], 'hand': ['102nd_rifles']},
             'opp': {'cp': 30}}, '102nd_rifles')
        from action_cost_auras import is_action_cost_zero
        self.assertTrue(is_action_cost_zero(gs, deployed),
                        '「友方步兵部署或加入后，本回合其行动花费为 0」必须落到被部署单位上')
        before = gs.players['self'].command_points
        result = actions.act('self', deployed)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(before - gs.players['self'].command_points, 0, '该单位本回合行动花费为 0')

    def test_enemy_deploy_adds_two_action_cost(self):
        gs, actions, deployed = self._deploy(
            {'self': {'cp': 30, 'support': ['p40_n5']},
             'opp': {'cp': 30, 'hand': ['102nd_rifles']}}, '102nd_rifles', side='opp')
        self.assertEqual(deployed.action_cost_delta, 2,
                         '「敌方单位部署时，使其获得 +2 行动花费」必须落到被部署单位上')
        base = _base_cost(self.facts, '102nd_rifles')
        before = gs.players['opp'].command_points
        result = actions.act('opp', deployed)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(before - gs.players['opp'].command_points, base + 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
