# -*- coding: utf-8 -*-
"""产品模型路由（ITEM-0012 缺口③）：pro 上限、flash 吞吐、A 确定性兜底 + **真实路由实测**。

轮 422 补的内容：
  · `MODEL_FOR_TIER`：把「pro／flash 档位」映射到本项目当前**真实可用**的模型名
    （DeepSeek：`deepseek-reasoner` 作 pro 上限、`deepseek-chat` 作 flash 吞吐）。
    与历史命名 v4-pro／v4.1-flash 的对应关系**未核实**，这里只记录映射本身，不声称等价。
  · `probe()`：端点配置齐全时对每档发**一次极小请求**（`max_tokens=16`）测延迟与 JSON 契约；
    端点缺失时返回 `blocked_no_endpoint`，不假装测过。
  · `fallback_report()`：给出断网／无 pro／无模型三种情形下 `choose()` 的确定性结论（A 兜底）。
  · 产物 `artifacts/item-0012/model-routing-422.json`；CLI `python -X utf8 tools/mvp/model_routing.py --probe`。
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARTIFACT = ROOT / "artifacts/item-0012/model-routing-422.json"

ROUTING = {
    "deck_build": "pro",
    "deck_review": "pro",
    "combo_reasoning": "pro",
    "card_lookup": "flash",
    "classification": "flash",
    "batch_extract": "flash",
}
FALLBACK = "deterministic"
# 档位 → 当前真实模型名（可用环境变量覆盖）
MODEL_FOR_TIER = {
    "pro": os.environ.get("KARDS_MODEL_PRO", "deepseek-reasoner"),
    "flash": os.environ.get("KARDS_MODEL_FLASH", "deepseek-chat"),
}
ENV_KEYS = ("KARDS_AI_URL", "KARDS_AI_MODEL", "KARDS_AI_KEY")


def choose(task, *, pro_available=True, flash_available=True, network=True):
    """返回使用的模型档位：pro / flash / deterministic。"""
    preferred = ROUTING.get(task, "flash")
    if not network:
        return FALLBACK
    if preferred == "pro" and pro_available:
        return "pro"
    if flash_available:
        return "flash"
    if pro_available:
        return "pro"
    return FALLBACK


def policy():
    return {"schema": 1, "task": "model-routing", "routing": dict(ROUTING),
            "fallback": FALLBACK,
            "model_for_tier": dict(MODEL_FOR_TIER),
            "note": ("复杂组卡/评卡走 pro；批量/分类走 flash；断网或无模型回退确定性 A。"
                     "档位到真实模型名的映射是本项目当前配置，与历史 v4-pro/v4.1-flash 命名"
                     "的等价性未核实。")}


def _endpoint():
    url = os.environ.get("KARDS_AI_URL", "")
    key = os.environ.get("KARDS_AI_KEY", "")
    return (url, key) if url and key else (None, None)


def _first_json_object(text):
    """从回复里取第一个完整 JSON 对象（模型可能加前后缀；不因首个 { 之前有字符就判死）。"""
    decoder = json.JSONDecoder()
    for index, char in enumerate(text or ""):
        if char != "{":
            continue
        try:
            value, _end = decoder.raw_decode(text[index:])
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _probe_one(url, key, model, timeout=90):
    """一次极小调用：只证明可达 + 能按要求返回 JSON 对象；不判质量。"""
    body = {"model": model,
            "messages": [{"role": "user",
                          "content": "只回复这个 JSON，不要任何其它字符：{\"ok\": true}"}],
            "max_tokens": 128, "stream": False}
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Bearer " + key})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(20000)
        elapsed = round(time.perf_counter() - started, 3)
        envelope = json.loads(raw)
        message = ((envelope.get("choices") or [{}])[0].get("message") or {})
        content = message.get("content") or ""
        parsed = _first_json_object(content)
        usage = envelope.get("usage") or {}
        return {"model": model, "ok": parsed is not None, "latency_seconds": elapsed,
                "json_contract_ok": parsed is not None,
                "content_preview": content[:80],
                "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens")}
    except urllib.error.HTTPError as error:
        return {"model": model, "ok": False, "http_status": error.code,
                "latency_seconds": round(time.perf_counter() - started, 3),
                "detail": (error.read(300) or b"").decode("utf-8", "replace")[:200]}
    except Exception as error:                                   # noqa: BLE001
        return {"model": model, "ok": False,
                "latency_seconds": round(time.perf_counter() - started, 3),
                "detail": "%s: %s" % (type(error).__name__, error)}


def probe(write=True):
    """真实路由实测：每档各一次极小调用；缺端点时如实记 blocked（不谎称测过）。"""
    url, key = _endpoint()
    if not url or not key:
        report = {"task": "ITEM-0012-model-routing-probe", "round": 422,
                  "result": "BLOCKED_NO_ENDPOINT",
                  "missing": [name for name in ENV_KEYS if not os.environ.get(name)],
                  "probe": [], "fallback": fallback_report(), "policy": policy(),
                  "limits": ["未配置端点：本轮**没有**任何真实路由读数，不声称测过",
                             "本轮零外部请求"]}
    else:
        rows = [_probe_one(url, key, model) for model in dict.fromkeys(MODEL_FOR_TIER.values())]
        report = {"task": "ITEM-0012-model-routing-probe", "round": 422,
                  "result": "PASS" if all(row["ok"] for row in rows) else "PARTIAL",
                  "endpoint_host": __import__("urllib.parse", fromlist=["urlsplit"]).urlsplit(url).hostname,
                  "probe": rows,
                  "latency_summary": {row["model"]: row.get("latency_seconds") for row in rows},
                  "fallback": fallback_report(), "policy": policy(),
                  "limits": ["每档只发 1 次极小请求（max_tokens=16），只证明可达与 JSON 契约，不证明质量",
                             "档位到模型名的映射是本项目当前配置，与 v4-pro/v4.1-flash 命名的等价性未核实"]}
    if write:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    return report


def fallback_report():
    """A 兜底的确定性结论（不需要网络）。"""
    cases = {
        "network_down": choose("deck_build", network=False),
        "no_pro": choose("deck_build", pro_available=False, flash_available=True),
        "no_model": choose("deck_build", pro_available=False, flash_available=False),
        "batch_task": choose("batch_extract"),
        "review_task": choose("deck_review"),
    }
    return {"decisions": cases,
            "deterministic_ok": cases["network_down"] == FALLBACK == cases["no_model"],
            "note": "deterministic＝本地 `build.construct` 种子＋结构批评者，不依赖任何模型"}


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--probe" in args:
        report = probe(write=True)
        print(json.dumps({"result": report["result"],
                          "probe": report["probe"],
                          "latency_summary": report.get("latency_summary"),
                          "fallback": report["fallback"]["decisions"],
                          "missing": report.get("missing")},
                         ensure_ascii=False, indent=1))
        raise SystemExit(0 if report["result"] in ("PASS", "BLOCKED_NO_ENDPOINT") else 1)
    print(json.dumps(policy(), ensure_ascii=False, indent=1))
