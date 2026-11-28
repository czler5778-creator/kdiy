"""转换事件与回合结束自转化的正反用例（ITEM-0091，goal 第 26 批）。

两件事：
  ①`turn_flow.end` ④段执行器现在按模板声明**传本单位实例** ⇒ `mosquito_b_mk_iv`／`mosquito_f_mk_ii`
    的「回合结束时，转换为“X”。」真的结算（且只在自己的回合结束结算——牌文没写阵营词，取保守读法）；
  ②转换写点派发 `convert` 事件 ⇒「友方转换卡牌时，…」观察者（`312th_novgorod`／`51st_rifle_brigade`／
    `bergmann_battalion`）结算，且**只对友方转换**、`一回合一次` 真的只一次。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from deck import Deck
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow

import card_rule_layer


class TurnEndSelfConvertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        actions.deck = Deck(gs, None, seed=7)
        return gs, actions

    def test_owner_turn_end_converts_the_mosquito(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['mosquito_b_mk_iv']},
                                   'opp': {'cp': 30}})
        result = TurnFlow(gs, actions).end('self')
        board = [u.card_id for u in gs.players['self'].support if u]
        self.assertEqual(board, ['mosquito_f_mk_ii'], '自己的回合结束应自转化为另一型')
        triggers = result.get('turn_end_board_triggers') or []
        self.assertEqual([t['template'] for t in triggers], ['convert_self_to_named'], triggers)

    def test_opponent_turn_end_does_not_convert(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['mosquito_b_mk_iv']},
                                   'opp': {'cp': 30}})
        TurnFlow(gs, actions).end('opp')
        board = [u.card_id for u in gs.players['self'].support if u]
        self.assertEqual(board, ['mosquito_b_mk_iv'],
                         '牌文未写阵营词 ⇒ 按保守读法只在所有者回合结束结算')

    def test_two_mosquito_forms_are_mutually_convertible(self):
        for cid, target in (('mosquito_b_mk_iv', 'mosquito_f_mk_ii'),
                            ('mosquito_f_mk_ii', 'mosquito_b_mk_iv')):
            with self.subTest(cid=cid):
                gs, actions = self._setup({'self': {'cp': 30, 'support': [cid]},
                                           'opp': {'cp': 30}})
                TurnFlow(gs, actions).end('self')
                board = [u.card_id for u in gs.players['self'].support if u]
                self.assertEqual(board, [target])


class ConvertObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _convert_plan(self, cid):
        entry = self.facts.get(cid)
        return compile_effect(entry['effect'].strip(), entry['type'])

    def test_friendly_conversion_triggers_the_observer(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['312th_novgorod',
                                                                '3rd_carpathian']},
                                   'opp': {'cp': 30}})
        converter = next(i for i in gs.players['self'].units_on_board()
                         if i.card_id == '3rd_carpathian')
        plan = self._convert_plan('3rd_carpathian')
        result = plan['run'](actions, 'self', converter)
        self.assertTrue(result['ok'], result)
        board = [u.card_id for u in gs.players['self'].support if u]
        self.assertIn('6th_motor_rifles', board, '「友方转换卡牌时」应加入摩托化步兵第 6 团')
        store = getattr(gs, 'convert_observer_triggers', None) or []
        self.assertEqual([row['source'] for row in store], ['312th_novgorod#1'])

    def test_enemy_conversion_does_not_trigger(self):
        # `rout` 的牌文限定「花费不大于 2 的」⇒ 夹具必须用便宜单位（`554th_rifle_regiment` 花费 0）
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['312th_novgorod']},
                                   'opp': {'cp': 30, 'support': ['554th_rifle_regiment']},
                                   'hand': []})
        enemy = gs.players['opp'].units_on_board()[0]
        plan = self._convert_plan('rout')
        result = plan['run'](actions, 'opp', enemy)
        self.assertTrue(result['ok'], result)
        board = [u.card_id for u in gs.players['self'].support if u]
        self.assertNotIn('6th_motor_rifles', board, '「友方转换」不包括敌方单位的转换')
        self.assertIsNone(getattr(gs, 'convert_observer_triggers', None))

    def test_once_per_turn_observer_fires_only_once(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['bergmann_battalion',
                                                                '3rd_carpathian']},
                                   'opp': {'cp': 30}})
        converter = next(i for i in gs.players['self'].units_on_board()
                         if i.card_id == '3rd_carpathian')
        plan = self._convert_plan('3rd_carpathian')
        plan['run'](actions, 'self', converter)
        hand_after_first = len(gs.players['self'].hand)
        # 同一回合第二次转换（换回来）：一回合一次 ⇒ 不再抽牌
        other = next(i for i in gs.players['self'].units_on_board()
                     if i.card_id == 'iron_division')  # 219 迁移：3rd_carpathian 转「钢铁师」
        plan2 = self._convert_plan('3rd_carpathian')
        plan2['run'](actions, 'self', other)
        self.assertEqual(len(gs.players['self'].hand), hand_after_first,
                         '「一回合一次」在同一回合只结算一次')
        store = getattr(gs, 'convert_observer_triggers', None) or []
        self.assertEqual([row['source'] for row in store], ['bergmann_battalion#1'])

    def test_claim_layer_counts_all_three_and_evidence_is_complete(self):
        claims, undrained, _unserved, evidence = card_rule_layer.card_rule_layer(self.facts)
        for cid in ('312th_novgorod', '51st_rifle_brigade', 'bergmann_battalion'):
            self.assertIn(cid, claims, cid)
            self.assertEqual(claims[cid]['kind'], 'convert', cid)
        self.assertEqual(evidence['convert']['missing'], [])
        self.assertEqual(list(undrained), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
