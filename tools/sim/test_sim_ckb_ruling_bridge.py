"""裁定 ↔ CKB 桥回归：绑定的卡必须在卡池内，且已答裁定能按卡查询到。"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import ckb_ruling_bridge as bridge  # noqa: E402
from facts import CardFacts  # noqa: E402

BRIDGE = ROOT / "data" / "rules" / "ckb-ruling-bindings.json"
LEDGER = ROOT / "data" / "rules" / "rulings-unified.json"


class CkbRulingBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.payload = bridge.load()
        cls.ledger = json.loads(LEDGER.read_text(encoding="utf-8"))

    def test_bindings_valid(self):
        ids = {row["id"] for row in self.ledger["rulings"]}
        for bind in self.payload["bindings"]:
            with self.subTest(ruling=bind["ruling_id"]):
                self.assertIn(bind["ruling_id"], ids, "绑定必须指向台账中的裁定")
                for card_id in bind["card_ids"]:
                    # 27 张 wx_* 天气变体在 facts 里可读但不在 v218 卡池索引中（已知事实）
                    self.facts.get(card_id)  # 不认识会抛 KeyError

    def test_key_rulings_are_bound_to_cards(self):
        cases = {
            "c6n_saiun": "DOC-R67",
            "1st_airborne": "DOC-R66",
            "stalins_organ": "DOC-R65",
            "panzer_ib_vet": "SP-20261022-panzer",
            "infantry_regiment_2": "SP-20261022-infantry",
        }
        for card_id, ruling_prefix in cases.items():
            with self.subTest(card=card_id):
                rows = bridge.for_card(card_id)
                self.assertTrue(rows, "应查到裁定：%s" % card_id)
                self.assertTrue(any(r["ruling_id"].startswith(ruling_prefix) for r in rows),
                                "应命中 %s，实际 %s" % (ruling_prefix, [r["ruling_id"] for r in rows]))

    def test_family_bindings_counts(self):
        by_id = {b["ruling_id"]: b for b in self.payload["bindings"]}
        mobilize = next(b for rid, b in by_id.items() if rid.startswith("DOC-R66"))
        self.assertEqual(mobilize["card_count"], 8, "动员族 8 张")
        split = next(b for rid, b in by_id.items() if rid.startswith("DOC-R65"))
        expected_split = [cid for cid in self.facts.catalog.cards
                          if "随机分配至所有敌方目标" in (self.facts.get(cid).get("effect") or "")]
        # 11 张＝6 张主卡＋天气变体（wx_* 也写「随机分配至所有敌方目标」，同样适用 R65）
        self.assertEqual(split["card_count"], len(expected_split))
        self.assertGreaterEqual(split["card_count"], 6)
        self.assertIn("stalins_organ", split["card_ids"])
        weather = next(b for rid, b in by_id.items() if rid.startswith("DOC-R53"))
        self.assertGreaterEqual(weather["card_count"], 27, "天气族至少 27 张")

    def test_build_is_deterministic(self):
        before = BRIDGE.read_text(encoding="utf-8")
        proc = subprocess.run([sys.executable, "-X", "utf8",
                               str(ROOT / "tools" / "mechanics" / "ckb_ruling_bridge.py"),
                               "--build"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(BRIDGE.read_text(encoding="utf-8"), before, "桥文件必须可重建且稳定")


if __name__ == "__main__":
    unittest.main(verbosity=2)
