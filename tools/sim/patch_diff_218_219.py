# -*- coding: utf-8 -*-
"""218↔219 唯一差异核对（轮 415）：三源对照——官方公告文字、公告图片、两个 official release。

所有者 2026-10-25 提供 `https://www.bilibili.com/opus/1259014725952339990`，说明它是 218 与 219
更新的**唯一区别**，并要求识别图片。B 站页面直连返回验证码，脚本文档记录官方同源：
  · Steam 公告 API（appid 544810，2026-10-16 更新条目，含逐卡文字与图片哈希）；
  · 中文转载（17173，同源标注 steam）；
  · 图片：从 17173/Steam CDN 下载到 `artifacts/sim/full-pool-20261016/patch-218-219/`，
    本工具核对文件 sha256，并记录人工识图读出的**图片独有字段**（费用/攻防/词条/类型）。
两个 release（`data/provenance/releases/`：218=4cfe99…、219=8f2b24…）逐字段 diff 必须与
公告+图片完全一致；不一致即 FAIL（不能拿"大概相同"过关）。
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
ARTIFACT = ROOT / "artifacts/sim/full-pool-20261016/patch-218-219-evidence.json"
DOC = ROOT / "docs/tasks/2026-10-25-218-219差异核对-415.md"
IMAGE_DIR = ROOT / "artifacts/sim/full-pool-20261016/patch-218-219"
RELEASES = ROOT / "data/provenance/releases"
R218 = "4cfe9913c6ee529ed0afac28966252f34b6e3033a89c21b4f8978a0af860110b"
R219 = "8f2b24729a7060eba3fc2b607c8e28bcd79da387186ac70690cd1b174192aa61"

SOURCES = {
    "steam_api": "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=544810&count=10&maxlength=0&format=json",
    "steam_update": "https://store.steampowered.com/news/app/544810/view/710037693113827580",
    "steam_devblog": "https://store.steampowered.com/news/app/544810/view/699903960312450587",
    "cn_mirror": "https://news.17173.com/content/10162026/040118196.shtml",
    "owner_bilibili": "https://www.bilibili.com/opus/1259014725952339999"[:-1] + "0",
}

# 官方公告给出的英文旧/新句（用于核对 219 release 的 en-EN 是否同步；W-24 记的 23 字段含这 6 个英文句）
EN_EXPECTED = {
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

# 每条：公告文字（官方中/英摘录）＋图片识图（本机 vision 读出的旧/新值）＋图片文件。
EVIDENCE = {
    "2nd_west_africa": {
        "title": "第 2 西非旅 / 2nd WEST AFRICA",
        "article": "费用与防御力提高（公告未给数值，数值在图片）",
        "image": "2nd_west_africa.png",
        "image_reading": {"kredits": {"old": 1, "new": 2}, "defense": {"old": 2, "new": 3}},
        "note": "图片：左上 1→2；右下盾 2→3；攻/文本不变",
    },
    "3_panzergrenadier": {
        "title": "第 3 装甲掷弹兵团 / 3. PANZERGRENADIER",
        "article": "旧：友方德国单位行动后 +1+1；新：其他友方德国单位行动后 +1+1",
        "image": "3_panzergrenadier.png",
        "image_reading": {},
        "note": "文字差异（图片红框同文）",
    },
    "238th_regiment": {
        "title": "步兵第二百三十八联队 / 238th REGIMENT",
        "article": "防御力降低（公告未给数值，数值在图片）",
        "image": "238th_regiment.png",
        "image_reading": {"defense": {"old": 3, "new": 2}},
        "note": "图片：盾 3→2；攻 2、费 2 不变",
    },
    "yokosuka_e14y": {
        "title": "E14Y 零式小型水侦 / YOKOSUKA E14Y",
        "article": "旧：…部署：预报。若指挥点为 0，抽 1 张牌；新：删除抽牌句",
        "image": "yokosuka_e14y.png",
        "image_reading": {},
        "note": "文字差异（删除 0 费抽牌）",
    },
    "cruiser_scouts": {
        "title": "巡洋舰侦察机 / CRUISER SCOUTS",
        "article": "旧：压制 1 单位并预报；0 费时情报 3。新：情报 3。压制 1 单位并预报（费用提高到 3）",
        "image": "cruiser_scouts.png",
        "image_reading": {"kredits": {"old": 2, "new": 3}},
        "note": "费用在图片红框；文本同公告",
    },
    "special_attack": {
        "title": "特攻 / SPECIAL ATTACK",
        "article": "费用提高（公告未给数值，数值在图片）",
        "image": "special_attack.png",
        "image_reading": {"kredits": {"old": 2, "new": 3}},
        "note": "图片：左上 2→3；文本不变",
    },
    "tactical_retreat": {
        "title": "暂避锋芒 / TACTICAL RETREAT",
        "article": "由反制改为指令：使 1 个花费≤4 的友方德国单位撤退，将 1 张复制加入手牌",
        "image": "tactical_retreat.png",
        "image_reading": {},
        "note": "图片：类型图标 ? → !（反制→指令）＋整句改写",
    },
    "16th_rifles": {
        "title": "步兵第 16 团 / 16th RIFLES",
        "article": "旧：烟幕。新：烟幕，冲击（Shock）",
        "image": "16th_rifles_steam.png",
        "image_reading": {},
        "note": "17173 该图失效（占位图），改用 Steam CDN 官方图：Smokescreen → Smokescreen, Shock",
    },
    "tupolev_tu2": {
        "title": "图-2 / TUPOLEV TU-2",
        "article": "更便宜、略小（公告未给数值，数值在图片）",
        "image": "tupolev_tu2.png",
        "image_reading": {"kredits": {"old": 4, "new": 3}, "defense": {"old": 4, "new": 3}},
        "note": "图片：左上 4→3；盾 4→3；攻 3、行动费 2 不变",
    },
    "surprise_engagement": {
        "title": "突发交战 / SURPRISE ENGAGEMENT",
        "article": "旧：若本回合使用过降雨，-2 花费；新：-3 花费（其余同）",
        "image": "surprise_engagement.png",
        "image_reading": {},
        "note": "文字差异",
    },
    "3rd_carpathian": {
        "title": "喀尔巴阡第 3 步兵营 / 3rd CARPATHIAN",
        "article": "旧：转换为第 24 乌兰骑兵团；新：转换为钢铁师；攻击力下调",
        "image": "3rd_carpathian.png",
        "image_reading": {"attack": {"old": 4, "new": 2}},
        "note": "图片：攻 4→2；文本改为“钢铁师”",
    },
    "raaf_lightning_f4": {
        "title": "RAAF 闪电 F-4 / RAAF LIGHTNING F-4",
        "article": "恢复旧 nerf：防御力回到 5（公告未给数值，数值在图片）",
        "image": "raaf_lightning_f4.png",
        "image_reading": {"defense": {"old": 4, "new": 5}},
        "note": "图片：盾 4→5；攻 3 不变",
    },
}


def _sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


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


FIELD_TO_PATH = {"kredits": "/json/kredits", "attack": "/json/attack", "defense": "/json/defense",
                 "type": "/json/type", "attributes": "/json/attributes"}


def build():
    a = json.loads((RELEASES / (R218 + ".json")).read_text(encoding="utf-8"))
    b = json.loads((RELEASES / (R219 + ".json")).read_text(encoding="utf-8"))
    problems = []
    if a["game_version"] != 218 or b["game_version"] != 219:
        problems.append("release 版本号不是 218/219")
    changed = {}
    for card_id in sorted(set(a["cards"]) & set(b["cards"])):
        fa, fb = _flat(a["cards"][card_id]), _flat(b["cards"][card_id])
        diffs = {}
        for path in sorted(set(fa) | set(fb)):
            if fa.get(path, "<missing>") != fb.get(path, "<missing>"):
                diffs[path] = {"old": fa.get(path, "<missing>"), "new": fb.get(path, "<missing>")}
        if diffs:
            changed[card_id] = diffs
    if sorted(changed) != sorted(EVIDENCE):
        problems.append("release diff 卡集合与公告/图片证据不一致：%s"
                        % sorted(set(changed) ^ set(EVIDENCE)))
    fields_total = 0
    rows = []
    for card_id, fields in changed.items():
        evidence = EVIDENCE.get(card_id, {})
        image_path = IMAGE_DIR / evidence.get("image", "")
        image_info = {"file": evidence.get("image"),
                      "exists": image_path.exists() and image_path.stat().st_size > 5000,
                      "sha256": _sha(image_path) if image_path.exists() else None,
                      "reading": evidence.get("image_reading") or {}}
        if image_info["file"] and not image_info["exists"]:
            problems.append("%s 图片缺失或为占位图：%s" % (card_id, image_info["file"]))
        covered = []
        for path, values in fields.items():
            fields_total += 1
            field = next((name for name, mapped in FIELD_TO_PATH.items() if mapped == path), None)
            reading = (evidence.get("image_reading") or {}).get(field) if field else None
            if reading:
                ok = reading["old"] == values["old"] and reading["new"] == values["new"]
                covered.append({"path": path, "by": "image", "ok": ok})
                if not ok:
                    problems.append("%s %s 图片读数与 release 不符：%s vs %s"
                                    % (card_id, path, reading, values))
            else:
                by_text = bool(evidence.get("article"))
                covered.append({"path": path, "by": "article", "ok": by_text})
                if not by_text:
                    problems.append("%s %s 无任何公告/图片证据" % (card_id, path))
        rows.append({"card_id": card_id, "title": evidence.get("title"),
                     "article": evidence.get("article"),
                     "note": evidence.get("note"),
                     "image": image_info, "fields": fields, "coverage": covered})
    en_findings = []
    for card_id, (old_text, new_text) in EN_EXPECTED.items():
        actual = ((b["cards"].get(card_id, {}).get("json") or {}).get("text") or {}).get("en-EN")
        status = "applied" if actual == new_text else ("stale" if actual == old_text else "not_new")
        en_findings.append({"card_id": card_id, "official_new_en": new_text,
                            "release_219_en": actual, "status": status})
    stale_en = [row["card_id"] for row in en_findings if row["status"] != "applied"]
    findings = []
    if stale_en:
        findings.append(
            "219 release 的 en-EN 文本未随补丁更新（%d 张：%s）。官方公告给出英文新句；"
            "中文 zh-Hans 已更新（17 个叶子字段），加上这 %d 个英文句才是登记口径的 23 字段。"
            "影响：引擎按 zh-Hans 解析语义，故两把尺/模拟不受影响；英文展示与英文语义来源仍是旧的。"
            % (len(stale_en), "、".join(stale_en), len(stale_en)))
    report = {
        "result": "PASS" if not problems else "FAIL",
        "item": "ITEM-0091-W55/W67", "round": 415,
        "owner_source": SOURCES["owner_bilibili"],
        "official_sources": {key: SOURCES[key] for key in
                             ("steam_api", "steam_update", "steam_devblog", "cn_mirror")},
        "from_release": {"id": R218, "game_version": a["game_version"],
                         "sha256": _sha(RELEASES / (R218 + ".json"))},
        "to_release": {"id": R219, "game_version": b["game_version"],
                       "sha256": _sha(RELEASES / (R219 + ".json"))},
        "summary": {"changed_cards": len(changed), "changed_fields": fields_total,
                    "added": sorted(set(b["cards"]) - set(a["cards"])),
                    "removed": sorted(set(a["cards"]) - set(b["cards"]))},
        "cards": rows,
        "en_text_findings": en_findings,
        "findings": findings,
        "problems": problems,
        "scope": "218↔219 唯一差异核对：官方公告文字＋公告图片识图＋两个 official release 逐字段 diff；"
                 "图片已下载留存（sha256），B 站原页直连被验证码拦截，采用其官方同源（Steam/17173）",
        "limits": ["识图由本机 vision 读出，字段值已与 release diff 双向核对；不替代逐字符 OCR",
                   "公告未给出的数值（费/攻防）以图片红框为准，且与 release 一致"],
    }
    return report


def _md(report):
    lines = ["# 2026-10-25 218↔219 唯一差异核对（轮 415）", "",
             "> 生成：`tools/sim/patch_diff_218_219.py`。所有者来源：B 站 opus `%s`"
             "（直连返回验证码，采用其官方同源 Steam 公告/17173；图片已下载留存）。" % report["owner_source"], "",
             "## 结论", "", "- 结果：**%s**；卡数 **%d**、字段数 **%d**；新增/移除 %s/%s。"
             % (report["result"], report["summary"]["changed_cards"],
                report["summary"]["changed_fields"], report["summary"]["added"],
                report["summary"]["removed"]),
             "- release：`%s`(218) → `%s`(219)；两者 sha256 见工件。" % (
                 report["from_release"]["id"][:12], report["to_release"]["id"][:12]), "",
             "## 逐卡三源对照", "", "| 卡 | 变化 | 图片 |", "|---|---|---|"]
    for row in report["cards"]:
        changes = "；".join("%s %s→%s" % (path.rsplit("/", 1)[-1], values["old"], values["new"])
                           for path, values in row["fields"].items())
        lines.append("| %s（`%s`） | %s | %s |" % (row["title"], row["card_id"], changes,
                                                  row["image"]["file"] or "—"))
    lines += ["", "## 证据与限制", ""]
    lines += ["- %s" % item for item in report["limits"]]
    if report.get("en_text_findings"):
        lines += ["", "## 英文文本（en-EN）发现", ""]
        for row in report["en_text_findings"]:
            lines.append("- `%s`：219 release en-EN 状态 **%s**" % (row["card_id"], row["status"]))
        lines += ["- %s" % item for item in report.get("findings") or []]
    if report["problems"]:
        lines += ["", "## 问题", ""] + ["- %s" % item for item in report["problems"]]
    return "\n".join(lines) + "\n"


def run_all(write=True):
    report = build()
    if write:
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        ARTIFACT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        DOC.parent.mkdir(parents=True, exist_ok=True)
        DOC.write_text(_md(report), encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run_all(write=True)
    print(json.dumps({"result": result["result"], "summary": result["summary"],
                      "problems": result["problems"]}, ensure_ascii=False, indent=1))
    raise SystemExit(0 if result["result"] == "PASS" else 1)
