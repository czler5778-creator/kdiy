"""轮 209 守卫：black_prince 前线容量门＋尾撤退、bm13n_us6 伤害前撤退、7th 情报溢出。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts, FRONTLINE, SUPPORT
from scenario import build_state
from combat import Combat
import revealed_state
import revealed_intel_bridge
import randomness

PRINCE = 'black_prince'
RETREAT_UNIT = 'bm13n_us6'
SEVENTH = '7th_scottish_borderers'
FILLER = '101_infantry_regiment'


class Batch209Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.intel_units = []
        cls.intel1_units = []
        for cid in sorted(cls.facts.catalog.cards):
            row = cls.facts.get(cid)
            if row.get('type') not in ('infantry', 'tank', 'artillery', 'fighter', 'bomber'):
                continue
            values = [int(str(a)[5:]) for a in (row.get('attributes') or ())
                      if str(a).lower().startswith('intel') and str(a)[5:].isdigit()]
            if values:
                cls.intel_units.append(cid)
                if max(values) == 1:
                    cls.intel1_units.append(cid)

    def _setup(self, hand=(), support_self=(), support_opp=(), opp_hand=None):
        state = {'self': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                          'hand': list(hand), 'support': list(support_self)},
                 'opp': {'cp': 40, 'slots': 8, 'deck': ['102nd_rifles'] * 12,
                         'support': list(support_opp), 'hand': list(opp_hand or ())}}
        gs = build_state(self.facts, state)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_prince_blocks_third_frontline_unit(self):
        gs, actions = self._setup(hand=[PRINCE, FILLER])
        prince = gs.players['self'].hand[0]
        self.assertTrue(actions.deploy('self', prince).get('ok'))
        # 前线放 2 个单位（容量上限）
        for _ in range(2):
            inst = gs.new_instance(FILLER, 'self', 'hand')
            gs.players['self'].hand.append(inst)
            result = actions.deploy('self', inst, zone=FRONTLINE)
            self.assertTrue(result.get('ok'), result)
        extra = gs.new_instance(FILLER, 'self', 'hand')
        gs.players['self'].hand.append(extra)
        blocked = actions.deploy('self', extra, zone=FRONTLINE)
        self.assertFalse(blocked.get('ok'), blocked)
        self.assertIn('前线至多', str(blocked.get('reason')))
        # 反例：支援阵线不受影响
        support_unit = gs.new_instance(FILLER, 'self', 'hand')
        gs.players['self'].hand.append(support_unit)
        self.assertTrue(actions.deploy('self', support_unit, zone=SUPPORT).get('ok'))

    def test_prince_tail_retreats_frontline(self):
        gs, actions = self._setup(hand=[PRINCE], support_opp=[])
        # 先放对手前线单位，验证「部署：使前线所有单位撤退」尾部执行
        enemy = gs.new_instance(FILLER, 'opp', FRONTLINE)
        gs.players['opp'].place(enemy, FRONTLINE)
        prince = gs.players['self'].hand[0]
        result = actions.deploy('self', prince)
        actions.drain_events(result.get('event'))
        templates = [row.get('template') for row in (getattr(gs, 'deploy_triggers', None) or [])]
        self.assertIn('retreat_group_filtered', templates, '尾部「使前线所有单位撤退」应执行')

    def test_us6_retreats_before_damage(self):
        gs, actions = self._setup(support_self=[RETREAT_UNIT])
        defender = next(u for u in gs.players['self'].units_on_board() if u.card_id == RETREAT_UNIT)
        attacker = gs.new_instance(FILLER, 'opp', FRONTLINE)
        gs.players['opp'].place(attacker, FRONTLINE)
        attacker.deployed_turn = -1
        before_zone = defender.zone
        result = Combat(actions).attack('opp', attacker, target=defender)
        self.assertTrue(result.get('ok'), result)
        # 观察：本仿真的 `Actions.retreat` 把单位移回**手牌**（非支援阵线）——与卡牌语义的差异记入承接。
        self.assertTrue(result.get('retreated_before_damage'), result)
        self.assertEqual(defender.damage, 0, '撤退后本次伤害未落地')
        self.assertNotEqual(defender.zone, FRONTLINE, '撤出前线')
        self.assertNotEqual(before_zone, defender.zone)

    def test_seventh_overflow_damages_enemy_hq(self):
        self.assertTrue(self.intel_units, '卡池应有情报单位')
        # 情报合计 = 3（三个情报 1 单位）；敌方手牌：1 未明牌 + 2 已明牌 ⇒ 溢出 2
        intel_unit = self.intel1_units[0]
        gs, actions = self._setup(support_self=[SEVENTH, intel_unit, intel_unit, intel_unit])
        opp_hand = []
        for _ in range(3):
            card = gs.new_instance(FILLER, 'opp', 'hand')
            gs.players['opp'].hand.append(card)
            opp_hand.append(card)
        revealed_state.reveal(gs, opp_hand[0])
        revealed_state.reveal(gs, opp_hand[1])
        hq_before = gs.players['opp'].hq
        value = revealed_intel_bridge.intel_value(gs, 'self')
        unseen = sum(1 for c in gs.players['opp'].hand if not revealed_state.is_revealed(gs, c))
        expected = max(0, value - unseen)
        revealed_intel_bridge.sync_intel(gs, 'self', actions=actions)
        self.assertGreater(expected, 0, '本用例应产生溢出')
        self.assertEqual(gs.players['opp'].hq, hq_before - expected,
                         '情报 %d − 未明牌 %d ⇒ 溢出 %d 点伤害' % (value, unseen, expected))

    def test_seventh_no_overflow_no_damage(self):
        intel_unit = self.intel1_units[0]
        gs, actions = self._setup(support_self=[SEVENTH, intel_unit])
        for _ in range(8):
            card = gs.new_instance(FILLER, 'opp', 'hand')
            gs.players['opp'].hand.append(card)
        value = revealed_intel_bridge.intel_value(gs, 'self')
        unseen = sum(1 for c in gs.players['opp'].hand if not revealed_state.is_revealed(gs, c))
        self.assertGreaterEqual(unseen, value, '本用例应无溢出')
        hq_before = gs.players['opp'].hq
        revealed_intel_bridge.sync_intel(gs, 'self', actions=actions)
        self.assertEqual(gs.players['opp'].hq, hq_before,
                         '反例：未明牌数 ≥ 情报数 ⇒ 无溢出')


if __name__ == '__main__':
    unittest.main(verbosity=2)
