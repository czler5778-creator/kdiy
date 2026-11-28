"""W-35 通用组合验证器回归（轮 378）：别4 OTK 正例＋反例＋回放哈希。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import capability_spec as cs  # noqa: E402
import combo_verify as cv  # noqa: E402

SPEC_PATH = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "combo-bie4-otk-spec.json"
EVIDENCE = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "combo-verified-bie4_otk-219.json"


class ComboVerifyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
        cls.payload = cv.verify_spec(cls.spec)

    def test_verified_with_evidence(self):
        self.assertTrue(self.payload["verified"])
        self.assertEqual(self.payload["capability_level"], "L3")
        self.assertEqual(self.payload["evidence_grade"], "B")
        self.assertEqual(self.payload["verification"]["handler"], "bie4_loop")
        self.assertTrue(self.payload["verification"]["replay_hash"])

    def test_positive_expected_matches(self):
        observed = self.payload["verification"]["observed"]
        for key, value in self.spec["expected"].items():
            self.assertEqual(observed[key], value)

    def test_negatives_required_and_passing(self):
        result = self.payload["verification"]
        self.assertGreaterEqual(result["negatives_count"], 2)
        self.assertTrue(result["negatives_ok"])
        for name, flags in result["negatives"].items():
            self.assertTrue(all(flags.values()), (name, flags))

    def test_unknown_handler_refused(self):
        spec = dict(self.spec, verification_handler="nope")
        with self.assertRaises(ValueError):
            cv.verify_spec(spec, write=False)

    def test_artifact_written(self):
        self.assertTrue(EVIDENCE.exists())
        payload = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        self.assertEqual(payload["capability_level"], "L3")
        self.assertTrue(payload["verified"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
