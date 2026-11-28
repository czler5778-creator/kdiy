"""`targeting_surcharge` 的正反用例（ITEM-0091，goal 第 14 批）。

证明：①三张真实牌编译到加费标记，第四张（`tupolev_sb2` 带「钳击：」前缀）**如实不接**；
②标记零改动；③**攻击**写着加费的敌方单位要多付 N（打别的单位 / 打总部不多付）；
④**指令指向**该单位时指令费 +N；⑤没有加费牌文的单位不产生加费。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from combat import Combat
from triggers import RuleRegistry
from effect_lang import compile_all, compile_effect
from facts import CardFacts
from scenario import build_state
from targeting_surcharge import surcharge_for

CARDS = {'pb4y2_privateer': 2, 'red_devils': 1, 'sturmi': 2}


class CompileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_real_cards_compile_with_their_value(self):
        for cid, value in CARDS.items():
            with self.subTest(cid=cid):
                entry = self.facts.get(cid)
                compiled = compile_effect(entry['effect'].strip(), entry['type'])
                self.assertIsNotNone(compiled, entry['effect'])
                self.assertEqual(compiled['name'], 'targeting_surcharge_marker')
                self.assertEqual(compiled['value'], value)

    def test_pincer_prefixed_card_now_goes_through_the_gated_wrapper(self):
        """goal 第 21 批：第四张（`tupolev_sb2`）已按**钳击门控**接线——
        编译成 `pincer_ability_marker`（内层 `targeting_surcharge_marker`），加费只在配对生效时算。"""
        text = self.facts.get('tupolev_sb2')['effect'].strip()
        compiled = compile_effect(text, self.facts.get('tupolev_sb2')['type'])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled['name'], 'pincer_ability_marker')
        self.assertEqual(compiled['inner'], 'targeting_surcharge_marker')
        self.assertTrue(compiled['pincer_gated'])

    def test_marker_changes_nothing(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'support': ['sturmi']}, 'opp': {'cp': 30}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        plan = compile_effect(self.facts.get('sturmi')['effect'].strip(), 'tank')
        result = plan['run'](actions, 'self')
        self.assertTrue(result['ok'])
        self.assertFalse(result['state_changed'])
        self.assertEqual(actions.mutations, [])


class BehaviourTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_attack_on_surcharged_unit_costs_more(self):
        # 敌方前线**只放 sturmi**：相邻守护单位会挡下这次攻击（`targeting.can_target`）
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['102nd_rifles']},
                                   'opp': {'cp': 30, 'frontline': ['sturmi']}})
        attacker = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == '102nd_rifles')
        surcharged = next(i for i in gs.players['opp'].units_on_board()
                          if i.card_id == 'sturmi')
        self.assertEqual(surcharge_for(gs, surcharged), 2)
        base = self.facts.get('102nd_rifles')['operation_cost']
        before = gs.players['self'].command_points
        result = Combat(actions).attack('self', attacker, target=surcharged)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(before - gs.players['self'].command_points, base + 2,
                         '攻击写着加费的敌方单位必须多付 2')

    def test_attack_on_plain_unit_or_face_costs_base(self):
        gs, actions = self._setup({'self': {'cp': 30, 'frontline': ['102nd_rifles']},
                                   'opp': {'cp': 30, 'frontline': ['sturmi']}})
        attacker = next(i for i in gs.players['self'].units_on_board()
                        if i.card_id == '102nd_rifles')
        base = self.facts.get('102nd_rifles')['operation_cost']
        before = gs.players['self'].command_points
        result = Combat(actions).attack('self', attacker, face=True)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(before - gs.players['self'].command_points, base,
                         '打总部不受单位加费影响')

    def test_order_targeting_the_unit_pays_the_surcharge(self):
        gs, actions = self._setup({'self': {'cp': 30, 'hand': ['attack_in_the_colonies']},
                                   'opp': {'cp': 30, 'frontline': ['sturmi']}})
        order = gs.players['self'].hand[0]
        target = next(i for i in gs.players['opp'].units_on_board() if i.card_id == 'sturmi')
        base = int(self.facts.get('attack_in_the_colonies')['cost'])
        before = gs.players['self'].command_points
        result = actions.play_order('self', order, target=target)
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(before - gs.players['self'].command_points, base + 2,
                         '指令指向加费单位必须多付 2')

    def test_plain_unit_has_no_surcharge(self):
        gs, _actions = self._setup({'self': {'cp': 30},
                                    'opp': {'cp': 30, 'frontline': ['102nd_rifles']}})
        plain = gs.players['opp'].units_on_board()[0]
        self.assertEqual(surcharge_for(gs, plain), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
