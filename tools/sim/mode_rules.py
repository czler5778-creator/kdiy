# -*- coding: utf-8 -*-
"""W-27：模式差异（standard / classic）——卡池、构筑与规则差异的实现与验证（轮 364）。

官方依据（`library-v218.sqlite3` 的 `sources`，authority=official_public_document_snapshot，文件
`support-articles-v2.json` 原文）：
  · KARDS 有两个卡池：**Active card pool** 与 **Reserve pool**；
  · **Classic** 模式「only available when you have a deck selected which contains cards in the Reserve pool」，
    且「face off ... using any card available in the game, including cards in the Reserve pool」；
    「It is not possible to play ranked games in Classic mode.」
本地规则快照（`data/rules/kards-v218.json` → `rules`）已有 `classic_requires_reserve: true`、
逐稀有度 copy_limits、ally 上限等。

实现差异（本模块）：
  1. **卡池差异**：standard 只允许 Active pool（`reserved=false`）；classic 允许 Active＋Reserve；
  2. **构筑差异**：classic 卡组**必须至少含 1 张 Reserve 卡**（official 原文）；
  3. **模式差异**：classic 不参与 ranked（`ranked_allowed=False`）。
`SimulationSession.from_deck` 在模式非法时 fail-closed（ValueError）。
产物：`artifacts/sim/full-pool-20261016/mode-rules-364.json`。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

DATA = _layout.profile_path()
ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "mode-rules-364.json"

OFFICIAL_QUOTE = (
    "Classic: The Classic game mode is only available when you have a deck selected which contains "
    "cards in the Reserve pool. In Classic, face off against other players using any card available "
    "in the game, including cards in the Reserve pool. It is not possible to play ranked games in "
    "Classic mode. / 卡池：There are two main card pools in KARDS: the Active card pool and the Reserve pool."
)

MODES = {
    "standard": {
        "label": "Battle/标准",
        "allowed_pools": ["active"],
        "requires_reserve_card": False,
        "ranked_allowed": True,
    },
    "classic": {
        "label": "Classic/经典",
        "allowed_pools": ["active", "reserve"],
        "requires_reserve_card": True,
        "ranked_allowed": False,
    },
}


def load_data():
    return json.loads(DATA.read_text(encoding="utf-8"))


def pool_of(cards_meta, card_id):
    meta = cards_meta.get(card_id)
    if meta is None:
        return "unknown"
    return "reserve" if meta.get("reserved") else "active"


def pools_summary(data=None):
    data = data or load_data()
    cards = data["cards"]
    active = sum(1 for meta in cards.values() if not meta.get("reserved"))
    reserve = len(cards) - active
    return {"active": active, "reserve": reserve, "total": len(cards),
            "rules": data.get("rules") or {}}


def validate_deck_mode(payload, mode, data=None):
    """卡组在该模式下是否合法：基础构筑校验（validator）＋模式卡池/构筑差异。"""
    if mode not in MODES:
        raise ValueError("未知模式：%r" % (mode,))
    data = data or load_data()
    cards = data["cards"]
    ids = []
    for entry in payload["deck"]["cards"]:
        ids.extend([entry["card_id"]] * int(entry["count"]))
    pools = {cid: pool_of(cards, cid) for cid in ids}
    unknown = sorted({cid for cid, pool in pools.items() if pool == "unknown"})
    reserved = [cid for cid, pool in pools.items() if pool == "reserve"]
    profile = MODES[mode]
    issues = []
    if unknown:
        issues.append({"code": "unknown_card", "cards": unknown[:8]})
    if profile["allowed_pools"] == ["active"] and reserved:
        issues.append({"code": "reserve_card_in_standard", "cards": sorted(set(reserved))[:8],
                       "count": len(reserved)})
    if profile["requires_reserve_card"] and not reserved:
        issues.append({"code": "classic_requires_reserve_card"})
    # 基础构筑校验（39 张/盟友/精英/复制上限）
    validator = None
    sys.path.insert(0, str(ROOT / "tools" / "deck_rules"))
    import validator as _v
    validator = _v
    base = validator.validate(payload, validator.load_profile())
    base_ok = bool(base.get("valid"))
    if not base_ok:
        issues.append({"code": "base_deck_invalid", "detail": base.get("issues")})
    result = {"mode": mode, "label": profile["label"], "ok": not issues,
              "base_deck_valid": base_ok,
              "reserved_cards": sorted(set(reserved)), "reserved_count": len(reserved),
              "issues": issues}
    return result


def build():
    data = load_data()
    summary = pools_summary(data)
    examples = {}
    # standard 合法样本（deckbuilder 生成）＋ classic 合法样本
    import deckbuilder
    for mode in ("standard", "classic"):
        payload = deckbuilder.build_deck("Germany", ally=None, seed=21, mode=mode)
        examples[mode] = validate_deck_mode(payload, mode, data)
    # 交叉样本：standard 拿 classic 卡组 ⇒ 必须拒绝；classic 拿 standard 卡组 ⇒ 必须拒绝
    cross = {}
    std_payload = deckbuilder.build_deck("Germany", ally=None, seed=22, mode="standard")
    cls_payload = deckbuilder.build_deck("Germany", ally=None, seed=23, mode="classic")
    cross["standard_with_classic_deck"] = validate_deck_mode(cls_payload, "standard", data)
    cross["classic_with_standard_deck"] = validate_deck_mode(std_payload, "classic", data)
    return {
        "schema": 1,
        "task": "W-27",
        "official_quote": OFFICIAL_QUOTE,
        "modes": MODES,
        "pools": {"active": summary["active"], "reserve": summary["reserve"],
                  "total": summary["total"]},
        "rules_snapshot": summary["rules"],
        "examples": examples,
        "cross_checks": cross,
        "differences_implemented": [
            "卡池：standard=Active only；classic=Active+Reserve（deckbuilder 按模式选池；from_deck 校验）",
            "构筑：classic 必须含 ≥1 张 Reserve 卡；standard 不得含 Reserve 卡",
            "模式：classic ranked_allowed=False（不参与排位）",
        ],
        "limits": [
            "Classic/Standard 的排位资格只作为模式属性记录；本模拟器没有排位/匹配系统。",
            "Draft/Campaigns 等其它官方模式不在本轮范围。",
            "official_verified=false：未用官方客户端对局核验模式行为。",
        ],
        "officially_verified": False,
    }


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    return ARTIFACT


def main():
    payload = build()
    path = write(payload)
    print("已写", path.relative_to(ROOT))
    print("pools:", payload["pools"])
    for name, row in payload["examples"].items():
        print("example", name, row["ok"], row["reserved_count"], row["issues"])
    for name, row in payload["cross_checks"].items():
        print("cross", name, row["ok"], row["issues"][:1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
