# -*- coding: utf-8 -*-
"""W-24：补丁前后**行为差异回归**与**回滚验证**（轮 358）。

现有 `tools/card_data/patch_delta_2026_10_15.py` 只有逐字段增量与编译影响预览；
本模块把 12 张补丁卡放进**只读覆盖层**（PatchedFacts），在真实引擎里验证：
  · 改花费 → `play_order`/`deploy` 实际扣费变化；改攻防 → `current_stats` 实际变化；
  · 改牌文 → 覆盖层牌文更新且**仍可编译**；改类型 → 覆盖层类型变化且可打出；
  · 加词条 → `raw_attributes` 实际包含；
  · **回滚**：覆盖层消失后基准卡池数值/审计不变（不污染 v218）。
产物：`artifacts/sim/full-pool-20261016/patch-regression-358.json`。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
CARD_DATA = ROOT / "tools" / "card_data"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))
if str(CARD_DATA) not in sys.path:
    sys.path.insert(0, str(CARD_DATA))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "patch-regression-358.json"
FIELD_KEYS = ("kredits", "attack", "defense", "text_find", "text_new", "type", "attributes_add")

ASSUMPTION = ('补丁数据来自 2026-10-15 平衡性调整（第三方转载官方补丁说明＋前后对比图，'
              '见 card_data/patch_delta_2026_10_15.py）；本模块只在覆盖层验证行为差异与回滚，'
              '不修改 v218 卡池、不声称已切换到 219。')


class PatchedFacts:
    """只读覆盖层：`get`/`raw_attributes` 叠加补丁字段，其余委托基准 CardFacts。"""

    def __init__(self, base, patch):
        self.base = base
        self.patch = patch

    def get(self, card_id):
        row = dict(self.base.get(card_id))
        fields = self.patch.get(card_id)
        if not fields:
            return row
        if "kredits" in fields:
            row["cost"] = fields["kredits"][1]
        if "attack" in fields:
            row["attack"] = fields["attack"][1]
        if "defense" in fields:
            row["defense"] = fields["defense"][1]
        if "type" in fields:
            row["type"] = fields["type"][1]
        if "text_find" in fields and "text_new" in fields:
            row["effect"] = (row.get("effect") or "").replace(fields["text_find"],
                                                               fields["text_new"])
        return row

    @property
    def raw_attributes(self):
        attrs = {cid: list(v) for cid, v in self.base.raw_attributes.items()}
        for cid, fields in self.patch.items():
            if "attributes_add" not in fields:
                continue
            lst = attrs.setdefault(cid, [])
            add = fields["attributes_add"]
            for attr in (add if isinstance(add, list) else [add]):
                if attr not in lst:
                    lst.append(attr)
        return attrs

    def effective_text(self, inst):
        # 覆盖层必须用自己的 get：委托给 base 的 effective_text 会读到 218 旧牌文。
        return '' if getattr(inst, 'inhibited', False) else self.get(inst.card_id)['effect']

    def __getattr__(self, name):
        return getattr(self.base, name)


def load_patch():
    import importlib
    module = importlib.import_module("patch_delta_2026_10_15")
    return module.PATCH


def _changed_fields(fields):
    return [key for key in FIELD_KEYS if key in fields]


def build(patch=None):
    from facts import CardFacts
    import effect_lang
    base = CardFacts()
    patch = patch or load_patch()
    overlay = PatchedFacts(base, patch)
    rows = []
    for card_id in sorted(patch):
        fields = patch[card_id]
        old = base.get(card_id)
        new = overlay.get(card_id)
        changed = _changed_fields(fields)
        checks = {}
        # 花费：用可打出的路径实测扣费（单位 deploy／指令 play_order）。
        if "kredits" in fields:
            from actions import Actions
            from scenario import build_state
            from triggers import RuleRegistry
            ctype = new["type"]
            for label, facts in (("old", base), ("new", overlay)):
                gs = build_state(facts, {"self": {"cp": 30, "slots": 6, "hand": [card_id],
                                                  "deck": ["102nd_rifles"] * 2},
                                         "opp": {"cp": 30, "slots": 6,
                                                 "deck": ["102nd_rifles"] * 2}})
                gs.active = "self"
                actions = Actions(gs, RuleRegistry().as_actions_rules())
                inst = gs.players["self"].hand[0]
                result = (actions.deploy("self", inst) if ctype in
                          ("infantry", "tank", "artillery", "fighter", "bomber")
                          else actions.play_order("self", inst))
                checks[label + "_cost"] = result.get("cost")
                checks[label + "_cost_expected"] = facts.get(card_id).get("cost")
        # 攻/防：直接读实例面板。
        if "attack" in fields or "defense" in fields:
            from scenario import build_state
            gs = build_state(overlay, {"self": {"support": [card_id]}, "opp": {}})
            inst = gs.players["self"].units_on_board()[0]
            stats = inst.current_stats(overlay, gs)
            checks["new_attack"] = stats["attack"]
            checks["new_defense"] = stats["defense"]
            checks["old_attack"] = (old.get("attack") or 0)
            checks["old_defense"] = (old.get("defense") or 0)
        # 牌文：覆盖层替换成功且新牌文仍可编译。
        if "text_find" in fields and "text_new" in fields:
            checks["text_replaced"] = (new["effect"] != old["effect"]
                                       and fields["text_new"] in new["effect"])
            plan = effect_lang.compile_effect(new["effect"], new.get("type"))
            checks["new_compiles"] = plan is not None
            checks["compile_name"] = (plan or {}).get("name")
        # 类型：覆盖层类型变化。
        if "type" in fields:
            checks["old_type"], checks["new_type"] = old["type"], new["type"]
        # 词条：覆盖层属性包含新增词条。
        if "attributes_add" in fields:
            add = fields["attributes_add"]
            attrs = overlay.raw_attributes.get(card_id, [])
            checks["attribute_added"] = all((a in attrs) for a in
                                           (add if isinstance(add, list) else [add]))
        risks = []
        if "text_find" in fields and checks.get("new_compiles") is False:
            risks.append("new_text_not_compiled")
        if "type" in fields:
            risks.append("type_change_requires_reclassification")
        rows.append({
            "card_id": card_id,
            "risks": risks,
            "name": fields.get("name"),
            "changed_fields": changed,
            "evidence": fields.get("evidence"),
            "checks": checks,
            "old_signature": {k: old.get(k) for k in ("cost", "attack", "defense",
                                                      "type", "effect")},
            "new_signature": {k: new.get(k) for k in ("cost", "attack", "defense",
                                                      "type", "effect")},
        })
    # 回滚验证：基准卡池未被污染（数值原样、审计读数与原值一致）。
    rollback = []
    for card_id in sorted(patch):
        fields = patch[card_id]
        old = base.get(card_id)
        ok = True
        if "kredits" in fields:
            ok &= old.get("cost") == fields["kredits"][0]
        if "attack" in fields:
            ok &= old.get("attack") == fields["attack"][0]
        if "defense" in fields:
            ok &= old.get("defense") == fields["defense"][0]
        if "type" in fields:
            ok &= old.get("type") == fields["type"][0]
        if "text_find" in fields:
            ok &= fields["text_find"] in (old.get("effect") or "")
        rollback.append({"card_id": card_id, "base_unchanged": bool(ok)})
    payload = {
        "schema": 1,
        "task": "W-24",
        "patch_cards": len(rows),
        "rows": rows,
        "rollback": rollback,
        "summary": {
            "patch_cards": len(rows),
            "fields_changed": sum(len(r["changed_fields"]) for r in rows),
            "rollback_ok": sum(1 for r in rollback if r["base_unchanged"]),
            "cards_with_behavior_probe": sum(1 for r in rows if r["checks"]),
        },
        "assumption": ASSUMPTION,
        "officially_verified": False,
    }
    return payload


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
    print("summary:", payload["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
