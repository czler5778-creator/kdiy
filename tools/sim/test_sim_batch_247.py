"""轮 247 守卫：R46「抽 1 张构筑之外的牌」两形状（`seac`／`46th_indian_brigade`）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state

SEAC = 'seac'
BRIGADE = '46th_indian_brigade'
INSIDE = '102nd_rifles'


class Batch247Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        candidates = [(cls.facts.get(cid).get('cost') or 0, cid)
                      for cid in sorted(cls.facts.catalog.cards) if cls.facts.is_unit(cid)]
        cls.outside = max(candidates)[1]

    def _setup(self, hand):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 12, 'deck': [INSIDE] * 3,
                                               'hand': list(hand)},
                                      'opp': {'cp': 30, 'slots': 12, 'deck': [INSIDE] * 3}})
        gs.active = 'self'
        # 把一张"构筑之外"的牌洗进卡组（模拟随机生成/洗入）
        maker = gs.new_instance(self.outside, 'self', 'deck')
        gs.players['self'].deck.insert(0, maker)
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_seac_draws_outside_and_copies(self):
        gs, actions = self._setup([SEAC])
        hand_before = len(gs.players['self'].hand)
        card = gs.players['self'].hand[0]
        result = actions.play_order('self', card)
        self.assertTrue(result.get('ok'), result)
        drawn = result.get('drawn')
        self.assertEqual(drawn, self.outside, '抽到的是构筑之外的牌')
        hand = gs.players['self'].hand
        self.assertEqual(len(hand), hand_before - 1 + 2, '打出 1 张（－1）＋抽 1（＋1）＋复制 1（＋1）')
        self.assertEqual([i.card_id for i in hand].count(self.outside), 2, '手牌里应有两张该卡（原＋复制）')

    def test_seac_refuses_when_no_outside_card(self):
        gs, actions = self._setup([SEAC])
        gs.players['self'].deck = [i for i in gs.players['self'].deck if i.card_id == INSIDE]
        card = gs.players['self'].hand[0]
        cp_before = gs.players['self'].command_points
        result = actions.play_order('self', card)
        self.assertFalse(result.get('ok'), '反例：卡组没有构筑之外的牌 ⇒ 拒绝且零改动')
        self.assertEqual(gs.players['self'].command_points, cp_before, '拒绝时不得扣费')
        self.assertIn(card, gs.players['self'].hand, '牌仍在手里')

    def test_brigade_deploy_draws_and_buffs(self):
        gs, actions = self._setup([BRIGADE])
        card = gs.players['self'].hand[0]
        result = actions.deploy('self', card)
        self.assertTrue(result.get('ok'), result)
        if result.get('event'):
            actions.drain_events(result['event'])
        units = [i for i in gs.players['self'].units_on_board() if i.card_id == BRIGADE]
        self.assertTrue(units, '旅应已上场')
        unit = units[0]
        stats = unit.current_stats(gs.facts, gs)
        printed = gs.facts.get(BRIGADE)
        ok_buff = (stats['attack'] == int(printed['attack']) + 1
                   and stats['defense'] == int(printed['defense']) + 1)
        self.assertTrue(ok_buff, '「若如此做」应 +1+1：%s' % stats)
        self.assertIn('blitz', getattr(unit, 'granted_keywords', set()) or set())


if __name__ == '__main__':
    unittest.main(verbosity=2)
