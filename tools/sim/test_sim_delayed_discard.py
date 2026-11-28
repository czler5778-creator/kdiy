"""延迟弃牌（goal 轮 67）：`infantry_regiment_36`／`dark_deeds`
「…**下个友方回合结束时，将其弃掉。**」。

知识包口径（EN）：`Draw a card. Discard it at the end of your next turn.` ⇒ 「其」＝**刚抽到的那张牌**
（不是主句创建的实例）。本批把它接入延迟账本（kind `discard_next_friendly_turn_end`）：
登记发生在**额外句之后**（`dark_deeds` 的抽牌在第二句里），结算在 `TurnFlow.end`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from turn_flow import TurnFlow
import delayed_destroy

DEPLOY_CARD = 'infantry_regiment_36'      # 部署：抽 1 张牌。下个友方回合结束时，将其弃掉。
ORDER_CARD = 'dark_deeds'                 # 加入 SISSI。抽 1 张牌。下个友方回合结束时，将其弃掉。


class DelayedDiscardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, deck):
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 6, 'deck': list(deck),
                                               'hand': list(hand)},
                                      'opp': {'cp': 20, 'slots': 6}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_only_accepts_this_clause(self):
        self.assertEqual(delayed_destroy.plan_discard('部署：抽 1 张牌。下个友方回合结束时，将其弃掉。'),
                         {'kind': 'discard_next_friendly_turn_end'})
        self.assertIsNone(delayed_destroy.plan_discard(
            '将 2 个“T-70”加入支援阵线。下个友方回合结束时，将其消灭。'))

    def test_order_draws_then_discards_it_at_the_next_friendly_turn_end(self):
        gs, actions = self._setup([ORDER_CARD], ['102nd_rifles'] * 3)
        order = next(i for i in gs.players['self'].hand if i.card_id == ORDER_CARD)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        entry = result.get('delayed_discard') or {}
        self.assertEqual(len(entry.get('instances') or []), 1,
                         '「其」＝刚抽到的那 1 张（不是主句创建的 SISSI）')
        drawn = entry['instances'][0]
        self.assertIn(drawn, [i.inst for i in gs.players['self'].hand], '登记时它还在手上')
        actions.drain_events()
        TurnFlow(gs, actions).end('self')
        actions.drain_events()
        self.assertIn(drawn, [i.inst for i in gs.players['self'].hand],
                      '登记当回合结束**不得**弃（"下个"回合才到期）')
        gs.turn += 1
        TurnFlow(gs, actions).end('self')
        actions.drain_events()
        self.assertNotIn(drawn, [i.inst for i in gs.players['self'].hand], '到期必须真的弃掉')
        self.assertIn(drawn, [i.inst for i in gs.players['self'].discard], '去弃牌堆')

    def test_deploy_card_with_draw_main_clause(self):
        gs, actions = self._setup([DEPLOY_CARD], ['102nd_rifles'] * 3)
        unit = next(i for i in gs.players['self'].hand if i.card_id == DEPLOY_CARD)
        res = actions.deploy('self', unit)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        records = [r for r in (getattr(gs, 'deploy_triggers', None) or [])
                   if (r.get('delayed_discard') or {}).get('instances')]
        self.assertTrue(records, '部署牌的延迟弃牌应登记（主句抽到的那张）')
        drawn = records[-1]['delayed_discard']['instances'][0]
        gs.turn += 1
        TurnFlow(gs, actions).end('self')
        actions.drain_events()
        self.assertNotIn(drawn, [i.inst for i in gs.players['self'].hand])

    def test_enemy_turn_end_does_not_fire(self):
        gs, actions = self._setup([ORDER_CARD], ['102nd_rifles'] * 3)
        order = next(i for i in gs.players['self'].hand if i.card_id == ORDER_CARD)
        result = actions.play_order('self', order)
        drawn = (result.get('delayed_discard') or {})['instances'][0]
        actions.drain_events()
        gs.turn += 1
        TurnFlow(gs, actions).end('opp')
        actions.drain_events()
        self.assertIn(drawn, [i.inst for i in gs.players['self'].hand],
                      '「**友方**回合结束时」不得在敌方回合结束触发（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([ORDER_CARD], ['102nd_rifles'] * 3)
            order = next(i for i in gs.players['self'].hand if i.card_id == ORDER_CARD)
            actions.play_order('self', order)
            actions.drain_events()
            gs.turn += 1
            TurnFlow(gs, actions).end('self')
            actions.drain_events()
            snaps.append((len(gs.players['self'].hand), len(gs.players['self'].discard)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
