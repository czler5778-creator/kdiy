"""219 派生文本快照回归（轮 369，goal 219 第 2 轮）。"""
import hashlib
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import card_semantics  # noqa: E402

ONLINE = ROOT / "artifacts" / "client" / "online-cards"
ADDITIONS = ROOT / "data" / "mechanics" / "text-sources-additions.json"
RECEIPT = ROOT / "artifacts" / "mechanics" / "text-sources-219.json"


class Derived219TextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.additions = json.loads(ADDITIONS.read_text(encoding="utf-8"))
        cls.entry = cls.additions["219"]
        cls.receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))

    def test_receipt_and_registry(self):
        self.assertEqual(self.receipt["version"], 219)
        self.assertEqual(self.entry["provenance"], "derived_from_release_candidate")
        self.assertIn("不是官方在线卡表重抓", self.entry["note"])
        self.assertEqual(card_semantics.text_sources(219), list(self.entry["sources"]))

    def test_files_and_hashes(self):
        for side, sha in zip(("", "zh-"), (self.entry["sources"][0], self.entry["sources"][1])):
            path = ONLINE / ("online-cards-%s%s.json" % (side, sha))
            self.assertTrue(path.exists(), path)
            raw = path.read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest()[:12], sha,
                             "文件名 sha 必须与内容一致：%s" % path.name)

    def test_218_not_affected(self):
        self.assertEqual(card_semantics.text_sources(218), ("f9b56861c741", "fd767652a82e"))
        self.assertEqual(card_semantics.missing_text_sources(218), [])
        self.assertEqual(card_semantics.missing_text_sources(219), [])

    def test_only_patch_texts_differ(self):
        from derive_219_text_capture import _load_online
        base = {e.get("json", e)["id"]: e.get("json", e)
                for e in _load_online("online-cards-zh-fd767652a82e.json")}
        new = {e.get("json", e)["id"]: e.get("json", e)
               for e in _load_online("online-cards-zh-%s.json" % self.entry["sources"][1])}
        diffs = sorted(cid for cid in base
                       if ((base[cid].get("text") or {}).get("zh-Hans") or "")
                       != ((new[cid].get("text") or {}).get("zh-Hans") or ""))
        self.assertEqual(diffs, ["3_panzergrenadier", "3rd_carpathian", "cruiser_scouts",
                                 "surprise_engagement", "tactical_retreat", "yokosuka_e14y"])
        self.assertEqual((new["tactical_retreat"]["text"])["zh-Hans"],
                         "使 1 个花费不大于 4 的友方德国单位撤退。将 1 张复制加入手中。")
        self.assertEqual((new["yokosuka_e14y"]["text"])["zh-Hans"], "部署：预报。")


if __name__ == "__main__":
    unittest.main(verbosity=2)
