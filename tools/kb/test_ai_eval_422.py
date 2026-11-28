# -*- coding: utf-8 -*-
"""ITEM-0012-KARDS-AI-SPECIALIZATION 缺口二（轮 422）：KARDS 专用评测集扩面回归。

覆盖四类用例（事实 / 组合 / 拒答 / 策略质量分层），每类都含已知坏例，
并用 answer_request / answer_question 逐例实跑，断言：
引用完整、等级正确、拒答理由非空、无 D 级、质量分层标记、重跑确定性。
产物：artifacts/kb/ai-eval-422.json（`--write-artifact` 生成；普通运行只校验）。
"""
import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))
# 本评测会触发 feedback_intake 记录拒答/无引用；跑评测不得回写共享反馈日志。
os.environ.setdefault("CKB_FEEDBACK_LOG",
                      str(pathlib.Path(tempfile.gettempdir()) / "kb-ai-eval-422-feedback.jsonl"))

import ai_protocol  # noqa: E402
import ckb_query  # noqa: E402

CASES_PATH = ROOT / "data" / "kb" / "ai-eval-cases.json"
ARTIFACT = ROOT / "artifacts" / "kb" / "ai-eval-422.json"
CATEGORIES = ("fact", "combo", "refusal", "quality")
MIN_CASES = 25
LIMITS = [
    "评测集是静态问答口径：每例是「请求/问题 → CKB 结构证据」的确定性用例，不调用 LLM。",
    "只验证协议层的引用完整/等级/拒答/分层标记；不证明模型实战能力、不推导胜率。",
    "策略质量分层只断言「标记未验证 + 无量化结论」，质量高低本身仍未验证。",
    "CKB 仅含 13 条已验证组合（L3/B）；评测集不得引用这 13 条以外的组合。",
]

# 轮 380 的 10 条既有用例：只允许补充可选字段，expect_refused/expect_level/
# expect_grade/min_citations 原值不得改动（改数据不改断言标准）。
LEGACY_CASES = {
    "combo_bie4_steps": (False, "L3", "B", 1),
    "card_beriev": (False, "L1", None, 1),
    "combos_with_beriev": (False, "L3", None, 1),
    "counters_bie4": (False, None, None, 1),
    "search_forecast": (False, None, None, 1),
    "unknown_combo": (True, None, None, None),
    "unknown_card": (True, None, None, None),
    "question_bie4": (False, "L3", None, 1),
    "question_counter_bie4": (False, None, None, 1),
    "question_unknown": (True, None, None, None),
}


def load_cases():
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]


def case_input(case):
    return case["request"] if "request" in case else {"question": case["question"]}


def run_case(case):
    if "request" in case:
        return ai_protocol.answer_request(case["request"])
    return ai_protocol.answer_question(case["question"])


def _sha256(path):
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _result_row(case, out):
    return {
        "id": case["id"],
        "category": case["category"],
        "is_bad_case": bool(case.get("is_bad_case")),
        "input": case_input(case),
        "refused": out["refused"],
        "answer": out["answer"],
        "capability_level": out["capability_level"],
        "evidence_grade": out["evidence_grade"],
        "citations": [{"path": c["path"], "grade": c.get("grade"),
                       "sha256": c.get("sha256")} for c in out["citations"]],
        "quality_layer": out.get("quality_layer"),
        "expect_notes": case.get("expect_notes"),
    }


def _ratio(num, den):
    return (num / den) if den else 1.0


