"""面板写回验证：加成必须落到单位的当前攻防上（不只是记日志）。

注意：卡 id 一律**按卡名从卡池查**，不手抄（此前在同一张卡上连续抄错 3 次）。
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import SUPPORT, CardFacts  # noqa: E402
from measure import run_action_loop  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


def id_of(facts, name):
    hits = [i for i, c in facts.catalog.cards.items() if c.get('name') == name]
    assert hits, '卡池里没有「%s」' % name
    return hits[0]


class PanelWritebackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _setup(self):
        self.tiger_id = id_of(self.facts, '虎王坦克')
        self.inf30_id = id_of(self.facts, '第 30 步兵团')
        self.blue_id = id_of(self.facts, '蓝色军团')
        self.gren_id = id_of(self.facts, '第 3 装甲掷弹兵团')
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 40,
                                               'support': [self.tiger_id, None, None, None]}})
        for cid in (self.inf30_id, self.blue_id, self.gren_id):
            gs.players['self'].place(gs.new_instance(cid, 'self', SUPPORT), SUPPORT)
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        tiger = [i for i in gs.players['self'].units_on_board() if i.card_id == self.tiger_id][0]
        return gs, actions, tiger

    def test_base_stats_come_from_official_facts(self):
        gs, actions, tiger = self._setup()
        stats = tiger.current_stats(self.facts)
        self.assertEqual(stats['base_attack'], 10)
        self.assertEqual(stats['base_defense'], 10)
        self.assertEqual(stats['attack'], 10, '未加成时当前攻防＝官方基础值')

    def test_blue_legion_writes_plus_one_per_command_point_spent(self):
        """蓝色军团：友方单位行动后，行动每花费 1 个指挥点 → 目标 +1+1（写回面板）。"""
        gs, actions, tiger = self._setup()
        run_action_loop(actions, 'self', tiger, max_iter=1)
        stats = tiger.current_stats(self.facts)
        cost = gs.facts.get(self.tiger_id)['operation_cost']
        self.assertEqual(stats['attack_delta'], cost, '花费 %d → 攻击 +%d' % (cost, cost))
        self.assertEqual(stats['defense_delta'], cost)
        self.assertEqual(stats['attack'], 10 + cost)

    def test_zero_cost_action_gives_no_blue_legion_growth(self):
        """行动费为 0 时"每花费 1 个指挥点"无从触发 → 不应加成。"""
        gs, actions, tiger = self._setup()
        blue = [i for i in gs.players['self'].units_on_board() if i.card_id == self.blue_id][0]
        tiger.action_cost_delta = -99          # 把虎王行动费压到 0
        before = tiger.attack_delta
        result = actions.act('self', tiger)
        self.assertEqual(result['cost'], 0)
        actions.drain_events(result['event'])
        self.assertEqual(tiger.attack_delta, before, '花费 0 → 无 +1+1')

    def test_grenadier_grows_itself_each_action(self):
        gs, actions, tiger = self._setup()
        gren = [i for i in gs.players['self'].units_on_board() if i.card_id == self.gren_id][0]
        base = gren.current_stats(self.facts)['attack']
        run_action_loop(actions, 'self', tiger, max_iter=3)
        stats = gren.current_stats(self.facts)
        self.assertEqual(stats['attack_delta'], 3, '每次德国单位行动 +1+1')
        self.assertEqual(stats['attack'], base + 3)

    def test_stats_are_serializable_for_receipts(self):
        gs, actions, tiger = self._setup()
        run_action_loop(actions, 'self', tiger, max_iter=1)
        stats = tiger.current_stats(self.facts)
        self.assertEqual(set(stats) >= {'attack', 'defense', 'base_attack', 'base_defense',
                                        'attack_delta', 'defense_delta'}, True)
        import json
        self.assertIn('attack', json.dumps(stats))


if __name__ == '__main__':
    unittest.main(verbosity=2)
