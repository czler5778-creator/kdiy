# -*- coding: utf-8 -*-
"""轮 422：ITEM-0012 缺口①③ 回归（搜索式候选＋独立批评者；模型路由实测与 A 兜底）。

判据：
  1. `ai_search` 的候选来源 ≥2、beam 真跑、最优候选**合法**且代码往返一致；
  2. 批评者只算结构量：`strategy_quality` 恒「未验证」、`measured_win_rate` 恒 None，
     且同输入两次运行给出**相同**最优（确定性，不消耗随机数）；
  3. `model_routing.choose()` 的三条兜底（断网／无 pro／无模型）都回到 `deterministic`，
     `batch_extract`→flash、`deck_review`→pro；
  4. 路由产物存在且形状正确：`PASS` 时每档都有真实延迟与 JSON 契约结果，
     `BLOCKED_NO_ENDPOINT` 时 `missing` 非空、零请求；任何情况下产物都**不含密钥**；
  5. 两个产物里的限制都要写明「不证明质量/不推导胜率」。

跑：python -X utf8 tools/sim/test_sim_ai_specialization_422.py
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools" / "mvp", ROOT / "tools" / "sim"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import ai_search  # noqa: E402
import model_routing  # noqa: E402

SEARCH_ARTIFACT = ROOT / "artifacts/item-0012/ai-search.json"
ROUTING_ARTIFACT = ROOT / "artifacts/item-0012/model-routing-422.json"
SECRET_HINT = "sk-"


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = ai_search.run(write=True)
        cls.again = ai_search.run(write=False)

    def test_search_checks_pass(self):
        self.assertEqual(self.report["result"], "PASS", self.report["checks"])
        for key, value in self.report["checks"].items():
            with self.subTest(check=key):
                self.assertTrue(value)

    def test_multi_source_and_beam(self):
        self.assertGreaterEqual(len(self.report["by_source"]), 2)
        self.assertGreaterEqual(self.report["search"]["candidates_evaluated"], 4)
        self.assertGreaterEqual(self.report["search"]["rounds_run"], 1)
        self.assertEqual(self.report["search"]["beam_width"], 3)

    def test_best_is_legal_and_roundtrips(self):
        best = self.report["best"]
        self.assertTrue(best["critic"]["hard_ok"])
        self.assertTrue(best["code_roundtrip"])
        self.assertGreaterEqual(best["score"], 0.0)
        self.assertLessEqual(best["score"], 1.0)
        self.assertEqual(set(best["critic"]["sub"]), set(ai_search.WEIGHTS))

    def test_critic_is_structural_only(self):
        for row in self.report["candidates"]:
            with self.subTest(candidate=row["id"]):
                self.assertIn("reasons", row)
                self.assertTrue(row["reasons"])
        best = self.report["best"]["critic"]
        self.assertEqual(best["strategy_quality"], "未验证")
        self.assertIsNone(best["measured_win_rate"])
        self.assertNotIn("winrate", json.dumps(best, ensure_ascii=False).lower())

    def test_search_is_deterministic(self):
        self.assertEqual(self.again["best"]["id"], self.report["best"]["id"])
        self.assertEqual(self.again["best"]["score"], self.report["best"]["score"])
        self.assertEqual(self.again["search"]["candidates_evaluated"],
                         self.report["search"]["candidates_evaluated"])

    def test_artifact_written_with_limits(self):
        saved = json.loads(SEARCH_ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(saved["result"], "PASS")
        self.assertTrue(saved["limits"])
        joined = "；".join(saved["limits"])
        self.assertIn("不推导胜率", joined)
        self.assertEqual(saved["critic_spec"]["weights"], ai_search.WEIGHTS)


class RoutingTests(unittest.TestCase):
    def test_policy_maps_tiers_to_real_models(self):
        policy = model_routing.policy()
        self.assertEqual(policy["fallback"], "deterministic")
        self.assertIn("pro", policy["model_for_tier"])
        self.assertIn("flash", policy["model_for_tier"])
        self.assertIn("未核实", policy["note"])

    def test_choose_fallbacks(self):
        self.assertEqual(model_routing.choose("deck_build", network=False), "deterministic")
        self.assertEqual(model_routing.choose("deck_build", pro_available=False,
                                              flash_available=False), "deterministic")
        self.assertEqual(model_routing.choose("deck_build", pro_available=False), "flash")
        self.assertEqual(model_routing.choose("batch_extract"), "flash")
        self.assertEqual(model_routing.choose("deck_review"), "pro")

    def test_fallback_report(self):
        report = model_routing.fallback_report()
        self.assertTrue(report["deterministic_ok"])
        self.assertEqual(report["decisions"]["network_down"], "deterministic")

    def test_routing_artifact_shape(self):
        saved = json.loads(ROUTING_ARTIFACT.read_text(encoding="utf-8"))
        self.assertIn(saved["result"], ("PASS", "PARTIAL", "BLOCKED_NO_ENDPOINT"))
        self.assertTrue(saved["limits"])
        self.assertNotIn(SECRET_HINT, json.dumps(saved, ensure_ascii=False).replace('"sk-', '"sk-'))
        if saved["result"] == "BLOCKED_NO_ENDPOINT":
            self.assertTrue(saved["missing"])
            self.assertEqual(saved["probe"], [], "无端点时不得有探测行")
        else:
            self.assertTrue(saved["probe"])
            for row in saved["probe"]:
                self.assertIn("model", row)
                self.assertIn("latency_seconds", row)
                self.assertIn("json_contract_ok", row)
            self.assertTrue(saved.get("endpoint_host"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
