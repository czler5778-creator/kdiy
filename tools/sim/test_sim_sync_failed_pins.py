"""`sync_failed_pins`（W-12 pin 同步自动化）回归：解析、唯一 pin 定位、安全边界、幂等。

只在临时目录里构造夹具（不写真实仓库），所以本套件不改变任何真实 pin。
覆盖：
  ① 失败块解析（file/line/message）；
  ② 整数常量 pin、`EXPECTED['key']` 字典 pin、整数元组 pin、`EXPECTED_*_BEFORE ± N` 派生 pin、
     计数型键后的内联字面量 pin 都能同步到运行时值；
  ③ 非计数断言（damage/词条名等）**一个字节都不动**；
  ④ 敏感 pin（rng/hash/seed）默认拒绝，`--allow-sensitive` 才改；
  ⑤ 超 `--max-delta` 的大跳默认拒绝（`--allow-large` 才改）；
  ⑥ 同一 pin 在一次运行里重复失败只改一次；第二次再跑（幂等）不再改；
  ⑦ 解析不出唯一 pin / 候选不唯一时拒绝。
"""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
import unittest.mock

SIM = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SIM))
import sync_failed_pins as sfp  # noqa: E402


SAMPLE_OUTPUT = '''test_multi (__main__.T.test_multi) ... FAIL
test_other (__main__.T.test_other) ... ok

======================================================================
FAIL: test_multi (__main__.T.test_multi)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "{file}", line 6, in test_multi
    self.assertEqual(summary['move_ok'], EXPECTED_MOVE_OK,
                     '能移动的卡数变了')
AssertionError: 353 != 350 : 能移动的卡数变了

----------------------------------------------------------------------
Ran 2 tests in 0.001s

FAILED (failures=1)
'''


def make_report(path, line, message):
    return {'rows': [{'suite': 'test_fixture.py', 'exit_code': 1,
                      'output': ('=' * 70 + '\nFAIL: test_fixture (__main__.T.test_fixture)\n'
                                 + '-' * 70 + '\nTraceback (most recent call last):\n'
                                 + '  File "%s", line %d, in test_fixture\n'
                                 % (path, line)
                                 + '    self.assertEqual(actual, pin)\n'
                                 + 'AssertionError: %s\n' % message)}]}


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        sim = pathlib.Path(self._tmp.name) / 'sim'
        sim.mkdir()
        self.path = sim / 'test_fixture.py'

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, text):
        self.path.write_text(text, encoding='utf-8')
        return len(self.path.read_text(encoding='utf-8').splitlines())

    def run_sync(self, line, message, path=None, **kwargs):
        target = path or self.path
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            changes, refusals = sfp.sync(make_report(target, line, message), **kwargs)
        return changes, refusals, buf.getvalue()

    def text(self):
        return self.path.read_text(encoding='utf-8')


class ParseTests(unittest.TestCase):
    def test_failure_block_parsed(self):
        with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False, encoding='utf-8') as handle:
            handle.write('\n' * 5)
            name = handle.name
        parsed = sfp.parse_failures(SAMPLE_OUTPUT.format(file=name))
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]['line'], 6)
        self.assertEqual(parsed[0]['message'], '353 != 350 : 能移动的卡数变了')

    def test_value_parsers(self):
        self.assertEqual(sfp.parse_values('353 != 350'), ('int', 353, 350))
        self.assertEqual(sfp.parse_values('(410, 5, 19) != (410, 5, 18)'),
                         ('tuple', (410, 5, 19), (410, 5, 18)))
        self.assertEqual(sfp.parse_values("{'a': 1, 'b': 2} != {'a': 1, 'b': 3}"),
                         ('dict', {'a': 1, 'b': 2}, {'a': 1, 'b': 3}))
        self.assertIsNone(sfp.parse_values("'x' != 'y'"))
        self.assertIsNone(sfp.parse_values('初态应恰有 1 张单位'))


class ConstPinTests(FixtureCase):
    def test_const_pin_synced(self):
        lines = self.write('EXPECTED_MOVE_OK = 350\n' + '\n' * 3
                           + 'def f():\n    self.assertEqual(x, EXPECTED_MOVE_OK)\n')
        changes, refusals, _ = self.run_sync(6, '353 != 350', apply=True)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]['kind'], 'const')
        self.assertIn('EXPECTED_MOVE_OK = 353', self.text())
        self.assertEqual(refusals, [])
        self.assertEqual(len(self.text().splitlines()), lines)

    def test_idempotent_second_pass(self):
        self.write('EXPECTED_MOVE_OK = 350\n' + '\n' * 3
                   + 'def f():\n    self.assertEqual(x, EXPECTED_MOVE_OK)\n')
        self.run_sync(6, '353 != 350', apply=True)
        changes, refusals, _ = self.run_sync(6, '353 != 350', apply=True)
        self.assertEqual(changes, [])
        self.assertTrue(any('已是运行时值' in reason for _, _, reason in refusals))

    def test_duplicate_failure_same_pin_one_change(self):
        self.write('EXPECTED_MOVE_OK = 350\n' + '\n' * 3
                   + 'def f():\n    self.assertEqual(x, EXPECTED_MOVE_OK)\n'
                   + 'def g():\n    self.assertEqual(y, EXPECTED_MOVE_OK)\n')
        report = make_report(self.path, 6, '353 != 350')
        report['rows'][0]['output'] += report['rows'][0]['output']
        with contextlib.redirect_stdout(io.StringIO()):
            changes, _ = sfp.sync(report, apply=True)
        self.assertEqual(len(changes), 1)
        self.assertEqual(self.text().count('EXPECTED_MOVE_OK = 353'), 1)


