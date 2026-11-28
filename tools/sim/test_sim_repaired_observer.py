"""「被完全修复时」观察者的正反用例（ITEM-0091，goal 第 23 批 Lead 侧）。

派发点：`effect_lang._repair` 在「修复前有伤害 → 修复后归零」时发 `repaired` 事件；
观察者：`repaired_observers.RepairedObserverRule`（body 按整段牌文编译，族批模板把触发头写进了自己的正则）。

证明：①真卡 `60th_infantry_regiment`「被完全修复时，将 1 个复制加入支援阵线。」在**完全修复**时
真的产生复制；②**没有伤害**时（本来就满血）不触发；③**部分修复**（「修复 1 点」）不触发——
只有"完全修复"（归零）才发事件；④逐卡主张层把它算作已接线；⑤未被本批接线的同类
（`iosef_stalin_ii`「本单位被返回手中时，…」）**不得**被算作已接线。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state

import card_rule_layer


class RepairedObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _support_cards(self, gs, side='self'):
        return [inst.card_id for inst in gs.players[side].support if inst]

    def test_full_repair_triggers_the_copy_clause(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['60th_infantry_regiment']},
                                   'opp': {'cp': 30}})
        unit = gs.players['self'].units_on_board()[0]
        unit.damage = 2
        result = compile_effect('完全修复本单位。')['run'](actions, 'self', target=unit)
        self.assertTrue(result['repaired'])
        self.assertEqual(self._support_cards(gs),
                         ['60th_infantry_regiment', '60th_infantry_regiment'],
                         '完全修复后应产生 1 个复制')
        store = getattr(gs, 'repaired_triggers', None) or []
        self.assertEqual(len(store), 1, store)
        self.assertEqual(store[0]['template'], 'copy_self_to_support')

    def test_undamaged_unit_does_not_trigger(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['60th_infantry_regiment']},
                                   'opp': {'cp': 30}})
        unit = gs.players['self'].units_on_board()[0]
        result = compile_effect('完全修复本单位。')['run'](actions, 'self', target=unit)
        self.assertFalse(result['repaired'], '满血单位不产生 repaired 事件')
        self.assertEqual(self._support_cards(gs), ['60th_infantry_regiment'])

    def test_partial_repair_does_not_trigger(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['60th_infantry_regiment']},
                                   'opp': {'cp': 30}})
        unit = gs.players['self'].units_on_board()[0]
        unit.damage = 2
        plan = compile_effect('修复 1 点。')
        result = plan['run'](actions, 'self', target=unit)
        self.assertFalse(result['repaired'], '部分修复不发完全修复事件')
        self.assertEqual(unit.damage, 1)
        self.assertEqual(self._support_cards(gs), ['60th_infantry_regiment'])

    def test_claim_layer_counts_it_and_not_the_unwired_sibling(self):
        claims, _undrained, _unserved, evidence = card_rule_layer.card_rule_layer(self.facts)
        self.assertIn('60th_infantry_regiment', claims)
        self.assertEqual(claims['60th_infantry_regiment']['kind'], 'repaired')
        self.assertEqual(evidence['repaired']['missing'], [],
                         'repaired 的派发点证据必须完整')
        # goal 第 25 批：`iosef_stalin_ii` 的「被返回手中时」观察者**已接线**
        # （`returned_observers.ReturnedToHandObserverRule`，行为证明见 test_sim_returned_observer.py），
        # 因此它现在**应当**出现在主张集合里；本条只钉住"不同 kind 各自成立"。
        self.assertIn('iosef_stalin_ii', claims)
        self.assertEqual(claims['iosef_stalin_ii']['kind'], 'returned_to_hand')


if __name__ == '__main__':
    unittest.main(verbosity=2)
