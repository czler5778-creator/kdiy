#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIY 桌面壳：pywebview 起窗口（title=KDIY，1200x800）+ 内置 HTTP 服务。

HTTP 服务同时挂载两个根：
    /       -> desktop/            （shell.html / shell.css / shell.js / mode_cards.js）
    /mvp/   -> tools/mvp/web/      （既有前端资产，本卡不修改）

用法：
    python desktop/app.py              # 起窗口（有 pywebview 时）
    python desktop/app.py --no-gui     # 只起 HTTP 服务
    python desktop/app.py --selftest   # 纯逻辑自测（不联网、不起窗口）
    python desktop/app.py --port 8801 --data path/to/cards.json
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import posixpath
import queue
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__:
    from .theory_review import evaluate as evaluate_theory
    from . import ai_review as ai_review_service
else:
    from theory_review import evaluate as evaluate_theory
    import ai_review as ai_review_service

APP_TITLE = "KDIY"
WINDOW_W = 1200
WINDOW_H = 800
VERSION = "0.1.0"

DESKTOP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = DESKTOP_DIR.parent
MVP_WEB_DIR = PROJECT_ROOT / "tools" / "mvp" / "web"
AI_CONFIG_PATH = DESKTOP_DIR / "ai.config.json"
AI_LOCK = threading.Lock()

# /api/cards 支持的筛选键（顺序即 UI 顺序）
FILTER_KEYS = ("set", "gen", "type", "nation", "cost")

# 桌面 UI 实际提供的筛选键（K1c 起不再提供「代」；/api/cards 仍兼容 gen）
UI_FILTER_KEYS = ("set", "type", "nation", "cost")

# 卡牌字段别名：内部统一到 set/gen/type/nation/cost 等
FIELD_ALIASES = {
    "id": ("id", "cardId", "card_id", "code", "key"),
    "name": ("name", "title", "cardName", "cn_name", "zh_name", "卡名"),
    "set": ("set", "setName", "set_id", "pack", "expansion", "卡包"),
    "gen": ("gen", "generation", "era", "代"),
    "type": ("type", "cardType", "kind", "类型"),
    "nation": ("nation", "country", "faction", "国家"),
    "cost": ("cost", "kredits", "price", "costValue", "费用"),
}

CARD_FILE_CANDIDATES = (
    "tools/mvp/web/cards.json",
    "tools/mvp/web/data/cards.json",
    "tools/mvp/data/cards.json",
    "tools/mvp/cards.json",
    "data/cards.json",
    "desktop/data/cards.json",
)


# --------------------------------------------------------------------------
# 筛选与统计（纯函数，便于自测）
# --------------------------------------------------------------------------
def parse_filters(query_string):
    """从查询串解析筛选条件；空值表示“不筛”。"""
    parsed = urllib.parse.parse_qs(query_string or "", keep_blank_values=True)
    filters = {}
    for key in FILTER_KEYS:
        raw = (parsed.get(key) or [""])[0]
        filters[key] = str(raw).strip()
    return filters


def _match_text(value, spec):
    """文本字段匹配：支持逗号分隔的候选值，大小写不敏感，精确相等。"""
    spec = (spec or "").strip()
    if not spec:
        return True
    val = "" if value is None else str(value).strip().lower()
    options = [o.strip().lower() for o in spec.split(",") if o.strip()]
    return any(val == o for o in options)


def _to_number(value):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _match_cost(value, spec):
    """费用匹配：支持 3 / 3,4 / 2-4 / <=3 / >=2 / <5 / >1（逗号可混写）。"""
    spec = (spec or "").strip()
    if not spec:
        return True
    num = _to_number(value)
    if num is None:
        return False
    for part in [p.strip() for p in spec.split(",") if p.strip()]:
        ok = False
        try:
            if part.startswith("<="):
                ok = num <= float(part[2:])
            elif part.startswith(">="):
                ok = num >= float(part[2:])
            elif part.startswith("<"):
                ok = num < float(part[1:])
            elif part.startswith(">"):
                ok = num > float(part[1:])
            elif part.startswith("="):
                ok = num == float(part[1:])
            elif "-" in part:
                left, _, right = part.partition("-")
                ok = float(left) <= num <= float(right)
            else:
                ok = num == float(part)
        except ValueError:
            ok = False
        if ok:
            return True
    return False


def filter_cards(cards, filters):
    """按筛选条件过滤卡牌；所有条件为 AND。"""
    filters = filters or {}
    out = []
    for card in cards:
        if not _match_text(card.get("set"), filters.get("set")):
            continue
        if not _match_text(card.get("gen"), filters.get("gen")):
            continue
        if not _match_text(card.get("type"), filters.get("type")):
            continue
        if not _match_text(card.get("nation"), filters.get("nation")):
            continue
        if not _match_cost(card.get("cost"), filters.get("cost")):
            continue
        out.append(card)
    return out


def _sort_key(text):
    num = _to_number(text)
    return (0, num) if num is not None else (1, 0)


def build_facets(cards, keys=FILTER_KEYS):
    """统计每个筛选维度的取值分布（用于下拉选项与各值计数）。"""
    facets = {}
    for key in keys:
        counts = {}
        for card in cards:
            value = card.get(key)
            if value is None or value == "":
                continue
            label = str(value)
            counts[label] = counts.get(label, 0) + 1
        ordered = sorted(counts.items(), key=lambda kv: (_sort_key(kv[0]), kv[0]))
        facets[key] = [{"value": k, "count": n} for k, n in ordered]
    return facets


def cards_payload(query_string, cards, source=None):
    """/api/cards 的响应体：列表 + 计数（总数/命中数/各维度计数）。"""
    filters = parse_filters(query_string)
    matched = filter_cards(cards, filters)
    return {
        "ok": True,
        "app": APP_TITLE,
        "version": VERSION,
        "source": str(source) if source else None,
        "filters": filters,
        "total": len(cards),
        "count": len(matched),
        "facets": build_facets(matched),
        "options": build_facets(cards),
        "items": matched,
    }


def normalize_card(raw, index=0):
    """把各种卡牌字段命名统一成内部结构。"""
    if not isinstance(raw, dict):
        return None
    card = {}
    for target, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in raw and raw[alias] not in (None, ""):
                card[target] = raw[alias]
                break
        card.setdefault(target, "" if target != "cost" else None)
    if not card.get("id"):
        card["id"] = str(index)
    if not card.get("name"):
        card["name"] = str(card["id"])
    # 保留其余原始字段，前端可按需展示
    for key, value in raw.items():
        card.setdefault(key, value)
    return card


