"""引擎级出牌路径回归（第三十二批，ITEM-0091）。

**背景**：此前引擎**没有通用「从手牌打出指令」路径**（只有 match_session 的 18 张抉择指令会话），
于是 receipt 的「打出即结算」桶只是「触发依据已知」，并非可执行（已加口径注记）。
本批新增 `Actions.play_order` ＋ `order_played` 规则，建立真正的引擎路径。
"""
import sys
import pathlib as _pathlib
import re
import unittest

sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))

from facts import CardFacts                                       # noqa: E402
from scenario import build_state                                  # noqa: E402
from actions import Actions                                       # noqa: E402
from triggers import RuleRegistry                                 # noqa: E402
from effect_lang import compile_effect                            # noqa: E402


def _simple_order(facts):
    """找一张无需目标、能结算的指令牌（正例素材）。"""
    for cid, card in facts.catalog.cards.items():
        if card.get('type') != 'order':
            continue
        text = (card.get('effect') or '').strip()
        # 第十一批：含未建模条件（若/如果/否则）的指令会被 fail-closed 拒绝，
        # 不能当「能打出去」的正例——本测试要测的是打出机制，不是条件。
        if re.search(r'若|如果|否则', text):
            continue
        compiled = compile_effect(text, 'order')
        if compiled and not compiled.get('requires_target') and compiled['name'] == 'draw':
            return cid
    return None


class OrderPlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.order = _simple_order(cls.facts)
        if cls.order is None:
            raise unittest.SkipTest('卡池里没有可用于正例的简单指令牌')

    def _play(self, *, cp=12, hand=None, support=(), side='self'):
        hand = [self.order] if hand is None else hand
        gs = build_state(self.facts, {'self': {'cp': cp, 'hand': list(hand), 'support': list(support)},
                                      'opp': {'cp': cp}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def test_play_moves_card_deducts_cp_and_broadcasts(self):
        gs, actions = self._play(support=['1st_gurkha_rifles'])
        inst = gs.players['self'].hand[0]
        before_cp = gs.players['self'].command_points
        result = actions.play_order('self', inst)
        self.assertTrue(result['ok'], result.get('reason'))
        self.assertEqual([c.card_id for c in gs.players['self'].hand], [], '打出的牌必须离开手牌')
        self.assertEqual([c.card_id for c in gs.players['self'].discard], [self.order], '必须进入弃牌堆')
        self.assertLess(gs.players['self'].command_points, before_cp, '必须扣指挥点')
        fired = [(x['template'], x['result'].get('ok'))
                 for x in (getattr(gs, 'order_played_triggers', []) or [])]
        self.assertEqual(fired, [('attack_delta', True)],
                         'order_played 事件必须广播给「友方使用指令时」观察者')

    def test_not_in_hand_is_rejected(self):
        gs, actions = self._play(hand=[])
        gs2, actions2 = self._play()
        inst = gs2.players['self'].hand[0]
        result = actions.play_order('self', inst)
        self.assertFalse(result['ok'])

    def test_insufficient_cp_is_rejected_and_changes_nothing(self):
        gs, actions = self._play(cp=0)
        inst = gs.players['self'].hand[0]
        snapshot = ([c.card_id for c in gs.players['self'].hand], gs.players['self'].command_points)
        result = actions.play_order('self', inst)
        self.assertFalse(result['ok'])
        self.assertIn('指挥点', result['reason'])
        self.assertEqual(([c.card_id for c in gs.players['self'].hand],
                          gs.players['self'].command_points), snapshot, '拒绝必须零状态改动')


if __name__ == '__main__':
    unittest.main(verbosity=2)
