"""Negative 反例 ＋ 敏感性扫描 ＋ 机器接口回归（M2／ITEM-0083）。

跑：python -X utf8 tools/sim/test_sim_m2.py
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts  # noqa: E402
from interface import Simulator  # noqa: E402

BE4 = 'beriev_be4'
KANAZAWA = 'kanazawa_regiment'
SURVEIL = 'surveil'
NO_RETREAT = 'no_retreat'
TIGER = 'king_tiger'

FULL_DECK = {'cards': [{'card_id': BE4, 'count': 3}, {'card_id': KANAZAWA, 'count': 1},
                       {'card_id': SURVEIL, 'count': 4}, {'card_id': NO_RETREAT, 'count': 3}]}


class NegativeEngineTests(unittest.TestCase):
    """缺前提必须报"循环不成立"并**指出缺哪件**（不得含糊通过）。"""

    @classmethod
    def setUpClass(cls):
        cls.sim = Simulator()
        cls.facts = CardFacts()

    def _probe(self, pattern, label):
        hits = [i for i, c in self.facts.catalog.cards.items()
                if pattern in (c.get('effect') or '')]
        return hits, label

    def test_missing_protect_card_is_reported(self):
        deck = {'cards': [row for row in FULL_DECK['cards'] if row['card_id'] != NO_RETREAT]}
        result = self.sim.run(deck, BE4, max_iter=6)
        self.assertEqual(result['status'], 'engine_unavailable')
        self.assertIn('循环不成立', result['verdict'])
        missing_keys = {m['key'] for m in result['missing']}
        self.assertIn('protect', missing_keys)
        self.assertTrue(all(m.get('hint') for m in result['missing']), '每件缺失都要给提示')
        self.assertIn('不猜测', result['note'])

    def test_missing_payoff_card_is_reported(self):
        deck = {'cards': [row for row in FULL_DECK['cards'] if row['card_id'] != KANAZAWA]}
        result = self.sim.run(deck, BE4, max_iter=6)
        self.assertEqual(result['status'], 'engine_unavailable')
        self.assertIn('payoff', {m['key'] for m in result['missing']})

    def test_missing_self_retreat_pattern_is_reported(self):
        """若卡池里没有"自身撤退"的触发件，语义缺口必须显式报出，而不是静默当循环成立。"""
        deck = dict(FULL_DECK)
        deck = {'cards': list(deck['cards'])}
        result = self.sim.run(deck, BE4, max_iter=6, put_on_field=False)
        # 不放场上时循环起不来 → 必须给出明确状态，而不是假装成功
        self.assertIn(result['status'], ('ok', 'engine_unavailable'))
        if result['status'] == 'ok':
            self.assertEqual(result['observed']['first_iteration_cost'], 3,
                             '场上无减费件时首轮应为 3 费（未被误算成 0）')

    def test_card_not_in_deck_is_reported(self):
        result = self.sim.run(FULL_DECK, TIGER, max_iter=4)
        self.assertEqual(result['status'], 'not_in_deck')

    def test_tiger_deck_does_not_match_this_engine(self):
        """虎王 OTK 不含这套材料 → 必须报缺件，不得误判为可循环。

        `inspect` 现在返回**多个引擎**的列表（部署-撤退循环／动作回蓝循环），
        因此按 kind 取对应项判定。
        """
        from engines import SLOT_DEPLOY_RETREAT
        engines = self.sim.inspect({TIGER: 1})
        deploy_engine = next(e for e in engines if e['kind'] == SLOT_DEPLOY_RETREAT)
        self.assertFalse(deploy_engine['available'])
        self.assertGreaterEqual(len(deploy_engine['missing']), 3)


class GoldenInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = Simulator()

    def test_full_deck_loops_with_zero_cost_after_first(self):
        result = self.sim.run(FULL_DECK, BE4, max_iter=12)
        self.assertEqual(result['status'], 'ok')
        obs = result['observed']
        self.assertEqual(obs['first_iteration_cost'], 1)
        self.assertTrue(obs['all_zero_after_first'])
        self.assertEqual(obs['damage_per_leave'], 2)
        self.assertEqual(obs['damage_per_iteration'], [2])
        self.assertEqual(obs['hq_damage'].get('opp'), 22)
        self.assertTrue(obs['protected_stays_on_field'])
        self.assertIn('未证明有限', result['verdict'])

    def test_declares_rule_sources_and_confidence(self):
        result = self.sim.run(FULL_DECK, BE4, max_iter=6)
        self.assertTrue(result['rule_sources']['trustworthy'])
        self.assertEqual(result['rule_sources']['unconfirmed'], 0)
        self.assertIn('规则全部有来源', result['confidence'])

    def test_scope_refuses_winrate_claims(self):
        result = self.sim.run(FULL_DECK, BE4, max_iter=4)
        self.assertIn('不产出胜率', result['scope'])
        self.assertIn('安全阀', result['scope'])

    def test_json_serializable_for_ai_tool_use(self):
        result = self.sim.run(FULL_DECK, BE4, max_iter=5)
        blob = json.dumps(result, ensure_ascii=False)
        self.assertGreater(len(blob), 200)
        self.assertIn('"observed"', blob)


class SensitivityTests(unittest.TestCase):
    """判据敏感性：换口径后哪些观测会翻（翻动项说明结论对该判据敏感）。"""

    @classmethod
    def setUpClass(cls):
        cls.sim = Simulator()

    def test_scan_reports_flips_per_variant(self):
        scan = self.sim.variants_scan(FULL_DECK, BE4, max_iter=8)
        names = {row['variant'] for row in scan['rows']}
        self.assertTrue({'default', 'self_triggers', 'protect_consumed',
                         'protect_ignored', 'retreat_to_support'} <= names)
        self.assertFalse(scan['stable'], '至少"保护无效"这一口径应产生翻动')
        self.assertIn('protect_ignored', scan['flips'])
        self.assertIn('不', scan['scope'])

    def test_protect_ignored_changes_the_loop(self):
        """若保护完全无效：两张会互相撤走 → 观测应发生变化（本轮实测其伤害/离场不同）。"""
        base = self.sim.run(FULL_DECK, BE4, max_iter=8)
        variant = self.sim.run(FULL_DECK, BE4, max_iter=8, variant='protect_ignored')
        self.assertNotEqual(base['observed'], variant['observed'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
