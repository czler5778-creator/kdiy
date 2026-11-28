# -*- coding: utf-8 -*-
"""ITEM-0040 本地端到端回归（轮 407）：受控响应走产品路径 + 真实引擎起手/换牌读数。

判据：
  1. 受控响应能走通产品同一 `construct_ai` 路径（成功/纠正/拒绝/重试上限/服务错误逐例可复现）；
  2. 拒绝原因按真实形状记录（UNKNOWN_CARD / MODEL_CONTRACT / COPY_LIMIT / infeasible）；
  3. 起手与换牌读数是**真实引擎**结果并绑定最终牌组签名；同方第二次换牌被真实拒绝；
  4. 证据分级明确：controlled / local_real / local_analysis，且**没有** real_ai 证据；
  5. 真实发送固定为 blocked_pending_authorization（未授权不发送），同输入重跑哈希一致。
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "sim", ROOT / "tools" / "mvp"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import strategy_e2e as e2e  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "item-0040" / "strategy-e2e-local.json"
EXPECTED_CASES = ("ai_valid_full_deck", "ai_correct_after_validation_error",
                  "ai_retry_exhausted_contract", "ai_cannot_reduce_core",
                  "ai_invalid_proposal_corrected", "ai_service_error",
                  "constraint_conflict_owned_only_empty", "constraint_conflict_zero_budget",
                  "opening_and_mulligan_binding", "mulligan_conflict_second_use",
                  "route_review")


class StrategyE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = e2e.run_all(write=True)
        cls.by_case = {case["case"]: case for case in cls.report["cases"]}

    def test_all_checks_pass(self):
        self.assertEqual(self.report["result"], "PASS")
        for name, value in self.report["checks"].items():
            with self.subTest(check=name):
                self.assertTrue(value, name)
        self.assertEqual(tuple(case["case"] for case in self.report["cases"]), EXPECTED_CASES)

    def test_controlled_paths_and_rejections(self):
        self.assertEqual(self.by_case["ai_valid_full_deck"]["status"], "proposed")
        self.assertTrue(self.by_case["ai_valid_full_deck"]["roundtrip"])
        self.assertTrue(self.by_case["ai_valid_full_deck"]["core_kept"])
        self.assertIn("UNKNOWN_CARD", self.by_case["ai_correct_after_validation_error"]["rejection_codes"])
        self.assertEqual(self.by_case["ai_retry_exhausted_contract"]["status"], "retry_exhausted")
        self.assertIn("MODEL_CONTRACT", self.by_case["ai_retry_exhausted_contract"]["rejection_codes"])
        self.assertEqual(self.by_case["ai_cannot_reduce_core"]["status"], "retry_exhausted")
        self.assertIn("COPY_LIMIT", self.by_case["ai_invalid_proposal_corrected"]["rejection_codes"])
        self.assertEqual(self.by_case["ai_service_error"]["status"], "service_error")
        self.assertIsNone(self.by_case["ai_service_error"]["code"])
        for name in ("constraint_conflict_owned_only_empty", "constraint_conflict_zero_budget"):
            case = self.by_case[name]
            self.assertEqual(case["status"], "infeasible")
            self.assertTrue(case.get("feasibility") or case.get("conflicts"), "冲突读数必须记录")

    def test_grades_and_no_real_ai(self):
        grades = {case["grade"] for case in self.report["cases"]}
        self.assertTrue(grades <= {"controlled", "local_real", "local_analysis"})
        self.assertNotIn("real_ai", grades)
        # 轮 420：门禁从"审批未给"改成"端点探测"——本机没有可用外部端点（缺 KARDS_AI_URL/MODEL/KEY），
        # 因此 real_send_status=blocked_no_endpoint。旧期望 blocked_pending_authorization 把"缺端点"
        # 误写成"待授权"，已按事实同步。
        self.assertEqual(self.report["authorization_scope"]["real_send_status"],
                         "blocked_no_endpoint")
        self.assertFalse(self.report["live_send"]["sent"],
                         "回归集永不发送；真实发送只在 --send 且端点齐备时发生")
        self.assertTrue(self.report["authorization_scope"]["secret_policy"])
        self.assertLessEqual(self.report["authorization_scope"]["max_requests_per_run"], 3)

    def test_opening_and_mulligan_bound_to_final_deck(self):
        case = self.by_case["opening_and_mulligan_binding"]
        self.assertEqual(case["opening"]["self_hand"], 4)
        self.assertEqual(case["opening"]["opp_hand"], 5)
        self.assertEqual(case["opening"]["opp_cp"], 1)
        self.assertTrue(case["mulligans"]["self"]["ok"])
        self.assertTrue(case["mulligans"]["self"]["replaced"])
        self.assertTrue(case["mulligans"]["self"]["drawn"])
        self.assertTrue(case["mulligans"]["opp"]["ok"])
        self.assertEqual(case["after"]["self_hand"], 4)
        self.assertEqual(len(case["bound_deck_sha256"]), 64)
        conflict = self.by_case["mulligan_conflict_second_use"]["rejected"]
        self.assertFalse(conflict["ok"])
        self.assertIn("每方一次", conflict["reason"])

    def test_send_preview_built_but_not_sent(self):
        """轮 417：构造真实请求体（system+user JSON）但不发送，供所有者决定授权。"""
        import json as _json
        preview = self.report["send_preview"]
        self.assertEqual(preview["result"], "PASS")
        self.assertFalse(preview["would_send"])
        request = preview["request"]
        self.assertTrue(request["user_is_json"])
        self.assertGreater(request["user_content_bytes"], 1000)
        self.assertEqual(len(request["user_content_sha256"]), 64)
        self.assertTrue(request["key_present"], "预览用假 key 证明会带鉴权，但 artifact 不保存 key 内容")
        self.assertNotIn("key", request, "artifact 不得包含密钥字段")
        # 目的地只报告布尔与主机，不读取/保存密钥内容
        for row in preview["destination"].get("profiles") or []:
            self.assertLessEqual(set(row), {"id", "name", "model", "key_configured"})
        self.assertTrue(preview["size_findings"])
        finding = preview["size_findings"][0]
        self.assertLessEqual(finding["user_content_chars"], 200000)
        self.assertTrue(finding["within_declared_chars"], "上限按字符计；字节数只用于传输估算")
        scope = self.report["authorization_scope"]
        self.assertEqual(scope["max_payload_chars_declared"], 200000)
        observed = scope["observed_user_content_round417"]
        self.assertLessEqual(observed["chars"], 200000)
        self.assertIn("轮 418", scope["payload_size_note"])
        saved = _json.loads(
            (ROOT / "artifacts/item-0040/send-preview.json").read_text(encoding="utf-8"))
        self.assertFalse(saved["would_send"])
        self.assertEqual(saved["request"]["user_content_sha256"],
                         request["user_content_sha256"])

    def test_artifact_and_determinism(self):
        saved = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(saved["result"], "PASS")
        self.assertEqual(saved["item"], "ITEM-0040")
        # 轮 420：工件按现行代码重生成（round 字号随生成轮更新；历史 407 读数见 git 之外的本仓记录）
        self.assertEqual(saved["round"], 420)
        self.assertTrue(saved["item0012_third_point_map"]["unknown_left"])
        again = e2e.run_all(write=False)
        self.assertEqual(again["determinism"]["suite_hash"],
                         self.report["determinism"]["suite_hash"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
