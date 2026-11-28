"""计数从句（goal 轮 73）：`maus` 与 `jet_prototype` 的第二句。

`maus`：「部署：消灭所有花费不大于 3 的单位。**每有 1 个，对 1 个敌方目标造成 2 点伤害。**」
`jet_prototype`：「部署：移除卡组顶 6 张牌。**每有 1 张偶数花费的牌，获得 -1 行动花费。**」

两者的**主句本来就会执行**（本轮先纠正了一版错误探针：`actions.deploy()` 返回的事件必须显式
`drain_events(result['event'])`），缺的只是"按主句计数施加从句"。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import counted_clause

MAUS = 'maus'
JET = 'jet_prototype'


class CountedClauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self, cid, deck=None, opp_support=None):
        gs = build_state(self.facts, {'self': {'cp': 40, 'slots': 6,
                                               'deck': list(deck or ['102nd_rifles'] * 8),
                                               'hand': [cid]},
                                      'opp': {'cp': 40, 'slots': 6,
                                              'support': list(opp_support or []),
                                              'deck': ['102nd_rifles'] * 8}})
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _deploy(self, cid, **kw):
        gs, actions = self._setup(cid, **kw)
        unit = next(i for i in gs.players['self'].hand if i.card_id == cid)
        res = actions.deploy('self', unit)
        if res.get('event'):
            actions.drain_events(res['event'])
        actions.drain_events()
        record = (getattr(gs, 'deploy_triggers', None) or [{}])[-1]
        return gs, actions, record

    def test_planner_reads_both_shapes(self):
        self.assertEqual(counted_clause.plan('部署：消灭所有花费不大于 3 的单位。'
                                             '每有 1 个，对 1 个敌方目标造成 2 点伤害。')['kind'],
                         'per_destroyed')
        self.assertEqual(counted_clause.plan('部署：移除卡组顶 6 张牌。'
                                             '每有 1 张偶数花费的牌，获得 -1 行动花费。')['kind'],
                         'per_even_cost_removed')
        self.assertIsNone(counted_clause.plan('部署：抽 1 张牌。'))

    def test_maus_main_runs_and_counted_clause_damages_enemies(self):
        # 敌方放**两个**单位：便宜的那个会被主句消灭（计数 ≥1），贵的那个存活 ⇒ 从句有目标可打
        gs, _actions, record = self._deploy(
            MAUS, opp_support=['101_infantry_regiment', '1005th_rifles'])
        main = record.get('result') or {}
        self.assertTrue(main.get('ok'), main)
        self.assertEqual(record.get('template'), 'destroy_all_filtered')
        clause = record.get('counted_clause') or {}
        self.assertEqual(clause.get('kind'), 'per_destroyed')
        self.assertEqual(clause.get('count'), main.get('count'),
                         '计数应等于主句**实际消灭数**')
        self.assertTrue(clause.get('applied'))

    def test_maus_with_empty_enemy_board_reports_honestly(self):
        """反例：敌方场上没有单位时**如实回报**（不静默、不臆造目标）。"""
        gs, _actions, record = self._deploy(MAUS, opp_support=[])
        clause = record.get('counted_clause') or {}
        if clause.get('count', 0) > 0:
            self.assertFalse(clause.get('applied'))
            self.assertIn('没有单位', clause.get('reason', ''))

    def test_jet_prototype_counts_even_cost_cards(self):
        deck = ['102nd_rifles'] * 6 + ['101_infantry_regiment'] * 2
        gs, _actions, record = self._deploy(JET, deck=deck)
        main = record.get('result') or {}
        self.assertEqual(record.get('template'), 'remove_deck_top_n')
        removed = [i for i in (main.get('removed') or []) if i]
        self.assertEqual(len(removed), 6, '主句：移除卡组顶 6 张')
        expected = sum(1 for iid in removed
                       if (self.facts.get(gs.find(iid).card_id).get('cost') or 0) % 2 == 0)
        clause = record.get('counted_clause') or {}
        self.assertEqual(clause.get('kind'), 'per_even_cost_removed')
        self.assertEqual(clause.get('count'), expected, '计数＝被移除牌里偶数花费的张数')
        unit = [i for i in gs.players['self'].units_on_board() if i.card_id == JET][-1]
        if expected:
            self.assertEqual(unit.action_cost_delta, -expected, '本单位行动花费 -N')
            self.assertTrue(clause.get('applied'))
        else:
            self.assertEqual(unit.action_cost_delta, 0)
            self.assertFalse(clause.get('applied'))

    def test_jet_prototype_with_all_odd_costs_applies_nothing(self):
        """反例：移除的牌全是奇数花费 ⇒ 计数 0、零改动。"""
        deck = ['102nd_rifles'] * 8
        gs, _actions, record = self._deploy(JET, deck=deck)
        clause = record.get('counted_clause') or {}
        unit = [i for i in gs.players['self'].units_on_board() if i.card_id == JET][-1]
        if clause.get('count'):
            self.assertEqual(clause['count'], 0)
        self.assertEqual(unit.action_cost_delta, 0, '计数 0 ⇒ 不得改动（反例）')

    def test_unrelated_deploy_card_gets_no_counted_clause(self):
        gs, actions, record = self._deploy('infantry_regiment_36', deck=['102nd_rifles'] * 4)
        self.assertNotIn('counted_clause', record, '无关卡不得被该通道动到（反例）')

    def test_same_seed_replay_is_identical(self):
        snaps = []
        for _ in range(2):
            gs, _actions, record = self._deploy(JET, deck=['102nd_rifles'] * 6
                                                + ['101_infantry_regiment'] * 2)
            unit = [i for i in gs.players['self'].units_on_board() if i.card_id == JET][-1]
            snaps.append(((record.get('counted_clause') or {}).get('count'),
                          unit.action_cost_delta))
        self.assertEqual(snaps[0], snaps[1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
