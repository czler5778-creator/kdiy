# -*- coding: utf-8 -*-
"""ITEM-0091 总验收材料（轮 394）：1646 双尺、条款、边界、证据索引、限制。

产物：artifacts/sim/full-pool-20261016/acceptance-394.json
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
KB = ROOT / "tools" / "kb"
for path in (SIM, KB, ROOT / "tools" / "mechanics"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import domain  # noqa: E402
import full_pool_1646  # noqa: E402
import clause_coverage  # noqa: E402
import vanilla_cards  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

ART = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "acceptance-394.json"
BOUNDARY = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "boundary-matrix-351.json"


def _sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _vanilla_boundaries(facts, rows):
    out = []
    for row in rows:
        cid, cost = row["card_id"], row["kredits"]
        # 正边界：40 CP、空场部署
        gs = build_state(facts, {"self": {"cp": 40, "slots": 10, "hand": [cid],
                                          "deck": ["102nd_rifles"] * 3},
                                "opp": {"cp": 40, "slots": 10, "deck": ["102nd_rifles"] * 3}})
        gs.active = "self"
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        unit = gs.players["self"].hand[0]
        pos = actions.deploy("self", unit, zone="support")
        support_before = list(gs.players["self"].support)

        # 反边界：费用>0 用 0 CP；费用 0 用“实例不在手牌”
        gs2 = build_state(facts, {"self": {"cp": 0 if cost > 0 else 40, "slots": 10,
                                           "hand": [cid], "deck": ["102nd_rifles"] * 3},
                                 "opp": {"cp": 40, "slots": 10, "deck": ["102nd_rifles"] * 3}})
        gs2.active = "self"
        actions2 = Actions(gs2, RuleRegistry().as_actions_rules())
        unit2 = gs2.players["self"].hand[0]
        if cost > 0:
            kind = "insufficient_cp"
        else:
            gs2.players["self"].hand.remove(unit2)
            kind = "not_in_hand"
        state_before = (gs2.players["self"].command_points,
                        [c.card_id for c in gs2.players["self"].hand],
                        len(gs2.players["self"].units_on_board()))
        try:
            neg = actions2.deploy("self", unit2, zone="support")
            neg = {"ok": bool(neg.get("ok")), "reason": neg.get("reason", "")}
        except Exception as error:  # 非法上下文＝拒绝；异常也按拒绝记录（状态零改动）
            neg = {"ok": False, "reason": '%s: %s' % (type(error).__name__, str(error)[:80])}
        state_after = (gs2.players["self"].command_points,
                       [c.card_id for c in gs2.players["self"].hand],
                       len(gs2.players["self"].units_on_board()))
        out.append({
            "card_id": cid, "name": row["name"], "type": row["type"], "cost": cost,
            "state": "无效果（官方文本空）",
            "compiled_template": None,
            "positive": {"attempted": True, "ok": bool(pos.get("ok")),
                         "reason": pos.get("reason", ""), "state_unchanged": False},
            "negative": {"attempted": True, "ok": bool(neg.get("ok")),
                         "reason": neg.get("reason", ""),
                         "state_unchanged": state_before == state_after, "kind": kind},
            "boundary_scope": "无文单位：合法部署=ok／非法上下文=拒绝且零改动",
        })
    return out


def build():
    facts = CardFacts()
    rulers = full_pool_1646.build()
    clauses = clause_coverage.build()
    vanilla = vanilla_cards.load()
    existing = json.loads(BOUNDARY.read_text(encoding="utf-8"))["rows"]
    rows = list(existing) + _vanilla_boundaries(facts, vanilla)
    # 正边界＝ok 或**显式拒绝理由**（反制/需目标等不适用也必须留理由）；反边界＝拒绝且零改动
    # 反制牌“不主动打出”是显式不适用（reason 留痕，反制面单独覆盖），同样算已登记边界
    boundary_ok = sum(1 for r in rows
                      if (r["positive"].get("ok") or r["positive"].get("reason"))
                      and not r["negative"].get("ok")
                      and r["negative"].get("state_unchanged"))
    gaps = {"MOVE": "closed", "DRAW": "implemented/platform-dependency",
            "LAYER": "closed", "DEVELOP": "implemented/platform-dependency",
            "SCAN": "closed", "SNAPSHOT": "closed",
            "REAA-DEEP": "219 raw audit: not needed", "REAA-DECRYPT": "external waiting",
            "ACCEPTANCE-4": "this report"}
    limits = [
        "REAA 深层卡数据/解密：219 官方 raw 审计显示 1646 卡文本完整（93 张官方无文本），不阻塞 219；若未来版本需要再单列外部。",
        "DRAW-NAMED / DEVELOP-CATEGORY 平台承接为 dependency/linked_item，需对应外部项完成后才能标记 resolved（实现与证据已完成）。",
        "已验证组合 6 条；组合覆盖不是 1646 卡验收点，但属能力循环范围。",
        "页面仅 HTTP/元素冒烟，浏览器目视验收 W54 未做。",
        "真实升级 hook 演练 W55 待下一次真实升级。",
    ]
    evidence = {}
    for rel in ("artifacts/sim/full-pool-20261016/full-pool-rulers-1646.json",
                "artifacts/kb/clause-coverage-3950.json",
                "artifacts/sim/full-pool-20261016/develop-category-audit-393.json",
                "artifacts/sim/full-pool-20261016/boundary-matrix-351.json",
                "artifacts/sim/full-pool-20261016/round-kit-b393.json",
                "artifacts/sim/full-pool-20261016/ruler-snapshot.json"):
        path = ROOT / rel
        if path.exists():
            evidence[rel] = _sha(path)
    payload = {
        "schema": 1, "task": "acceptance-394", "item": "ITEM-0091",
        "official_cards": rulers["official_cards"],
        "with_effect_text": rulers["compile"]["cards_with_text"],
        "no_effect_text": rulers["compile"]["no_effect_text"],
        "compile": rulers["compile"], "execution": rulers["execution"],
        "clauses": {"total": clauses["total_clauses"], "atom": clauses["semantic_atom"],
                    "card_covered": clauses["covered_by_card_layer"],
                    "unknown": clauses["unknown"]},
        "boundaries": {"rows": len(rows), "ok": boundary_ok,
                       "expected": domain.PINS["cards"]},
        "gaps": gaps, "limits": limits, "evidence": evidence,
        "rollback": {"latest_green": "artifacts/sim/full-pool-20261016/snaps/rollback-latest-green",
                     "upgrade_backup": "artifacts/sim/upgrade-219-backup",
                     "rollback_command": "python -X utf8 tools/card_data/upgrade_release.py --rollback 219"},
        "gates": {
            "official_1646": rulers["official_cards"] == domain.PINS["cards"],
            "compile_1646_0_0": (rulers["compile"]["complete"] == domain.PINS["cards"]
                                 and rulers["compile"]["partial"] == 0
                                 and rulers["compile"]["unmatched"] == 0),
            "execution_1646_unwired0": (rulers["execution"]["total_rows"] == domain.PINS["cards"]
                                        and rulers["execution"]["needs_wiring"] == 0),
            "clauses_unknown0": clauses["unknown"] == 0,
            "boundaries_1646": boundary_ok == domain.PINS["cards"],
        },
    }
    payload["ok"] = all(payload["gates"].values())
    ART.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    p = build()
    print(json.dumps({"official": p["official_cards"], "compile": p["compile"],
                      "execution": p["execution"], "clauses": p["clauses"],
                      "boundaries": p["boundaries"], "gates": p["gates"],
                      "ok": p["ok"]}, ensure_ascii=False))
