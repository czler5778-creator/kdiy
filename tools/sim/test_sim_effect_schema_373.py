"""ITEM-0021：效果 schema 校验回归（轮 373）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import effect_schema as es  # noqa: E402
from facts import CardFacts  # noqa: E402


class EffectSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()

    def _valid(self, template, **params):
        return {"schema": 1, "template": template, "params": params}

    def test_valid_specs_pass(self):
        self.assertEqual(es.validate_spec(self._valid("draw", value=1)), [])
        self.assertEqual(es.validate_spec(self._valid("damage_hq", value=2,
                                                     target={"inst": "x#1"})), [])
        self.assertEqual(es.validate_spec(self._valid("retreat_then_copy")), [])

    def test_unknown_operation_rejected(self):
        errors = es.validate_spec(self._valid("teleport_units"))
        self.assertTrue(any("未知操作" in e for e in errors), errors)

    def test_missing_required_param_rejected(self):
        errors = es.validate_spec(self._valid("damage_hq"))
        self.assertTrue(any("缺失必需参数" in e for e in errors), errors)

    def test_invalid_target_rejected(self):
        for bad in (123, "", {"inst": ""}, {"card_id": 5}, []):
            with self.subTest(target=bad):
                errors = es.validate_spec(self._valid("damage_enemy_unit", value=1,
                                                      target=bad))
                self.assertTrue(any("非法目标" in e for e in errors), (bad, errors))

    def test_version_incompatible_rejected(self):
        for schema in (2, "1", True, None):
            with self.subTest(schema=schema):
                errors = es.validate_spec({"schema": schema, "template": "draw",
                                           "params": {"value": 1}})
                self.assertTrue(errors and "版本不兼容" in errors[0], (schema, errors))

    def test_unknown_param_rejected(self):
        errors = es.validate_spec(self._valid("draw", value=1, valeu=2))
        self.assertTrue(any("未知参数" in e for e in errors), errors)

    def test_every_compiled_card_round_trips_through_spec(self):
        checked = 0
        problems = []
        for card_id in sorted(self.facts.catalog.cards):
            row = self.facts.get(card_id)
            if not (row.get("effect") or "").strip():
                continue
            result = es.validate_card(self.facts, card_id)
            if not result["compiled"]:
                continue
            checked += 1
            if result["errors"]:
                problems.append((card_id, result["errors"]))
        self.assertGreaterEqual(checked, 1499, "编译完整卡应能序列化为 spec")
        self.assertEqual(problems, [], "合法编译计划不得被 schema 拒绝：%s" % problems[:5])

    def test_serialize_requires_name(self):
        with self.assertRaises(ValueError):
            es.serialize_spec({"run": lambda: None})


if __name__ == "__main__":
    unittest.main(verbosity=2)
