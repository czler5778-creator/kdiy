"""Version bundle must reject a stale manifest before the player service starts."""
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import version_bundle


class VersionBundleTests(unittest.TestCase):
    def test_current_bundle_verifies(self):
        result = version_bundle.verify()
        self.assertEqual(result["game_version"], 219)
        self.assertIn("artifacts/kb/ckb-v1.sqlite3", result["files"])

    def test_changed_hash_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = pathlib.Path(temp) / "bundle.json"
            candidate = version_bundle.build()
            candidate["files"]["artifacts/kb/ckb-v1.sqlite3"] = "0" * 64
            path.write_text(json.dumps(candidate), encoding="utf-8")
            with patch.object(version_bundle, "MANIFEST", path), self.assertRaises(ValueError):
                version_bundle.verify()


if __name__ == "__main__":
    unittest.main()
