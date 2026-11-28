# -*- coding: utf-8 -*-
"""为 219 准备**派生文本快照**（供机制语义层/知识库重建用）。

背景（`upgrade_release.knowledge_layer_status(219)`）：
  机制语义层 `card_semantics.build()` 需要该期的在线卡表快照（EN/ZH 按 SHA 固定），
  官方 GraphQL 在补丁上线当天重抓仍是 218 前数据 ⇒ 219 没有**官方重抓快照**。
  219 release 候选（`8f2b…`）本身是「218＋2026-10 补丁说明/前后对比图」派生的，
  其文本就是 219 候选文本（牌文仅改 zh-Hans）。

本工具把该候选快照转成 `card_semantics` 需要的在线卡表形状，**明确标注为派生**：
  · EN：取 218 在线快照 ∖ 用 219 release 的 en-EN 覆盖（补丁只改中文，EN 不变）；
  · ZH：用 219 release 的 zh-Hans 全量重写（12 张改动生效）；
  · 写 `artifacts/client/online-cards/online-cards-<sha>.json` / `online-cards-zh-<sha>.json`；
  · 写 `data/mechanics/text-sources-additions.json`（`card_semantics.text_sources` 的通用扩展入口）。
`provenance='derived_from_release_candidate'`——不是官方在线抓取，任何使用处都必须如实说明。
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "provenance"))

TARGET_VERSION = 219
# 轮 419（所有者 2026-10-25 B 路线）：文本来源从官方 219 基线换成**派生 219**
# （`1af6add9…`，与官方 `8f2b…` 只差 6 条 en-EN，按官方公告落定、客户端未核）。
# 换绑后 EN 侧自然带上那 6 条新句，知识层（语义/库/CKB）与引擎读到的是同一份文本。
RELEASE = "1af6add9e872f0e78a2eda73e66da16df980d69fbceb13801f65c9c51aca1583"
BASE_218_EN = "f9b56861c741"
ONLINE = ROOT / "artifacts" / "client" / "online-cards"
ADDITIONS = ROOT / "data" / "mechanics" / "text-sources-additions.json"
RECEIPT = ROOT / "artifacts" / "mechanics" / "text-sources-219.json"


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()[:12]


def _load_online(name):
    return json.loads((ONLINE / name).read_text(encoding="utf-8"))


def _wrap(cards_by_id):
    """在线快照形状：[{'json': {...}}]（build/load 会取 .json 或原对象）。"""
    out = []
    for cid in sorted(cards_by_id):
        row = cards_by_id[cid]
        out.append({"json": {"id": cid, "text": {"en-EN": row.get("en"),
                                                 "zh-Hans": row.get("zh")},
                             "title": {"en-EN": row.get("name_en"), "zh-Hans": row.get("name_zh")},
                             "type": row.get("type"), "attributes": row.get("attributes") or [],
                             "faction": row.get("faction"), "rarity": row.get("rarity"),
                             "kredits": row.get("kredits")}})
    return out


def build():
    import store
    release = store.load(store.DEFAULT / "releases", RELEASE)
    cards = release["cards"]
    en = {}
    zh = {}
    for cid, node in cards.items():
        body = node.get("json", node)
        texts = body.get("text") or {}
        meta = {"type": body.get("type"), "attributes": list(body.get("attributes") or []),
                "faction": body.get("faction"), "rarity": body.get("rarity"),
                "kredits": body.get("kredits"),
                "name_en": (body.get("title") or {}).get("en-EN"),
                "name_zh": (body.get("title") or {}).get("zh-Hans")}
        en[cid] = dict(meta, en=texts.get("en-EN") or "", zh="")
        zh[cid] = dict(meta, en="", zh=texts.get("zh-Hans") or "")
    en_payload = _wrap(en)
    zh_payload = _wrap(zh)
    raw_en = json.dumps(en_payload, ensure_ascii=False, sort_keys=True).encode()
    raw_zh = json.dumps(zh_payload, ensure_ascii=False, sort_keys=True).encode()
    en_sha, zh_sha = _sha(raw_en), _sha(raw_zh)
    (ONLINE / ("online-cards-%s.json" % en_sha)).write_bytes(raw_en)
    (ONLINE / ("online-cards-zh-%s.json" % zh_sha)).write_bytes(raw_zh)
    additions = {}
    if ADDITIONS.exists():
        additions = json.loads(ADDITIONS.read_text(encoding="utf-8"))
    additions[str(TARGET_VERSION)] = {
        "sources": [en_sha, zh_sha],
        "provenance": "derived_from_release_candidate",
        "release": RELEASE,
        "note": ("由 219 release 候选转换（218 在线快照文本 + 2026-10 补丁 zh-Hans"
                 "；轮 419 起来源换成派生 219，EN 含 6 条按官方公告落定的修订句）——"
                 "**不是官方在线卡表重抓**；官方 GraphQL 补丁当日重抓仍为 pre-219；"
                 "6 条英文以公告为准、客户端未核。"),
    }
    ADDITIONS.parent.mkdir(parents=True, exist_ok=True)
    ADDITIONS.write_text(json.dumps(additions, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8")
    receipt = {"schema": 1, "version": TARGET_VERSION, "release": RELEASE,
               "en_sha": en_sha, "zh_sha": zh_sha,
               "files": ["artifacts/client/online-cards/online-cards-%s.json" % en_sha,
                         "artifacts/client/online-cards/online-cards-zh-%s.json" % zh_sha],
               "provenance": "derived_from_release_candidate",
               "note": additions[str(TARGET_VERSION)]["note"],
               "changed_cards_zh": sorted(
                   cid for cid, node in cards.items()
                   if (node.get("json") or node).get("text", {}).get("zh-Hans")
                   != _base_text(cid)),
               }
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
    return receipt


def _base_text(cid):
    """218 在线快照里的 zh 文本（用于列出改动卡）。"""
    try:
        data = _load_online("online-cards-zh-%s.json" % _zh218_sha())
        for entry in data:
            body = entry.get("json", entry)
            if body.get("id") == cid:
                return (body.get("text") or {}).get("zh-Hans") or ""
    except Exception:                                    # noqa: BLE001
        return None
    return None


def _zh218_sha():
    import card_semantics
    pair = card_semantics.TEXT_SOURCES.get(218)
    return pair[1] if pair else None


if __name__ == "__main__":
    receipt = build()
    print(json.dumps({k: receipt[k] for k in ("version", "en_sha", "zh_sha",
                                              "provenance")}, ensure_ascii=False))
    print("changed cards zh:", len(receipt["changed_cards_zh"]), receipt["changed_cards_zh"][:6])
