# -*- coding: utf-8 -*-
"""ITEM-0034 验收② 回归（轮 405）：五种坏上手／打断情形在真实引擎里的执行轨迹。

判据（任一不成立即失败）：
  1. 五种情形都在 `SimulationSession` 里产生**真实事件**（部署位置／行动／晋升／晋升触发面／
     伤害／被消灭／非法动作拒绝），且失败条件可复现；
  2. 每种情形恰好 1 张组件改动，且通过官方校验器（规则／受控库存／锁卡／换卡上限／代码往返）；
  3. 独立轨迹里「老兵晋升轴」仍成立（同轴、来源/收益集合不变、核心至少 1 副本、收益副本不减）；
  4. 同种子重跑的事件序列与最终状态指纹一致。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import deck_trajectory as dt  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "deck-methods" / "scenario-trajectory-405.json"
EXPECTED = ("来源先到", "收益先到", "关键牌晚到", "重复核心", "轴被打断")
REQUIRED_CHECKS = ("failure_confirmed", "adjustment_valid", "one_card_change",
                   "code_roundtrip", "size_39", "trajectory_events",
                   "strategic_task_preserved")


class DeckScenarioTrajectoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = dt.run_all(write=True)
        cls.by_name = {row["name"]: row for row in cls.report["scenarios"]}

    def test_five_scenarios_pass(self):
        self.assertEqual(self.report["result"], "PASS")
        self.assertTrue(self.report["full_trajectory_verified"])
        self.assertEqual(tuple(row["name"] for row in self.report["scenarios"]), EXPECTED)
        for row in self.report["scenarios"]:
            with self.subTest(scenario=row["name"]):
                for key in REQUIRED_CHECKS:
                    self.assertTrue(row["checks"][key], "%s：%s 未通过" % (row["name"], key))
                self.assertTrue(row["strategic_task"]["ok"], row["strategic_task"])
                self.assertEqual(row["adjustment"]["validation"]["metrics"]["replacements"], 1)

    def test_failures_are_real_engine_events(self):
        self.assertEqual(self.by_name["来源先到"]["failure"]["kind"], "PAYOFF_MISSING")
        self.assertEqual(self.by_name["收益先到"]["failure"]["kind"], "NO_SOURCE")
        self.assertEqual(self.by_name["关键牌晚到"]["failure"]["kind"], "CORE_ARRIVES_LATE")
        self.assertEqual(self.by_name["重复核心"]["failure"]["kind"], "ACTION_REJECTED")
        self.assertEqual(self.by_name["轴被打断"]["failure"]["kind"], "AXIS_INTERRUPTED")
        # ① 来源先到：晋升真实发生（promote），但收益触发面不在场 ⇒ 没有 promote_face_fired，总部 2 伤。
        first = self.by_name["来源先到"]
        self.assertIn("promote", first["failure"]["before_kinds"])
        self.assertNotIn("promote_face_fired", first["failure"]["before_kinds"])
        self.assertEqual(first["failure"]["hq_damage"], [2])
        self.assertEqual(first["trajectory"]["hq_damage"], [4])
        # ② 收益先到：两回合没有任何晋升。
        self.assertNotIn("promote", self.by_name["收益先到"]["failure"]["before_kinds"])
        # ③ 关键牌晚到：同一随机源、同一窗口，调整前抽不到来源，调整后抽到。
        late = self.by_name["关键牌晚到"]
        self.assertEqual(late["failure"]["seed"], late["trajectory"]["seed"])
        self.assertNotIn(dt.BACKUP, late["failure"]["window_draws"])
        self.assertIn(dt.BACKUP, late["trajectory"]["window_draws"])
        # ④ 重复核心：第二张部署被拒绝且零副作用。
        dup = self.by_name["重复核心"]["failure"]
        self.assertFalse(dup["ok"])
        self.assertEqual(dup["reason"], "指挥点不足")
        self.assertTrue(dup["zero_side_effects"])
        # ⑤ 轴被打断：来源在行动前被消灭（destroyed），之后晋升未发生。
        cut = self.by_name["轴被打断"]
        self.assertIn("destroyed", cut["failure"]["before_kinds"])
        self.assertNotIn("promote", cut["failure"]["before_kinds"])
        self.assertIn("promote", cut["trajectory"]["after_kinds"])
        self.assertIn("promote_face_fired", cut["trajectory"]["after_kinds"])

    def test_validation_covers_rules_inventory_locks_and_roundtrip(self):
        for row in self.report["scenarios"]:
            with self.subTest(scenario=row["name"]):
                checked = row["adjustment"]["validation"]["checked"]
                for key in ("game_rules", "inventory", "locked_cards", "max_replacements"):
                    self.assertIn(key, checked)
                self.assertTrue(row["adjustment"]["validation"]["valid"])
                self.assertTrue(row["adjustment"]["code_roundtrip_equal"])
                self.assertEqual(row["adjustment"]["size"], 39)

    def test_artifact_matches_run(self):
        saved = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(saved["result"], "PASS")
        self.assertEqual(saved["item"], "ITEM-0034")
        self.assertEqual(saved["acceptance_point"], 2)
        self.assertEqual(len(saved["scenarios"]), 5)
        self.assertTrue(saved["full_trajectory_verified"])

    def test_same_seed_same_events(self):
        catalog = dt.engine.Catalog()
        deck, _, _ = dt.load_owner_deck(catalog)
        first = dt.scenario_source_first(catalog, deck)
        second = dt.scenario_source_first(catalog, deck)
        self.assertEqual(dt.event_kinds(first["before_steps"]),
                         dt.event_kinds(second["before_steps"]))
        self.assertEqual(first["before_steps"][-1]["state_hash"],
                         second["before_steps"][-1]["state_hash"])
        self.assertEqual(dt.event_kinds(first["trajectory"]["steps"]),
                         dt.event_kinds(second["trajectory"]["steps"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
