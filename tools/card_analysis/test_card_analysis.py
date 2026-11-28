# -*- coding: utf-8 -*-
"""KDIY 卡牌分析层离线测试：模板、档案、版本、卡组服务、单卡探针。"""
import json
import unittest

from . import common, compile as compile_mod, dossier, probe, deck_service

CODE = "%%38|5ChHjQp2s0zjzq;5Z6wpetFzw;5Bp1p6pczpzs;zi"


class CompileTest(unittest.TestCase):
    def test_102_promote(self):
        catalog = common.load_catalog()
        facts = compile_mod.compile_facts("102_grenadier", catalog)
        self.assertEqual(facts["templates"], ["promote"])
        self.assertEqual(facts["coverage"], "complete")
        self.assertIn("pressure", facts["roles"])

    def test_unmatched_or_no_effect(self):
        catalog = common.load_catalog()
        no_effect = [cid for cid, card in catalog.cards.items() if not (card.get("effect") or "").strip()]
        self.assertTrue(no_effect, "卡池应包含无效果文本卡")
        facts = compile_mod.compile_facts(no_effect[0], catalog)
        self.assertEqual(facts["coverage"], "no_effect")


class DossierTest(unittest.TestCase):
    def test_append_and_dedupe(self):
        catalog = common.load_catalog()
        card_id = "102_grenadier"
        facts = compile_mod.compile_facts(card_id, catalog)
        first = dossier.record(card_id, source="test", kind="compile", facts=facts, catalog=catalog)
        second = dossier.record(card_id, source="test", kind="compile", facts=facts, catalog=catalog)
        self.assertFalse(second["appended"], "相同内容不应重复追加")
        self.assertEqual(dossier.get(card_id)["depth"] in ("L1", "L2"), True)

    def test_stale_on_version_change(self):
        catalog = common.load_catalog()
        card_id = "102_grenadier"
        compile_mod.record_compile(card_id, catalog)
        store = dossier.load()
        store["cards"][card_id]["version"] = {"text_sha": "old", "sim_version": "old"}
        dossier.save(store)
        facts = compile_mod.compile_facts(card_id, catalog)
        dossier.record(card_id, source="test", kind="compile", facts=facts, catalog=catalog)
        row = dossier.get(card_id)
        self.assertTrue(any(rev.get("stale") for rev in row["revisions"]),
                        "版本变化后旧 revision 应标记 stale")


class DeckServiceTest(unittest.TestCase):
    def test_real_code(self):
        result = deck_service.analyze(CODE, "standard")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["deck"]["total"], 39)
        self.assertEqual(result["deck"]["main"], "Japan")
        self.assertTrue(result["validation"]["valid"])
        self.assertEqual(len(result["cards"]), result["deck"]["distinct"])
        self.assertTrue(result["curve"]["mean_cost"] > 0)
        self.assertIn("coverage", result)

    def test_bad_code(self):
        with self.assertRaises(Exception):
            deck_service.analyze("%%38|bad", "standard")


class ProbeTest(unittest.TestCase):
    def test_102_act_promotes(self):
        catalog = common.load_catalog()
        facts = probe.probe_card("102_grenadier", catalog)
        self.assertTrue(facts["ok"])
        self.assertIn("晋升", facts["summary"])
        self.assertEqual(facts["not_exercised"], [])

    def test_deathrattle_marks_not_exercised(self):
        catalog = common.load_catalog()
        facts = probe.probe_card("13th_rifle_regiment", catalog)
        self.assertTrue(any("亡计" in item for item in facts["not_exercised"]))

    def test_order_probe_has_observable_change(self):
        catalog = common.load_catalog()
        facts = probe.probe_card("fiery_ambush", catalog)
        self.assertEqual(facts["scenario"], "order_probe")
        self.assertTrue(facts["ok"])


if __name__ == "__main__":
    unittest.main()