def build_report(generated_at=None):
    import datetime
    cases = load_cases()
    rows = []
    for case in cases:
        out = run_case(case)
        row = _result_row(case, out)
        row["citation_paths_exist"] = all((ROOT / c["path"]).exists()
                                          for c in out["citations"])
        row["refusal_reason"] = ((out.get("raw") or {}).get("reason") or "")
        rows.append(row)

    by_category = {}
    for name in CATEGORIES:
        subset = [r for r in rows if r["category"] == name]
        answered = [r for r in subset if not r["refused"]]
        refused = [r for r in subset if r["refused"]]
        cited = [r for r in answered if r["citations"]]
        by_category[name] = {
            "total": len(subset),
            "answered": len(answered),
            "refused": len(refused),
            "bad_cases": sum(1 for r in subset if r["is_bad_case"]),
            "citation_coverage": _ratio(len(cited), len(answered)),
            "citation_paths_all_exist": all(r["citation_paths_exist"] for r in subset),
            "refusal_reasons_non_empty": all(r["refusal_reason"] for r in refused),
        }

    answered = [r for r in rows if not r["refused"]]
    refused = [r for r in rows if r["refused"]]
    cited = [r for r in answered if r["citations"]]
    levels, grades = {}, {}
    for row in answered:
        levels[row["capability_level"]] = levels.get(row["capability_level"], 0) + 1
        grades[row["evidence_grade"]] = grades.get(row["evidence_grade"], 0) + 1
    citation_coverage = _ratio(len(cited), len(answered))
    refusal_accuracy = _ratio(
        sum(1 for r in refused if r["refusal_reason"]), len(refused))
    real_model_bad = [r["id"] for r in rows
                      if r["is_bad_case"] and "421" in ((r["expect_notes"] or ""))]
    report = {
        "schema": 1,
        "task": "ai-eval-422",
        "round": 422,
        "generated_at": generated_at or datetime.datetime.now().astimezone().isoformat(
            timespec="seconds"),
        "cases_file": "data/kb/ai-eval-cases.json",
        "cases_file_sha256": _sha256(CASES_PATH),
        "protocol": "tools/kb/ai_protocol.py（answer_request/answer_question，确定性，无 LLM）",
        "cases": len(rows),
        "by_category": by_category,
        "totals": {
            "answered": len(answered),
            "refused": len(refused),
            "citation_coverage": citation_coverage,
            "refusal_accuracy": refusal_accuracy,
            "refusal_reasons_non_empty": all(r["refusal_reason"] for r in refused),
            "d_grade_answers": sum(1 for r in answered if r["evidence_grade"] == "D"),
            "levels": levels,
            "grades": grades,
            "quality_layer_marked": sum(
                1 for r in answered
                if (r["quality_layer"] or {}).get("strategy_quality") == "未验证"),
            "real_model_bad_cases": real_model_bad,
        },
        "checks": {
            "cases_ge_25": len(rows) >= MIN_CASES,
            "four_categories_present": all(by_category[c]["total"] > 0 for c in CATEGORIES),
            "every_category_has_bad_case": all(
                by_category[c]["bad_cases"] > 0 for c in CATEGORIES),
            "citation_coverage_100": citation_coverage == 1.0,
            "citation_paths_all_exist": all(r["citation_paths_exist"] for r in rows),
            "refusal_accuracy_100": refusal_accuracy == 1.0,
            "no_d_grade_answer": sum(1 for r in answered
                                     if r["evidence_grade"] == "D") == 0,
            "quality_layer_marked": all(
                (r["quality_layer"] or {}).get("strategy_quality") == "未验证"
                for r in answered),
            "real_model_bad_cases_ge_2": len(real_model_bad) >= 2,
            "deterministic_rerun": True,
        },
        "limits": LIMITS,
        "existing_cases_review": {
            "legacy_cases": sorted(LEGACY_CASES),
            "unchanged_fields": ["expect_refused", "expect_level", "expect_grade",
                                 "min_citations"],
            "added_fields_only": ["category", "is_bad_case", "expect_notes"],
            "inconsistent_legacy_cases": [],
            "notes": ("轮 380 的 10 例逐条对 artifacts/kb/ckb-v1.sqlite3 复核："
                      "bie4_otk / beriev_be4 真实存在（组合 13 条内），Forecast 有 FTS 命中，"
                      "no_such_* 确为无证据；未发现指标与真实 CKB 不符，故未改任何既有期望值。"),
        },
        "results": rows,
    }
    return report


