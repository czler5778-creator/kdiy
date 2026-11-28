"""ITEM-0020 / U007：前线独占（同一时间只允许一方占线）的取得与能力路径回归。

来源（官方／所有者，逐条可查）：
  · 官方 The Frontline／项目规则手册·战线：「前线是双方之间的**单一战线**，
    同一时间只允许**一方**占领；对方占线时不存在可供己方加入的前线空位。」
    （同口径已用于 `GameState.claim_frontline` 与 `turn_flow` 的「遥远的桥」分支。）
  · 「发现敌人」牌文：「敌方占领前线时，抽 3 张牌。」——触发条件是**敌方首次占领**，
    因此**己方**已在前线时再次加入不触发（既有 pin：`test_enemy_spotted_second_frontline_entry_does_not_trigger`）。

本轮修的是同一规则在**三条取得路径**上的不对称：
  ① 移动（`movement.Movement.can_move_to`）只在给了显式 `index` 时才做独占预检；
  ② 加入战场（`effects_named_battlefield`）与本方前线空格数直接把对方占线当 0 空位；
  ③ 反制触发判据把「**本方**是否已占线」写成了「本方前线上有没有格子」，
     预置初态下两者会不一致（`build_state` 预置不经过 `claim_frontline`）。

跑：python -X utf8 tools/sim/test_sim_item0020_frontline_exclusivity.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import FRONTLINE, SUPPORT, CardFacts  # noqa: E402
from match_session import SimulationSession  # noqa: E402
from movement import Movement  # noqa: E402
from scenario import build_state  # noqa: E402
from state import GameState, preferred_slots  # noqa: E402

COUNTER_CARD_TEXT = '敌方占领前线时，抽 3 张牌。'


class FrontlineExclusivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    # ── ① 移动路径 ────────────────────────────────────────────────
    def test_move_without_explicit_index_still_checks_exclusivity(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'slots': 10, 'support': ['102nd_rifles']},
            'opp': {'cp': 20, 'slots': 10, 'frontline': ['102nd_rifles']},
        })
        mover = gs.players['self'].support[0]
        result = Movement(_stub_actions(gs)).move(
            'self', mover, FRONTLINE)          # index 省略：必须与显式格位同样被独占挡住
        self.assertFalse(result['ok'], result)
        self.assertIn('已被对方占据', result['reason'])
        self.assertEqual(gs.players['self'].frontline, [None] * 5, '拒绝时零状态改动')

    def test_move_index_none_on_free_frontline_still_places(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'slots': 10, 'support': ['102nd_rifles']},
        })
        mover = gs.players['self'].support[0]
        result = Movement(_stub_actions(gs)).move('self', mover, FRONTLINE)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['zone'], FRONTLINE)
        self.assertEqual([u.card_id for u in gs.players['self'].frontline if u],
                         ['102nd_rifles'])

    # ── ② 加入战场路径（空中掩护／USS 约克城号）────────────────────
    def test_named_battlefield_spills_to_support_when_enemy_holds_frontline(self):
        from effect_lang import compile_effect
        from actions import Actions
        from triggers import RuleRegistry
        text = '将 2 个“F2A 水牛”加入战场，若可能，加入前线。'
        compiled = compile_effect(text, 'order')
        self.assertIsNotNone(compiled, '具名加入战场模板必须仍能编译')
        self.assertEqual(compiled.get('name'), 'add_named_to_battlefield')

        gs = build_state(self.facts, {
            'self': {'cp': 20, 'slots': 10},
            'opp': {'cp': 20, 'slots': 10, 'frontline': ['102nd_rifles']},
        })
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = compiled['run'](actions, 'self', None)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['in_frontline'], 0, '对方占线时一张也不得进入前线')
        self.assertEqual(result['in_support'], 2)
        self.assertEqual(gs.players['self'].frontline, [None] * 5)
        self.assertEqual(sorted(u.card_id for u in gs.players['self'].support if u),
                         ['brewster_f2a', 'brewster_f2a'])

    def test_named_battlefield_uses_frontline_when_uncontested(self):
        from effect_lang import compile_effect
        from actions import Actions
        from triggers import RuleRegistry
        compiled = compile_effect('将 2 个“F2A 水牛”加入战场，若可能，加入前线。', 'order')
        gs = build_state(self.facts, {'self': {'cp': 20, 'slots': 10}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        result = compiled['run'](actions, 'self', None)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['in_frontline'], 2)
        self.assertEqual(result['in_support'], 0)

    # ── ③ 反制触发判据（发现敌人）──────────────────────────────────
    def _spotted_session(self, opp_extra=None):
        opp = {'cp': 20, 'slots': 10, 'hand': ['enemy_spotted'],
               'deck': ['production_order'] * 3}
        opp.update(opp_extra or {})
        return SimulationSession({
            'active': 'opp',
            'self': {'cp': 20, 'slots': 10, 'support': ['102nd_rifles'],
                     'deck': ['production_order']},
            'opp': opp,
        }, facts=self.facts)

    def _activate_and_pass(self, sim):
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        return counter

    def test_enemy_spotted_triggers_on_own_first_frontline_entry(self):
        sim = self._spotted_session()
        counter = self._activate_and_pass(sim)
        request = next(a for a in sim.legal_actions('self') if a['kind'] == 'move')
        self.assertTrue(sim.execute('self', request)['ok'])
        self.assertIn(counter.inst,
                      [c.inst for c in sim.gs.players['opp'].discard])
        self.assertEqual(len(sim.gs.players['opp'].hand), 3, '占领前线抽 3 张')
        self.assertTrue(sim.gs.players['self'].occupied_frontline)

    def test_enemy_spotted_does_not_trigger_when_own_frontline_already_held(self):
        """本方**已占线**时再加入：不触发（既有 pin 的等价初态，走真实占领路径）。"""
        sim = SimulationSession({
            'active': 'opp',
            'self': {'cp': 20, 'slots': 10,
                     'support': ['102nd_rifles'],
                     'frontline': ['102nd_rifles'],
                     'deck': ['production_order']},
            'opp': {'cp': 20, 'slots': 10, 'hand': ['enemy_spotted'],
                    'deck': ['production_order'] * 3},
        }, facts=self.facts)
        self.assertTrue(sim.gs.players['self'].occupied_frontline,
                        '预置前线必须记为「本方已占领」')
        counter = sim.gs.players['opp'].hand[0]
        self.assertTrue(sim.execute('opp', {'kind': 'activate_counter',
                                            'inst': counter.inst})['ok'])
        self.assertTrue(sim.execute('opp', {'kind': 'end_turn'})['ok'])
        self.assertEqual(sim.gs.active, 'self')
        mover = sim.gs.players['self'].support[0]
        self.assertTrue(sim.execute('self', {'kind': 'move', 'inst': mover.inst,
                                             'zone': 'frontline', 'index': 1})['ok'])
        self.assertEqual([u.inst for u in sim.gs.players['self'].units_on_board()
                          if u.zone == FRONTLINE].count(mover.inst), 1)
        self.assertNotIn(counter.inst,
                         [c.inst for c in sim.gs.players['opp'].discard],
                         '本方已占线，敌方未「占领」')
        self.assertEqual(len(sim.gs.players['opp'].hand), 1)
        self.assertTrue(sim.gs.players['opp'].hand[0].counter_activated)
        self.assertEqual(SimulationSession.replay(sim.export_replay(), facts=self.facts)
                         .observe('opp'), sim.observe('opp'))

    def test_enemy_spotted_counter_text_still_exact(self):
        """判据复用牌文精确匹配：牌文漂移时本层必须停用。"""
        row = self.facts.get('enemy_spotted')
        self.assertEqual(row['type'], 'countermeasure')
        self.assertEqual(row['effect'], COUNTER_CARD_TEXT)
        self.assertEqual(self.facts.effective_text(
            self._spotted_session().gs.players['opp'].hand[0]), COUNTER_CARD_TEXT)

    # ── 共享助手语义 ──────────────────────────────────────────────
    def test_preferred_slots_drops_frontline_when_enemy_holds_it(self):
        gs = build_state(self.facts, {
            'self': {'cp': 20, 'slots': 10},
            'opp': {'cp': 20, 'slots': 10, 'frontline': ['102nd_rifles']},
        })
        self.assertEqual(preferred_slots(gs, 'self', FRONTLINE), [])
        self.assertEqual(preferred_slots(gs, 'self', SUPPORT), [0, 1, 2, 3])
        self.assertEqual(preferred_slots(gs, 'opp', FRONTLINE), [1, 2, 3, 4],
                         '占线一方自己的空格不受影响')

    def test_place_primitive_does_not_silently_reassign_zone(self):
        """底层 `place` 是不预检的原语（测试夹具依赖）；预检必须在调用层完成。"""
        gs = GameState(self.facts)
        enemy = gs.new_instance('102nd_rifles', 'opp')
        gs.players['opp'].place(enemy, FRONTLINE, 0)
        mine = gs.new_instance('102nd_rifles', 'self')
        self.assertEqual(gs.players['self'].place(mine, FRONTLINE, None), 0,
                         '原语不搬区：调用层（move／spawn／加入战场）负责独占预检')


def _stub_actions(gs):
    """最小 Actions（`Movement.move` 的 as_action=False 路径不触发费用与事件）。"""
    from actions import Actions
    from triggers import RuleRegistry
    return Actions(gs, RuleRegistry().as_actions_rules())


if __name__ == '__main__':
    unittest.main()
