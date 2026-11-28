"""W-08 无牌文单位矩阵回归（轮 349）。

断言：
  ① 矩阵与卡池一致：93 张无牌文单位，兵种/国家聚合自洽；
  ② 每张无牌文单位：`supported_turn_card=True` 且编译计划为 None（无触发面）；
  ③ 反例：有牌文的单位不得混入矩阵；
  ④ 矩阵文件可确定性重建（逐字节相同）；
  ⑤ 白板单位可正常部署（抽样 12 张，覆盖 5 兵种）且不产生触发回执。
"""
import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import effect_lang  # noqa: E402
import machine_turn_support as mts  # noqa: E402
import no_effect_matrix as nem  # noqa: E402
from actions import Actions  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

EXPECTED_NO_EFFECT_UNITS = 93


class NoEffectMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.matrix = nem.build(cls.facts)

    def test_matrix_matches_catalog(self):
        self.assertEqual(self.matrix["no_effect_units"], EXPECTED_NO_EFFECT_UNITS)
        self.assertEqual(len(self.matrix["rows"]), EXPECTED_NO_EFFECT_UNITS)
        self.assertEqual(sum(self.matrix["by_type"].values()), EXPECTED_NO_EFFECT_UNITS)
        self.assertEqual(sum(self.matrix["by_faction"].values()), EXPECTED_NO_EFFECT_UNITS)
        self.assertEqual(self.matrix["units_total"], 959)

    def test_every_blank_unit_is_supported_and_uncompiled(self):
        for row in self.matrix["rows"]:
            with self.subTest(card=row["card_id"]):
                self.assertTrue(mts.supported_turn_card(self.facts, row["card_id"]))
                self.assertIsNone(row["compiled_template"], "无牌文不应编译出模板")
                self.assertEqual((row["effect"] or "").strip(), "")

    def test_no_texted_unit_leaks_in(self):
        ids = {row["card_id"] for row in self.matrix["rows"]}
        for cid in self.facts.catalog.cards:
            row = self.facts.get(cid)
            if row.get("type") not in nem.UNIT_TYPES:
                continue
            if cid in ids:
                self.assertEqual((row.get("effect") or "").strip(), "")
            elif (row.get("effect") or "").strip() == "":
                self.fail("空牌文单位漏进矩阵：%s" % cid)

    def test_matrix_file_is_deterministic(self):
        path = nem.write(nem.build(self.facts))
        before = path.read_text(encoding="utf-8")
        proc = subprocess.run([sys.executable, "-X", "utf8",
                               str(ROOT / "tools" / "sim" / "no_effect_matrix.py")],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(path.read_text(encoding="utf-8"), before)
        payload = json.loads(before)
        self.assertEqual(payload["supported_count"], EXPECTED_NO_EFFECT_UNITS)
        self.assertEqual(payload["compiled_none_count"], EXPECTED_NO_EFFECT_UNITS)

    def test_sample_blanks_deploy_cleanly(self):
        by_type = {}
        for row in self.matrix["rows"]:
            by_type.setdefault(row["type"], []).append(row["card_id"])
        picks = [by_type[t][0] for t in nem.UNIT_TYPES] + \
                [row["card_id"] for row in self.matrix["rows"][:7]]
        for cid in picks:
            with self.subTest(card=cid):
                gs = build_state(self.facts, {
                    'self': {'cp': 40, 'slots': 10, 'hand': [cid], 'deck': ['102nd_rifles'] * 3},
                    'opp': {'cp': 40, 'slots': 10, 'deck': ['102nd_rifles'] * 3}})
                gs.active = 'self'
                actions = Actions(gs, RuleRegistry().as_actions_rules())
                result = actions.deploy('self', gs.players['self'].hand[0])
                actions.drain_events(result.get('event'))
                self.assertTrue(result.get('ok'), result)
                self.assertEqual(len(gs.players['self'].units_on_board()), 1)
                self.assertFalse(getattr(gs, 'deploy_triggers', None),
                                 "无牌文单位不应产生部署触发回执")


if __name__ == "__main__":
    unittest.main(verbosity=2)
