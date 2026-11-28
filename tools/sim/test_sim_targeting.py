"""选靶／随机／归属 五项功能回归。

覆盖：守护、烟幕、战线相邻、反击类型差异、确定性随机与隐藏信息、复制体归属。
跑：python -X utf8 tools/sim/test_sim_targeting.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from facts import FRONTLINE, SUPPORT, CardFacts  # noqa: E402
from randomness import Rng, intel_count, visible_hand  # noqa: E402
from scenario import build_state  # noqa: E402
from second_front import SecondFront  # noqa: E402
from sources import Undecidable  # noqa: E402
from targeting import can_target, counter_damage, lane_is_adjacent  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turns import TurnEngine  # noqa: E402
import keywords  # noqa: E402


def unit_of(facts, predicate, label):
    for i, c in facts.catalog.cards.items():
        if c.get('type') in ('infantry', 'tank', 'artillery', 'fighter', 'bomber') and predicate(c):
            return i
    raise AssertionError('卡池里找不到%s' % label)


class TargetingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.guard_id = unit_of(cls.facts, lambda c: 'guard' in (c.get('attributes') or []), '守护单位')
        cls.smoke_id = unit_of(cls.facts, lambda c: 'smokescreen' in (c.get('attributes') or []), '烟幕单位')
        cls.arty_id = unit_of(cls.facts, lambda c: c.get('type') == 'artillery', '炮兵')
        cls.infantry_id = unit_of(cls.facts, lambda c: c.get('type') == 'infantry' and c.get('faction') == 'Germany', '德国步兵')

    def _board(self, attacker_id, defender_id, def_index=0, guard_beside=False):
        support = [None] * 4
        support[def_index] = defender_id
        if guard_beside:
            support[min(3, def_index + 1)] = self.guard_id
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 30, 'support': [attacker_id, None, None, None]},
            'opp': {'support': support}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions, Combat(actions)

    @staticmethod
    def _advance(gs, attacker):
        gs.players['self'].remove_from_board(attacker)
        gs.players['self'].place(attacker, FRONTLINE, 0)

    def test_lane_must_match_for_combat(self):
        self.assertFalse(lane_is_adjacent(SUPPORT, SUPPORT))
        self.assertTrue(lane_is_adjacent(SUPPORT, FRONTLINE))
        self.assertTrue(lane_is_adjacent(FRONTLINE, FRONTLINE))
        self.assertTrue(lane_is_adjacent(FRONTLINE, SUPPORT))

    def test_frontline_infantry_can_hit_opposing_frontline(self):
        gs, actions, combat = self._board(self.infantry_id, self.infantry_id)
        attacker = gs.players['self'].units_on_board()[0]
        target = gs.players['opp'].support[0]
        gs.players['self'].remove_from_board(attacker)
        gs.players['self'].place(attacker, FRONTLINE, 0)
        gs.players['opp'].remove_from_board(target)
        gs.players['opp'].place(target, FRONTLINE, 0)
        allowed, reason = can_target(self.facts, attacker, target, target_index=0,
                                     target_lane=gs.players['opp'].frontline)
        self.assertTrue(allowed, '同战线应可交战：%s' % reason)

    def test_smokescreen_cannot_be_attacked(self):
        gs, actions, combat = self._board(self.infantry_id, self.smoke_id)
        attacker = gs.players['self'].units_on_board()[0]
        target = gs.players['opp'].units_on_board()[0]
        allowed, reason = can_target(self.facts, attacker, target, target_index=0,
                                     target_lane=gs.players['opp'].support)
        self.assertFalse(allowed)
        self.assertIn('烟幕', reason)
        with self.assertRaises(Undecidable):
            combat.attack('self', attacker, target=target)

    def test_smokescreen_is_lost_when_attacking(self):
        gs, actions, combat = self._board(self.smoke_id, self.infantry_id)
        smoke = gs.players['self'].support[0]
        target = gs.players['opp'].support[0]
        smoke.defense_delta = 20
        target.defense_delta = 20
        gs.players['opp'].remove_from_board(target)
        gs.players['opp'].place(target, FRONTLINE, 0)
        self.assertFalse(can_target(self.facts, target, smoke, 0,
                                    gs.players['self'].support)[0])
        result = combat.attack('self', smoke, target=target)
        self.assertTrue(result['ok'], result)
        self.assertTrue(smoke.lost_smokescreen)
        self.assertTrue(can_target(self.facts, target, smoke, 0,
                                   gs.players['self'].support)[0])

    def test_smokescreen_loss_transition_is_single_use_until_regrant(self):
        gs, actions, _ = self._board(self.smoke_id, self.infantry_id)
        smoke = gs.players['self'].support[0]
        self.assertTrue(keywords.lose_smokescreen(self.facts, smoke))
        self.assertFalse(keywords.lose_smokescreen(self.facts, smoke))
        from effect_lang import _grant_keyword
        self.assertTrue(_grant_keyword(actions, 'self', '使其获得烟幕', None)[
            'run'](actions, 'self', smoke)['ok'])
        self.assertTrue(keywords.lose_smokescreen(self.facts, smoke))

    def test_guard_protects_neighbour_from_melee(self):
        """相邻非守护单位不能被非远程攻击。"""
        gs, actions, combat = self._board(self.infantry_id, self.infantry_id,
                                          def_index=0, guard_beside=True)
        attacker = gs.players['self'].units_on_board()[0]
        self._advance(gs, attacker)
        target = gs.players['opp'].support[0]
        allowed, reason = can_target(self.facts, attacker, target, target_index=0,
                                     target_lane=gs.players['opp'].support)
        self.assertFalse(allowed, '步兵不应能穿过守护打相邻目标')
        self.assertIn('守护', reason)

    def test_guard_next_to_hq_blocks_melee_before_cost(self):
        gs, actions, combat = self._board(self.infantry_id, self.guard_id)
        attacker = gs.players['self'].support[0]
        self._advance(gs, attacker)
        before = (gs.players['self'].command_points, gs.players['opp'].hq,
                  attacker.action_used, list(gs.log))
        result = combat.attack('self', attacker, face=True)
        self.assertFalse(result['ok'])
        self.assertIn('守护', result['reason'])
        self.assertEqual((gs.players['self'].command_points, gs.players['opp'].hq,
                          attacker.action_used, gs.log), before)

        gs.players['opp'].remove_from_board(gs.players['opp'].support[0])
        gs.players['opp'].place(gs.new_instance(self.guard_id, 'opp'), SUPPORT, 1)
        self.assertTrue(combat.attack('self', attacker, face=True)['ok'])

    def test_artillery_bypasses_guard_next_to_hq(self):
        gs, actions, combat = self._board(self.arty_id, self.guard_id)
        result = combat.attack('self', gs.players['self'].support[0], face=True)
        self.assertTrue(result['ok'], result)

    def test_hq_guard_uses_current_keyword_after_inhibit_and_grant(self):
        gs, actions, combat = self._board(self.infantry_id, self.guard_id)
        guard = gs.players['opp'].support[0]
        attacker = gs.players['self'].support[0]
        self._advance(gs, attacker)
        self.assertFalse(combat.attack('self', attacker, face=True)['ok'])
        guard.inhibit()
        self.assertTrue(combat.attack('self', attacker, face=True)['ok'])

        gs2, actions2, combat2 = self._board(self.infantry_id, self.infantry_id)
        gs2.players['opp'].support[0].granted_keywords.add('guard')
        attacker2 = gs2.players['self'].support[0]
        self._advance(gs2, attacker2)
        blocked = combat2.attack('self', attacker2, face=True)
        self.assertFalse(blocked['ok'])
        self.assertIn('守护', blocked['reason'])

    def test_ranged_attacker_ignores_guard(self):
        """炮兵／轰炸机可以越过守护。"""
        gs, actions, combat = self._board(self.arty_id, self.infantry_id,
                                          def_index=0, guard_beside=True)
        attacker = gs.players['self'].units_on_board()[0]
        target = gs.players['opp'].support[0]
        allowed, reason = can_target(self.facts, attacker, target, target_index=0,
                                     target_lane=gs.players['opp'].support)
        self.assertTrue(allowed, '炮兵应可越过守护：%s' % reason)

    def test_walking_type_cannot_hit_other_lane(self):
        gs, actions, combat = self._board(self.infantry_id, self.infantry_id)
        attacker = gs.players['self'].units_on_board()[0]
        target = gs.players['opp'].support[0]
        allowed, reason = can_target(self.facts, attacker, target, target_index=0,
                                     target_lane=gs.players['opp'].support)
        self.assertFalse(allowed, '支援阵线的步兵不能打对方支援阵线')
        self.assertIn('前线', reason)
        gs.players['opp'].remove_from_board(target)
        gs.players['opp'].place(target, FRONTLINE, 0)
        self.assertTrue(can_target(self.facts, attacker, target, 0,
                                   gs.players['opp'].frontline)[0])


class CounterTypeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _inst(self, card_id, side='opp'):
        gs = build_state(self.facts, {side: {'support': [card_id, None, None, None]}})
        return gs, gs.players[side].units_on_board()[0]

    def test_artillery_takes_no_counter(self):
        arty = unit_of(self.facts, lambda c: c.get('type') == 'artillery', '炮兵')
        _, attacker = self._inst(arty, 'self')
        _, target = self._inst(arty, 'opp')
        damage, why = counter_damage(self.facts, attacker, target)
        self.assertEqual(damage, 0)
        self.assertIn('炮兵', why)

    def test_bomber_takes_no_counter_except_vs_fighter(self):
        bomber = unit_of(self.facts, lambda c: c.get('type') == 'bomber', '轰炸机')
        infantry = unit_of(self.facts, lambda c: c.get('type') == 'infantry', '步兵')
        fighter = unit_of(self.facts, lambda c: c.get('type') == 'fighter', '战斗机')
        _, b = self._inst(bomber, 'self')
        _, i = self._inst(infantry, 'opp')
        _, f = self._inst(fighter, 'opp')
        self.assertEqual(counter_damage(self.facts, b, i)[0], 0)
        self.assertGreater(counter_damage(self.facts, b, f)[0], 0,
                           '轰炸机打战斗机时会受反击')

    def test_bomber_defending_deals_no_counter(self):
        bomber = unit_of(self.facts, lambda c: c.get('type') == 'bomber', '轰炸机')
        infantry = unit_of(self.facts, lambda c: c.get('type') == 'infantry', '步兵')
        _, i = self._inst(infantry, 'self')
        _, b = self._inst(bomber, 'opp')
        damage, why = counter_damage(self.facts, i, b)
        self.assertEqual(damage, 0, '轰炸机防御时不造成反击伤害')
        self.assertIn('轰炸机', why)


class RandomnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_same_seed_reproduces_same_order(self):
        items = list(range(20))
        first = Rng(seed=7).shuffle(items)
        second = Rng(seed=7).shuffle(items)
        self.assertEqual(first, second, '同 seed 必须可复现')
        self.assertNotEqual(Rng(seed=8).shuffle(items), first, '不同 seed 应不同')

    def test_shuffle_is_a_permutation(self):
        items = [1, 2, 3, 4, 5]
        out = Rng(seed=1).shuffle(items)
        self.assertEqual(sorted(out), sorted(items))

    def test_intel_reveals_only_that_many_cards(self):
        gs = build_state(self.facts, {'self': {'support': [None, None, None, None]},
                                      'opp': {'hand': ['101_infantry_regiment', '102_grenadier',
                                                       '104_panzergrenadier']}})
        rows = visible_hand(self.facts, gs.players['opp'], 'self', intel=1)
        self.assertEqual(len(rows), 3)
        self.assertEqual(sum(1 for r in rows if r['visible']), 1, '情报 1 → 只揭示 1 张')
        self.assertIsNone(rows[1]['card_id'], '未揭示的卡不得泄露卡号')

    def test_own_hand_is_fully_visible(self):
        gs = build_state(self.facts, {'self': {'hand': ['101_infantry_regiment']}})
        rows = visible_hand(self.facts, gs.players['self'], 'self')
        self.assertTrue(all(r['visible'] for r in rows))

    def test_intel_count_reads_attribute(self):
        intel = [i for i, c in self.facts.catalog.cards.items()
                 if any(isinstance(a, str) and a.startswith('intel')
                        for a in (c.get('attributes') or []))]
        if not intel:
            self.skipTest('卡池没有情报词条')
        gs = build_state(self.facts, {'self': {'support': [intel[0], None, None, None]}})
        inst = gs.players['self'].units_on_board()[0]
        self.assertGreaterEqual(intel_count(self.facts, inst), 1)


class OwnershipTests(unittest.TestCase):
    """跨回合复制体的拥有者归属。"""

    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_copy_belongs_to_the_original_owner(self):
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20,
                                               'support': ['king_tiger', None, None, None],
                                               'hand': ['second_front']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        turns = TurnEngine(gs)
        front = SecondFront(actions, turns)
        tiger = gs.players['self'].support[0]
        front.resolve('self', tiger)
        turns.advance('opp')
        fired = turns.advance('self')
        payload = fired[0]['result']
        self.assertEqual(payload['copy_owner'], 'self', '复制体应归原拥有者')
        copy = gs.find(payload['copy'])
        self.assertEqual(copy.owner, 'self')
        self.assertEqual(copy.card_id, 'king_tiger')


if __name__ == '__main__':
    unittest.main(verbosity=2)
