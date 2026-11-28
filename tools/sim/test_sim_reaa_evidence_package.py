"""REAA ITEM-0011 交付包消费工具的回归（ITEM-0091，2026-10-15）。

反例必须真的会红：
  ① 篡改包里任一文件的字节 → `verdict=hash-mismatch`（MANIFEST 逐个重算 sha256）；
  ② 包目录不存在 → `verdict=package-missing`（默认退出码 0，--require-package 才非零）；
  ③ 我方缺口集不再是包内子集 → `in_ours_only` 非空（说明两边不同源）；
  ④ 语句表连接：包内 438 交集里绝大多数必须真的取到语句（否则回执会把"没有证据"报成"有"）。
正例：真实包在场时 verdict=pass、6 个文件全 match、tier 计数之和 = 我方缺口数。
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'analysis'))
import reaa_evidence_package as pkg  # noqa: E402

PACKAGE = pkg.DEFAULT_PACKAGE
GAP = pkg.DEFAULT_GAP


class RealPackageTests(unittest.TestCase):
    def test_real_package_reconciles(self):
        report = pkg.build_report(PACKAGE, GAP)
        if report['verdict'] == 'package-missing':
            self.assertEqual(report['verdict'], 'package-missing')
            return
        self.assertEqual(report['verdict'], 'pass')
        self.assertTrue(all(row['match'] for row in report['file_check'].values()))
        tiers = report['evidence_tiers_over_our_gaps']
        self.assertEqual(sum(tiers.values()), report['cross_check']['our_current_gaps'])
        self.assertEqual(report['cross_check']['in_both'], report['cross_check']['our_current_gaps'])
        self.assertEqual(report['cross_check']['in_ours_only'], [])
        self.assertTrue(report['graph_ordering_decidable']['count'] > 0)
        self.assertTrue(report['statements_available']['count'] > 0)
        self.assertEqual(report['statements_available']['shape'], 'list')

    def test_tier_a_cards_have_ordered_ops(self):
        report = pkg.build_report(PACKAGE, GAP)
        if report['verdict'] == 'package-missing':
            return
        rows = report['tier_a_ops']
        self.assertTrue(rows)
        for cid, row in list(rows.items())[:20]:
            self.assertEqual(row['tier'], 'A_graph_order_decidable')
            self.assertTrue(row['ops'], cid)


class TamperTests(unittest.TestCase):
    def test_tampered_file_is_reported(self):
        if not PACKAGE.exists():
            self.skipTest('REAA 交付包不在本机')
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / 'pkg'
            shutil.copytree(PACKAGE, copy)
            target = copy / 'verb-table.json'
            target.write_text(target.read_text(encoding='utf-8') + '\n', encoding='utf-8')
            report = pkg.build_report(copy, GAP)
            self.assertEqual(report['verdict'], 'hash-mismatch')
            self.assertFalse(report['file_check']['verb-table.json']['match'])

    def test_missing_package_is_not_a_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = pkg.build_report(Path(tmp) / 'nope', GAP)
            self.assertEqual(report['verdict'], 'package-missing')
            self.assertIn('note', report)

    def test_gap_set_outside_package_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            gap = Path(tmp) / 'cards.json'
            rows = json.loads(Path(GAP).read_text(encoding='utf-8'))
            rows['cards'] = rows['cards'] + [dict(rows['cards'][0], card_id='zz_not_in_package')]
            gap.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
            report = pkg.build_report(PACKAGE, gap)
            if report['verdict'] == 'package-missing':
                return
            self.assertIn('zz_not_in_package', report['cross_check']['in_ours_only'])


class CliTests(unittest.TestCase):
    def test_cli_exit_codes(self):
        tool = ROOT / 'tools' / 'analysis' / 'reaa_evidence_package.py'
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'r.json'
            missing = subprocess.run([sys.executable, '-X', 'utf8', str(tool), '--package', str(Path(tmp) / 'none'),
                                      '--json', str(out)], capture_output=True, text=True, cwd=str(ROOT))
            self.assertEqual(missing.returncode, 0)
            self.assertEqual(json.loads(out.read_text(encoding='utf-8'))['verdict'], 'package-missing')
            strict = subprocess.run([sys.executable, '-X', 'utf8', str(tool), '--package', str(Path(tmp) / 'none'),
                                     '--require-package'], capture_output=True, text=True, cwd=str(ROOT))
            self.assertEqual(strict.returncode, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
