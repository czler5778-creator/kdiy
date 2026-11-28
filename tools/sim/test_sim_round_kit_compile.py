"""批量语法预检保持全文件覆盖，失败不得进入套件。"""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('round_kit', ROOT / 'tools/round_kit.py')
kit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kit)


class BatchCompileTests(unittest.TestCase):
    def test_green_path_compiles_all_files_once(self):
        calls = []
        def fake(*args):
            calls.append(args)
            output = ("{'passed': True}\n" if args[0] == 'artifacts/sim/verify_batch18.py'
                      else ('{"ok": true}\n' if (args[0].endswith('e2e_capability_cycle.py') or args[0].endswith('full_pool_1646.py'))
                            else ('{"result": "PASS", "cases": []}\n' if args[0].endswith('owner_question_gate.py')
                            else 'gates: 8 | passed: 8 | result: PASS\n')))
            return subprocess.CompletedProcess(args, 0, output, '')
        options = SimpleNamespace(json='', suite_report='unused', batch='test')
        with patch.object(kit, '_py', side_effect=fake), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(kit.cmd_check(options), 0)
        compiles = [c for c in calls if c[:2] == ('-m', 'py_compile')]
        # 轮 335：套件数接近 480，一次性命令行会撞 Windows 长度上限（WinError 206）
        # ⇒ round_kit 改为分块预编译；此处验证「所有文件都被编译且每块不超 80 个路径」。
        self.assertGreaterEqual(len(compiles), 1)
        self.assertTrue(all(len(c[2:]) <= 80 for c in compiles), '每块不超过 80 个路径')
        compiled_paths = set()
        for c in compiles:
            compiled_paths.update(c[2:])
        self.assertEqual(compiled_paths, {str(p.relative_to(ROOT)) for p in kit.SIM.glob('*.py')})

    def test_long_runner_metadata_does_not_hide_pass(self):
        def fake(*args):
            output = (repr({'source_hash': 'x' * 200, 'passed': True}) + '\n'
                      if args[0] == 'artifacts/sim/verify_batch18.py' else ('{"ok": true}\n' if (args[0].endswith('e2e_capability_cycle.py') or args[0].endswith('full_pool_1646.py'))
                            else ('{"result": "PASS", "cases": []}\n' if args[0].endswith('owner_question_gate.py')
                            else 'gates: 8 | passed: 8 | result: PASS\n')))
            return subprocess.CompletedProcess(args, 0, output, '')
        options = SimpleNamespace(json='', suite_report='unused', batch='test')
        with patch.object(kit, '_py', side_effect=fake), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(kit.cmd_check(options), 0)

    def test_false_summary_with_zero_exit_is_rejected(self):
        def fake(*args):
            output = (repr({'passed': False}) + '\n'
                      if args[0] == 'artifacts/sim/verify_batch18.py' else ('{"ok": true}\n' if (args[0].endswith('e2e_capability_cycle.py') or args[0].endswith('full_pool_1646.py'))
                            else ('{"result": "PASS", "cases": []}\n' if args[0].endswith('owner_question_gate.py')
                            else 'gates: 8 | passed: 8 | result: PASS\n')))
            return subprocess.CompletedProcess(args, 0, output, '')
        options = SimpleNamespace(json='', suite_report='unused', batch='test')
        with patch.object(kit, '_py', side_effect=fake), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(kit.cmd_check(options), 1)

    def test_suite_metadata_cannot_impersonate_gate_pass(self):
        for gate_output in ('', 'gates: 8 | passed: 7 | result: PASS\n',
                            'gates: 8 | passed: 7 | result: FAIL\n'):
            def fake(*args):
                if args[0] == 'artifacts/sim/verify_batch18.py':
                    output = repr({'note': 'result: PASS', 'passed': True}) + '\n'
                elif args[0] == 'tools/mechanics/gates.py':
                    output = gate_output
                else:
                    output = ''
                return subprocess.CompletedProcess(args, 0, output, '')
            options = SimpleNamespace(json='', suite_report='unused', batch='test')
            with patch.object(kit, '_py', side_effect=fake), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(kit.cmd_check(options), 1)

    def test_red_batch_stops_suite_and_reports_file(self):
        calls = []
        def fake(*args):
            calls.append(args)
            return subprocess.CompletedProcess(args, 1, '', 'SyntaxError: test injection')
        options = SimpleNamespace(json='', suite_report='unused', batch='test')
        with patch.object(kit, '_py', side_effect=fake), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(kit.cmd_check(options), 1)
        self.assertTrue(all(c[:2] == ('-m', 'py_compile') for c in calls))

    def test_green_check_leaves_a_rollback_snapshot(self):
        """一次全绿要自动留一份"最近绿色源码"快照（修"开工前忘 snap"这个已出现两次的过程缺陷）。"""
        import json as _json
        import tempfile
        calls = []
        def fake(*args):
            calls.append(args)
            output = ("{'passed': True}\n" if args[0] == 'artifacts/sim/verify_batch18.py'
                      else ('{"ok": true}\n' if (args[0].endswith('e2e_capability_cycle.py') or args[0].endswith('full_pool_1646.py'))
                            else ('{"result": "PASS", "cases": []}\n' if args[0].endswith('owner_question_gate.py')
                            else 'gates: 8 | passed: 8 | result: PASS\n')))
            return subprocess.CompletedProcess(args, 0, output, '')
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / 'check.json'
            options = SimpleNamespace(json=str(report), suite_report='unused', batch='test')
            with patch.object(kit, '_py', side_effect=fake), \
                 patch.object(kit, 'SNAPS', Path(tmp) / 'snaps'), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(kit.cmd_check(options), 0)
            steps = _json.loads(report.read_text(encoding='utf-8'))
            snap = [s for s in steps if s.get('step') == 'green_snapshot']
            self.assertEqual(len(snap), 1, '全绿必须留快照步骤')
            self.assertGreater(snap[0]['files'], 0)
            self.assertTrue((Path(tmp) / 'snaps' / 'rollback-latest-green' / 'MANIFEST.json').exists())
            immutable = Path(tmp) / 'snaps' / ('green-' + snap[0]['sha256_16'])
            self.assertTrue((immutable / 'MANIFEST.json').exists(), '不可变历史快照必须保留')

    def test_red_check_does_not_leave_a_snapshot(self):
        import json as _json
        import tempfile
        def fake(*args):
            output = (repr({'passed': False}) + '\n'
                      if args[0] == 'artifacts/sim/verify_batch18.py'
                      else 'gates: 8 | passed: 7 | result: FAIL\n')
            return subprocess.CompletedProcess(args, 0, output, '')
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / 'check.json'
            options = SimpleNamespace(json=str(report), suite_report='unused', batch='test')
            with patch.object(kit, '_py', side_effect=fake), \
                 patch.object(kit, 'SNAPS', Path(tmp) / 'snaps'), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(kit.cmd_check(options), 1)
            steps = _json.loads(report.read_text(encoding='utf-8'))
            self.assertEqual([s for s in steps if s.get('step') == 'green_snapshot'], [])
            self.assertFalse((Path(tmp) / 'snaps').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
