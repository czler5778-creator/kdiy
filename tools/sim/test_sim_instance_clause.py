"""实例从句（goal 轮 72）：`ijn_akagi` 与 `audacity` 的**第二句**。

知识包判定（EN 原文）：`ijn_akagi` "…draw 3 cards. **They** cost 2 less to play this turn." ⇒ 指**刚抽的牌**；
`audacity` "Add an AICHI D3A-2 to your support line. **Deal damage to a random enemy unit equal to its attack.**"
⇒ 指**刚加入的单位**（伤害＝它当前攻击力，目标随机敌方）。
此前这两句都无人执行（前者编译成要目标的 `cost_delta`，后者编译成"按剩余指挥点缩放"的 `damage_scaled_unit`，语义不符）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import instance_clause

AKAGI = 'ijn_akagi'
AUDACITY = 'audacity'


class InstanceClauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, hand, deck=None, opp_support=None):
        gs = build_state(self.facts, {'self': {'cp': 30, 'slots': 6,
                                               'deck': list(deck or ['102nd_rifles'] * 5),
                                               'hand': list(hand)},
                                      'opp': {'cp': 30, 'slots': 6,
                                              'support': list(opp_support or []),
                                              'deck': ['102nd_rifles'] * 5}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def test_planner_reads_both_clauses(self):
        self.assertEqual(instance_clause.plan('将所有手牌洗入卡组，抽 3 张牌。使其本回合具有 -2 花费。'),
                         {'kind': 'hand_cost_delta', 'amount': 2})
        self.assertEqual(instance_clause.plan('将 1 个“D3A2 九九舰爆”加入支援阵线。'
                                              '其随机对 1 个敌方单位造成等同于其攻击力的伤害。'),
                         {'kind': 'scaled_random_damage'})
        self.assertIsNone(instance_clause.plan('抽 1 张牌。'))

    def test_akagi_drawn_cards_cost_two_less_this_turn(self):
        gs, actions = self._setup([AKAGI], deck=['102nd_rifles', 'irish_guards', 'honor'])
        order = next(i for i in gs.players['self'].hand if i.card_id == AKAGI)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        clause = result.get('instance_clause') or {}
        self.assertEqual(clause.get('kind'), 'hand_cost_delta')
        entries = clause.get('entries') or []
        self.assertEqual(len(entries), len(result.get('drawn') or []), '目标＝**刚抽到的牌**')
        self.assertTrue(all(e['ok'] for e in entries), entries)
        for entry in entries:
            inst = gs.find(entry['inst'])
            base = self.facts.get(inst.card_id)['cost'] or 0
            self.assertEqual(inst.cost_delta, -2)
            self.assertEqual(inst.current_cost(self.facts, gs=gs), max(0, base - 2))
        actions.drain_events()
        self.assertTrue(getattr(gs, 'temporary_costs', {'self': []})['self'],
                        '本回合修正应记入临时账（回合末归还）')

    def test_audacity_deals_the_added_units_attack_to_a_random_enemy(self):
        gs, actions = self._setup([AUDACITY], opp_support=['101_infantry_regiment'])
        order = next(i for i in gs.players['self'].hand if i.card_id == AUDACITY)
        enemy = next(i for i in gs.players['opp'].units_on_board())
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        clause = result.get('instance_clause') or {}
        self.assertEqual(clause.get('kind'), 'scaled_random_damage')
        source = gs.find(clause['source'])
        self.assertEqual(source.attack_delta, 0)
        stats = source.current_stats(self.facts, gs=gs)
        base_attack = stats['attack'] if isinstance(stats, dict) else stats[0]
        self.assertEqual(clause['amount'], base_attack, '伤害量＝**刚加入单位的攻击力**')
        self.assertEqual(clause['target'], enemy.inst, '敌方只有 1 个单位 ⇒ 随机即它')
        self.assertEqual(enemy.damage, base_attack, '应真的造成等同攻击力的伤害')

    def test_audacity_with_empty_enemy_board_is_honest(self):
        gs, actions = self._setup([AUDACITY], opp_support=[])
        order = next(i for i in gs.players['self'].hand if i.card_id == AUDACITY)
        result = actions.play_order('self', order)
        self.assertTrue(result['ok'], result)
        clause = result.get('instance_clause') or {}
        self.assertFalse(clause.get('ok', True), '敌方无单位时**如实报告**而非静默')
        self.assertIn('没有单位', clause.get('reason', ''))
        self.assertTrue(any(u.card_id.startswith('d3a2') or 'D3A2' in (self.facts.get(u.card_id)['name'] or '')
                            for u in gs.players['self'].units_on_board()), '主句仍应生效（加入单位）')

    def test_unrelated_card_gets_no_instance_clause(self):
        gs, actions = self._setup(['honor'])
        order = next(i for i in gs.players['self'].hand if i.card_id == 'honor')
        result = actions.play_order('self', order)
        self.assertNotIn('instance_clause', result, '无关卡不得被该通道动到（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, actions = self._setup([AUDACITY], opp_support=['101_infantry_regiment'])
            order = next(i for i in gs.players['self'].hand if i.card_id == AUDACITY)
            result = actions.play_order('self', order)
            clause = result.get('instance_clause') or {}
            enemy = next(i for i in gs.players['opp'].units_on_board())
            snaps.append((clause.get('amount'), clause.get('target'), enemy.damage))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
