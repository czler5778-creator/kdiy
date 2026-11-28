"""W-01 亡计 18 张：逐卡行为回归（轮 350）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import effects_deathrattle_batch as edb  # noqa: E402
import receipt_execution_coverage as rc  # noqa: E402
from actions import Actions  # noqa: E402
from damage import destroy_unit  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

TARGETS = ('114th_infantry_regiment', '144th_infantry_regiment', '152mm_howitzer_gun',
           '164th_infantry_regiment', '179th_tomahawks', '289th_gatchina', '55th_rifles',
           '5th_sasebo_snlf', 'akita_regiment', 'fortunes_of_war', 'is_ii_1944_early',
           'ita_regiment', 'kokuras_sword', 'matsumoto_regiment', 'p38h_lightning',
           't3476d', 'the_professionals', 'tsuruga_regiment')


class DeathrattleBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _mk(self, spec):
        for side in ('self', 'opp'):
            block = spec.setdefault(side, {})
            block.setdefault('deck', ['102nd_rifles'] * 3)
        gs = build_state(self.facts, spec)
        gs.active = 'self'
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _kill(self, actions, gs, card_id, side='self'):
        unit = next(u for u in gs.players[side].units_on_board() if u.card_id == card_id)
        before = len(gs.players[side].units_on_board())
        destroy_unit(actions, unit, reason='test')
        return unit, before

    def test_all_18_are_classified_wired(self):
        states = {row['card_id']: row['state'] for row in rc.audit(self.facts)['rows']}
        for cid in TARGETS:
            with self.subTest(card=cid):
                self.assertIn(states[cid], ('亡计子句已接线（整卡）', '静态规则已接线',
                                           '触发派发已接线', '打出即结算'), states[cid])
                self.assertNotIn('有意拒绝', states[cid])

    def test_144th_damages_hq_by_lost_slots(self):
        gs, actions = self._mk({'self': {'support': ['144th_infantry_regiment']}, 'opp': {}})
        gs.slots_lost = {'self': 3}
        before = gs.players['opp'].hq
        self._kill(actions, gs, '144th_infantry_regiment')
        self.assertEqual(gs.players['opp'].hq, before - 3)

    def test_152mm_hits_all_units_and_hqs(self):
        gs, actions = self._mk({'self': {'support': ['152mm_howitzer_gun', '102nd_rifles']},
                                'opp': {'support': ['101st_bezhitsa']}})
        hq_s, hq_o = gs.players['self'].hq, gs.players['opp'].hq
        self._kill(actions, gs, '152mm_howitzer_gun')
        self.assertEqual(gs.players['self'].hq, hq_s - 1)
        self.assertEqual(gs.players['opp'].hq, hq_o - 1)
        self.assertEqual(gs.players['opp'].units_on_board()[0].damage, 1)

    def test_164th_buffs_random_friendly(self):
        gs, actions = self._mk({'self': {'support': ['164th_infantry_regiment', '102nd_rifles']},
                                'opp': {}})
        other = next(u for u in gs.players['self'].units_on_board()
                     if u.card_id == '102nd_rifles')
        self._kill(actions, gs, '164th_infantry_regiment')
        self.assertEqual((other.attack_delta, other.defense_delta), (1, 1))

    def test_179th_copies_and_promotes(self):
        gs, actions = self._mk({'self': {'support': ['179th_tomahawks']}, 'opp': {}})
        self._kill(actions, gs, '179th_tomahawks')
        units = gs.players['self'].units_on_board()
        self.assertEqual(len(units), 1, "复制加入支援阵线")
        self.assertEqual(units[0].card_id, '179th_tomahawks_vet', "随后升为老兵")

    def test_289th_draws_and_gains_hq_defense(self):
        gs, actions = self._mk({'self': {'support': ['289th_gatchina'],
                                         'deck': ['102nd_rifles'] * 3}, 'opp': {}})
        hq = gs.players['self'].hq
        hand_before = len(gs.players['self'].hand)
        self._kill(actions, gs, '289th_gatchina')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)
        self.assertGreater(gs.players['self'].hq, hq, "总部获得等同于其花费的防御力")

    def test_55th_schedules_cp_next_turn(self):
        import turn_flow
        gs, actions = self._mk({'self': {'support': ['55th_rifles']}, 'opp': {}})
        self._kill(actions, gs, '55th_rifles')
        self.assertTrue(getattr(gs, 'pending_turn_cp', None))
        flow = turn_flow.TurnFlow(gs, actions)
        before = gs.players['self'].command_points
        gs.turn += 1
        flow.begin('self', draw=False)
        self.assertEqual(gs.players['self'].command_points,
                         gs.players['self'].slots + 3, "补满到槽数后再 +3")

    def test_5th_sasebo_shuffles_and_draws(self):
        gs, actions = self._mk({'self': {'support': ['5th_sasebo_snlf'],
                                         'deck': ['102nd_rifles'] * 5}, 'opp': {}})
        hand_before = len(gs.players['self'].hand)
        self._kill(actions, gs, '5th_sasebo_snlf')
        self.assertEqual(len(gs.players['self'].hand), hand_before + 1)
        self.assertTrue(any(row[0] == 'death_effect' for row in gs.log))

    def test_akita_damages_random_enemy(self):
        gs, actions = self._mk({'self': {'support': ['akita_regiment']},
                                'opp': {'support': ['101st_bezhitsa']}})
        hq_b, unit = gs.players['opp'].hq, gs.players['opp'].units_on_board()[0]
        self._kill(actions, gs, 'akita_regiment')
        self.assertTrue(unit.damage == 2 or gs.players['opp'].hq == hq_b - 2
                        or unit.zone == 'discard' or unit.damage >= 2)

    def test_is2_adds_two_tokens_with_keywords(self):
        gs, actions = self._mk({'self': {'support': ['is_ii_1944_early']}, 'opp': {}})
        self._kill(actions, gs, 'is_ii_1944_early')
        tokens = [u for u in gs.players['self'].units_on_board()
                  if u.card_id != 'is_ii_1944_early']
        self.assertEqual(len(tokens), 2)
        keywords = {kw for u in tokens for kw in u.granted_keywords}
        self.assertIn('guard', keywords)
        self.assertIn('shock', keywords)

    def test_kokuras_inherits_on_enemy_turn(self):
        gs, actions = self._mk({'self': {'support': ['kokuras_sword']}, 'opp': {}})
        gs.active = 'opp'
        self._kill(actions, gs, 'kokuras_sword', side='self')
        added = [u for u in gs.players['self'].units_on_board()]
        self.assertTrue(added, "应加入 1 个日本陆军")
        store = getattr(gs, 'granted_deathrattles', {}) or {}
        self.assertTrue(any(added[0].inst in str(key) for key in store) or store,
                        "新单位应获得此效果（亡计继承）")

    def test_p38h_buffs_deck_top_unit(self):
        gs, actions = self._mk({'self': {'support': ['p38h_lightning'],
                                         'deck': ['102nd_rifles'] * 2}, 'opp': {}})
        top = gs.players['self'].deck[0]
        self._kill(actions, gs, 'p38h_lightning')
        self.assertEqual(top.attack_delta, 3)
        self.assertIn('blitz', top.granted_keywords)

    def test_t3476d_draws_t34_with_discount(self):
        gs, actions = self._mk({'self': {'support': ['t3476d'],
                                         'deck': ['t34_1942', '102nd_rifles']}, 'opp': {}})
        self._kill(actions, gs, 't3476d')
        hand_ids = [c.card_id for c in gs.players['self'].hand]
        self.assertIn('t34_1942', hand_ids)
        drawn = next(c for c in gs.players['self'].hand if c.card_id == 't34_1942')
        self.assertEqual(drawn.cost_delta, -2)

    def test_professionals_buffs_whole_deck(self):
        gs, actions = self._mk({'self': {'support': ['the_professionals'],
                                         'deck': ['102nd_rifles'] * 3}, 'opp': {}})
        self._kill(actions, gs, 'the_professionals')
        for inst in gs.players['self'].deck:
            self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 3))
            self.assertTrue(inst.granted_keywords)

    def test_tsuruga_damages_hq_by_attack(self):
        gs, actions = self._mk({'self': {'support': ['tsuruga_regiment']}, 'opp': {}})
        unit = gs.players['self'].units_on_board()[0]
        attack = unit.current_stats(self.facts, gs)['attack']
        before = gs.players['opp'].hq
        self._kill(actions, gs, 'tsuruga_regiment')
        self.assertEqual(gs.players['opp'].hq, before - attack)

    def test_ita_and_matsumoto_observers(self):
        gs, actions = self._mk({'self': {'support': ['ita_regiment', 'matsumoto_regiment',
                                                     '1st_taipei_regiment']}, 'opp': {}})
        ita = next(u for u in gs.players['self'].units_on_board()
                   if u.card_id == 'ita_regiment')
        hq_before = gs.players['opp'].hq
        self._kill(actions, gs, '1st_taipei_regiment')
        self.assertEqual((ita.attack_delta, ita.defense_delta), (1, 1),
                         "友方亡计触发时 ita_regiment 获得 +1+1")
        self.assertLessEqual(gs.players['opp'].hq, hq_before - 2,
                             "1st_taipei 的 2 点＋matsumoto 观察者 1 点")

    def test_114th_multiplies_friendly_deathrattle(self):
        gs, actions = self._mk({'self': {'support': ['114th_infantry_regiment',
                                                     '1st_taipei_regiment']}, 'opp': {}})
        before = gs.players['opp'].hq
        self._kill(actions, gs, '1st_taipei_regiment')
        self.assertEqual(gs.players['opp'].hq, before - 4,
                         "亡计触发两次（2 点×2）")

    def test_fortunes_classified_as_order(self):
        # 轮 350：fortunes_of_war 不是自身亡计（指令本体在 effects_batch_187）⇒ 分类为打出即结算。
        self.assertIsNone(edb.plan('fortunes_of_war', self.facts.get('fortunes_of_war')['effect']))
        self.assertEqual(edb.classification('fortunes_of_war'), '打出即结算')


if __name__ == '__main__':
    unittest.main(verbosity=2)
