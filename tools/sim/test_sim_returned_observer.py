"""「被返回手中时」观察者的正反用例（ITEM-0091，goal 第 25 批）。

派发点：`effect_lang._bounce` 在移入**手牌**后派发 `returned_to_hand`；
观察者：`returned_observers.ReturnedToHandObserverRule`（整段牌文编译，族批模板把触发头写进了正则）。

证明：①真卡 `iosef_stalin_ii`「本单位被返回手中时，将 1 个复制加入支援阵线。」被返回手中时
**真的产生 1 个复制**（且原单位确实到了手牌）；②返回**别的卡**不触发（观察者只服务带该从句的牌）；
③手牌满时返回被拒绝 ⇒ **不派发事件、不产生复制**（零改动）；④逐卡主张层把它算作已接线且派发证据完整。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from effect_lang import compile_effect
from facts import CardFacts, HAND_LIMIT
from scenario import build_state

import card_rule_layer


class ReturnedToHandObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, spec):
        gs = build_state(self.facts, spec)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _bounce_plan(self):
        return compile_effect('将本单位返回手牌。')

    def test_returning_the_card_to_hand_makes_the_copy(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['iosef_stalin_ii']},
                                   'opp': {'cp': 30}})
        unit = gs.players['self'].units_on_board()[0]
        result = self._bounce_plan()['run'](actions, 'self', target=unit)
        self.assertTrue(result['ok'], result)
        self.assertIn('iosef_stalin_ii', [c.card_id for c in gs.players['self'].hand],
                      '原单位应到所有者手牌')
        support = [inst.card_id for inst in gs.players['self'].support if inst]
        self.assertEqual(support, ['iosef_stalin_ii'], '观察者应补 1 个复制到支援阵线')
        store = getattr(gs, 'returned_to_hand_triggers', None) or []
        self.assertEqual(len(store), 1, store)
        self.assertEqual(store[0]['template'], 'copy_self_to_support')

    def test_returning_another_card_does_not_trigger(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['102nd_rifles']},
                                   'opp': {'cp': 30}})
        unit = gs.players['self'].units_on_board()[0]
        result = self._bounce_plan()['run'](actions, 'self', target=unit)
        self.assertTrue(result['ok'], result)
        self.assertEqual([inst.card_id for inst in gs.players['self'].support if inst], [],
                         '没有该从句的卡不得产生复制')
        self.assertIsNone(getattr(gs, 'returned_to_hand_triggers', None))

    def test_full_hand_refuses_and_produces_no_copy(self):
        gs, actions = self._setup({'self': {'cp': 30, 'support': ['iosef_stalin_ii']},
                                   'opp': {'cp': 30}})
        player = gs.players['self']
        while len(player.hand) < HAND_LIMIT.value:            # 按引擎口径填满（>= 上限即拒绝）
            filler = gs.new_instance('102nd_rifles', 'self', 'hand')
            player.hand.append(filler)
        self.assertGreaterEqual(len(player.hand), HAND_LIMIT.value)
        unit = next(i for i in gs.players['self'].units_on_board()
                    if i.card_id == 'iosef_stalin_ii')
        result = self._bounce_plan()['run'](actions, 'self', target=unit)
        self.assertFalse(result['ok'], result)
        self.assertEqual([i.card_id for i in gs.players['self'].support if i],
                         ['iosef_stalin_ii'], '单位仍在场上')
        self.assertIsNone(getattr(gs, 'returned_to_hand_triggers', None),
                          '被拒绝时不派发事件')

    def test_claim_layer_counts_it_and_evidence_is_complete(self):
        claims, undrained, _unserved, evidence = card_rule_layer.card_rule_layer(self.facts)
        self.assertIn('iosef_stalin_ii', claims)
        self.assertEqual(claims['iosef_stalin_ii']['kind'], 'returned_to_hand')
        self.assertEqual(evidence['returned_to_hand']['missing'], [])
        self.assertEqual(list(undrained), [], '不得留下无派发点的 kind')


if __name__ == '__main__':
    unittest.main(verbosity=2)
