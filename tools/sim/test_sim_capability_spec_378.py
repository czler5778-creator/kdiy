"""W-34 能力/组合 spec schema 回归（轮 378）。"""
import copy
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import capability_spec as cs  # noqa: E402

SPEC_PATH = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "combo-bie4-otk-spec.json"


class CapabilitySpecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))

    def test_bie4_spec_is_valid(self):
        self.assertEqual(cs.validate_spec(self.spec, handlers={"bie4_loop"}), [])

    def test_missing_fields_rejected(self):
        for key in ("combo_id", "cards", "sequence", "expected", "failure_modes",
                    "capability_level", "evidence_grade", "verification_handler"):
            with self.subTest(missing=key):
                broken = copy.deepcopy(self.spec)
                broken.pop(key)
                self.assertTrue(cs.validate_spec(broken, handlers={"bie4_loop"}))

    def test_level_and_grade_rejected(self):
        broken = copy.deepcopy(self.spec)
        broken["capability_level"] = "L9"
        self.assertTrue(any("capability_level" in e
                            for e in cs.validate_spec(broken, handlers={"bie4_loop"})))
        broken = copy.deepcopy(self.spec)
        broken["evidence_grade"] = "E"
        self.assertTrue(any("evidence_grade" in e
                            for e in cs.validate_spec(broken, handlers={"bie4_loop"})))

    def test_cards_and_sequence_rejected(self):
        broken = copy.deepcopy(self.spec)
        broken["cards"] = []
        self.assertTrue(any("cards" in e for e in cs.validate_spec(broken, handlers={"bie4_loop"})))
        broken = copy.deepcopy(self.spec)
        broken["cards"] = [{"card_id": "x", "count": 5}]
        self.assertTrue(any("cards" in e for e in cs.validate_spec(broken, handlers={"bie4_loop"})))
        broken = copy.deepcopy(self.spec)
        broken["sequence"] = []
        self.assertTrue(any("sequence" in e for e in cs.validate_spec(broken, handlers={"bie4_loop"})))

    def test_unknown_handler_rejected(self):
        broken = copy.deepcopy(self.spec)
        broken["verification_handler"] = "not_registered"
        errors = cs.validate_spec(broken, handlers={"bie4_loop"})
        self.assertTrue(any("未注册" in e for e in errors), errors)

    def test_freshness(self):
        self.assertTrue(cs.is_fresh(self.spec, 219))
        self.assertFalse(cs.is_fresh(self.spec, 218))


if __name__ == "__main__":
    unittest.main(verbosity=2)
