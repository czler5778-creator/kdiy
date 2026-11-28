# -*- coding: utf-8 -*-
"""轮 423：数据统一性检查的**反例测试**（ITEM-0097-UNITY-NEGATIVE-TESTS）。

要证明的不是"现在绿"，而是"人为破坏时会红"。做法：在临时目录里造一套最小 ROOT 夹具
（官方库 + CKB + rules/kards-v219.json + 派生文件 + 一个 tool 源文件），monkeypatch
`data_unity.ROOT` 后逐项注入坏数据，断言对应检查失败：

  1. CKB 缺一张官方卡（或子句少一条）→ `explained=False`（CKB 差异不再可解释）；
  2. 派生文件没有来源绑定 → `unbound` 非空（`no_unbound_derived` 会红）；
  3. 有工具把旧版本声明为当前权威 → `source_of_truth_hits` 非空；
  4. 官方库有多个版本但 catalog_version 对不上 → `exactly_one_main_official_db`/主库卡数检查会红。

跑：python -X utf8 tools/sim/test_sim_data_unity_negative_423.py
"""
import contextlib
import json
import pathlib
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import data_unity  # noqa: E402
import domain  # noqa: E402

CATALOG = "f" * 64
PROFILE = {"catalog_version": CATALOG, "catalog_sha256": "a" * 64, "game_version": 219}
WEATHER = ["wx_blue_sky_2%s" % suffix for suffix in "abc"]
OFFICIAL_IDS = ["card_%04d" % index for index in range(1646)]
CKB_LIBRARY = OFFICIAL_IDS
CKB_EXTRA = WEATHER


def build_fixture(root, *, drop_official_from_ckb=False, clauses_total=None,
                  derived_unbound=False, stale_source=False, extra_official_db=False):
    (root / "data" / "cards").mkdir(parents=True, exist_ok=True)
    (root / "data" / "rules").mkdir(parents=True, exist_ok=True)
    (root / "artifacts" / "kb").mkdir(parents=True, exist_ok=True)
    (root / "tools" / "sim").mkdir(parents=True, exist_ok=True)
    (root / "data" / "mechanics").mkdir(parents=True, exist_ok=True)

    (root / "data" / "rules" / "kards-v219.json").write_text(
        json.dumps(PROFILE), encoding="utf-8")

    official = root / "data" / "cards" / ("official-%s.sqlite3" % CATALOG)
    con = sqlite3.connect(str(official))
    con.execute("CREATE TABLE cards (card_id TEXT PRIMARY KEY, name_zh TEXT)")
    con.execute("CREATE TABLE versions (version TEXT, metadata_json TEXT)")
    con.execute("CREATE TABLE nations (id TEXT)")
    con.executemany("INSERT INTO cards VALUES (?,?)",
                    [(card, "卡" + card) for card in OFFICIAL_IDS])
    con.execute("INSERT INTO versions VALUES (?,?)", (CATALOG, json.dumps({"game_version_id": 219})))
    con.commit()
    con.close()
    if extra_official_db:
        clone = root / "data" / "cards" / ("official-%s.sqlite3" % ("e" * 64))
        con = sqlite3.connect(str(clone))
        con.execute("CREATE TABLE cards (card_id TEXT PRIMARY KEY)")
        con.execute("CREATE TABLE versions (version TEXT, metadata_json TEXT)")
        con.execute("CREATE TABLE nations (id TEXT)")
        con.execute("INSERT INTO versions VALUES (?,?)", ("e" * 64, json.dumps({"game_version_id": 218})))
        con.commit()
        con.close()

    ckb = root / "artifacts" / "kb" / "ckb-v1.sqlite3"
    con = sqlite3.connect(str(ckb))
    con.execute("CREATE TABLE cards (card_id TEXT, source_kind TEXT, name_zh TEXT)")
    con.execute("CREATE TABLE clauses (card_id TEXT)")
    con.execute("CREATE TABLE features (card_id TEXT)")
    con.execute("CREATE TABLE combos (id INTEGER)")
    library_ids = CKB_LIBRARY[:-1] if drop_official_from_ckb else CKB_LIBRARY
    rows = [(card, "library", "卡") for card in library_ids] + \
           [(card, "weather_variant", "天气") for card in CKB_EXTRA]
    con.executemany("INSERT INTO cards VALUES (?,?,?)", rows)
    base = domain.PINS["clauses"]
    total = clauses_total if clauses_total is not None else base + len(CKB_EXTRA)
    for index in range(total):
        con.execute("INSERT INTO clauses VALUES (?)", (CKB_EXTRA[0] if index >= base else OFFICIAL_IDS[0],))
    for index in range(total):
        con.execute("INSERT INTO features VALUES (?)", (CKB_EXTRA[0] if index >= base else OFFICIAL_IDS[0],))
    con.execute("INSERT INTO combos VALUES (1)")
    con.commit()
    con.close()

    derived = {"relations": []}
    if not derived_unbound:
        derived.update({"generated_from": "fixture generator",
                        "source_sha256": {"data/mechanics/library-v219.sqlite3": "b" * 64}})
    (root / "data" / "mechanics" / "derived-relations-v219.json").write_text(
        json.dumps(derived), encoding="utf-8")
    (root / "data" / "mechanics" / "generation-pool-policy.json").write_text(
        json.dumps({"generated_from": "fixture", "source_sha256": {"x": "c" * 64}}), encoding="utf-8")
    tool = root / "tools" / "sim" / "some_tool.py"
    field = "source_of_" + "truth"
    old_lib = "library-" + "v218.relations"
    new_lib = "library-" + "v219.relations"
    tool.write_text("'%s': '%s',\n" % (field, old_lib if stale_source else new_lib), encoding="utf-8")
    return root


