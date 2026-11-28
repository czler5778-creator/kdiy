"""L2 回合流程 ＋ 火力分配回归。

跑：python -X utf8 tools/sim/test_sim_turnflow.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from combat import Combat  # noqa: E402
from deck import HAND_LIMIT, Deck  # noqa: E402
from facts import SUPPORT, CardFacts  # noqa: E402
from fire_plan import FirePlan  # noqa: E402
from scenario import build_state  # noqa: E402
from sources import Undecidable  # noqa: E402
from triggers import RuleRegistry  # noqa: E402
from turn_flow import NATURAL_SLOT_CAP, TurnFlow  # noqa: E402


def id_where(facts, predicate, label):
    for i, c in facts.catalog.cards.items():
        if predicate(c):
            return i
    raise AssertionError('卡池里找不到%s' % label)


class TurnFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = id_where(cls.facts, lambda c: c.get('type') == 'infantry'
                                and c.get('faction') == 'Germany'
                                and 'fury' not in (c.get('attributes') or []), '德国步兵')

    def _flow(self, slots=4, hand=None, deck_cards=None):
        gs = build_state(self.facts, {'self': {'slots': slots, 'cp': 0, 'hand': hand or []},
                                      'opp': {'slots': slots, 'cp': 0}})
        # 槽位起点设为 slots-1，使 begin 的自然增长补到 slots
        gs.players['self'].slots = max(0, slots - 1)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        deck = Deck(gs, None, seed=1)
        deck.load('self', deck_cards or [self.infantry] * 5)
        flow = TurnFlow(gs, actions, deck=deck)
        return gs, actions, deck, flow

    def test_begin_grows_slot_and_refills_command_points(self):
        gs, actions, deck, flow = self._flow(slots=4)
        before = gs.players['self'].slots
        result = flow.begin('self')
        self.assertEqual(result['slots'], before + 1, '每回合槽 +1')
        self.assertEqual(gs.players['self'].command_points, result['slots'],
                         '指挥点补满到槽数')

    def test_begin_draws_one_card(self):
        gs, actions, deck, flow = self._flow()
        result = flow.begin('self')
        self.assertEqual(len(result['drawn']), 1, '每回合抽 1 张')

    def test_begin_resets_action_counts(self):
        gs, actions, deck, flow = self._flow()
        inst = gs.new_instance(self.infantry, 'self', SUPPORT)
        gs.players['self'].place(inst, SUPPORT, 0)
        inst.action_used = 1
        inst.move_used = 1
        inst.attack_used = 1
        flow.begin('self')
        self.assertEqual(inst.action_used, 0, '回合开始重置行动次数')
        self.assertEqual((inst.move_used, inst.attack_used), (0, 0),
                         '回合开始同时重置移动与攻击额度')

    def test_slot_growth_is_capped_at_twelve(self):
        gs, actions, deck, flow = self._flow(slots=NATURAL_SLOT_CAP)
        gs.players['self'].slots = NATURAL_SLOT_CAP
        flow.begin('self')
        self.assertLessEqual(gs.players['self'].slots, NATURAL_SLOT_CAP,
                             '槽位自然增长上限 12')

    def test_end_discards_overflow_and_clears_temporary_buffs(self):
        gs, actions, deck, flow = self._flow(hand=[self.infantry] * (HAND_LIMIT + 1))
        inst = gs.new_instance(self.infantry, 'self', SUPPORT)
        gs.players['self'].place(inst, SUPPORT, 0)
        inst.attack_delta = 3
        inst.temporary_buffs.append((gs.turn, 3, 0))
        result = flow.end('self')
        self.assertEqual(len(result['discarded']), 1, '回合末弃掉超上限的牌')
        self.assertEqual(inst.attack_delta, 0, '"直到回合结束"的修正应清除')

    def test_end_preserves_permanent_buffs(self):
        gs, _, _, flow = self._flow()
        inst = gs.new_instance(self.infantry, 'self', SUPPORT)
        gs.players['self'].place(inst, SUPPORT, 0)
        inst.attack_delta, inst.defense_delta = 3, 4
        flow.end('self')
        self.assertEqual((inst.attack_delta, inst.defense_delta), (3, 4))

    def test_end_expires_enemy_temporary_buff_only(self):
        from effect_lang import _temp_buff
        gs, actions, _, flow = self._flow()
        inst = gs.new_instance(self.infantry, 'opp', SUPPORT)
        gs.players['opp'].place(inst, SUPPORT, 0)
        inst.attack_delta, inst.defense_delta = 2, 1
        rule = _temp_buff(actions, 'self', '直到回合结束，获得 +3+4。', None)
        rule['run'](actions, 'self', target=inst)
        self.assertEqual((inst.attack_delta, inst.defense_delta), (5, 5))
        flow.end('self')
        self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 1))
        flow.end('opp')
        self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 1))

    def test_removed_unit_does_not_return_with_expired_buff(self):
        from effect_lang import _temp_buff
        from second_front import SecondFront
        gs, actions, _, flow = self._flow()
        inst = gs.new_instance(self.infantry, 'self', SUPPORT)
        gs.players['self'].place(inst, SUPPORT, 0)
        inst.attack_delta = 2
        _temp_buff(actions, 'self', '直到回合结束，获得 +3+4。', None)['run'](actions, 'self', inst)
        SecondFront(actions, flow.turns).resolve('self', inst)
        flow.end('self')
        flow.end('opp')
        self.assertIn(inst, gs.players['self'].units_on_board())
        self.assertEqual((inst.attack_delta, inst.defense_delta), (2, 0))
        self.assertEqual(inst.temporary_buffs, [])

    def test_reset_attack_cancels_temporary_attack_expiry(self):
        from effect_lang import _temp_buff, _reset_attack, _attack_equal_defense
        for reset in (False, True):
            with self.subTest(reset=reset):
                gs, actions, _, flow = self._flow()
                inst = gs.new_instance(self.infantry, 'self', SUPPORT)
                gs.players['self'].place(inst, SUPPORT, 0)
                _temp_buff(actions, 'self', '直到回合结束，获得 +3+4。', None)['run'](actions, 'self', inst)
                if reset:
                    rule = _reset_attack(actions, 'self', '重置被攻击单位的攻击力', None)
                    expected = 0
                else:
                    rule = _attack_equal_defense(actions, 'self', '使 1 个友方单位的攻击力等同于其防御力', None)
                    base = self.facts.get(self.infantry)
                    expected = base['defense'] + 4 - base['attack']
                rule['run'](actions, 'self', inst)
                flow.end('self')
                self.assertEqual((inst.attack_delta, inst.defense_delta), (expected, 0))

    def test_begin_keeps_lost_smokescreen(self):
        gs, _, _, flow = self._flow()
        inst = gs.new_instance(self.infantry, 'self', SUPPORT)
        gs.players['self'].place(inst, SUPPORT, 0)
        inst.lost_smokescreen = True
        flow.begin('self', draw=False)
        self.assertTrue(inst.lost_smokescreen)

    def test_begin_preserves_extra_slots(self):
        gs, _, _, flow = self._flow()
        gs.players['self'].slots = 16
        flow.begin('self', draw=False)
        self.assertEqual((gs.players['self'].slots, gs.players['self'].command_points), (16, 16))

    def test_end_fires_delayed_effects(self):
        gs, actions, deck, flow = self._flow()
        fired_calls = []
        flow.turns.schedule(1, 'end', lambda: fired_calls.append(1) or 'ok', '测试延迟')
        result = flow.end('self')
        self.assertTrue(fired_calls, '回合结束阶段应结算到期的延迟效果')
        self.assertTrue(result['delayed_fired'])

    def test_run_turn_executes_a_plan(self):
        gs, actions, deck, flow = self._flow(slots=6)
        gs.players['self'].hand.append(gs.new_instance(self.infantry, 'self', 'hand'))
        plan = [{'op': 'deploy', 'card_id': self.infantry}]
        result = flow.run_turn('self', plan=plan)
        self.assertTrue(result['executed'][0]['ok'], result['executed'][0])
        self.assertEqual(len(gs.players['self'].units_on_board()), 1)

    def test_unknown_turn_plan_op_raises(self):
        gs, actions, deck, flow = self._flow()
        with self.assertRaises(Undecidable):
            flow.run_turn('self', plan=[{'op': 'cheat_win'}])

    def test_deploy_from_empty_hand_reports_clearly(self):
        """注意：`begin()` 默认会抽 1 张牌，因此要真正构造"空手牌"必须 `draw=False`。"""
        gs, actions, deck, flow = self._flow()
        gs.players['self'].deck.clear()          # 牌库也空 → 不会抽到牌
        result = flow.run_turn('self', plan=[{'op': 'deploy', 'card_id': self.infantry}],
                               draw=False)
        step = result['executed'][0]
        self.assertFalse(step['ok'])
        self.assertIn('手牌里没有', step['reason'])
        self.assertEqual(len(gs.players['self'].hand), 0, '确实没有手牌')


class FirePlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.infantry = id_where(cls.facts, lambda c: c.get('type') == 'infantry'
                                and c.get('faction') == 'Germany', '德国步兵')

    def _arena(self, attackers=3):
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 40,
                     'frontline': [self.infantry] * min(attackers, 4)},
            'opp': {'support': [self.infantry, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, FirePlan(Combat(actions))

    def test_multiple_attackers_hit_one_target(self):
        gs, plan = self._arena(3)
        attackers = gs.players['self'].units_on_board()
        target = gs.players['opp'].support[0]
        result = plan.allocate('self', attackers, target=target)
        self.assertGreater(result['attackers_used'], 1)

    def test_dead_target_is_skipped_not_reassigned(self):
        """目标被消灭后，后续攻击**跳过并如实报告**，不自动改派。"""
        gs, plan = self._arena(3)
        attackers = gs.players['self'].units_on_board()
        target = gs.players['opp'].support[0]
        target.damage = 999              # 一击即死
        result = plan.allocate('self', attackers, target=target)
        self.assertTrue(result['skipped'], '后续攻击应被跳过并记录')
        self.assertTrue(any('不自动改派' in (r.get('reason') or '') for r in result['skipped']))

    def test_face_attack_totals_damage(self):
        gs, plan = self._arena(3)
        attackers = gs.players['self'].units_on_board()
        result = plan.allocate('self', attackers, face=True)
        self.assertGreater(result['total_damage'], 0)
        self.assertLess(gs.players['opp'].hq, 20, '对总部攻击应扣 HQ')

    def test_illegal_target_is_reported_not_thrown(self):
        """非法目标（烟幕）在火力分配里应被记为失败，而不是中断整轮。"""
        smoke = id_where(self.facts, lambda c: 'smokescreen' in (c.get('attributes') or []),
                         '烟幕单位')
        gs = build_state(self.facts, {
            'self': {'slots': 12, 'cp': 40, 'support': [self.infantry, None, None, None]},
            'opp': {'support': [smoke, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        plan = FirePlan(Combat(actions))
        attackers = gs.players['self'].units_on_board()
        target = gs.players['opp'].support[0]
        result = plan.allocate('self', attackers, target=target)
        self.assertTrue(result['skipped'])
        self.assertEqual(result['attackers_used'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
