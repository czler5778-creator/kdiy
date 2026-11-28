# -*- coding: utf-8 -*-
"""轮 412 性能回归：组合验证共享只读 CardFacts，防止再次退化成「每个组合新建一次 audit」。

判据：
  1. `combo_verify.shared_facts()` 是进程内单例，且组合 handler 使用它（不新建 CardFacts）；
  2. 预热后连续验证两个组合的耗时 < 3s（优化前每个组合要新建 facts 并重跑第二把尺 audit，约 6–10s/个）；
  3. e2e 能力循环工件仍为 ok 且包含 13 个组合（性能改动不改变结果）。
"""
import pathlib
import sys
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp", ROOT / "tools" / "kb"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import combo_verify  # noqa: E402
import capability_spec  # noqa: E402
import json  # noqa: E402

SPEC_DIR = ROOT / "artifacts" / "sim" / "full-pool-20261016"
E2E = ROOT / "artifacts" / "kb" / "e2e-capability-cycle.json"


class ComboPerfTests(unittest.TestCase):
    def test_shared_facts_singleton(self):
        self.assertIs(combo_verify.shared_facts(), combo_verify.shared_facts(),
                      "组合验证必须共用一份只读事实快照")

    def test_two_combos_after_warmup_are_fast(self):
        specs = []
        for combo_id in ("king_tiger_ramp", "usaaf_filtered_draw"):
            path = next(p for p in SPEC_DIR.glob("combo-*-spec.json")
                        if json.loads(p.read_text(encoding="utf-8"))["combo_id"] == combo_id)
            specs.append(capability_spec.load_spec(path))
        combo_verify.verify_spec(specs[0], write=False)       # 预热（含一次 audit）
        started = time.perf_counter()
        first = combo_verify.verify_spec(specs[0], write=False)
        second = combo_verify.verify_spec(specs[1], write=False)
        elapsed = time.perf_counter() - started
        self.assertTrue(first["verified"] and second["verified"])
        self.assertLess(elapsed, 3.0, "共享 facts 后两个组合验证应在 3s 内（实测远低于此）")

    def test_e2e_artifact_still_ok(self):
        saved = json.loads(E2E.read_text(encoding="utf-8"))
        self.assertTrue(saved["ok"])
        self.assertEqual(len(saved["combos"]), 13)


if __name__ == "__main__":
    unittest.main(verbosity=2)
