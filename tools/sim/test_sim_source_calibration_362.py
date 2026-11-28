"""W-30 来源校准回归（轮 362）。"""
import hashlib
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import source_calibration as sc  # noqa: E402

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "source-calibration-362.json"


class SourceCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        cls.rows = {row["id"]: row for row in cls.payload["rulings"]}

    def test_ruling_ledger_calibrated(self):
        self.assertEqual(self.payload["ruling_count"], 65)
        summary = self.payload["summary"]
        self.assertEqual(summary["ruling_by_level"], {
            "owner_ruling_machine_ledger": 37,
            "owner_ruling_doc": 24,
            "owner_ruling_verbatim": 4,  # 含 2026-10-22 派生证据与回滚演练授权
        })
        self.assertEqual(summary["source_hash_checked"], 37)
        self.assertEqual(summary["source_hash_mismatches"], 0)

    def test_library_sources_calibrated(self):
        self.assertEqual(self.payload["library_source_count"], 83)
        self.assertEqual(self.payload["summary"]["library_by_level"], {
            "official_public_document": 76,
            "owner_provided_rule_document": 1,
            "owner_provided_client_encyclopedia": 1,
            "archived_official_text": 1,
            "official_api_snapshot": 3,
            "player_report": 1,
        })

    def test_conflicts_recorded(self):
        kinds = [c["kind"] for c in self.payload["conflicts"]]
        self.assertEqual(kinds, ["alias_collision", "alias_collision"])
        aliases = [c["alias"] for c in self.payload["conflicts"]]
        self.assertEqual(aliases, ["R39", "R44"])
        for conflict in self.payload["conflicts"]:
            self.assertEqual(len(conflict["ids"]), 2)
            self.assertTrue(conflict["resolution"])

    def test_source_hash_matches_file(self):
        rulings = json.loads((ROOT / "data" / "rules" / "rulings-unified.json")
                             .read_text(encoding="utf-8"))
        source = rulings["rulings"][0]["source"]
        hashes = rulings["source_hashes"]
        expected = hashes.get(source) or hashes.get(source.replace("/", "\\"))
        path = ROOT / source
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(got, expected, "裁定台账来源必须与记录 hash 一致")

    def test_assumption_and_no_official_claim(self):
        self.assertFalse(self.payload["officially_verified"])
        self.assertIn("所有者裁定", self.payload["assumption"])
        self.assertIn("official_verified", self.payload["assumption"])

    def test_build_is_deterministic(self):
        again = sc.build()
        self.assertEqual(again["summary"], self.payload["summary"])
        self.assertEqual(again["conflicts"], self.payload["conflicts"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
