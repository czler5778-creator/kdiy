"""219 补丁回归（历史记录核对）：12 卡/23 字段/回滚/风险。

219 迁移后基线 facts 已是 219，不再用当前 facts 重放 218→219 overlay；
本测试以 artifact `patch-regression-358.json` 的历史读数 + 219 新牌文编译为判据。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "patch-regression-358.json"


class PatchRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.rows = {row["card_id"]: row for row in cls.payload["rows"]}

    def test_twelve_patch_cards_all_probed(self):
        self.assertEqual(self.payload["patch_cards"], 12)
        self.assertEqual(self.payload["summary"]["patch_cards"], 12)
        self.assertEqual(self.payload["summary"]["cards_with_behavior_probe"], 12)
        self.assertEqual(self.payload["summary"]["fields_changed"], 23)
        for card_id, row in self.rows.items():
            with self.subTest(card=card_id):
                self.assertTrue(row["changed_fields"])
                self.assertTrue(row["checks"])

    def test_cost_changes_recorded(self):
        cases = {"2nd_west_africa": (1, 2), "special_attack": (2, 3),
                 "tupolev_tu2": (4, 3), "cruiser_scouts": (2, 3)}
        for card_id, (old, new) in cases.items():
            with self.subTest(card=card_id):
                checks = self.rows[card_id]["checks"]
                self.assertEqual(checks.get("old_cost_expected"), old)
                self.assertEqual(checks.get("new_cost_expected"), new)

    def test_stat_changes_recorded(self):
        cases = {"238th_regiment": ("defense", 3, 2),
                 "raaf_lightning_f4": ("defense", 4, 5),
                 "tupolev_tu2": ("defense", 4, 3),
                 "3rd_carpathian": ("attack", 4, 2)}
        for card_id, (field, old, new) in cases.items():
            with self.subTest(card=card_id):
                checks = self.rows[card_id]["checks"]
                self.assertEqual(checks["old_" + field], old)
                self.assertEqual(checks["new_" + field], new)

    def test_text_type_attr_changes_recorded(self):
        for card_id in ("3_panzergrenadier", "3rd_carpathian", "cruiser_scouts",
                        "surprise_engagement", "tactical_retreat", "yokosuka_e14y"):
            with self.subTest(card=card_id):
                self.assertTrue(self.rows[card_id]["checks"]["text_replaced"])
        self.assertTrue(self.rows["16th_rifles"]["checks"]["attribute_added"])
        self.assertEqual(self.rows["tactical_retreat"]["checks"]["new_type"], "order")

    def test_patch_risks_recorded(self):
        self.assertIn("new_text_not_compiled", self.rows["yokosuka_e14y"]["risks"])
        self.assertIn("new_text_not_compiled", self.rows["tactical_retreat"]["risks"])
        self.assertIn("type_change_requires_reclassification",
                      self.rows["tactical_retreat"]["risks"])

    def test_rollback_record_is_complete(self):
        self.assertEqual(self.payload["summary"]["rollback_ok"], 12)
        self.assertTrue(all(row["base_unchanged"] for row in self.payload["rollback"]))

    def test_new_texts_now_wired_under_219(self):
        """历史风险（2 张新牌文编译不出）已在轮 368 接线，219 下不再回归。"""
        import effect_lang
        self.assertIsNotNone(effect_lang.compile_effect("部署：预报。", "fighter"))
        self.assertIsNotNone(effect_lang.compile_effect(
            "使 1 个花费不大于 4 的友方德国单位撤退。将 1 张复制加入手中。", "order"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
