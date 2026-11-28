"""W-31 性能／复现门禁回归（轮 363）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import perf_gate  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "perf-gate-363.json"


class PerfGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))

    def test_all_gates_pass(self):
        summary = self.payload["summary"]
        self.assertEqual(summary["failed"], [])
        self.assertEqual(summary["gates"], 6)

    def test_budgets_respected(self):
        for row in self.payload["rows"]:
            with self.subTest(gate=row["id"]):
                self.assertLessEqual(row["seconds"], row["budget"], row)
                self.assertTrue(row["passed"])
        coverage = next(r for r in self.payload["rows"] if r["id"] == "compile_coverage")
        self.assertEqual(coverage["reading"], {"complete": 1553, "partial": 0,
                                               "unmatched": 0})
        audit = next(r for r in self.payload["rows"] if r["id"] == "execution_audit")
        self.assertEqual(audit["reading"]["rows"], 1553)

    def test_reproducibility(self):
        repro = self.payload["reproducibility"]
        self.assertTrue(repro["same_seed_same_trace"])
        self.assertTrue(repro["state_hash"])
        self.assertTrue(repro["record_hash"])
        self.assertEqual(repro["seed"], 1)

    def test_snapshot_consistency(self):
        snapshot = self.payload["snapshot"]
        self.assertEqual(snapshot["mismatch"], [])
        self.assertTrue(snapshot["consistent"])

    def test_measurements_are_repeatable_enough(self):
        again = perf_gate.measure(max_steps=40, seed=2)
        self.assertEqual(again["summary"]["failed"], [])
        self.assertTrue(again["reproducibility"]["same_seed_same_trace"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
