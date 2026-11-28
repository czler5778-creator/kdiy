# -*- coding: utf-8 -*-
"""W67 预置：把官方公告里的 6 条英文新句应用到 219 release 的**派生副本**（暂存，不启用）。

为什么暂存：
  · 官方 release id 是身份标识，直接改 `data/provenance/releases/` 会破坏可追溯性；
  · 所有者尚未决定「官方 EN 快照」还是「授权受控派生 release」。
所以本工具只生成 `artifacts/sim/full-pool-20261016/derived-219-en-staging.json`（带 provenance），
并逐字段验证「相对官方 219 只差 6 条 en-EN」，不写入 releases 目录、不改 consumer/DB/profile。

启用步骤（需所有者批准，工具不会自动执行）：
  1. 把暂存文件复制为 `data/provenance/releases/<derived_id>.json`，在 provenance 注明派生依据；
  2. `upgrade_release.py --release <derived_id> --apply --refresh-backup`（真实重建 DB/上下文/规则/绑定）；
  3. 用 `patch_diff_218_219.py` 同口径核对 23 字段（17 中文/数值＋6 英文）；
  4. 两尺 1553/0/0、CKB G1–G6、kit 8/8 复验；若不通过则 `--rollback 219` 回退。
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data/provenance/releases/8f2b24729a7060eba3fc2b607c8e28bcd79da387186ac70690cd1b174192aa61.json"
STAGING = ROOT / "artifacts/sim/full-pool-20261016/derived-219-en-staging.json"
ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/derived-219-en-verification.json"
DOC = ROOT / "docs/tasks/2026-10-25-W67英文修订预置-418.md"
SOURCES = {
    "steam_api": "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=544810&count=10&maxlength=0&format=json",
    "cn_mirror": "https://news.17173.com/content/10162026/040118196.shtml",
    "owner_bilibili": "https://www.bilibili.com/opus/1259014725952339990",
}
# 官方公告英文旧/新句（New 侧写入派生副本；待所有者用官方客户端英文核对）
CORRECTIONS = {
    "3_panzergrenadier": ("Blitz. Gets +1+1 after you operate a German unit.",
                          "Blitz. Gets +1+1 after you operate another German unit."),
    "yokosuka_e14y": ("Blitz, Intel 2. Deployment: Forecast. Draw a card if you have 0 kredits.",
                      "Blitz, Intel 2. Deployment: Forecast."),
    "cruiser_scouts": ("Pin a unit and Forecast. Also Intel 3 if you have 0 kredits",
                       "Intel 3. Pin a unit and Forecast."),
    "tactical_retreat": ("When a friendly unit is attacked, send it to hand before damage.",
                         "Retreat a friendly German unit with cost 4 or less. Add a copy to hand."),
    "surprise_engagement": ("Costs 2 less if Rain was played this turn. Destroy a random enemy unit. "
                            "Draw the top unit of your deck.",
                            "Costs 3 less if Rain was played this turn. Destroy a random enemy unit. "
                            "Draw the top unit of your deck."),
    "3rd_carpathian": ("Guard. Deployment: Convert a friendly unit into 24th UŁAN.",
                       "Guard. Deployment: Convert a friendly unit into IRON DIVISION."),
}
PROTECTED_ZH_FIELDS = {  # 219 已应用的 17 个中文/数值叶子字段（派生不得改动）
    "2nd_west_africa": ["/json/kredits", "/json/defense"],
    "238th_regiment": ["/json/defense"],
    "special_attack": ["/json/kredits"],
    "tupolev_tu2": ["/json/kredits", "/json/defense"],
    "raaf_lightning_f4": ["/json/defense"],
    "tactical_retreat": ["/json/type", "/json/text/zh-Hans"],
    "16th_rifles": ["/json/attributes/1"],
    "3rd_carpathian": ["/json/attack", "/json/text/zh-Hans"],
    "cruiser_scouts": ["/json/kredits", "/json/text/zh-Hans"],
    "3_panzergrenadier": ["/json/text/zh-Hans"],
    "yokosuka_e14y": ["/json/text/zh-Hans"],
    "surprise_engagement": ["/json/text/zh-Hans"],
}


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _flat(node, prefix=""):
    out = {}
    if isinstance(node, dict):
        for key, value in node.items():
            out.update(_flat(value, prefix + "/" + str(key)))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            out.update(_flat(value, prefix + "/" + str(index)))
    else:
        out[prefix] = node
    return out


def build():
    base_raw = BASE.read_bytes()
    base = json.loads(base_raw.decode("utf-8"))
    derived = json.loads(json.dumps(base))       # 深拷贝，不改 base 变量
    problems = []
    old_actual = {}
    for card_id, (old_text, new_text) in CORRECTIONS.items():
        card = derived["cards"].get(card_id)
        if card is None:
            problems.append("派生缺卡：%s" % card_id)
            continue
        text = card.setdefault("json", {}).setdefault("text", {})
        actual = text.get("en-EN")
        old_actual[card_id] = actual
        if actual == new_text:
            problems.append("%s 的 en-EN 已是官方新句，无需修正（公告与客户端文本需复核）" % card_id)
        text["en-EN"] = new_text
    derived["source"] = (base.get("source", "") +
                         " ; 派生（W67 预置，未启用）：6 条 en-EN 按官方 2026-10 公告英文新句修正；"
                         "中文 zh-Hans 与数值沿用官方 219 快照的人工补丁")
    derived["provenance"] = {
        "kind": "derived-release-staging",
        "base_release_id": BASE.stem,
        "base_sha256": hashlib.sha256(base_raw).hexdigest(),
        "base_game_version": base.get("game_version"),
        "corrections": {card_id: {"field": "json/text/en-EN", "old": old, "new": new}
                        for card_id, (old, new) in CORRECTIONS.items()},
        "sources": SOURCES,
        "owner_approval_required": True,
        "note": "英文新句取自官方公告；正式启用前需所有者用官方客户端英文核对，并按启用步骤重建复验",
    }
    payload = json.dumps(derived, ensure_ascii=False, indent=1) + "\n"
    derived_id = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    STAGING.write_text(payload, encoding="utf-8")
    # 验证：相对官方 219 只允许 6 条 en-EN 差异
    base_cards = base["cards"]
    derived_cards = json.loads(STAGING.read_text(encoding="utf-8"))["cards"]
    changed = {}
    for card_id in sorted(set(base_cards) | set(derived_cards)):
        fa, fb = _flat(base_cards.get(card_id, {})), _flat(derived_cards.get(card_id, {}))
        diffs = {path: {"old": fa.get(path), "new": fb.get(path)}
                 for path in sorted(set(fa) | set(fb)) if fa.get(path) != fb.get(path)}
        if diffs:
            changed[card_id] = diffs
    expected = {card_id: {"/json/text/en-EN": {"old": old_actual.get(card_id), "new": new}}
                for card_id, (old, new) in CORRECTIONS.items()}
    only_en = set(changed) == set(expected) and all(
        set(changed[card_id]) == {"/json/text/en-EN"} for card_id in changed)
    values_ok = all(changed[card_id]["/json/text/en-EN"]["new"] == CORRECTIONS[card_id][1]
                    for card_id in changed) if only_en else False
    if not only_en:
        problems.append("派生相对官方的差异不止 6 条 en-EN：%s" % sorted(changed))
    if not values_ok:
        problems.append("派生 en-EN 值与公告新句不一致")
    # 受保护的中文/数值字段必须保持官方 219 值
    protected_ok = {}
    for card_id, paths in PROTECTED_ZH_FIELDS.items():
        fb = _flat(derived_cards.get(card_id, {}))
        f219 = _flat(base_cards.get(card_id, {}))
        protected_ok[card_id] = all(fb.get(path) == f219.get(path) for path in paths)
    if not all(protected_ok.values()):
        problems.append("受保护的中文/数值字段被改动：%s"
                        % [card for card, ok in protected_ok.items() if not ok])
    consumer = json.loads((ROOT / "data/provenance/consumer.json").read_text(encoding="utf-8"))
    report = {
        "result": "PASS" if not problems else "FAIL",
        "task": "W67-derived-en-staging", "round": 418,
        "staging_path": str(STAGING.relative_to(ROOT)),
        "staging_sha256": _sha(STAGING),
        "derived_id": derived_id,
        "base": {"release_id": BASE.stem, "sha256": hashlib.sha256(base_raw).hexdigest(),
                 "game_version": base.get("game_version"),
                 "sha_unchanged": _sha(BASE) == hashlib.sha256(base_raw).hexdigest()},
        "corrections": {card_id: {"old_actual": old_actual.get(card_id),
                                  "announcement_old": CORRECTIONS[card_id][0],
                                  "new": CORRECTIONS[card_id][1]}
                        for card_id in CORRECTIONS},
        "diff_vs_official_219": changed,
        "diff_only_six_en_fields": only_en,
        "en_values_match_announcement": values_ok,
        "protected_zh_numeric_fields_unchanged": protected_ok,
        "field_count": {"zh_numeric_applied_219": 17, "en_corrected_in_staging": 6,
                        "total_register_scope": 23},
        "activation": {
            "status": "staged_not_activated",
            "owner_approval_required": True,
            "steps": ["复制暂存文件为 data/provenance/releases/<derived_id>.json（保留 provenance）",
                      "upgrade_release.py --release <derived_id> --apply --refresh-backup",
                      "patch_diff_218_219.py 同口径核对 23 字段",
                      "两尺 1553/0/0、CKB G1–G6、kit 8/8；失败则 --rollback 219"],
        },
        "consumer_now": {"release": consumer.get("release"),
                         "game_version": consumer.get("game_version")},
        "safety": {"wrote_releases_dir": False, "changed_consumer": False,
                   "changed_db_or_profile": False},
        "problems": problems,
        "limits": ["英文新句来自官方公告；正式启用前需所有者用官方客户端英文核对",
                   "暂存文件不在 data/provenance/releases/，不会影响当前 219 绑定"],
    }
    ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 2026-10-25 W67 英文修订预置（轮 418，暂存未启用）", "",
             "> 生成：`tools/card_data/stage_en_correction.py`。只写暂存文件，不启用、不改绑定。", "",
             "## 结果：**%s**" % report["result"], "",
             "- 派生 id：`%s`（暂存 `%s`）" % (derived_id[:16], report["staging_path"]),
             "- 相对官方 219：**只差 6 条 en-EN**；中文/数值 17 字段保持原值；合计 23 字段＝登记口径。",
             "- 当前 consumer 仍是官方 `%s`（%s）：未启用派生。" % (
                 consumer.get("release", "")[:12], consumer.get("game_version")), "",
             "## 6 条英文修正", "",
             "| 卡 | 新句（官方公告） |", "|---|---|"]
    for card_id, (old, new) in CORRECTIONS.items():
        lines.append("| `%s` | %s |" % (card_id, new))
    lines += ["", "## 启用步骤（需所有者批准；工具不会自动执行）", ""]
    lines += ["1. %s" % step for step in report["activation"]["steps"]]
    lines += ["", "## 安全与限制", "",
              "- 只写 `artifacts/sim/full-pool-20261016/derived-219-en-staging.json`；未写 releases/、未改 consumer/DB/profile。",
              "- %s" % report["limits"][0],
              "- %s" % report["limits"][1]]
    if report["problems"]:
        lines += ["", "## 问题", ""] + ["- %s" % item for item in report["problems"]]
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def run_all(write=True):
    return build()


if __name__ == "__main__":
    result = build()
    print(json.dumps({"result": result["result"], "derived_id": result["derived_id"][:16],
                      "diff_only_six_en_fields": result["diff_only_six_en_fields"],
                      "problems": result["problems"]}, ensure_ascii=False, indent=1))
    raise SystemExit(0 if result["result"] == "PASS" else 1)
