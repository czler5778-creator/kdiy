"""「buff 目标 + 延迟消灭」两张（goal 轮 101）。

  · `honor`「使 1 个友方单位获得 +4+4。回合结束时，将其消灭。」⇒ buff ＋ **本回合结束**消灭；
  · `romanian_bridgehead`「使 1 个单位获得 +2+2 和闪击。两回合后，将其消灭。」⇒ buff ＋ 闪击 ＋ **两回合后**消灭。

修复前：整卡被单句模板 `destroy_target` 吃掉 ⇒ **buff 丢失**，且延迟时点未建模（会**立刻**消灭，语义相反）。
本批同时给 `delayed_destroy` 扩了两种时点：`destroy_this_turn_end`／`destroy_after_two_turns`。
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
from effect_lang import compile_effect

HONOR = 'honor'
BRIDGE = 'romanian_bridgehead'


class BuffDelayedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, card_id, support=('101_infantry_regiment',)):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': [card_id], 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': ['1005th_rifles']}})
        gs.active = 'self'
        gs.turn = 5
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_cards_compile_to_the_anchored_templates(self):
        honor_text = (self.facts.get(HONOR).get('effect') or '').strip()
        bridge_text = (self.facts.get(BRIDGE).get('effect') or '').strip()
        self.assertEqual(compile_effect(honor_text, 'order')['name'],
                         'buff_then_destroy_this_turn_end')
        self.assertEqual(compile_effect(bridge_text, 'order')['name'],
                         'buff_then_destroy_after_two_turns')

    def test_honor_buffs_and_destroys_at_this_turn_end(self):
        gs, actions = self._setup(HONOR)
        target = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == HONOR)
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual((target.attack_delta, target.defense_delta), (4, 4), 'buff 必须生效（旧缺陷是丢 buff）')
        self.assertNotEqual(target.zone, 'discard', '打出时**不得**立刻消灭（时点是回合结束）')
        TurnFlow(gs, actions).end('self')
        actions.drain_events()
        self.assertEqual(target.zone, 'discard', '本回合结束时应消灭')

    def test_bridge_buffs_with_blitz_and_survives_two_turn_ends(self):
        gs, actions = self._setup(BRIDGE)
        target = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == BRIDGE)
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual((target.attack_delta, target.defense_delta), (2, 2))
        self.assertIn('blitz', set(target.granted_keywords or ()), '「和闪击」必须生效')
        self.assertNotEqual(target.zone, 'discard', '打出时不得立刻消灭')
        # 第 1 个该方回合结束：仍存活
        TurnFlow(gs, actions).end('self')
        actions.drain_events()
        self.assertNotEqual(target.zone, 'discard', '「两回合后」不是当回合')
        # 第 2 个该方回合结束：消灭
        gs.turn += 2
        TurnFlow(gs, actions).end('self')
        actions.drain_events()
        self.assertEqual(target.zone, 'discard', '两回合后应消灭')

    def test_without_target_refuses(self):
        for cid in (HONOR, BRIDGE):
            with self.subTest(card=cid):
                gs, actions = self._setup(cid)
                order = next(i for i in gs.players['self'].hand if i.card_id == cid)
                res = actions.play_order('self', order)
                self.assertFalse(res.get('ok'), res)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup(HONOR)
            target = next(i for i in gs.players['self'].units_on_board())
            order = next(i for i in gs.players['self'].hand if i.card_id == HONOR)
            actions.play_order('self', order, target=target)
            actions.drain_events()
            TurnFlow(gs, actions).end('self')
            actions.drain_events()
            snaps.append((target.attack_delta, target.zone))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
