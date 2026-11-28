# -*- coding: utf-8 -*-
"""ITEM-0033 回归（轮 406）：主国固定下的盟国自动比较、硬限制与拒绝路径。

判据：
  1. 自动模式必须比较「纯主国＋多个合法盟国」，选出合法 39 张完整牌组（同一 validate 校验）；
  2. 指定盟国是硬限制：只比较该盟国、不自动替换；
  3. 两种盟国收益互换的具名反例：控制目标按防守维度选苏联、快攻目标按发力时段选日本；
  4. 拒绝路径可重跑（未知盟国／同主国／收藏无盟国牌），且不抛异常、不产出假牌组；
  5. 同输入重跑结果哈希一致。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import ally_selection as ally  # noqa: E402
import engine  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "deck-methods" / "ally-selection-406.json"
AUTO_INPUT = {"main": "Germany", "ally": "auto", "mode": "standard",
              "style": "balanced", "goal": "老兵晋升与资源续航", "core": [], "constraints": {}}


class AllySelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = engine.Catalog()
        cls.report = ally.run_all(write=True)

    def test_run_all_pass(self):
        self.assertEqual(self.report["result"], "PASS")
        for name, value in self.report["checks"].items():
            with self.subTest(check=name):
                self.assertTrue(value, name)

    def test_auto_compares_and_returns_valid_deck(self):
        auto = self.report["auto"]
        self.assertEqual(auto["status"], "selected")
        selected = auto["selected"]
        self.assertTrue(selected["validation"]["valid"])
        self.assertEqual(sum(entry["count"] for entry in selected["deck"]["cards"]), 39)
        self.assertLessEqual(selected["validation"]["metrics"]["ally_count"], 12)
        self.assertGreaterEqual(len([o for o in auto["options"] if o["status"] == "valid"]), 3)
        # 官方候选与轴证据逐项记录（不是只给一个结论）。
        self.assertTrue(all(o["official_candidate_count"] >= 1 for o in auto["options"]
                            if o["status"] == "valid"))
        self.assertTrue(selected["axes"])
        self.assertIn("decision_basis", selected)
        self.assertIsInstance(auto.get("tradeoffs"), list)

    def test_fixed_ally_is_hard_limit(self):
        fixed = self.report["fixed"]
        self.assertEqual(fixed["status"], "selected")
        self.assertTrue(fixed["fixed_ally"])
        self.assertEqual(len(fixed["options"]), 1)
        self.assertEqual(fixed["selected"]["ally"], "Soviet")
        self.assertIn("硬限制", fixed["selected"]["decision_basis"])

    def test_named_counterexample_swaps_selection_basis(self):
        swap = self.report["swap"]
        control, aggro = swap["soviet_control"], swap["japan_aggro"]
        self.assertEqual(control["status"], "selected")
        self.assertEqual(aggro["status"], "selected")
        self.assertEqual(control["selected"]["ally"], "Soviet")
        self.assertEqual(aggro["selected"]["ally"], "Japan")
        self.assertEqual(control["comparison"]["priorities"][0], "defense")
        self.assertEqual(aggro["comparison"]["priorities"][0], "tempo")
        self.assertGreater(control["selected"]["metrics"]["defense"],
                           aggro["selected"]["metrics"]["defense"])
        self.assertGreater(aggro["selected"]["metrics"]["tempo"],
                           control["selected"]["metrics"]["tempo"])
        # 指定盟国时不得因为分数换成别的盟国。
        hard = ally.select_ally(self.catalog, {"main": "Germany", "ally": "Japan",
                                               "mode": "standard", "style": "control",
                                               "goal": "解场防守", "core": [], "constraints": {}})
        self.assertEqual(hard["selected"]["ally"], "Japan")

    def test_rejection_paths_are_recorded(self):
        cases = self.report["rejected_cases"]
        self.assertEqual(cases["unknown_ally"]["status"], "rejected")
        self.assertEqual(cases["unknown_ally"]["reason_code"], "UNKNOWN_ALLY")
        self.assertEqual(cases["same_as_main"]["status"], "rejected")
        self.assertEqual(cases["same_as_main"]["reason_code"], "ALLY_EQUALS_MAIN")
        restricted = cases["restricted_inventory"]
        self.assertEqual(restricted["status"], "selected")
        self.assertIsNone(restricted["selected"]["ally"], "收藏里没有盟国牌时必须退回纯主国")
        codes = {entry["reason_code"] for entry in restricted["rejected"]}
        self.assertIn("NO_AVAILABLE_ALLY_CARDS", codes)

    def test_rejected_payload_with_unusable_inventory(self):
        payload = {"main": "Germany", "ally": "Soviet", "mode": "standard", "style": "balanced",
                   "goal": "", "core": [],
                   "constraints": {"inventory_policy": "owned_only", "inventory_complete": True,
                                   "inventory": {ident: 4 for ident in ally.GERMAN_FULL}}}
        result = ally.select_ally(self.catalog, payload)
        self.assertEqual(result["status"], "rejected", "指定盟国无可用牌时必须明确拒绝")
        self.assertIn("NO_AVAILABLE_ALLY_CARDS",
                      {entry["reason_code"] for entry in result["rejected"]})

    def test_determinism_and_artifact(self):
        again = ally.select_ally(self.catalog, AUTO_INPUT)
        self.assertEqual(again["determinism"]["result_hash"],
                         self.report["auto"]["determinism"]["result_hash"])
        self.assertEqual(again["selected"]["code"], self.report["auto"]["selected"]["code"])
        saved = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(saved["result"], "PASS")
        self.assertEqual(saved["item"], "ITEM-0033")
        self.assertEqual(saved["round"], 406)
        self.assertTrue(saved["checks"]["swap_selection_changes_basis"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
