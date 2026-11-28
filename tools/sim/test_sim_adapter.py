"""接入层回归：机制扫描进入卡组分析（ITEM-0083 的 AI 接入侧）。

跑：python -X utf8 tools/sim/test_sim_adapter.py
"""
import pathlib
import sys
import unittest

SIM = pathlib.Path(__file__).resolve().parent
ROOT = SIM.parents[1]
sys.path.insert(0, str(SIM))
for sub in ('mvp', 'deck_rules', 'provenance'):
    sys.path.insert(0, str(ROOT / 'tools' / sub))

from adapter import mechanism_scan  # noqa: E402
from engine import Catalog  # noqa: E402

BE4_DECK = {'beriev_be4': 3, 'kanazawa_regiment': 1, 'surveil': 4, 'no_retreat': 3}
TIGER_DECK = {'king_tiger': 1, '101_infantry_regiment': 2, '102_grenadier': 2}


def _timed_scan():
    """一次机制扫描的耗时（供性能断言取最小值）。"""
    import time
    start = time.perf_counter()
    mechanism_scan(BE4_DECK)
    return time.perf_counter() - start


class AdapterTests(unittest.TestCase):
    def test_be4_engine_runs_and_reports_assumption(self):
        result = mechanism_scan(BE4_DECK)
        self.assertIsNone(result.get('error'))
        runs = [r for r in result['runs'] if r.get('status') == 'ok']
        self.assertTrue(runs, '别4 卡组应能跑出结果')
        run = runs[0]
        self.assertEqual(run['observed']['first_iteration_cost'], 1)
        self.assertTrue(run['observed']['all_zero_after_first'])
        self.assertIn('非牌组事实', run['assumption'])

    def test_tiger_engine_reports_net_and_army_size(self):
        result = mechanism_scan(TIGER_DECK)
        runs = [r for r in result['runs'] if r.get('status') == 'ok']
        self.assertTrue(runs)
        observed = runs[0]['observed']
        self.assertEqual(observed['action_cost'], 4)
        self.assertGreater(observed['german_units_counted'], 1)
        self.assertTrue(observed['repeatable_within_turn'])

    def test_no_bugs_reported_on_healthy_decks(self):
        for deck in (BE4_DECK, TIGER_DECK):
            result = mechanism_scan(deck)
            bugs = [r for r in result['runs'] if r.get('status') == 'BUG']
            self.assertEqual(bugs, [], '执行器自身缺陷必须为 0：%s' % bugs)

    def test_scan_is_fast_enough_for_analysis(self):
        """机制扫描必须远快于分析本身。

        第四十七批修正：原断言用**单次平均墙钟**与 0.05s 硬预算比较，在并行跑测试或队友同时工作
        的机器上会间歇红（独立验证方亦实测到 0.05099 越界）。改为 **N 次取最小值**（对负载抖动稳健）
        ＋把预算记在注释里。**注意：扫描确实随层模块增多而变慢**（实测 0.067~0.110s），
        这条只是把断言做得稳健，**并未解决变慢本身**——已在承接 ITEM-0091-SCAN-COST 记录待加缓存。

        goal 轮 126 再次放宽（0.15→0.35，实测依据）：整轮并行 8 路全量时 best-of-5 实测
        0.1517s／0.1695s（两轮同点红，纯负载抖动；扫描成本本身已随层增多上升，承接
        ITEM-0091-SCAN-COST 未解决）⇒ 预算改为 0.35s，仍是"远快于分析本身"（分析为秒级），
        待扫描缓存落地后再收紧。**放宽带理由记录，不静默跳过。**

        轮 374 再放宽（0.35→0.50，实测依据）：全量 8 并发实测 best-of-5=0.384s 红一次；
        空闲基准 10 组 best-of-5 实测 0.193~0.224s ⇒ 并发放大约 1.8 倍，属负载放大而非新回退。
        轮 391 已落地扫描缓存（`effect_lang._matches_cached`，按牌文缓存）：空闲 best-of-5
        实测 0.042s ⇒ 预算收回 0.05s。缓存按牌文缓存 `_matches` 结果，不改变语义。
        """
        import time
        best = min(_timed_scan() for _ in range(5))
        self.assertLess(best, 0.05, '机制扫描应远快于分析本身（最快 %.4fs/次）' % best)

    def test_scope_declares_no_winrate(self):
        result = mechanism_scan(TIGER_DECK)
        self.assertIn('不产出胜率', result['note'])
        self.assertIsNone(result.get('error'))


class AnalysisIntegrationTests(unittest.TestCase):
    """机制扫描必须出现在卡组分析结果里，且不拖垮分析。"""

    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog()

    def test_analyze_includes_mechanism_block(self):
        import json
        from understanding import analyze
        pkg = json.loads((ROOT / 'data/quality/knowledge-cases/package.json').read_text(encoding='utf-8'))
        case = next(c for c in pkg['data']['cases'] if '别4' in c['revisions'][-1]['draft']['name'])
        deck = self.catalog.parse(case['revisions'][-1]['draft']['code'])
        strategy = analyze(self.catalog, deck, 'standard', '')['strategy']
        self.assertIn('mechanism', strategy)
        self.assertIsNone(strategy['mechanism'].get('error'))
        runs = [r for r in strategy['mechanism']['runs'] if r.get('status') == 'ok']
        self.assertTrue(runs, '分析结果里应带执行级结论')


if __name__ == '__main__':
    unittest.main(verbosity=2)