def load_cards(path):
    """读卡牌 JSON：支持 [..] / {"cards": [..]} / {"id": {..}} 三种形态。"""
    path = Path(path)
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict):
        for key in ("cards", "items", "data", "list"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [v for v in data.values() if isinstance(v, dict)]
    if not isinstance(data, list):
        return []
    cards = []
    for index, raw in enumerate(data):
        card = normalize_card(raw, index)
        if card is not None:
            cards.append(card)
    return cards


def discover_card_file(root=PROJECT_ROOT):
    """按候选路径找卡牌数据文件；可用环境变量 KDIY_CARDS_FILE 覆盖。"""
    override = os.environ.get("KDIY_CARDS_FILE")
    if override:
        candidate = Path(override)
        return candidate if candidate.is_file() else None
    for rel in CARD_FILE_CANDIDATES:
        candidate = Path(root) / rel
        if candidate.is_file():
            return candidate
    return None


# --------------------------------------------------------------------------
# 静态资源路由（两个挂载根）
# --------------------------------------------------------------------------
def default_mounts():
    return [("/", DESKTOP_DIR), ("/mvp/", MVP_WEB_DIR)]


# 目录请求的默认文件：desktop/ 以 shell.html 为首页，mvp 前端仍按 index.html
DEFAULT_INDEX = {"/": "shell.html", "/mvp/": "index.html"}


def safe_join(root, rel):
    """把 URL 相对路径拼到 root 下；越界返回 None。"""
    root_path = Path(root).resolve()
    try:
        target = (root_path / rel).resolve()
    except (OSError, ValueError):
        return None
    if target == root_path:
        return target
    try:
        target.relative_to(root_path)
    except ValueError:
        return None
    return target


def resolve_static(url_path, mounts=None):
    """返回 (绝对路径 | None, HTTP 状态码)。最长前缀优先（/mvp/ 先于 /）。"""
    mounts = list(mounts or default_mounts())
    raw = urllib.parse.unquote(url_path or "/")
    if "\x00" in raw:
        return None, 400
    if not raw.startswith("/"):
        raw = "/" + raw
    # 折叠 . / .. ，但保留 .. 以便下面判定越界
    raw = posixpath.normpath(raw)
    if raw.startswith("//"):
        raw = "/" + raw.lstrip("/")

    for prefix, root in sorted(mounts, key=lambda m: len(m[0]), reverse=True):
        if prefix != "/":
            if raw == prefix.rstrip("/"):
                rel = ""
            elif raw.startswith(prefix):
                rel = raw[len(prefix):]
            else:
                continue
        else:
            rel = raw[len("/"):]
        target = safe_join(root, rel)
        if target is None:
            return None, 403
        if target.is_dir():
            names = ["index.html"]
            preferred = DEFAULT_INDEX.get(prefix)
            if preferred and preferred not in names:
                names.append(preferred)
            for name in names:
                candidate = target / name
                if candidate.is_file():
                    return candidate, 200
            return None, 404
        if target.is_file():
            return target, 200
        return None, 404
    return None, 404


def guess_content_type(path):
    ctype, _ = mimetypes.guess_type(str(path))
    if not ctype:
        ctype = "application/octet-stream"
    if ctype.startswith("text/") or ctype in ("application/json", "application/javascript"):
        ctype += "; charset=utf-8"
    return ctype


# --------------------------------------------------------------------------
# HTTP 服务
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# 真 AI 会话（DSH 模式）：转给 KDIY 自己的 desktop/ai_bridge.py（不依赖 CZLH）
# --------------------------------------------------------------------------
_DIY_LOCK = threading.Lock()
_DIY_REVIEWER = None
_OCCUPANCY_LOCK = threading.Lock()
_OCCUPANCY = None
_READINESS_LOCK = threading.Lock()
_READINESS = None
_READINESS_INPUT_MTIMES = None
_CHAIN_LOCK = threading.Lock()
_ROOTS = None
_DERIVED = None


def occupancy_record(card_id):
    """单卡占模 v0：读 platform/local/card-occupancy-v0.json，按 id 取一条。"""
    global _OCCUPANCY
    with _OCCUPANCY_LOCK:
        if _OCCUPANCY is None:
            path = PROJECT_ROOT / "platform/local/card-occupancy-v0.json"
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _OCCUPANCY = {}
            else:
                _OCCUPANCY = {card.get("id"): card for card in data.get("cards", [])}
        return _OCCUPANCY.get(str(card_id or "").strip())


def readiness_record(card_id):
    """Read the version-bound review index; never trust a stale artifact."""
    global _READINESS, _READINESS_INPUT_MTIMES
    with _READINESS_LOCK:
        path = PROJECT_ROOT / "platform/local/review-readiness-v1.json"
        if _READINESS is None:
            data = _load_json(path)
            inputs = data.get("inputs_sha256") or {}
            mtimes = {}
            valid = bool(inputs) and data.get("schema") == "kdiy.review-readiness/1"
            for rel, expected in inputs.items():
                source = PROJECT_ROOT / rel
                try:
                    import hashlib
                    actual = hashlib.sha256(source.read_bytes()).hexdigest()
                    mtimes[rel] = source.stat().st_mtime_ns
                except OSError:
                    valid = False
                    break
                if actual != expected:
                    valid = False
                    break
            _READINESS = data if valid else {}
            _READINESS_INPUT_MTIMES = mtimes
        for rel, previous in (_READINESS_INPUT_MTIMES or {}).items():
            try:
                if (PROJECT_ROOT / rel).stat().st_mtime_ns != previous:
                    _READINESS = {}
            except OSError:
                _READINESS = {}
        if not _READINESS:
            return {"mechanism_status": "unavailable", "valuation_status": "screening_only",
                    "reasons": ["评审索引缺失或来源已更新；请重新生成索引"], "templates": []}
        return (_READINESS.get("cards") or {}).get(str(card_id), {
            "mechanism_status": "unavailable", "valuation_status": "screening_only",
            "reasons": ["当前卡缺少评审索引"], "templates": []})


_DOSSIER_LOCK = threading.Lock()
_DOSSIERS = None


def dossier_summary(card_id):
    """从单卡档案取最新 L1 模板与 L2 实测摘要，给右栏评析用。"""
    global _DOSSIERS
    with _DOSSIER_LOCK:
        if _DOSSIERS is None:
            data = _load_json(PROJECT_ROOT / "platform/local/card-dossiers.json")
            _DOSSIERS = data.get("cards") or data or {}
    row = _DOSSIERS.get(str(card_id or "")) or {}
    revisions = row.get("revisions") or []

    def latest(kind):
        found = [rev for rev in revisions if rev.get("kind") == kind]
        return (found[-1].get("facts") or {}) if found else {}

    compile_facts = latest("compile")
    probe_facts = latest("probe")
    return {
        "coverage": compile_facts.get("coverage") or "",
        "roles": compile_facts.get("roles") or [],
        "templates": compile_facts.get("templates") or [],
        "template_details": compile_facts.get("template_details") or [],
        "probe": {
            "ok": probe_facts.get("ok"),
            "summary": probe_facts.get("summary") or "",
            "scenario": probe_facts.get("scenario") or "",
        } if probe_facts else None,
        "revision_count": len(revisions),
    }


_SUBSTITUTE_LOCK = threading.Lock()


def _meta_coverage(target, cards):
    """按“动词 + 数量”算组合覆盖；draw(1) 不能当 draw(2)。"""
    metas = target.get("meta_effects") or []
    if not metas:
        return None
    total_weight = 0.0
    score = 0.0
    for meta in metas:
        quantity = abs(float(meta.get("quantity") or 0))
        weight = abs(float(meta.get("points") or 0)) or 1.0
        total_weight += weight
        if not quantity:
            continue
        got = 0.0
        for card in cards:
            for other in (card.get("meta_effects") or []):
                if other.get("verb") != meta.get("verb"):
                    continue
                if meta.get("verb") == "grant_keyword" and other.get("keyword") != meta.get("keyword"):
                    continue
                got += abs(float(other.get("quantity") or 0))
        score += min(1.0, got / quantity) * weight
    return round(score / total_weight, 2) if total_weight else None


def substitutes(card_id, limit=3):
    """用模板类别/角色找“可拼凑”的近似组合；只做筛查，不考虑牌位与时机。"""
    target = occupancy_record(card_id)
    if not target:
        return {"target": card_id, "substitutes": []}
    target_classes = {item.get("class") for item in (target.get("effects_detail") or [])
                      if item.get("class") not in (None, "unknown", "text")}
    target_effect = float(target.get("effect_points") or 0)
    target_roles = set(target.get("roles") or [])
    if not target_classes:
        return {"target": card_id, "substitutes": []}
    with _SUBSTITUTE_LOCK:
        pool = [record for record in (_OCCUPANCY or {}).values()
                if record.get("form") == "base" and record.get("id") != card_id]
    scored = []
    for record in pool:
        classes = {item.get("class") for item in (record.get("effects_detail") or [])
                   if item.get("class") not in (None, "unknown", "text")}
        roles = set(record.get("roles") or [])
        if not classes:
            continue
        class_hit = len(target_classes & classes) / float(len(target_classes))
        role_hit = len(target_roles & roles) / float(len(target_roles) or 1)
        score = class_hit * 0.75 + role_hit * 0.25
        if score <= 0:
            continue
        scored.append((score, record))
    scored.sort(key=lambda item: item[0], reverse=True)
    top = [record for _, record in scored[:28]]
    combos = []
    for i, first in enumerate(top):
        for second in top[i + 1:]:
            classes = {item.get("class") for item in (first.get("effects_detail") or [])
                       if item.get("class") not in (None, "unknown", "text")}
            classes |= {item.get("class") for item in (second.get("effects_detail") or [])
                        if item.get("class") not in (None, "unknown", "text")}
            coverage = len(target_classes & classes) / float(len(target_classes))
            if coverage < 0.5:
                continue
            cost = (first.get("effective_cost") or 0) + (second.get("effective_cost") or 0)
            effect_sum = float(first.get("effect_points") or 0) + float(second.get("effect_points") or 0)
            effect_coverage = min(1.0, effect_sum / target_effect) if target_effect else 1.0
            meta_coverage = _meta_coverage(target, [first, second])
            if meta_coverage is not None:
                effect_coverage = meta_coverage
            if effect_coverage < 0.4:
                continue
            combos.append({
                "coverage": round(coverage, 2), "effect_coverage": round(effect_coverage, 2),
                "meta_coverage": meta_coverage,
                "cost": round(cost, 1),
                "cards": [
                    {"id": first.get("id"), "name": first.get("name"),
                     "cost": first.get("effective_cost")},
                    {"id": second.get("id"), "name": second.get("name"),
                     "cost": second.get("effective_cost")},
                ],
            })
    combos.sort(key=lambda item: (-(item["coverage"] * 0.6 + item.get("effect_coverage", 0) * 0.4),
                                  item["cost"]))
    seen = set()
    result = []
    for combo in combos:
        key = tuple(sorted(card["id"] for card in combo["cards"]))
        if key in seen:
            continue
        seen.add(key)
        result.append(combo)
        if len(result) >= limit:
            break
    return {"target": card_id, "substitutes": result}


def _load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def chain_review(card_id):
    """返回一张卡所在研发链的全部卡（根卡 + 阶段 + 产物）。"""
    global _ROOTS, _DERIVED
    with _CHAIN_LOCK:
        if _ROOTS is None:
            _ROOTS = (_load_json(DESKTOP_DIR / "data/cards-roots.json").get("items") or {})
        if _DERIVED is None:
            _DERIVED = (_load_json(DESKTOP_DIR / "data/cards-derived.json").get("items") or {})
    key = str(card_id or "").strip()
    root = (_ROOTS.get(key) or {}).get("root") or key
    children = _DERIVED
    order = [root]
    seen = {root}
    index = 0
    while index < len(order):
        source = order[index]
        for child in children.get(source) or []:
            child_id = child.get("id")
            if child_id and child_id not in seen:
                seen.add(child_id)
                order.append(child_id)
        index += 1
    cards = []
    for item_id in order:
        record = occupancy_record(item_id)
        if not record:
            continue
        cards.append({
            "id": record.get("id"), "name": record.get("name"),
            "type": record.get("type"), "cost": record.get("cost"),
            "effective_cost": record.get("effective_cost"),
            "access_tax": record.get("access_tax"),
            "choice_value": record.get("choice_value"),
            "chain_role": record.get("chain_role"),
            "band": record.get("band"), "confidence": record.get("confidence"),
            "roles": record.get("roles") or [],
            "templates": record.get("templates") or [],
            "keywords": record.get("keywords") or [],
            "type": record.get("type"), "nation": record.get("nation"),
            "rarity": record.get("rarity"),
            "effect": record.get("effect"),
            "stat_points": record.get("stat_points"),
            "keyword_points": record.get("keyword_points"),
            "effect_points": record.get("effect_points"),
            "total_points": record.get("total_points"),
            "budget": record.get("budget"), "residual": record.get("residual"),
            "sample_size": record.get("sample_size"),
        })
    return {"root": root, "cards": cards}


def diy_reviewer():
    """旧版 DIY 评审器（tools/mvp/diy.py）；首次调用才加载旧 Catalog。"""
    global _DIY_REVIEWER
    with _DIY_LOCK:
        if _DIY_REVIEWER is None:
            for rel in ("tools/mvp", "tools/provenance"):
                path = str(PROJECT_ROOT / rel)
                if path not in sys.path:
                    sys.path.insert(0, path)
            from engine import Catalog  # type: ignore
            from diy import DesignReviewer  # type: ignore

            _DIY_REVIEWER = DesignReviewer(Catalog())
        return _DIY_REVIEWER


def load_ai_config():
    """读 desktop/ai.config.json，再叠 desktop/ai.config.local.json（迁移时生成）。"""
    data = {}
    for path in (AI_CONFIG_PATH, DESKTOP_DIR / "ai.config.local.json"):
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(loaded, dict):
            data.update(loaded)
    return data


def ai_environment(config):
    """KDIY 自己的桥：不需要 CZLH，工作目录就是项目根。"""
    return PROJECT_ROOT, dict(os.environ)


def ai_bridge_args(config):
    python = str(config.get("python") or "").strip() or sys.executable or "python"
    return [python, "-B", "-X", "utf8", str(DESKTOP_DIR / "ai_bridge.py")]


def ai_run_status(config, timeout=20):
    """同步问一次桥：授权/模型/密钥是否就绪（不触发真实调用）。"""
    root, env = ai_environment(config)
    proc = subprocess.run(
        ai_bridge_args(config),
        input=json.dumps({"project": str(PROJECT_ROOT), "status": True}).encode("utf-8"),
        cwd=str(root), env=env, capture_output=True, timeout=timeout)
    line = ""
    for raw in (proc.stdout or b"").splitlines():
        if raw.strip():
            line = raw.decode("utf-8", "replace")
            break
    if not line:
        raise RuntimeError((proc.stderr or b"").decode("utf-8", "replace")[-400:] or "桥没有输出")
    return json.loads(line)


class KDIYHandler(BaseHTTPRequestHandler):
    server_version = "KDIY/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 输出保持简短
        if str(args[1] if len(args) > 1 else "") .startswith(("4", "5")):
            sys.stderr.write("[KDIY] %s %s\n" % (args[0], args[1]))

    def do_GET(self):
        self._handle(head_only=False)

    def do_HEAD(self):
        self._handle(head_only=True)

    def do_POST(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path.rstrip("/") == "/api/ai/review/followup":
            self._ai_followup()
            return
        if parsed.path.rstrip("/") == "/api/ai/card/review/followup":
            self._ai_card_followup()
            return
        if parsed.path.rstrip("/") == "/api/ai/card/review/stream":
            self._ai_card_review_stream()
            return
        if parsed.path.rstrip("/") == "/api/ai/card/review":
            self._ai_card_review()
            return
        if parsed.path.rstrip("/") == "/api/ai/review/stream":
            self._ai_review_stream()
            return
        if parsed.path.rstrip("/") == "/api/ai/review":
            self._ai_review()
            return
        if parsed.path.rstrip("/") == "/api/ai/prior-decision":
            self._prior_decision()
            return
        if parsed.path.rstrip("/") == "/api/ai/prior-apply":
            self._prior_apply()
            return
        if parsed.path.rstrip("/") == "/api/chat":
            self._chat_stream()
            return
        if parsed.path.rstrip("/") == "/api/deck/analyze":
            self._deck_analyze()
            return
        if parsed.path.rstrip("/") == "/api/deck/review":
            self._deck_tool("review")
            return
        if parsed.path.rstrip("/") == "/api/deck/optimize":
            self._deck_tool("optimize")
            return
        if parsed.path.rstrip("/") == "/api/deck/rebuild":
            self._deck_tool("rebuild")
            return
        if parsed.path.rstrip("/") == "/api/deck/build":
            self._deck_tool("build")
            return
        if parsed.path.rstrip("/") == "/api/diy/review":
            self._diy_review()
            return
        self._send_text(404, "KDIY: 404 %s\n" % parsed.path)

    def _diy_review(self):
        """旧版 DIY 制作/评审：复用 tools/mvp/diy.DesignReviewer（只读评审）。"""
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用\n")
            return
        body = self._read_json_body(limit=256 * 1024)
        if not body:
            self._send_json({"error": "请求体不是 JSON 对象"}, status=400)
            return
        try:
            reviewer = diy_reviewer()
            self._send_json(reviewer.review(body.get("draft")))
        except Exception as exc:  # noqa: BLE001 - 旧评审的错误直接给前端显示
            self._send_json({"error": "%s: %s" % (type(exc).__name__, str(exc)[:400])},
                            status=400)

    def _deck_analyze(self):
        """卡组分析服务：代码 → 39 张 + 模板/覆盖/曲线（KDIY 自己的分析层）。"""
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用\n")
            return
        body = self._read_json_body()
        if not body or not str(body.get("code") or "").strip():
            self._send_json({"status": "error", "error": "缺少 card code"}, status=400)
            return
        request = {"code": str(body.get("code")).strip(),
                   "mode": str(body.get("mode") or "standard"),
                   "goal": str(body.get("goal") or ""),
                   "probe": bool(body.get("probe"))}
        python = sys.executable or "python"
        try:
            proc = subprocess.run(
                [python, "-B", "-X", "utf8", "-m", "tools.card_analysis.deck_service"],
                input=json.dumps(request, ensure_ascii=False).encode("utf-8"),
                cwd=str(PROJECT_ROOT), capture_output=True, timeout=600)
        except subprocess.TimeoutExpired:
            self._send_json({"status": "error", "error": "分析超时"}, status=504)
            return
        line = ""
        for raw in (proc.stdout or b"").splitlines():
            if raw.strip():
                line = raw.decode("utf-8", "replace")
        if not line:
            self._send_json({"status": "error",
                             "error": (proc.stderr or b"").decode("utf-8", "replace")[-400:]
                             or ("退出码 %s" % proc.returncode)}, status=500)
            return
        try:
            payload = json.loads(line)
        except ValueError:
            self._send_json({"status": "error", "error": "分析输出不是 JSON"}, status=500)
            return
        self._send_json(payload)

    def _deck_tool(self, op):
        """卡组优化/组建工具：确定性 Python 模块，不调用 LLM。"""
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用\n")
            return
        body = self._read_json_body(limit=256 * 1024)
        if not isinstance(body, dict):
            self._send_json({"status": "error", "error": "请求体不是 JSON 对象"}, status=400)
            return
        python = sys.executable or "python"
        module = "tools.card_analysis.deck_review" if op == "review" else "tools.card_analysis.deck_optimizer"
        args = [python, "-B", "-X", "utf8", "-m", module, "--stdin"]
        if op != "review":
            args = [python, "-B", "-X", "utf8", "-m", module, "--op", op, "--stdin"]
        try:
            proc = subprocess.run(
                args,
                input=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                cwd=str(PROJECT_ROOT), capture_output=True, timeout=600)
        except subprocess.TimeoutExpired:
            self._send_json({"status": "error", "error": "%s 超时" % op}, status=504)
            return
        line = ""
        for raw in (proc.stdout or b"").splitlines():
            if raw.strip():
                line = raw.decode("utf-8", "replace")
        if not line:
            self._send_json({"status": "error",
                             "error": (proc.stderr or b"").decode("utf-8", "replace")[-400:]
                             or ("退出码 %s" % proc.returncode)}, status=500)
            return
        try:
            payload = json.loads(line)
        except ValueError:
            self._send_json({"status": "error", "error": "%s 输出不是 JSON" % op}, status=500)
            return
        self._send_json(payload)

    def _read_json_body(self, limit=64 * 1024):
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = 0
        if length <= 0 or length > limit:
            return None
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def _chat_status(self):
        config = load_ai_config()
        if not config.get("enabled"):
            self._send_json({"ok": False, "code": "AI_DISABLED",
                             "message": "会话未启用（desktop/ai.config.json）"})
            return
        try:
            result = ai_run_status(config)
            result["enabled"] = True
            self._send_json(result)
        except Exception as exc:  # noqa: BLE001 - 原因原样给前端
            self._send_json({"ok": False, "code": "AI_STATUS_FAILED",
                             "message": "%s: %s" % (type(exc).__name__, str(exc)[:300])})
            return

    def _ai_followup(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用 AI 追问\n")
            return
        body = self._read_json_body(limit=256 * 1024)
        if not body:
            self._send_json({"status": "error", "error": {
                "code": "REQUEST_INVALID", "message": "请求体不是合法 JSON"}}, status=400)
            return
        try:
            self._send_json(ai_review_service.followup(body))
        except Exception as exc:  # noqa: BLE001
            self._send_json({"status": "error", "error": {
                "code": "AI_FOLLOWUP_FAILED",
                "message": "%s: %s" % (type(exc).__name__, str(exc)[:400])}}, status=500)

    def _ai_card_followup(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用 AI 单卡追问\n")
            return
        body = self._read_json_body(limit=128 * 1024)
        if not body:
            self._send_json({"status": "error", "error": {
                "code": "REQUEST_INVALID", "message": "请求体不是合法 JSON"}}, status=400)
            return
        try:
            self._send_json(ai_review_service.card_followup(body))
        except Exception as exc:  # noqa: BLE001
            self._send_json({"status": "error", "error": {
                "code": "AI_CARD_FOLLOWUP_FAILED",
                "message": "%s: %s" % (type(exc).__name__, str(exc)[:400])}}, status=500)

    def _ai_card_review(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用 AI 单卡评审\n")
            return
        body = self._read_json_body(limit=64 * 1024)
        if not body:
            self._send_json({"status": "error", "error": {
                "code": "REQUEST_INVALID", "message": "请求体不是合法 JSON"}}, status=400)
            return
        try:
            result = ai_review_service.review_card(body)
            self._send_json(result)
        except Exception as exc:  # noqa: BLE001 - endpoint boundary
            self._send_json({"status": "error", "error": {
                "code": "AI_CARD_REVIEW_FAILED",
                "message": "%s: %s" % (type(exc).__name__, str(exc)[:400])}}, status=500)

    def _ai_card_review_stream(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用 AI 单卡评审\n")
            return
        body = self._read_json_body(limit=64 * 1024)
        if not body:
            self._send_json({"status": "error", "error": {
                "code": "REQUEST_INVALID", "message": "请求体不是合法 JSON"}}, status=400)
            return
        events = queue.Queue()

        def work():
            try:
                ai_review_service.review_card(body, emit=events.put)
            except Exception as exc:  # noqa: BLE001
                events.put({"type": "final", "result": {
                    "status": "error", "error": {
                        "code": "AI_CARD_REVIEW_FAILED",
                        "message": "%s: %s" % (type(exc).__name__, str(exc)[:400])}}})
            finally:
                events.put(None)

        threading.Thread(target=work, daemon=True).start()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            while True:
                event = events.get(timeout=300)
                if event is None:
                    break
                self.wfile.write(b"data: " + json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, queue.Empty):
            pass

    def _ai_review_stream(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用 AI 评审\n")
            return
        body = self._read_json_body(limit=128 * 1024)
        if not body:
            self._send_json({"status": "error", "error": {
                "code": "REQUEST_INVALID", "message": "请求体不是合法 JSON"}}, status=400)
            return
        events = queue.Queue()

        def work():
            try:
                ai_review_service.review(body, emit=events.put)
            except Exception as exc:  # noqa: BLE001 - thread boundary
                events.put({"type": "final", "result": {
                    "status": "error", "error": {
                        "code": "AI_REVIEW_FAILED",
                        "message": "%s: %s" % (type(exc).__name__, str(exc)[:400])}}})
            finally:
                events.put(None)

        threading.Thread(target=work, daemon=True).start()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            while True:
                event = events.get(timeout=300)
                if event is None:
                    break
                payload = json.dumps(event, ensure_ascii=False).encode("utf-8")
                self.wfile.write(b"data: " + payload + b"\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, queue.Empty):
            pass

    def _ai_review(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用 AI 评审\n")
            return
        body = self._read_json_body(limit=128 * 1024)
        if not body:
            self._send_json({"status": "error", "error": {
                "code": "REQUEST_INVALID", "message": "请求体不是合法 JSON"}}, status=400)
            return
        try:
            result = ai_review_service.review(body)
            self._send_json(result)
        except Exception as exc:  # noqa: BLE001 - endpoint boundary
            self._send_json({"status": "error", "error": {
                "code": "AI_REVIEW_FAILED",
                "message": "%s: %s" % (type(exc).__name__, str(exc)[:400])}}, status=500)

    def _prior_apply(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用先验 overlay\n")
            return
        body = self._read_json_body(limit=16 * 1024)
        if not body:
            self._send_json({"status": "error", "error": {
                "code": "REQUEST_INVALID", "message": "请求体不是合法 JSON"}}, status=400)
            return
        try:
            item = ai_review_service.apply_prior(str(body.get("id") or ""))
            self._send_json({"status": "ok", "item": item})
        except Exception as exc:  # noqa: BLE001 - endpoint boundary
            self._send_json({"status": "error", "error": {
                "code": getattr(exc, "code", "PRIOR_APPLY_FAILED"),
                "message": str(exc)[:400]}}, status=400)

    def _prior_decision(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用先验队列\n")
            return
        body = self._read_json_body(limit=16 * 1024)
        if not body:
            self._send_json({"status": "error", "error": {
                "code": "REQUEST_INVALID", "message": "请求体不是合法 JSON"}}, status=400)
            return
        try:
            item = ai_review_service.decide_prior(
                str(body.get("id") or ""), str(body.get("decision") or ""),
                str(body.get("reason") or ""))
            self._send_json({"status": "ok", "item": item})
        except Exception as exc:  # noqa: BLE001 - endpoint boundary
            self._send_json({"status": "error", "error": {
                "code": getattr(exc, "code", "PRIOR_DECISION_FAILED"),
                "message": str(exc)[:400]}}, status=400)

    def _chat_stream(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send_text(403, "KDIY: 只允许本机调用会话\n")
            return
        config = load_ai_config()
        if not config.get("enabled"):
            self._send_json({"type": "error", "code": "AI_DISABLED",
                             "message": "会话未启用（desktop/ai.config.json）"})
            return
        body = self._read_json_body()
        if not body:
            self._send_json({"type": "error", "code": "REQUEST_INVALID",
                             "message": "请求体不是合法 JSON"}, status=400)
            return
        message = str(body.get("message") or "").strip()
        if not message:
            self._send_json({"type": "error", "code": "MESSAGE_EMPTY",
                             "message": "消息为空"}, status=400)
            return
        if len(message) > 4000:
            self._send_json({"type": "error", "code": "MESSAGE_TOO_LONG",
                             "message": "消息超过 4000 字符"}, status=400)
            return
        try:
            root, env = ai_environment(config)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"type": "error", "code": "AI_CONFIG_INVALID",
                             "message": str(exc)}, status=503)
            return

        request = {
            "project": str(PROJECT_ROOT),
            "message": message,
            "session": str(body.get("session") or "")[:80],
            "filters": body.get("filters") if isinstance(body.get("filters"), dict) else {},
            "max_tokens": int(config.get("max_tokens") or 1500),
        }
        if not AI_LOCK.acquire(blocking=False):
            self._send_json({"type": "error", "code": "AI_BUSY",
                             "message": "上一条还在回答，稍等再发"}, status=429)
            return
        proc = None
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            proc = subprocess.Popen(
                ai_bridge_args(config), cwd=str(root), env=env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            proc.stdin.write(json.dumps(request, ensure_ascii=False).encode("utf-8"))
            proc.stdin.close()
            wrote = False
            for raw in proc.stdout:
                line = raw.strip()
                if not line:
                    continue
                wrote = True
                chunk = line + b"\n"
                self.wfile.write(b"%x\r\n" % len(chunk) + chunk + b"\r\n")
                self.wfile.flush()
            code = proc.wait(timeout=30)
            if not wrote:
                err = (proc.stderr.read() or b"").decode("utf-8", "replace")[-300:]
                payload = json.dumps({"type": "error", "code": "AI_BRIDGE_FAILED",
                                      "message": err or ("桥退出码 %s" % code)},
                                     ensure_ascii=False).encode("utf-8")
                self.wfile.write(b"%x\r\n" % len(payload) + payload + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            if proc and proc.poll() is None:
                proc.kill()
        finally:
            if proc and proc.poll() is None:
                proc.kill()
            AI_LOCK.release()

    def _handle(self, head_only):
        parsed = urllib.parse.urlsplit(self.path)
        route = parsed.path or "/"
        if route.rstrip("/") == "/api/chat/status":
            self._chat_status()
            return
        if route.rstrip("/") == "/api/ai/review/status":
            self._send_json(ai_review_service.status(), head_only)
            return
        if route.rstrip("/") == "/api/ai/prior-queue":
            self._send_json(ai_review_service.prior_queue(), head_only)
            return
        if route.rstrip("/") == "/api/ai/prior-writeback-plan":
            self._send_json(ai_review_service.prior_writeback_plan(), head_only)
            return
        if route.rstrip("/") == "/api/ai/prior-overlay":
            self._send_json(ai_review_service.prior_overlay(), head_only)
            return
        if route.rstrip("/") == "/api/diy/meta":
            try:
                self._send_json(diy_reviewer().metadata(), head_only)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": "%s: %s" % (type(exc).__name__, str(exc)[:400])},
                                head_only, status=500)
            return
        if route.rstrip("/") == "/api/card/review":
            card_id = urllib.parse.parse_qs(parsed.query).get("id", [""])[0]
            record = occupancy_record(card_id)
            if not record:
                self._send_json({"error": "no occupancy for %s" % card_id}, head_only, status=404)
                return
            payload = dict(record)
            payload["dossier"] = dossier_summary(card_id)
            payload["review_readiness"] = readiness_record(card_id)
            payload["theory_review"] = evaluate_theory(record)
            self._send_json(payload, head_only)
            return
        if route.rstrip("/") == "/api/card/chain":
            card_id = urllib.parse.parse_qs(parsed.query).get("id", [""])[0]
            payload = chain_review(card_id)
            if not payload.get("cards"):
                self._send_json({"error": "no chain for %s" % card_id}, head_only, status=404)
                return
            self._send_json(payload, head_only)
            return
        if route.rstrip("/") == "/api/card/substitutes":
            card_id = urllib.parse.parse_qs(parsed.query).get("id", [""])[0]
            self._send_json(substitutes(card_id), head_only)
            return
        if route.rstrip("/") == "/diy":
            target = DESKTOP_DIR / "diy.html"
            try:
                body = target.read_bytes()
            except OSError as exc:
                self._send_text(500, "KDIY: 读取失败 %s (%s)\n" % (target, exc), head_only)
                return
            self._send(200, "text/html; charset=utf-8", body, head_only)
            return
        if route.rstrip("/") == "/api/cards":
            payload = cards_payload(parsed.query, self.server.cards(), self.server.card_file)
            self._send_json(payload, head_only)
            return
        if route.rstrip("/") == "/api/health":
            self._send_json(
                {
                    "ok": True,
                    "app": APP_TITLE,
                    "version": VERSION,
                    "mounts": [{"prefix": p, "root": str(r)} for p, r in self.server.mounts],
                    "cards": self.server.card_file and str(self.server.card_file),
                    "count": len(self.server.cards()),
                },
                head_only,
            )
            return
        target, status = resolve_static(route, self.server.mounts)
        if target is None:
            self._send_text(
                status,
                "KDIY: %s %s\n挂载：%s\n"
                % (
                    status,
                    route,
                    ", ".join("%s -> %s" % (p, r) for p, r in self.server.mounts),
                ),
                head_only,
            )
            return
        try:
            body = target.read_bytes()
        except OSError as exc:
            self._send_text(500, "KDIY: 读取失败 %s (%s)\n" % (target, exc), head_only)
            return
        self._send(200, guess_content_type(target), body, head_only)

    def _send_json(self, payload, head_only=False, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, "application/json; charset=utf-8", body, head_only)

    def _send_text(self, status, text, head_only=False):
        self._send(status, "text/plain; charset=utf-8", text.encode("utf-8"), head_only)

    def _send(self, status, content_type, body, head_only=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head_only:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass


class KDIYServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, card_file=None, mounts=None):
        self.mounts = list(mounts or default_mounts())
        self.card_file = Path(card_file) if card_file else discover_card_file()
        self._cards = None
        self._cards_mtime = None
        self._cards_lock = threading.Lock()
        super().__init__(address, KDIYHandler)

    def cards(self):
        """带 mtime 失效的卡牌缓存；文件缺失时返回空列表（不报错）。"""
        with self._cards_lock:
            path = self.card_file
            if not path or not Path(path).is_file():
                self._cards, self._cards_mtime = [], None
                return []
            mtime = Path(path).stat().st_mtime
            if self._cards is None or mtime != self._cards_mtime:
                try:
                    self._cards = load_cards(path)
                except (OSError, ValueError) as exc:
                    sys.stderr.write("[KDIY] 卡牌数据读取失败：%s (%s)\n" % (path, exc))
                    self._cards = []
                self._cards_mtime = mtime
            return list(self._cards)


def create_server(host="127.0.0.1", port=0, card_file=None):
    server = KDIYServer((host, port), card_file=card_file)
    bound_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    url = "http://%s:%d/" % (bound_host, server.server_address[1])
    return server, url


SERVICE_PID_FILE = DESKTOP_DIR / ".kdi-http.pid"


def desktop_requirement_hint():
    """缺依赖时的诊断文本：解释器、版本、补齐命令（纯文本，不抛异常）。"""
    exe = sys.executable or "<unknown>"
    version = sys.version.replace("\n", " ").strip()
    return (
        "[KDIY] 缺少 GUI 依赖 pywebview，无法开窗口\n"
        "[KDIY] python: %s\n"
        "[KDIY] version: %s\n"
        "[KDIY] 补齐依赖（用同一个解释器执行）：\n"
        "[KDIY]   \"%s\" -m pip install pywebview\n"
        "[KDIY] 只要 HTTP 调试可加 --no-gui"
    ) % (exe, version, exe)


def _write_service_pid():
    """记录 HTTP 服务 pid，供启动器在失败退出前停服务。"""
    try:
        SERVICE_PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass


def _clear_service_pid():
    try:
        if SERVICE_PID_FILE.exists():
            SERVICE_PID_FILE.unlink()
    except OSError:
        pass


def has_pywebview():
    try:
        import webview  # noqa: F401
    except Exception:
        return False
    return True


def run_gui(url):
    """起 pywebview 窗口：title=KDIY，1200x800。窗口关闭后返回。"""
    import webview

    webview.create_window(
        APP_TITLE,
        url,
        width=WINDOW_W,
        height=WINDOW_H,
        min_size=(900, 600),
    )
    webview.start()


# --------------------------------------------------------------------------
# 自测（不联网、不开窗口、不写文件）
# --------------------------------------------------------------------------
SAMPLE_CARDS = [
    {"id": "k1", "name": "88mm Flak", "set": "Base", "gen": "1", "type": "Artillery", "nation": "Germany", "cost": 4},
    {"id": "k2", "name": "M4 Sherman", "set": "Base", "gen": "1", "type": "Tank", "nation": "USA", "cost": 3},
    {"id": "k3", "name": "T-34", "set": "Alpine", "gen": "2", "type": "Tank", "nation": "USSR", "cost": 2},
    {"id": "k4", "name": "Sherman Firefly", "set": "Alpine", "gen": "2", "type": "Tank", "nation": "UK", "cost": 5},
    {"id": "k5", "name": "Infantry", "set": "Base", "gen": "1", "type": "Infantry", "nation": "USA", "cost": 1},
]


def _selftest_fail(problems, label, detail=""):
    problems.append("%s %s" % (label, detail))


class _StubServer:
    """自测用的服务器替身：不监听端口、不读卡牌文件。"""

    mounts = default_mounts()
    card_file = None

    @staticmethod
    def cards():
        return []


def _http_once(raw_request):
    """把一段原始 HTTP 请求喂给 KDIYHandler（无 socket），返回原始响应字节。"""
    import io

    pair = (io.BytesIO(raw_request.encode("latin-1")), io.BytesIO())

    class _Handler(KDIYHandler):
        def setup(self):
            self.rfile, self.wfile = pair

        def finish(self):
            pass

    _Handler(pair, ("127.0.0.1", 12345), _StubServer())
    return pair[1].getvalue()


def _http_probe(path, method="GET"):
    raw = "%s %s HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n" % (method, path)
    data = _http_once(raw)
    head, _, body = data.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split(" ")[1]) if lines and " " in lines[0] else 0
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            key, _, value = line.partition(":")
            headers[key.strip().lower()] = value.strip()
    return status, headers, body


def selftest():
    problems = []
    checks = [0]

    def ok(cond, label, detail=""):
        checks[0] += 1
        if not cond:
            _selftest_fail(problems, label, detail)

    cards = [normalize_card(c, i) for i, c in enumerate(SAMPLE_CARDS)]

    # 1. 筛选解析
    f = parse_filters("set=Base&gen=&type=Tank&nation=&cost=")
    ok(f["set"] == "Base" and f["gen"] == "" and f["type"] == "Tank", "parse_filters", f)
    ok(set(f) == set(FILTER_KEYS), "parse_filters keys", sorted(f))

    # 2. 单维/多维筛选
    ok(len(filter_cards(cards, {"set": "Base"})) == 3, "filter set=Base")
    ok(len(filter_cards(cards, {"set": "Base", "type": "Tank"})) == 1, "filter AND")
    ok(len(filter_cards(cards, {"nation": "usa"})) == 2, "filter nation 大小写不敏感")
    ok(len(filter_cards(cards, {})) == 5, "filter 空条件=全量")

    # 3. 费用表达式
    ok(len(filter_cards(cards, {"cost": "3"})) == 1, "cost 精确")
    ok(len(filter_cards(cards, {"cost": "2-4"})) == 3, "cost 区间")
    ok(len(filter_cards(cards, {"cost": "<=2"})) == 2, "cost <=")
    ok(len(filter_cards(cards, {"cost": ">4"})) == 1, "cost >")
    ok(len(filter_cards(cards, {"cost": "1,5"})) == 2, "cost 列表")
    ok(len(filter_cards(cards, {"cost": "abc"})) == 0, "cost 非法值不崩且不命中")

    # 4. /api/cards 响应体
    payload = cards_payload("set=Alpine&cost=>2", cards, source="sample.json")
    ok(payload["count"] == 1 and payload["total"] == 5, "payload count/total", payload["count"])
    ok(payload["filters"]["set"] == "Alpine", "payload filters 回显")
    ok(set(payload["facets"]) == set(FILTER_KEYS), "payload facets 五维")
    ok(
        [o["value"] for o in payload["options"]["set"]] == ["Alpine", "Base"],
        "options 覆盖全量",
        payload["options"]["set"],
    )
    empty = cards_payload("", [])
    ok(empty["count"] == 0 and empty["items"] == [], "空数据可用")

    # 5. 静态路由与越界防护
    path, status = resolve_static("/")
    ok(status == 200 and path and path.name == "shell.html", "根路径 -> shell.html", (path, status))
    path, status = resolve_static("/shell.js")
    ok(status == 200 and path and path.name == "shell.js", "shell.js 可达", (path, status))
    path, status = resolve_static("/../../etc/passwd")
    ok(status in (403, 404) and path is None, "路径越界被拒", status)
    path, status = resolve_static("/mvp/")
    ok(status in (200, 404), "/mvp/ 挂载已注册", status)
    ok(
        any(prefix == "/mvp/" and root == MVP_WEB_DIR for prefix, root in default_mounts()),
        "挂载表含 tools/mvp/web",
    )
    ok(DESKTOP_DIR in [p for _, p in default_mounts()], "挂载表含 desktop/")
    ok(safe_join(DESKTOP_DIR, "../app.py") is None, "safe_join 阻断 ..")

    # 6. 卡牌文件发现不抛错（缺失时返回 None）
    ok(discover_card_file(Path("/nonexistent-kdiy")) is None, "discover_card_file 缺失安全")

    # 6b. HTTP 层（无 socket，直接喂 handler）
    status, headers, body = _http_probe("/")
    ok(status == 200, "GET / 200", status)
    ok(b'id="center"' in body, "GET / 返回 shell.html", body[:40])
    ok(headers.get("content-type", "").startswith("text/html"), "GET / content-type", headers.get("content-type"))
    status, headers, body = _http_probe("/shell.css")
    ok(status == 200 and b".col.collapsed" in body, "GET /shell.css 200 含 collapsed 样式", status)
    status, headers, body = _http_probe("/api/cards?set=&gen=&type=&nation=&cost=")
    ok(status == 200, "/api/cards 200", status)
    payload_http = json.loads(body.decode("utf-8"))
    ok(
        payload_http.get("ok") is True and "count" in payload_http and "items" in payload_http,
        "/api/cards 返回列表与计数",
        sorted(payload_http)[:6],
    )
    ok(
        payload_http.get("filters") == {k: "" for k in FILTER_KEYS},
        "/api/cards 五参数均被解析",
        payload_http.get("filters"),
    )
    status, headers, body = _http_probe("/api/health")
    ok(status == 200 and b'"app": "KDIY"' in body, "/api/health 200", status)
    status, _, _ = _http_probe("/definitely-missing.html")
    ok(status == 404, "缺失静态资源 404", status)
    status, _, body = _http_probe("/../../app.py")
    escaped, _ = resolve_static("/../../app.py")
    ok(
        escaped is not None and escaped.parent == DESKTOP_DIR,
        "越界路径被规整回挂载根内（未逃逸）",
        str(escaped),
    )
    status, _, body = _http_probe("/%2e%2e/%2e%2e/Windows/win.ini")
    ok(status == 404, "编码越界请求不命中外部文件", status)
    status, headers, body = _http_probe("/shell.js", method="HEAD")
    ok(status == 200 and body == b"" and int(headers.get("content-length", "0")) > 0, "HEAD 有长度无 body", status)

    # 7. 前端资产契约
    def read(name):
        target = DESKTOP_DIR / name
        return target.read_text(encoding="utf-8") if target.is_file() else ""

    shell_html = read("shell.html")
    shell_css = read("shell.css")
    shell_js = read("shell.js")
    mode_js = read("mode_cards.js")

    for ident in ("left", "center", "right"):
        ok(('id="%s"' % ident) in shell_html, "shell.html 含 #%s" % ident)
    for mode in ("cards", "deck", "diy"):
        ok(('data-mode="%s"' % mode) in shell_html, "shell.html 含 data-mode=%s" % mode)
    ok("collapsed" in shell_js, "shell.js 实现 collapsed 切换")
    ok("collapsed" in shell_css, "shell.css 有 collapsed 样式")
    ok("location.reload" not in shell_js, "shell.js 模式切换不刷新页")
    ok("/api/cards" in mode_js, "mode_cards.js 调 /api/cards")
    for key in UI_FILTER_KEYS:
        ok(("'%s'" % key) in mode_js or ('"%s"' % key) in mode_js, "mode_cards.js 覆盖筛选键 %s" % key)
    ok("registerMode" in shell_js and "registerMode" in mode_js, "模式注册机制打通")

    # 8. 窗口参数
    ok(APP_TITLE == "KDIY", "窗口标题 KDIY")
    ok((WINDOW_W, WINDOW_H) == (1200, 800), "窗口尺寸 1200x800")

    if problems:
        print("SELFTEST FAIL (%d/%d)" % (len(problems), checks[0]))
        for item in problems:
            print("  - " + item)
        return 1
    print("SELFTEST OK (%d checks)" % checks[0])
    return 0


# --------------------------------------------------------------------------
# 入口
# --------------------------------------------------------------------------
def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="kdi-desktop",
        description="KDIY 桌面壳：pywebview 窗口 + 内置 HTTP（desktop/ 与 tools/mvp/web/）",
    )
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=int(os.environ.get("KDIY_PORT", "0")),
                        help="端口，0=自动分配（默认）")
    parser.add_argument("--data", default=None, help="卡牌 JSON 路径（默认自动发现）")
    parser.add_argument("--no-gui", action="store_true", help="只起 HTTP 服务，不开窗口")
    parser.add_argument("--selftest", action="store_true", help="运行纯逻辑自测后退出")
    parser.add_argument("--version", action="version", version="kdi-desktop %s" % VERSION)
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()

    server, url = create_server(args.host, args.port, card_file=args.data)
    print("[KDIY] %s" % url)
    print("[KDIY] desktop=%s" % DESKTOP_DIR)
    print("[KDIY] mvp=%s%s" % (MVP_WEB_DIR, "" if MVP_WEB_DIR.is_dir() else " (缺失，未挂载到内容)"))

    thread = threading.Thread(target=server.serve_forever, name="kdi-http", daemon=True)
    thread.start()
    _write_service_pid()

    try:
        if args.no_gui:
            print("[KDIY] HTTP 运行中，Ctrl+C 退出")
            while thread.is_alive():
                thread.join(0.5)
        elif not has_pywebview():
            # 缺依赖不再静默降级为 HTTP-only：走 finally 停服务后返回非 0
            print(desktop_requirement_hint(), file=sys.stderr)
            return 3
        else:
            run_gui(url)
    except KeyboardInterrupt:
        print("[KDIY] 收到中断，退出")
    finally:
        _clear_service_pid()
        server.shutdown()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
