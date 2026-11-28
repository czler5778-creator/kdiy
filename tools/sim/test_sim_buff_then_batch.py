"""三类「buff 目标 + 另一效果」卡（goal 轮 99，修"前半句 buff 被丢"）。

  · `aunt_frieda`「使 1 个友方步兵获得 +1+1。将 1 张“坦克机动”加入手中。」
  · `tank_maneuver`「使 1 个友方坦克获得 +2+1。将 1 张“空中支援”加入手中。」
  · `retribution_k`「使 1 个单位获得 +1+1。使其行动花费为 0 。」

修复前：整卡被后半句模板（`add_named_to_hand`／`set_cost_zero`）吃掉 ⇒ **buff 静默丢失**（轮 98 探针确认）。
现在：整卡锚定 `buff_then_add_named`／`buff_then_cost_zero`（`declare_combined`）⇒ 两句都执行。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
from effect_lang import compile_effect

CASES = {
    'aunt_frieda': 'buff_then_add_named',
    'tank_maneuver': 'buff_then_add_named',
    'retribution_k': 'buff_then_cost_zero',
}


class BuffThenBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, card_id, support):
        gs = build_state(self.facts, {'self': {'cp': 60, 'slots': 10,
                                               'deck': ['102nd_rifles'] * 8,
                                               'hand': [card_id], 'support': list(support)},
                                      'opp': {'cp': 60, 'slots': 10,
                                              'deck': ['102nd_rifles'] * 8,
                                              'support': ['1005th_rifles']}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_cards_compile_to_the_anchored_templates(self):
        for cid, expect in CASES.items():
            with self.subTest(card=cid):
                text = (self.facts.get(cid).get('effect') or '').strip()
                compiled = compile_effect(text, 'order')
                self.assertIsNotNone(compiled)
                self.assertEqual(compiled['name'], expect)
                self.assertTrue(compiled['requires_target'])

    def test_aunt_frieda_buffs_and_adds_named(self):
        gs, actions = self._setup('aunt_frieda', ['101_infantry_regiment'])
        target = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == 'aunt_frieda')
        hand_before = len(gs.players['self'].hand)
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual((target.attack_delta, target.defense_delta), (1, 1), '前半句 buff 必须生效')
        self.assertEqual(len(gs.players['self'].hand), hand_before - 1 + 1, '后半句加 1 张手牌')
        self.assertEqual([s['step'] for s in res['steps']], ['buff', 'add_named'], '按牌文顺序')

    def test_tank_maneuver_buffs_two_one(self):
        gs, actions = self._setup('tank_maneuver', ['panzer_ib'])
        target = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == 'tank_maneuver')
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual((target.attack_delta, target.defense_delta), (2, 1))

    def test_retribution_k_buffs_and_zeroes_cost(self):
        gs, actions = self._setup('retribution_k', ['101_infantry_regiment'])
        target = next(i for i in gs.players['self'].units_on_board())
        order = next(i for i in gs.players['self'].hand if i.card_id == 'retribution_k')
        res = actions.play_order('self', order, target=target)
        actions.drain_events()
        self.assertTrue(res['ok'], res)
        self.assertEqual((target.attack_delta, target.defense_delta), (1, 1))
        self.assertEqual([s['step'] for s in res['steps']], ['buff', 'cost_zero'])

    def test_without_target_refuses(self):
        for cid in CASES:
            with self.subTest(card=cid):
                gs, actions = self._setup(cid, ['101_infantry_regiment'])
                order = next(i for i in gs.players['self'].hand if i.card_id == cid)
                res = actions.play_order('self', order)
                self.assertFalse(res.get('ok'), res)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup('aunt_frieda', ['101_infantry_regiment'])
            target = next(i for i in gs.players['self'].units_on_board())
            order = next(i for i in gs.players['self'].hand if i.card_id == 'aunt_frieda')
            actions.play_order('self', order, target=target)
            actions.drain_events()
            snaps.append((target.attack_delta, len(gs.players['self'].hand)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