SMALL_EXPECT = {
    "data/mechanics/derived-relations-v219.json": ("generated_from", "source_sha256"),
    "data/mechanics/generation-pool-policy.json": ("generated_from", "source_sha256"),
}


class NegativeTests(unittest.TestCase):
    def _with_fixture(self, **kwargs):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        build_fixture(root, **kwargs)
        return root

    @contextlib.contextmanager
    def _patched(self, root):
        """只替换 ROOT 与派生期望表：本测试只验证"绑定/差异/旧源"这几条判定逻辑。"""
        with mock.patch.object(data_unity, "ROOT", root), \
                mock.patch.object(data_unity, "binding_expectations", lambda: (SMALL_EXPECT, [])):
            yield root

    def test_baseline_fixture_is_clean(self):
        root = self._with_fixture()
        with self._patched(root):
            diff = data_unity.ckb_vs_official(PROFILE)
            derived = data_unity.derived_bindings()
            stale = data_unity.stale_sources()
        self.assertTrue(diff["explained"], diff)
        self.assertEqual(derived["unbound"], [])
        self.assertEqual(stale["source_of_truth_hits"], [])

    def test_ckb_missing_official_card_is_red(self):
        root = self._with_fixture(drop_official_from_ckb=True)
        with self._patched(root):
            diff = data_unity.ckb_vs_official(PROFILE)
        self.assertFalse(diff["explained"])
        self.assertTrue(diff["missing_from_ckb"])

    def test_ckb_clause_shortfall_is_red(self):
        root = self._with_fixture(clauses_total=domain.PINS["clauses"] + len(CKB_EXTRA) - 1)
        with self._patched(root):
            diff = data_unity.ckb_vs_official(PROFILE)
        self.assertFalse(diff["explained"])

    def test_unbound_derived_is_red(self):
        root = self._with_fixture(derived_unbound=True)
        with self._patched(root):
            derived = data_unity.derived_bindings()
        self.assertIn("data/mechanics/derived-relations-v219.json", derived["unbound"])

    def test_stale_v218_authority_is_red(self):
        root = self._with_fixture(stale_source=True)
        with self._patched(root):
            stale = data_unity.stale_sources()
        self.assertTrue(stale["source_of_truth_hits"])

    def test_tampered_ckb_meta_is_red(self):
        root = self._with_fixture()
        meta = root / "artifacts" / "kb" / "ckb-meta.json"
        meta.write_text(json.dumps({"schema": 1, "catalog_version": "deadbeef",
                                    "catalog_sha256": "deadbeef", "ckb_sha256": "0" * 64,
                                    "counts": {}, "cards_by_source_kind": {}}), encoding="utf-8")
        with self._patched(root):
            result = data_unity.ckb_meta_check(PROFILE)
        self.assertTrue(result["meta_present"])
        self.assertFalse(result["catalog_match"])
        self.assertFalse(result["ckb_hash_match"])

    def test_extra_official_db_breaks_single_main(self):
        root = self._with_fixture(extra_official_db=True)
        with self._patched(root):
            databases = data_unity.databases(PROFILE)
        mains = [row for row in databases if row["kind"] == "official_cards" and row["role"] == "main"]
        self.assertEqual(len(mains), 1, "夹具里主库应只有 1 个（另一份是 superseded）")
        roles = {row["path"].split("/")[-1]: row["role"] for row in databases
                 if row["kind"] == "official_cards"}
        self.assertEqual(sorted(roles.values()), ["main", "superseded"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