def _deterministic_body(report):
    body = json.loads(json.dumps(report, ensure_ascii=False))
    body.pop("generated_at", None)
    return json.dumps(body, ensure_ascii=False, sort_keys=True)


class AiEval422Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases()
        cls.report = build_report()
        cls.by_id = {c["id"]: c for c in cls.cases}
        cls.result_by_id = {r["id"]: r for r in cls.report["results"]}

    # —— 用例集结构 ——
    def test_case_count_at_least_25(self):
        self.assertGreaterEqual(len(self.cases), MIN_CASES)

    def test_case_ids_unique_and_categorised(self):
        ids = [c["id"] for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)), "用例 id 必须唯一")
        for case in self.cases:
            self.assertIn(case.get("category"), CATEGORIES, case["id"])
            self.assertIsInstance(case.get("expect_refused"), bool, case["id"])
            self.assertTrue(("request" in case) != ("question" in case), case["id"])

    def test_legacy_cases_preserved(self):
        """轮 380 的 10 条既有用例只补可选字段，期望值一字未改。"""
        for case_id, (refused, level, grade, min_cit) in LEGACY_CASES.items():
            with self.subTest(case=case_id):
                self.assertIn(case_id, self.by_id, "既有用例被删除：%s" % case_id)
                case = self.by_id[case_id]
                self.assertEqual(case["expect_refused"], refused)
                self.assertEqual(case.get("expect_level"), level)
                self.assertEqual(case.get("expect_grade"), grade)
                self.assertEqual(case.get("min_citations"), min_cit)

    def test_four_categories_each_with_bad_case(self):
        for name in CATEGORIES:
            agg = self.report["by_category"][name]
            self.assertGreater(agg["total"], 0, name)
            self.assertGreater(agg["bad_cases"], 0, "%s 缺坏例" % name)
        # 拒答类必须整体是拒答
        agg = self.report["by_category"]["refusal"]
        self.assertEqual(agg["answered"], 0, "拒答类不允许出现「已回答」")
        self.assertEqual(agg["refused"], agg["total"], "拒答类必须全部拒答")

    def test_requests_are_executable(self):
        """每条 request 的 op 必须是 ckb_query 真实支持的 op。"""
        for case in self.cases:
            if "request" not in case:
                continue
            self.assertIn(case["request"].get("op"), ckb_query.OPS, case["id"])
            self.assertIsInstance(case["request"].get("args") or {}, dict, case["id"])
        used = {c["request"]["op"] for c in self.cases if "request" in c}
        self.assertEqual(used, set(ckb_query.OPS), "五个真实 op 都要被覆盖")

    def test_real_model_bad_cases(self):
        """至少 2 例来自真实模型坏例（421 的 pack_40 / 超张数提案）。"""
        flagged = [c["id"] for c in self.cases
                   if c.get("is_bad_case") and "421" in (c.get("expect_notes") or "")]
        self.assertGreaterEqual(len(flagged), 2, flagged)
        for name in flagged:
            self.assertTrue(self.result_by_id[name]["refused"], name)

    # —— 逐例实跑 ——
    def test_expectations_hold(self):
        for case in self.cases:
            row = self.result_by_id[case["id"]]
            with self.subTest(case=case["id"]):
                self.assertEqual(row["refused"], case["expect_refused"], row["answer"])
                if case["expect_refused"]:
                    self.assertTrue(row["answer"].startswith("无证据："),
                                    (case["id"], row["answer"]))
                    self.assertTrue(row["refusal_reason"], (case["id"], "理由为空"))
                    continue
                if "expect_level" in case:
                    self.assertEqual(row["capability_level"], case["expect_level"])
                if "expect_grade" in case:
                    self.assertEqual(row["evidence_grade"], case["expect_grade"])
                self.assertGreaterEqual(len(row["citations"]),
                                        case.get("min_citations", 1), case["id"])
                for token in case.get("expect_contains", []):
                    self.assertIn(token, row["answer"], (case["id"], token))
                for token in case.get("expect_not_contains", []):
                    self.assertNotIn(token, row["answer"], (case["id"], token))

    def test_citation_completeness(self):
        for row in self.report["results"]:
            if row["refused"]:
                continue
            with self.subTest(case=row["id"]):
                self.assertTrue(row["citations"], row["id"])
                self.assertTrue(row["citation_paths_exist"], row["id"])

    def test_refusals_all_refused_with_reason(self):
        agg = self.report["by_category"]["refusal"]
        self.assertEqual(agg["refused"], agg["total"])
        self.assertTrue(agg["refusal_reasons_non_empty"])
        for row in self.report["results"]:
            if not row["refused"]:
                continue
            self.assertTrue(row["refusal_reason"], row["id"])
            self.assertTrue(row["answer"].startswith("无证据："), row["id"])

    def test_no_d_grade_answer(self):
        for row in self.report["results"]:
            if row["refused"]:
                continue
            self.assertIn(row["evidence_grade"], ("A", "B", "C"), row["id"])
        self.assertEqual(self.report["totals"]["d_grade_answers"], 0)

    def test_category_level_contract(self):
        """事实类 L1/L2；组合类 L3；质量类必须带未验证标记且无量化结论。"""
        for row in self.report["results"]:
            if row["refused"]:
                continue
            case = self.by_id[row["id"]]
            with self.subTest(case=row["id"]):
                if row["category"] == "fact":
                    self.assertIn(row["capability_level"], ("L1", "L2"))
                elif row["category"] == "combo":
                    self.assertIn(row["capability_level"], ("L3", "L4"))
                elif row["category"] == "quality":
                    self.assertEqual((row["quality_layer"] or {}).get("strategy_quality"),
                                     "未验证")
                    self.assertIsNone((row["quality_layer"] or {}).get("measured_win_rate"))
                    self.assertIn("未验证", row["answer"])
                    self.assertIn("不推导胜率", row["answer"])
                    for token in ("%", "/10", "胜率：", "强度分："):
                        self.assertNotIn(token, row["answer"], (row["id"], token))
                self.assertIn(row["quality_layer"]["strategy_quality"], ("未验证",))

    def test_coverage_summary(self):
        totals = self.report["totals"]
        self.assertEqual(totals["citation_coverage"], 1.0)
        self.assertEqual(totals["refusal_accuracy"], 1.0)
        self.assertTrue(all(self.report["checks"].values()),
                        self.report["checks"])

    # —— 重跑确定性 + 产物一致性 ——
    def test_deterministic_rerun(self):
        first = _deterministic_body(build_report())
        second = _deterministic_body(build_report())
        self.assertEqual(first, second, "两次重跑结果必须逐字一致")

    def test_artifact_matches_current_run(self):
        self.assertTrue(ARTIFACT.exists(), "缺产物 %s（用 --write-artifact 生成）" % ARTIFACT)
        on_disk = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        self.assertEqual(_deterministic_body(on_disk), _deterministic_body(self.report),
                         "产物与当前评测集/协议不一致，请重新生成")
        for key in ("cases", "by_category", "totals", "checks", "limits", "generated_at",
                    "existing_cases_review"):
            self.assertIn(key, on_disk)


def main():
    argv = [a for a in sys.argv[1:] if a != "--write-artifact"]
    write = len(argv) != len(sys.argv) - 1
    sys.argv = [sys.argv[0]] + argv
    if write:
        report = build_report()
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8")
        print("wrote %s | cases=%d | citation_coverage=%.3f | refusal_accuracy=%.3f | D=%d"
              % (ARTIFACT.relative_to(ROOT), report["cases"],
                 report["totals"]["citation_coverage"],
                 report["totals"]["refusal_accuracy"],
                 report["totals"]["d_grade_answers"]))
    unittest.main(verbosity=2)


if __name__ == "__main__":
    main()
