# -*- coding: utf-8 -*-
"""轮 423：孤儿数上限门禁（ITEM-0097 P4.3 D4 / ORPHAN-DISPOSITION）回归。

判据：
  1. 正常状态：当前孤儿数 == 上限 → PASS；
  2. 注入"孤儿变多"→ check() FAIL（门禁会拦新增未登记孤儿）；
  3. `--write` **只允许下调**：当前数 > 旧上限时拒绝（防止悄悄放宽）；
  4. 当前数 < 旧上限时 --write 把上限下调并留 history；
  5. workspace_guard 的 `orphan_ceiling` 检查存在且为 True。

跑：python -X utf8 tools/sim/test_sim_orphan_ceiling_423.py
"""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import orphan_ceiling  # noqa: E402
import workspace_guard  # noqa: E402


def _write_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


class OrphanCeilingTests(unittest.TestCase):
    def _temp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        return root / "inventory.json", root / "ceiling.json"

    def test_pass_when_equal(self):
        inventory, ceiling = self._temp()
        _write_json(inventory, {"summary": {"by_category": {"orphan_candidate": {"count": 100}}}})
        _write_json(ceiling, {"ceiling": 100, "history": []})
        with mock.patch.object(orphan_ceiling, "INVENTORY", inventory), \
                mock.patch.object(orphan_ceiling, "CEILING", ceiling):
            result = orphan_ceiling.check()
        self.assertEqual(result["result"], "PASS", result)

    def test_red_when_orphans_grow(self):
        inventory, ceiling = self._temp()
        _write_json(inventory, {"summary": {"by_category": {"orphan_candidate": {"count": 120}}}})
        _write_json(ceiling, {"ceiling": 100, "history": []})
        with mock.patch.object(orphan_ceiling, "INVENTORY", inventory), \
                mock.patch.object(orphan_ceiling, "CEILING", ceiling):
            result = orphan_ceiling.check()
        self.assertEqual(result["result"], "FAIL")
        self.assertIn("超过上限", " ".join(result["problems"]))

    def test_write_refuses_to_loosen(self):
        inventory, ceiling = self._temp()
        _write_json(inventory, {"summary": {"by_category": {"orphan_candidate": {"count": 120}}}})
        _write_json(ceiling, {"ceiling": 100, "history": []})
        with mock.patch.object(orphan_ceiling, "INVENTORY", inventory), \
                mock.patch.object(orphan_ceiling, "CEILING", ceiling), \
                self.assertRaises(SystemExit):
            orphan_ceiling.write()

    def test_write_lowers_ceiling(self):
        inventory, ceiling = self._temp()
        _write_json(inventory, {"summary": {"by_category": {"orphan_candidate": {"count": 80}}}})
        _write_json(ceiling, {"ceiling": 100, "history": [{"round": 1, "after": 100}]})
        with mock.patch.object(orphan_ceiling, "INVENTORY", inventory), \
                mock.patch.object(orphan_ceiling, "CEILING", ceiling):
            payload = orphan_ceiling.write()
        self.assertEqual(payload["ceiling"], 80)
        self.assertEqual(len(payload["history"]), 2)

    def test_workspace_guard_has_orphan_ceiling(self):
        report = workspace_guard.check()
        self.assertIn("orphan_ceiling", report["checks"])
        self.assertTrue(report["checks"]["orphan_ceiling"], report["problems"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