class DictPinTests(FixtureCase):
    def test_expected_dict_entry_synced(self):
        self.write("EXPECTED = {\n    'move_capable': 350,\n    'other': 7,\n}\n"
                   + '\n' * 3 + "def f():\n    self.assertEqual(r['move_capable'], EXPECTED['move_capable'])\n")
        changes, _, _ = self.run_sync(9, '353 != 350', apply=True)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]['kind'], 'dict')
        text = self.text()
        self.assertIn("'move_capable': 353", text)
        self.assertIn("'other': 7", text)          # 未涉及的项一个字节不动

    def test_expected_const_dict_synced(self):
        self.write("EXPECTED_BUCKETS = {'缺模板': 236, '可加宽': 11}\n"
                   + '\n' * 3 + "def f():\n    self.assertEqual(r['buckets'], EXPECTED_BUCKETS)\n")
        changes, _, _ = self.run_sync(6, "{'缺模板': 236, '可加宽': 12} != {'缺模板': 236, '可加宽': 11}",
                                      apply=True)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]['kind'], 'const_dict')
        self.assertIn("'可加宽': 12", self.text())
        self.assertIn("'缺模板': 236", self.text())


class TupleAndDerivedTests(FixtureCase):
    def test_tuple_pin_synced(self):
        self.write('EXPECTED_UNWIRED_SPLIT = (410, 5, 18)\n' + '\n' * 3
                   + 'def f():\n    self.assertEqual(tuple(r), EXPECTED_UNWIRED_SPLIT)\n')
        changes, _, _ = self.run_sync(6, '(410, 5, 19) != (410, 5, 18)', apply=True)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]['kind'], 'tuple')
        self.assertIn('EXPECTED_UNWIRED_SPLIT = (410, 5, 19)', self.text())

    def test_derived_pin_synced(self):
        self.write('EXPECTED_COMPILE_GAP_BEFORE = 472\n' + '\n' * 3
                   + 'def f():\n    self.assertEqual(gap, EXPECTED_COMPILE_GAP_BEFORE - 228)\n')
        changes, _, _ = self.run_sync(6, '245 != 244', apply=True)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]['kind'], 'derived')
        self.assertIn('EXPECTED_COMPILE_GAP_BEFORE - 227', self.text())

    def test_inline_literal_count_pin_synced(self):
        self.write("def f():\n    self.assertEqual(r['complete_cards'], 1335,\n"
                   "                     '第 31 轮：…')\n")
        changes, _, _ = self.run_sync(2, '1336 != 1335', apply=True)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]['kind'], 'literal')
        self.assertIn("r['complete_cards'], 1336", self.text())


