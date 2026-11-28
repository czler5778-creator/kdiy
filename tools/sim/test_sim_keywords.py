"""L2 词条层回归：行动上限（狂热）、山地撤退免疫、未解决词条必须显式暴露。

跑：python -X utf8 tools/sim/test_sim_keywords.py
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from facts import SUPPORT, CardFacts  # noqa: E402
from keywords import (DEFAULT_ACTION_LIMIT, UNRESOLVED, action_index, action_limit,  # noqa: E402
                      describe, unresolved_attrs)
from movement import Movement  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402


def id_where(facts, predicate, label):
    for i, c in facts.catalog.cards.items():
        if predicate(c):
            return i
    raise AssertionError('卡池里找不到%s' % label)


class KeywordTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_fury_grants_two_actions(self):
        fury = id_where(self.facts, lambda c: 'fury' in (c.get('attributes') or []), '狂热单位')
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 30,
                                               'support': [fury, None, None, None]}})
        inst = gs.players['self'].support[0]
        self.assertEqual(action_limit(self.facts, inst), 2)
        self.assertEqual(action_index(self.facts, inst), 0)

    def test_default_limit_is_one(self):
        plain = id_where(self.facts, lambda c: c.get('type') == 'infantry'
                         and 'fury' not in (c.get('attributes') or []), '普通步兵')
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 30,
                                               'support': [plain, None, None, None]}})
        inst = gs.players['self'].support[0]
        self.assertEqual(action_limit(self.facts, inst), DEFAULT_ACTION_LIMIT)

    def test_unresolved_attributes_are_exposed_not_ignored(self):
        """未解决词条必须能被查出来（调用方据此抛不可判定），不得静默当无效果。"""
        cases = {}
        for attr in UNRESOLVED:
            hit = next((i for i, c in self.facts.catalog.cards.items()
                        if attr in (c.get('attributes') or [])), None)
            if hit:
                cases[attr] = hit
        self.assertTrue(cases, '至少要能找到一种未解决词条的卡')
        for attr, card_id in cases.items():
            gs = build_state(self.facts, {'self': {'support': [card_id, None, None, None]}})
            inst = gs.players['self'].support[0]
            self.assertIn(attr, unresolved_attrs(self.facts, inst),
                          '%s 应被列为未解决' % attr)

    def test_describe_lists_both_buckets(self):
        table = describe()
        self.assertIn('implemented', table)
        self.assertIn('unresolved', table)
        self.assertIn('不可判定', table['note'])

    def test_fury_unit_can_act_twice_but_not_three_times(self):
        fury = id_where(self.facts, lambda c: 'fury' in (c.get('attributes') or []), '狂热单位')
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 40,
                                               'support': [fury, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        move = Movement(actions)
        inst = gs.players['self'].support[0]
        inst.deployed_turn = 0
        self.assertTrue(move.can_act(inst)[0])
        self.assertTrue(actions.act('self', inst)['ok'])
        self.assertTrue(move.can_act(inst)[0], '狂热应还能行动第二次')
        self.assertTrue(actions.act('self', inst)['ok'])
        ok, reason = move.can_act(inst)
        self.assertFalse(ok, '第三次应被拒')
        self.assertIn('上限', reason)


class AlpineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def test_alpine_unit_cannot_be_retreated(self):
        alpine = id_where(self.facts, lambda c: 'alpine' in (c.get('attributes') or []), '山地单位')
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20,
                                               'support': [alpine, None, None, None]}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].support[0]
        result = actions.retreat('self', inst)
        self.assertFalse(result['ok'], '山地单位不应被撤退')
        self.assertIn('山地', result['reason'])
        self.assertIn(inst, gs.players['self'].units_on_board())

    def test_hard_block_still_works_for_non_alpine(self):
        """回归：非山地单位仍按"无法撤退"保护判定。"""
        from actions import CANNOT_RETREAT
        plain = id_where(self.facts, lambda c: c.get('type') == 'infantry'
                         and 'alpine' not in (c.get('attributes') or []), '普通步兵')
        gs = build_state(self.facts, {'self': {'slots': 12, 'cp': 20,
                                               'support': [plain, None, None, None],
                                               'protect': {0: [CANNOT_RETREAT]}}})
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = gs.players['self'].support[0]
        result = actions.retreat('self', inst)
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], CANNOT_RETREAT)


if __name__ == '__main__':
    unittest.main(verbosity=2)
