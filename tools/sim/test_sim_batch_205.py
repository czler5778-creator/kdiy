"""轮 205 守卫：限时效果剩余两张（raid 手牌加费／reichsbank 下回合给 CP＋自禁指令）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import delayed_destroy
import timed_restriction

RAID = 'raid'
REICHSBANK = 'reichsbank'


class Batch205Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        # 便宜的普通指令（无目标、可编译、无抉择）做费用探针
        def playable_order():
            for card_id in sorted(cls.facts.catalog.cards):
                row = cls.facts.get(card_id)
                if row.get('type') != 'order':
                    continue
                text = (row.get('effect') or '').strip()
                if any(word in text for word in ('若', '如果', '否则', '抉择', '开发', '选择')):
                    continue
                import effect_lang
                compiled = effect_lang.compile_effect(text, 'order')
                if compiled is None or compiled.get('requires_target'):
                    continue
                if int(row.get('cost') or 0) == 1:
                    return card_id
            return None
        cls.cheap_order = playable_order()

    def _build(self, self_hand, opp_hand, cp=40):
        gs = build_state(self.facts, {'self': {'cp': cp, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                               'hand': list(self_hand)},
                                      'opp': {'cp': cp, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                                              'hand': list(opp_hand)}})
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, actions, gs, side, index=0):
        inst = gs.players[side].hand[index]
        result = actions.play_order(side, inst)
        actions.drain_events(result.get('event'))
        return inst, result

    def test_raid_adds_enemy_hand_cost_next_turn(self):
        self.assertTrue(self.cheap_order)
        gs, actions = self._build([RAID], [self.cheap_order])
        _inst, result = self._play(actions, gs, 'self')
        self.assertTrue(result.get('ok'), result)
        gs.turn += 1
        base = int(self.facts.get(self.cheap_order).get('cost') or 0)
        cp_before = gs.players['opp'].command_points
        _i2, result2 = self._play(actions, gs, 'opp')
        self.assertTrue(result2.get('ok'), result2)
        self.assertEqual(result2.get('cost'), base + 2, '敌方下个回合手牌 +2 花费')
        self.assertEqual(gs.players['opp'].command_points, cp_before - (base + 2))

    def test_raid_absent_no_surcharge(self):
        self.assertTrue(self.cheap_order)
        gs, actions = self._build([], [self.cheap_order])
        base = int(self.facts.get(self.cheap_order).get('cost') or 0)
        _i, result = self._play(actions, gs, 'opp')
        self.assertTrue(result.get('ok'), result)
        self.assertEqual(result.get('cost'), base, '反例：未打出 raid ⇒ 无加费')

    def test_reichsbank_gains_cp_and_blocks_own_orders_next_turn(self):
        gs, actions = self._build([REICHSBANK], [])
        _inst, result = self._play(actions, gs, 'self')
        self.assertTrue(result.get('ok'), result)
        gs.turn += 1
        player = gs.players['self']
        player.command_points = player.slots
        slots = player.slots
        fired = delayed_destroy.resolve_turn_start(actions, 'self')
        self.assertTrue(fired, fired)
        self.assertEqual(player.command_points, slots + 5, '下个友方回合开始 +5 指挥点')
        self.assertTrue(timed_restriction.active(gs, 'self', 'no_orders'),
                        '同回合无法使用指令')
        inst = gs.new_instance(self.cheap_order, 'self', 'hand')
        player.hand.append(inst)
        blocked = actions.play_order('self', inst)
        self.assertFalse(blocked.get('ok'), blocked)
        self.assertIn('no_orders', str(blocked.get('reason')))

    def test_reichsbank_absent_no_restriction(self):
        gs, actions = self._build([], [])
        self.assertFalse(timed_restriction.active(gs, 'self', 'no_orders'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