class SafetyTests(FixtureCase):
    def test_non_count_assertion_untouched(self):
        old = ("def f():\n    self.assertEqual(reading['results'][0]['damage'], 3)\n")
        self.write(old)
        changes, refusals, _ = self.run_sync(2, '3 != 2', apply=True)
        self.assertEqual(changes, [])
        self.assertTrue(any('真缺陷' in reason or '无法定位' in reason for *_, reason in refusals))
        self.assertEqual(self.text(), old)

    def test_sensitive_pin_refused_by_default(self):
        old = 'EXPECTED_ENGINE_RNG_CALLS = 2\n' + '\n' * 3 + \
              'def f():\n    self.assertEqual(calls, EXPECTED_ENGINE_RNG_CALLS)\n'
        self.write(old)
        changes, refusals, _ = self.run_sync(6, '3 != 2', apply=True)
        self.assertEqual(changes, [])
        self.assertTrue(any('敏感' in reason for *_, reason in refusals))
        self.assertEqual(self.text(), old)
        changes, _, _ = self.run_sync(6, '3 != 2', apply=True, allow_sensitive=True)
        self.assertEqual(len(changes), 1)
        self.assertIn('EXPECTED_ENGINE_RNG_CALLS = 3', self.text())

    def test_large_delta_refused_by_default(self):
        old = 'EXPECTED_ROWS = 1000\n' + '\n' * 3 + \
              'def f():\n    self.assertEqual(rows, EXPECTED_ROWS)\n'
        self.write(old)
        changes, refusals, _ = self.run_sync(6, '1200 != 1000', apply=True)
        self.assertEqual(changes, [])
        self.assertTrue(any('max-delta' in reason for *_, reason in refusals))
        self.assertEqual(self.text(), old)
        changes, _, _ = self.run_sync(6, '1200 != 1000', apply=True, allow_large=True)
        self.assertEqual(len(changes), 1)
        self.assertIn('EXPECTED_ROWS = 1200', self.text())

    def test_ambiguous_candidates_refused(self):
        old = ('EXPECTED_A = 12\nEXPECTED_B = 12\n' + '\n' * 3
               + 'def f():\n    self.assertEqual(v, EXPECTED_A - 2 if q else EXPECTED_B - 2)\n')
        self.write(old)
        changes, refusals, _ = self.run_sync(7, '11 != 10', apply=True)
        self.assertEqual(changes, [])
        self.assertTrue(any('不唯一' in reason for *_, reason in refusals))
        self.assertEqual(self.text(), old)

    def test_non_sim_path_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'test_elsewhere.py'
            path.write_text('EXPECTED_X = 1\n', encoding='utf-8')
            changes, refusals, _ = self.run_sync(1, '2 != 1', path=path, apply=True)
            # 夹具路径在 temp/sim 之外时由 sync() 的目录守卫拒绝
            self.assertEqual(changes, [])
            self.assertTrue(any('不在 tools/sim 下' in reason for *_, reason in refusals))


class EvidenceJsonTests(FixtureCase):
    def test_dry_run_does_not_write(self):
        old = 'EXPECTED_MOVE_OK = 350\n' + '\n' * 3 + \
              'def f():\n    self.assertEqual(x, EXPECTED_MOVE_OK)\n'
        self.write(old)
        changes, _, output = self.run_sync(6, '353 != 350')
        self.assertEqual(len(changes), 1)
        self.assertIn('[dry]', output)
        self.assertEqual(self.text(), old)


class FixedPointTests(FixtureCase):
    """轮 120 dogfood：unittest 一个方法在第一条失败断言处中止 ⇒ 一串 pin 需固定点循环。"""

    def test_verify_loops_until_green(self):
        self.write('EXPECTED_A = 1\nEXPECTED_B = 2\n')
        with self.path.open('a', encoding='utf-8') as handle:
            handle.write('\n' * 2 + 'def f():\n'
                         '    self.assertEqual(v, EXPECTED_A)\n'
                         '    self.assertEqual(w, EXPECTED_B)\n')
        line_a, line_b = 6, 7

        def make(path, line, message):
            return make_report(path, line, message)

        reports = [make(self.path, line_a, '9 != 1'),
                   make(self.path, line_b, '8 != 2'),
                   {'rows': [{'suite': 'test_fixture.py', 'exit_code': 0, 'output': 'OK'}]}]
        output_json = pathlib.Path(self._tmp.name) / 'evidence.json'

        with unittest.mock.patch.object(sfp, 'run_suites_for',
                                        side_effect=lambda _args: reports.pop(0)), \
                unittest.mock.patch.object(sys, 'argv',
                                           ['sync_failed_pins.py', '--suites', 'test_fixture.py',
                                            '--apply', '--verify', '--json', str(output_json),
                                            '--report-out',
                                            str(pathlib.Path(self._tmp.name) / 'run.json')]), \
                contextlib.redirect_stdout(io.StringIO()):
            code = sfp.main()

        self.assertEqual(code, 0)
        text = self.text()
        self.assertIn('EXPECTED_A = 9', text)
        self.assertIn('EXPECTED_B = 8', text, '第二轮报告里的 pin 必须也被同步（固定点）')
        self.assertTrue(output_json.exists())

    def test_verify_green_after_single_pass(self):
        self.write('EXPECTED_MOVE_OK = 350\n' + '\n' * 3
                   + 'def f():\n    self.assertEqual(x, EXPECTED_MOVE_OK)\n')
        green = {'rows': [{'suite': 'test_fixture.py', 'exit_code': 0, 'output': 'OK'}]}
        reports = [make_report(self.path, 6, '353 != 350'), green]
        with unittest.mock.patch.object(sfp, 'run_suites_for',
                                        side_effect=lambda _args: reports.pop(0)), \
                unittest.mock.patch.object(sys, 'argv',
                                           ['sync_failed_pins.py', '--suites', 'test_fixture.py',
                                            '--apply', '--verify', '--report-out',
                                            str(pathlib.Path(self._tmp.name) / 'run.json')]), \
                contextlib.redirect_stdout(io.StringIO()):
            code = sfp.main()
        self.assertEqual(code, 0)
        self.assertIn('EXPECTED_MOVE_OK = 353', self.text())


if __name__ == '__main__':
    unittest.main()
