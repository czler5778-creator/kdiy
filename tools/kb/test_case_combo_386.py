# -*- coding: utf-8 -*-
"""W-50/W-51/W-52 回归（轮 386）：案例组合、页面冒烟、升级演练。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "tools" / "kb"))

import capability_spec  # noqa: E402
import combo_verify  # noqa: E402

SPEC = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "combo-nichi_selfbomb-spec.json"
E2E = ROOT / "artifacts" / "kb" / "e2e-capability-cycle.json"
SMOKE = ROOT / "artifacts" / "kb" / "page-smoke-386.json"
DRILL = ROOT / "artifacts" / "kb" / "upgrade-hook-drill-386.json"


class CaseComboTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = capability_spec.load_spec(SPEC)
        cls.result = combo_verify.verify_spec(cls.spec, write=False)

    def test_case_combo_verified(self):
        self.assertTrue(self.result["verified"])
        self.assertEqual(self.result["capability_level"], "L3")
        self.assertEqual(self.result["evidence_grade"], "B")
        observed = self.result["verification"]["observed"]
        self.assertEqual(observed["hq_damage"], 6)
        self.assertTrue(observed["double_trigger"])
        self.assertTrue(self.result["verification"]["negatives_ok"])

    def test_case_combo_in_ckb_e2e(self):
        payload = json.loads(E2E.read_text(encoding="utf-8"))
        self.assertIn("nichi_selfbomb", payload["combos"])
        self.assertTrue(payload["ok"])

    def test_page_smoke_passed(self):
        payload = json.loads(SMOKE.read_text(encoding="utf-8"))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["page_http"], 200)
        self.assertTrue(payload["page_has_evidence_section"])

    def test_upgrade_drill_passed(self):
        payload = json.loads(DRILL.read_text(encoding="utf-8"))
        self.assertTrue(payload["ok"])
        self.assertFalse(payload["gate_before"])
        self.assertTrue(payload["gate_after"])
        self.assertEqual(sorted(payload["stale_combos"]), ["aura_deathrattle", "aura_summon"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
