# -*- coding: utf-8 -*-
"""KDIY 卡牌分析公共件：路径、版本、目录读取。

归属：KDIY 自己的分析层（不依赖 CZLH）。
只读官方库与已有 sim/mvp 模块；写入只落在 KDIY 的 platform/local 与 desktop/data。
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # KDIY 根
MVP = ROOT / "tools" / "mvp"
SIM = ROOT / "tools" / "sim"
DECK_RULES = ROOT / "tools" / "deck_rules"
PROVENANCE = ROOT / "tools" / "provenance"
LOCAL = ROOT / "platform" / "local"
DESKTOP_DATA = ROOT / "desktop" / "data"

for _path in (MVP, SIM, DECK_RULES, PROVENANCE, ROOT / "tools"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

_CATALOG = None
_META_CACHE = None
_SIM_VERSION = None
_ANALYSIS_VERSION = None
_FACTS_CACHE = {}
_TEXT_SHA_CACHE = {}


def load_catalog():
    """单例 Catalog（只读官方库 + release/profile）。"""
    global _CATALOG
    if _CATALOG is None:
        from engine import Catalog
        _CATALOG = Catalog()
    return _CATALOG


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_text(text):
    return sha256_bytes(str(text or "").encode("utf-8"))


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def atomic_write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def card_facts(catalog, card_id):
    """一张卡的官方只读事实（含攻防/行动费/属性）。"""
    key = str(card_id)
    if key in _FACTS_CACHE:
        return dict(_FACTS_CACHE[key])
    card = catalog.cards[card_id]
    details = catalog.official_details(card_id)
    facts = {
        "card_id": card_id,
        "name": card.get("name"),
        "type": card.get("type"),
        "nation": card.get("faction") or card.get("nation") or "",
        "cost": card.get("cost"),
        "operation_cost": details.get("operation_cost"),
        "attack": details.get("attack"),
        "defense": details.get("defense"),
        "attributes": list(details.get("attributes") or []),
        "text": card.get("effect") or "",
    }
    _FACTS_CACHE[key] = dict(facts)
    return facts


def card_text_sha(catalog, card_id):
    key = str(card_id)
    if key in _TEXT_SHA_CACHE:
        return _TEXT_SHA_CACHE[key]
    facts = card_facts(catalog, card_id)
    material = [facts.get("text"), facts.get("type"), facts.get("cost"),
                facts.get("attack"), facts.get("defense"),
                facts.get("operation_cost"), facts.get("attributes")]
    value = sha256_text(json.dumps(material, ensure_ascii=False, sort_keys=True))
    _TEXT_SHA_CACHE[key] = value
    return value


def sim_version():
    """模拟器/模板版本：模板源 + 执行器源码的哈希（任一处变，测评即需复核）。"""
    global _SIM_VERSION
    if _SIM_VERSION is not None:
        return _SIM_VERSION
    parts = []
    paths = [ROOT / rel for rel in
             ("tools/sim/effect_lang.py", "tools/sim/match_session.py",
              "tools/sim/actions.py", "tools/sim/effect_registry.py")]
    paths.extend(sorted((ROOT / "tools/sim").glob("effects_*.py")))
    for path in paths:
        try:
            parts.append(str(path.relative_to(ROOT)).encode("utf-8"))
            parts.append(path.read_bytes())
        except OSError:
            parts.append(str(path).encode("utf-8"))
    _SIM_VERSION = sha256_bytes(b"".join(parts))
    return _SIM_VERSION


def analysis_version():
    """分析层版本：探针/编译脚本一变，旧的实测/模板结论就需要重跑（不静默沿用）。"""
    global _ANALYSIS_VERSION
    if _ANALYSIS_VERSION is not None:
        return _ANALYSIS_VERSION
    parts = []
    for rel in ("tools/card_analysis/probe.py", "tools/card_analysis/compile.py",
                "tools/card_analysis/common.py", "tools/card_analysis/deck_service.py"):
        path = ROOT / rel
        try:
            parts.append(path.read_bytes())
        except OSError:
            parts.append(rel.encode("utf-8"))
    _ANALYSIS_VERSION = sha256_bytes(b"".join(parts))
    return _ANALYSIS_VERSION


def card_meta_index():
    """desktop 卡索引（id → name/set/type/nation/cost），只读。"""
    global _META_CACHE
    if _META_CACHE is not None:
        return _META_CACHE
    data = read_json(DESKTOP_DATA / "cards-index.json", {})
    items = data.get("items") if isinstance(data, dict) else []
    _META_CACHE = {str(item.get("id")): item for item in items or [] if item.get("id")}
    return _META_CACHE


def card_image_base():
    data = read_json(DESKTOP_DATA / "cards-images.json", {})
    return data if isinstance(data, dict) else {}
