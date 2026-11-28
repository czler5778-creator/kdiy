"""触发型授予（goal 轮 51）：`vanguard`「使 1 个友方山地单位获得闪击，且：“本单位造成伤害时，
使友方总部获得同等防御力。”」。

此前：尾句不是限制分句 ⇒ `plan_grant_tail` 返回 None ⇒ `strip_granted_abilities` 丢掉、**静默丢失**（审计
`silent_loss`）。本批：`plan_grant_tail` 增加触发型分支（内层命中已注册触发头且能编译）＋
`event_hooks._compiled` 改为**逐段编译**（印刷 → 拼接串 → 每条授予片段）并在**真正编译成功的那段**里校验触发句。
真实入口：`combat.attack` 调用的 `event_hooks.on_unit_dealt_damage`。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import grant_ability
import event_hooks

CARD = 'vanguard'
ALPINE = '139_gebirgsjger'
PLAIN = '102nd_rifles'


class DamageTriggerGrantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        gs = build_state(self.facts, {'self': {'cp': 30, 'hand': [CARD],
                                               'support': [ALPINE, PLAIN]},
                                      'opp': {'cp': 30, 'support': ['irish_guards']}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        return gs, actions

    def test_planner_takes_the_damage_trigger_tail(self):
        _main, plan = grant_ability.plan_grant_tail(self.facts.get(CARD)['effect'].strip())
        self.assertEqual(plan['kind'], 'unit_ability')
        self.assertEqual(plan['trigger_head'], '本单位造成伤害时')
        self.assertEqual(plan['scope'], 'one')
        # 反面：同样带触发头但**没有已注册的执行体** ⇒ 如实不接。
        # （轮 53 之前这里用的是「对友方总部造成等量伤害」，本轮为 `reckless_assault` 补了该执行体
        #  `hq_self_damage_from_event` ⇒ 那个形状现在**应当被接**，故反面换成仍无执行体的「抽 1 张牌」。）
        self.assertIsNone(grant_ability.plan_grant_tail(
            '使 1 个友方单位获得守护，且：“本单位造成伤害时，抽 1 张牌。”'))

    def test_play_order_attaches_the_fragment_to_the_chosen_unit_only(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        chosen = next(i for i in gs.players['self'].units_on_board() if i.card_id == ALPINE)
        other = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        result = actions.play_order('self', order, target=chosen)
        self.assertTrue(result['ok'], result)
        self.assertIn('本单位造成伤害时', ' '.join(chosen.granted_ability_text),
                      '被指定的山地单位应拿到触发型授予')
        self.assertEqual([f for f in other.granted_ability_text if '造成伤害时' in f], [],
                         '未指定的单位不得获得（反例）')

    def test_dealt_damage_grants_hq_defense(self):
        gs, actions = self._setup()
        order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
        chosen = next(i for i in gs.players['self'].units_on_board() if i.card_id == ALPINE)
        actions.play_order('self', order, target=chosen)
        before = gs.players['self'].hq
        # 真实派发入口（`combat.attack` 就是调它）
        entries = event_hooks.on_unit_dealt_damage(actions, chosen, 3)
        self.assertTrue(entries, '授予来的触发句必须真的进入伤害触发面')
        self.assertEqual(gs.players['self'].hq, before + 3, '友方总部应获得等量防御力')

    def test_plain_unit_does_not_trigger(self):
        gs, actions = self._setup()
        other = next(i for i in gs.players['self'].units_on_board() if i.card_id == PLAIN)
        before = gs.players['self'].hq
        entries = event_hooks.on_unit_dealt_damage(actions, other, 3)
        self.assertFalse(entries, '没有授予的单位不得触发（反例）')
        self.assertEqual(gs.players['self'].hq, before)

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup()
            order = next(i for i in gs.players['self'].hand if i.card_id == CARD)
            chosen = next(i for i in gs.players['self'].units_on_board() if i.card_id == ALPINE)
            actions.play_order('self', order, target=chosen)
            event_hooks.on_unit_dealt_damage(actions, chosen, 2)
            snaps.append((gs.players['self'].hq, tuple(chosen.granted_ability_text)))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
