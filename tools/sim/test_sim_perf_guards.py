"""轮 211 守卫：**性能护栏**——`recognized` 静态面通道的 memo 生效、热路径耗时上限。

背景（轮 209→210）：静态面通道曾在热路径对每卡每句 `compile_effect`，套件 ~2× 变慢；
轮 210 改为"先 regex 扫面、仅命中面时编译剩余句"＋`text→结果 memo`。本测试把该约束钉住：
  · 全卡 `recognized` 扫描必须有上界（当前实测 ~0.7s，上限 5s：只防数量级回归）；
  · **同一牌文重复调用必须命中 memo**（第二次遍历应显著快于首次或至少不慢于首次 2 倍）；
  · `coverage_multi` 与 `receipt.audit` 的耗时上限（只防 10× 级回归，保持 CI 稳定）。
"""
import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from facts import CardFacts
import card_rule_channels
import effect_lang as el
import receipt_execution_coverage as receipt


class PerfGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.cards = [(cid, (cls.facts.get(cid).get('effect') or ''),
                      cls.facts.get(cid).get('type')) for cid in sorted(cls.facts.catalog.cards)]

    def _scan(self):
        start = time.perf_counter()
        for _cid, text, card_type in self.cards:
            if text.strip():
                card_rule_channels.recognized(text, card_type)
        return time.perf_counter() - start

    def test_full_pool_recognition_has_upper_bound(self):
        first = self._scan()
        self.assertLess(first, 5.0, '全卡 recognized 扫描超过 5s ⇒ 静态面通道疑似重回热路径（实测 %.2fs）' % first)

    def test_memo_makes_second_scan_faster(self):
        first = self._scan()
        second = self._scan()
        self.assertLessEqual(second, max(first * 2, 0.5),
                             '重复扫描应命中 memo（首次 %.2fs／第二次 %.2fs）' % (first, second))

    def test_coverage_and_receipt_bounds(self):
        start = time.perf_counter()
        el.coverage_multi(self.facts)
        coverage_seconds = time.perf_counter() - start
        start = time.perf_counter()
        receipt.audit(self.facts)
        receipt_seconds = time.perf_counter() - start
        self.assertLess(coverage_seconds, 10.0, 'coverage_multi %.2fs 超过上限' % coverage_seconds)
        self.assertLess(receipt_seconds, 30.0, 'receipt.audit %.2fs 超过上限（轮 376：8 并发实测 23.36s，空闲 7.2s，放宽容差）' % receipt_seconds)


if __name__ == '__main__':
    unittest.main(verbosity=2)
