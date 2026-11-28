# -*- coding: utf-8 -*-
"""ITEM-0021：效果语义 schema 校验（轮 373，L2 补齐）。

把「可执行效果」投影为**可序列化 spec**（template + params），并校验：
  · 版本不兼容（schema != 1）拒绝；
  · 未知模板/未知操作拒绝；
  · 缺失必需参数拒绝；
  · 非法目标（target 既不是实例引用也不是 {'card_id': str}）拒绝；
  · 未知参数键拒绝（防止拼写错误被静默忽略）。
`serialize_spec(plan)` 把编译出的 plan 投影成 spec；`validate_card(facts, card_id)` 对单卡做
「牌文→编译→序列化→校验」往返，作为逐卡 schema 契约证据。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

SCHEMA_VERSION = 1
ALLOWED_PARAMS = frozenset({
    "requires_target", "value", "mode", "scope", "choice", "count", "target",
    "card_id", "kind", "assumption", "unverified", "requires_choice",
    "player_target", "faction", "zone", "attribute", "template",
})
REQUIRED_PARAMS = {
    "draw": ("value",),
    "damage_hq": ("value",),
    "damage_enemy_unit": ("value",),
    "damage_any_unit": ("value",),
    "hq_defense": ("value",),
}


def known_templates():
    import effect_lang  # noqa: F401  触发模板发现
    import effect_registry
    return set(effect_registry.BY_NAME)


def _validate_target(value):
    if value is None:
        return None
    if isinstance(value, str):
        return None if value.strip() else "非法目标：空字符串"
    if isinstance(value, dict):
        if isinstance(value.get("inst"), str) and value["inst"].strip():
            return None
        if isinstance(value.get("card_id"), str) and value["card_id"].strip():
            return None
    return "非法目标：%r（需要实例引用或 {'card_id': str}）" % (value,)


def validate_spec(spec, *, templates=None):
    """校验一个效果 spec，返回错误列表（空列表=通过）。"""
    errors = []
    if not isinstance(spec, dict):
        return ["spec 必须是对象"]
    schema = spec.get("schema")
    if type(schema) is not int or schema != SCHEMA_VERSION:
        return ["版本不兼容：schema 必须是整数 %d（收到 %r）" % (SCHEMA_VERSION, schema)]
    template = spec.get("template")
    if not isinstance(template, str) or not template.strip():
        return ["缺失 op：template 必须是非空字符串"]
    known = templates if templates is not None else known_templates()
    if template not in known:
        errors.append("未知操作/模板：%s" % template)
    params = spec.get("params", {})
    if not isinstance(params, dict):
        return errors + ["params 必须是对象"]
    unknown = sorted(set(params) - ALLOWED_PARAMS)
    if unknown:
        errors.append("未知参数：%s" % ", ".join(unknown))
    for key in REQUIRED_PARAMS.get(template, ()):  # 必需参数
        if key not in params:
            errors.append("缺失必需参数：%s.%s" % (template, key))
    if "target" in params:
        target_error = _validate_target(params["target"])
        if target_error:
            errors.append(target_error)
    if "requires_target" in params and not isinstance(params["requires_target"], bool):
        errors.append("requires_target 必须是布尔值")
    return errors


def serialize_spec(plan):
    """把编译 plan 投影成可 JSON 往返的 spec（丢弃 run/unverified 等）。"""
    if not isinstance(plan, dict) or not plan.get("name"):
        raise ValueError("plan 缺少 name，无法序列化")
    params = {}
    for key, value in plan.items():
        if key in ("name", "run"):
            continue
        try:
            json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            continue  # 不可 JSON 化的内部对象（set/实例等）不进入 spec
        if key in ALLOWED_PARAMS:  # spec 只保留契约字段；模板私有参数不进外部 schema
            params[key] = value
    return {"schema": SCHEMA_VERSION, "template": plan["name"], "params": params}


def validate_card(facts, card_id):
    """单卡「牌文→编译→spec→JSON 往返→校验」；不可编译的卡返回 not_compiled。"""
    import effect_lang
    row = facts.get(card_id)
    plan = effect_lang.compile_effect(row.get("effect") or "", row.get("type"))
    if plan is None:
        return {"card_id": card_id, "compiled": False, "spec": None, "errors": []}
    spec = serialize_spec(plan)
    round_tripped = json.loads(json.dumps(spec, ensure_ascii=False))
    return {"card_id": card_id, "compiled": True, "spec": round_tripped,
            "errors": validate_spec(round_tripped)}
