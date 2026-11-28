# -*- coding: utf-8 -*-
"""W-34：能力/组合规格（capability/combo spec）schema 校验。

规格是可验证能力的唯一输入契约：卡与数量、初始手牌/场面、动作序列、预期、失败模式、
来源与版本、能力深度 L0–L4、证据等级 A–D、验证 handler。
不可执行/缺字段的规格必须在进入验证器前被拒绝。
"""
import json
import pathlib

SCHEMA = 1
CAPABILITY_LEVELS = ("L0", "L1", "L2", "L3", "L4")
EVIDENCE_GRADES = ("A", "B", "C", "D")
REQUIRED = ("schema", "combo_id", "name", "version", "capability_level",
            "evidence_grade", "source", "cards", "setup", "sequence",
            "expected", "failure_modes", "verification_handler")
MAX_CARD_COPIES = 4


def _is_card(row):
    return (isinstance(row, dict) and isinstance(row.get("card_id"), str)
            and row["card_id"].strip() and type(row.get("count")) is int
            and 1 <= row["count"] <= MAX_CARD_COPIES)


def validate_spec(spec, handlers=None):
    """返回错误列表；空列表=通过。"""
    errors = []
    if not isinstance(spec, dict):
        return ["spec 必须是对象"]
    for key in REQUIRED:
        if key not in spec:
            errors.append("缺字段：%s" % key)
    if errors:
        return errors
    if type(spec["schema"]) is not int or spec["schema"] != SCHEMA:
        errors.append("schema 不兼容：需要整数 %d" % SCHEMA)
    if not isinstance(spec["combo_id"], str) or not spec["combo_id"].strip():
        errors.append("combo_id 必须是非空字符串")
    if not isinstance(spec["name"], str) or not spec["name"].strip():
        errors.append("name 必须是非空字符串")
    if type(spec["version"]) is not int or spec["version"] <= 0:
        errors.append("version 必须是正整数")
    if spec.get("capability_level") not in CAPABILITY_LEVELS:
        errors.append("capability_level 必须是 %s" % (CAPABILITY_LEVELS,))
    if spec.get("evidence_grade") not in EVIDENCE_GRADES:
        errors.append("evidence_grade 必须是 %s" % (EVIDENCE_GRADES,))
    if not isinstance(spec["source"], dict) or not spec["source"]:
        errors.append("source 必须是非空对象（含 provenance/case/来源）")
    cards = spec["cards"]
    if not isinstance(cards, list) or not cards:
        errors.append("cards 必须是非空数组")
    elif not all(_is_card(row) for row in cards):
        errors.append("cards 每项须为 {card_id: str, count: 1..4, role?: str}")
    if not isinstance(spec["setup"], dict):
        errors.append("setup 必须是对象")
    sequence = spec["sequence"]
    if not isinstance(sequence, list) or not sequence:
        errors.append("sequence 必须是非空数组（动作步骤）")
    elif not all(isinstance(step, (str, dict)) and str(step).strip() for step in sequence):
        errors.append("sequence 每步须为非空字符串或动作对象")
    if not isinstance(spec["expected"], dict) or not spec["expected"]:
        errors.append("expected 必须是非空对象（可判定断言）")
    modes = spec["failure_modes"]
    if not isinstance(modes, list) or len(modes) < 1:
        errors.append("failure_modes 至少 1 条")
    handler = spec.get("verification_handler")
    if not isinstance(handler, str) or not handler.strip():
        errors.append("verification_handler 必须是注册的验证器名称")
    elif handlers is not None and handler not in handlers:
        errors.append("未注册的 verification_handler：%s" % handler)
    return errors


def is_fresh(spec, current_version):
    return spec.get("version") == current_version


def load_spec(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def write_spec(spec, path):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")
    return path
