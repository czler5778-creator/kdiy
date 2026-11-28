# -*- coding: utf-8 -*-
"""W-37：AI 查询协议（确定性、无 LLM）：请求 → CKB 查询 → 带证据的回答/拒答。

协议输出固定字段：answer / citations / capability_level / evidence_grade / refused，
外加轮 422 起的 quality_layer（structure / strategy_quality / measured_win_rate）。
只有 L3+A/B 可作组合结论；无证据必须 refused=true，不允许猜。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
KB = ROOT / "tools" / "kb"
if str(KB) not in sys.path:
    sys.path.insert(0, str(KB))
import ckb_query  # noqa: E402

EVAL = ROOT / "data" / "kb" / "ai-eval-cases.json"

# 轮 422：策略质量分层。结构事实（步骤/卡面/失败模式）才是 CKB 有证据的部分；
# 「这组合强不强/胜率多少」一律标记未验证，且不输出量化结论。
QUALITY_NOTE = "；策略质量=未验证（只陈述结构事实，不推导胜率/强度分等量化结论）"
QUALITY_OPS = ("combo_steps", "combos_with", "counters")


def _answer_from(result, context=None):
    citations = []
    for row in result.get("evidence") or []:
        if row.get("path"):
            citations.append({"path": row["path"], "sha256": row.get("sha256"),
                              "grade": row.get("grade")})
    refused = result.get("status") != "ok"
    level = result.get("capability_level")
    grade = result.get("evidence_grade")
    if refused:
        answer = "无证据：%s" % result.get("reason", "CKB 无结果")
    elif result["op"] == "combo_steps":
        steps = result.get("sequence") or []
        cards = result.get("cards") or []
        answer = ("组合「%s」：%d 张核心卡；执行步骤 %d 步：%s；失败模式：%s"
                  % (result.get("name") or result.get("combo_id"),
                     len(cards), len(steps),
                     "；".join("%d) %s" % (i + 1, s) for i, s in enumerate(steps)),
                     "；".join(result.get("failure_modes") or []) or "无"))
    elif result["op"] == "card_capability":
        card = result.get("card") or {}
        answer = ("%s（%s）：角色=%s；子句=%d；原子=%d；实现模板=%s"
                  % (card.get("name_zh") or card.get("card_id"),
                     card.get("card_id"), "、".join(result.get("roles") or []) or "无",
                     len(result.get("clauses") or []),
                     len(result.get("atoms") or []), result.get("template")))
    elif result["op"] == "combos_with":
        answer = "涉及该卡的已验证组合：%s" % "、".join(
            c["combo_id"] for c in result.get("combos") or [])
    elif result["op"] == "counters":
        answer = "组合反制/失败点：%s" % "；".join(
            c["counter"] for c in result.get("counters") or [])
    elif result["op"] == "search_cards":
        answer = "命中卡：%s" % "、".join(c["card_id"] for c in result.get("cards") or [])
    else:
        answer = "ok"
    quality_layer = {"structure": "无证据" if refused else "有证据",
                     "strategy_quality": "未验证", "measured_win_rate": None}
    if not refused and result.get("op") in QUALITY_OPS:
        answer = "%s%s" % (answer, QUALITY_NOTE)
    out = {"answer": answer, "citations": citations,
           "capability_level": level, "evidence_grade": grade,
           "refused": refused, "quality_layer": quality_layer, "raw": result}
    if refused or not citations:
        try:
            import feedback_intake
            feedback_intake.record("refused" if refused else "no_citation",
                                   context or {}, "refused" if refused else "answered",
                                   result.get("reason") or "无引用")
        except Exception:
            pass
    return out


def answer_request(request):
    if not isinstance(request, dict):
        return {"answer": "无效请求", "citations": [], "capability_level": None,
                "evidence_grade": None, "refused": True, "raw": None}
    op = request.get("op")
    args = request.get("args") or {}
    if not isinstance(args, dict):
        args = {}
    result = ckb_query.query(op, **args)
    return _answer_from(result, {"request": request})


def answer_question(question):
    """简单路由器：把自然语言问题映射到 CKB 查询（确定性，无 LLM）。"""
    q = (question or "").strip()
    if not q:
        return _answer_from(ckb_query._no("空问题", "answer"), {"question": q})
    low = q.lower()
    if ("别4" in q or "别-4" in q or "bie4" in low):
        if "克制" in q or "反制" in q or "怕" in q:
            return _answer_from(ckb_query.counters(combo_id="bie4_otk"), {"question": q})
        return _answer_from(ckb_query.combo_steps(combo_id="bie4_otk"), {"question": q})
    if "克制" in q or "counter" in low:
        return _answer_from(ckb_query._no("未指定组合", "answer"), {"question": q})
    if "BERIEV" in q.upper() or "别-4" in q:
        return _answer_from(ckb_query.card_capability(card_id="beriev_be4"), {"question": q})
    card = ckb_query.search_cards(q, limit=1)
    if card.get("status") == "ok":
        return _answer_from(ckb_query.card_capability(card_id=card["cards"][0]["card_id"]), {"question": q})
    return _answer_from(ckb_query._no("无匹配能力条目", "answer"), {"question": q})


def main():
    parser = __import__("argparse").ArgumentParser()
    parser.add_argument("--question")
    parser.add_argument("--request")
    args = parser.parse_args()
    if args.request:
        out = answer_request(json.loads(args.request))
    else:
        out = answer_question(args.question or "")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if not out["refused"] else 2


if __name__ == "__main__":
    sys.exit(main())
