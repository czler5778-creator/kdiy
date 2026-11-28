"""tools/sim/batch_close.py 的正反用例。

跑：python -X utf8 tools/sim/test_sim_batch_close.py
（也可从项目根跑：python -X utf8 tools/sim/test_sim_batch_close.py）

安全约定：本测试**不修改**真实的 docs/STATE.md、docs/INDEX.md、docs/工作项登记册.md。
所有会写文件的路径都在 tempfile.TemporaryDirectory() 里对自造最小副本执行；
对真实仓库只做只读断言（precheck / 套件枚举），不落任何字节。
"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import batch_close  # noqa: E402

REAL_ROOT = pathlib.Path(__file__).resolve().parents[2]

SAMPLE_STATE = (
    '2026-10-07 用户采用ITEM-0091效率调整：夹具顶部区块。\n'
    '\n'
    '2026-10-07 ITEM-0091 第十八批：旧批次记录（夹具）。\n'
    '\n'
    '2026-10-06 ITEM-0091 第十七批：更旧记录（夹具）。\n'
)

HEADER = ('| id | title | module | type | status | severity | blocks_acceptance | parent | '
          'clause | evidence | owner_role | direction | acceptance |')
HEADER_SEP = '|---|---|---|---|---|---|---|---|---|---|---|---|---|'


def registry_text(rows=None):
    if rows is None:
        rows = [
            '| ITEM-0001 | 夹具甲 | product | epic | 完成 | — | 否 | — | 旧条款 | 旧证据 '
            '| Codex | DIR-0004 | 旧验收 |',
            '| ITEM-0091 | 夹具乙 | simulation | epic | 进行中 | — | 否 | ITEM-0018 | 旧条款 '
            '| 第九批：旧证据 | Codex | DIR-0004 | 旧验收口径 |',
        ]
    return '\n'.join(['# 工作项登记册', '', HEADER, HEADER_SEP] + rows) + '\n'


def make_root(tmp):
    root = pathlib.Path(tmp)
    for rel in ('tools/sim', 'tools/mechanics', 'collab-system/platform',
                'docs', 'docs/tasks', 'artifacts/sim'):
        (root / rel).mkdir(parents=True, exist_ok=True)
    for name in ('receipt_effect_coverage.py', 'receipt_death_clause.py',
                 'receipt_death_coverage.py', 'test_sim_fixture.py'):
        (root / 'tools/sim' / name).write_text('# stub\n', encoding='utf-8')
    for name in ('gates.py', 'manifest.py'):
        (root / 'tools/mechanics' / name).write_text('# stub\n', encoding='utf-8')
    (root / 'collab-system/platform/l4_cli.py').write_text('# stub\n', encoding='utf-8')
    (root / 'docs/STATE.md').write_text(SAMPLE_STATE, encoding='utf-8')
    (root / 'docs/INDEX.md').write_text(SAMPLE_STATE, encoding='utf-8')
    (root / 'docs/工作项登记册.md').write_text(registry_text(), encoding='utf-8')
    return root


def facts(**overrides):
    base = dict(
        batch=19,
        date='2026-10-07',
        title='第十九批：夹具批次（非真实批次）',
        summary_lines=['ITEM-0091 第十九批：夹具摘要，仅供测试。'],
        task_doc='docs/tasks/2026-10-07-fixture.md',
        evidence=[{'path': 'artifacts/sim/batch18-tests.json', 'note': '夹具引用'}],
        rollback_dir='artifacts/sim/batch18-before',
        registry_evidence_append='第十九批：夹具追加证据',
        registry_acceptance='旧验收口径',
        still_manual=['写任务文档正文', '独立审查'],
    )
    base.update(overrides)
    return base


def snapshot(root):
    data = {}
    for path in sorted(pathlib.Path(root).rglob('*')):
        if path.is_file() and path.relative_to(root).as_posix() != 'platform/local/workpool.lock':
            data[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return data


def run_main(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = batch_close.main(argv)
    return code, buf.getvalue()


def write_facts(root, payload):
    path = pathlib.Path(root) / 'facts.json'
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return path


STUB_COMMAND = (
    "import os, sys\n"
    "name = os.path.basename(os.path.abspath(__file__))\n"
    "log = os.environ.get('BC_STUB_LOG')\n"
    "if log:\n"
    "    open(log, 'a', encoding='utf-8').write(name + '\\n')\n"
    "if os.environ.get('BC_STUB_FAIL') == name:\n"
    "    sys.stderr.write('stub failure: %s\\n' % name)\n"
    "    sys.exit(5)\n"
    "print('stub ok: %s' % name)\n"
)

STUB_TEST = (
    "import os, sys\n"
    "name = os.path.basename(os.path.abspath(__file__))\n"
    "log = os.environ.get('BC_STUB_LOG')\n"
    "if log:\n"
    "    open(log, 'a', encoding='utf-8').write(name + '\\n')\n"
    "fail = os.environ.get('BC_STUB_TEST_FAIL') == '1'\n"
    "print('test_fixture (__main__.T.test_a) ... ok')\n"
    "print()\n"
    "print('Ran 3 tests in 0.001s')\n"
    "print()\n"
    "print('FAILED (failures=1)' if fail else 'OK')\n"
    "sys.exit(1 if fail else 0)\n"
)

STUB_COMMAND_RELS = (
    'tools/sim/receipt_effect_coverage.py',
    'tools/sim/receipt_death_clause.py',
    'tools/sim/receipt_death_coverage.py',
    'tools/mechanics/gates.py',
    'tools/mechanics/manifest.py',
    'collab-system/platform/l4_cli.py',
)


def make_exec_root(tmp):
    """最小副本 + 可执行桩命令：用于验证收尾流水线的顺序与中止语义（不跑真实脚本）。"""
    root = make_root(tmp)
    for rel in STUB_COMMAND_RELS:
        (root / rel).write_text(STUB_COMMAND, encoding='utf-8')
    (root / 'tools/sim/test_sim_fixture.py').write_text(STUB_TEST, encoding='utf-8')
    return root


def read_calls(tmp):
    log = pathlib.Path(tmp) / 'calls.log'
    if not log.is_file():
        return []
    return [line for line in log.read_text(encoding='utf-8').split('\n') if line]


DOC_RELS = ('docs/STATE.md', 'docs/INDEX.md', 'docs/工作项登记册.md')


class ValidationTests(unittest.TestCase):
    def test_missing_fields_are_all_listed(self):
        payload = {'batch': 19}
        problems = batch_close.validate_facts(payload)
        for name, _ in batch_close.FIELD_SPEC:
            if name == 'batch':
                continue
            self.assertTrue(any(name in p for p in problems), '未列出缺字段 %s: %s' % (name, problems))
        self.assertEqual(batch_close.main(['--facts', 'no-such-file.json']), batch_close.EXIT_REFUSED)

    def test_normal_run_missing_fields_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            payload = facts()
            for key in ('summary_lines', 'registry_acceptance', 'rollback_dir'):
                payload.pop(key)
            path = write_facts(root, payload)
            before = snapshot(root)
            code, out = run_main(['--facts', str(path), '--root', str(root)])
            self.assertEqual(code, batch_close.EXIT_REFUSED)
            for key in ('summary_lines', 'registry_acceptance', 'rollback_dir'):
                self.assertIn(key, out)
            self.assertNotIn('--check', out)
            self.assertEqual(snapshot(root), before, '拒绝时必须一个文件都没写')

    def test_bad_types_and_layout_breaks_rejected(self):
        self.assertTrue(batch_close.validate_facts(facts(batch=True)))
        self.assertTrue(batch_close.validate_facts(facts(date='10/07/2026')))
        self.assertTrue(batch_close.validate_facts(facts(summary_lines=['两行\n摘要'])))
        self.assertTrue(batch_close.validate_facts(
            facts(registry_acceptance='含|竖线')))
        self.assertTrue(batch_close.validate_facts(
            facts(registry_evidence_append='')))
        self.assertTrue(batch_close.validate_facts(facts(evidence=[])))
        self.assertTrue(batch_close.validate_facts(
            facts(evidence=[{'path': 'artifacts/x.json'}])))
        self.assertTrue(batch_close.validate_facts(facts(task_doc='C:/abs/x.md')))
        self.assertEqual(batch_close.validate_facts(facts()), [])

    def test_bad_json_and_missing_file_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            bad = pathlib.Path(root) / 'bad.json'
            bad.write_text('{not json', encoding='utf-8')
            before = snapshot(root)
            code, out = run_main(['--facts', str(bad), '--root', str(root)])
            self.assertEqual(code, batch_close.EXIT_REFUSED)
            self.assertIn('JSON', out)
            self.assertEqual(snapshot(root), before)


class CheckModeTests(unittest.TestCase):
    def test_check_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            path = write_facts(root, facts())
            before = snapshot(root)
            code, out = run_main(['--facts', str(path), '--root', str(root), '--check'])
            self.assertEqual(code, batch_close.EXIT_OK, out)
            self.assertIn('不会写任何文件', out)
            self.assertIn('校验通过', out)
            self.assertEqual(snapshot(root), before, '--check 必须不写任何文件')

    def test_check_accepts_bom_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            path = pathlib.Path(root) / 'facts-bom.json'
            path.write_text(json.dumps(facts(), ensure_ascii=False, indent=2),
                            encoding='utf-8-sig')
            code, out = run_main(['--facts', str(path), '--root', str(root), '--check'])
            self.assertEqual(code, batch_close.EXIT_OK, out)

    def test_check_rejects_missing_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            payload = facts()
            payload.pop('date')
            path = write_facts(root, payload)
            before = snapshot(root)
            code, out = run_main(['--facts', str(path), '--root', str(root), '--check'])
            self.assertEqual(code, batch_close.EXIT_REFUSED)
            self.assertIn('date', out)
            self.assertEqual(snapshot(root), before)

    def test_check_previews_registry_before_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            path = write_facts(root, facts())
            code, out = run_main(['--facts', str(path), '--root', str(root), '--check'])
            self.assertEqual(code, batch_close.EXIT_OK, out)
            self.assertIn('第九批：旧证据；第十九批：夹具追加证据', out)
            self.assertIn('旧验收口径', out)
            self.assertIn('旧验收口径', out)

    def test_check_refuses_when_registry_row_duplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            rows = [
                '| ITEM-0091 | 夹具乙 | simulation | epic | 进行中 | — | 否 | ITEM-0018 | 旧条款 '
                '| 第九批：旧证据 | Codex | DIR-0004 | 旧验收口径 |',
                '| ITEM-0091 | 重复行 | simulation | epic | 进行中 | — | 否 | ITEM-0018 | 旧条款 '
                '| 第九批：旧证据 | Codex | DIR-0004 | 旧验收口径 |',
            ]
            (root / 'docs/工作项登记册.md').write_text(registry_text(rows), encoding='utf-8')
            path = write_facts(root, facts())
            before = snapshot(root)
            code, out = run_main(['--facts', str(path), '--root', str(root), '--check'])
            self.assertEqual(code, batch_close.EXIT_REFUSED)
            self.assertIn('出现 2 次', out)
            self.assertEqual(snapshot(root), before)

    def test_check_refuses_when_dependency_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            (root / 'tools/sim/receipt_death_clause.py').unlink()
            path = write_facts(root, facts())
            code, out = run_main(['--facts', str(path), '--root', str(root), '--check'])
            self.assertEqual(code, batch_close.EXIT_REFUSED)
            self.assertIn('receipt_death_clause.py', out)


class StateIndexTests(unittest.TestCase):
    def test_record_line_starts_with_date(self):
        payload = facts(summary_lines=['甲。', '乙。'])
        self.assertEqual(batch_close.record_line(payload), '2026-10-07 甲。 乙。')

    def test_insert_position_is_after_top_block(self):
        payload = facts()
        text, status = batch_close.insert_record_text(SAMPLE_STATE, payload)
        self.assertEqual(status, 'inserted')
        lines = text.split('\n')
        self.assertEqual(lines[0], SAMPLE_STATE.split('\n')[0])
        self.assertEqual(lines[1], '')
        self.assertEqual(lines[2], batch_close.record_line(payload))
        self.assertEqual(lines[3], '')
        self.assertTrue(lines[4].startswith('2026-10-07 ITEM-0091 第十八批'),
                        '新行必须排在旧的批次记录之前: %r' % lines[4])
        self.assertNotIn('第十九批', lines[0])

    def test_idempotent_second_insert_skips(self):
        payload = facts()
        first, status = batch_close.insert_record_text(SAMPLE_STATE, payload)
        self.assertEqual(status, 'inserted')
        second, status2 = batch_close.insert_record_text(first, payload)
        self.assertEqual(status2, 'skipped')
        self.assertEqual(second, first)
        self.assertEqual(second.count('第十九批'), 1)

    def test_write_state_index_on_tmp_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            payload = facts()
            statuses = batch_close.write_state_index(root, payload)
            self.assertEqual(statuses['docs/STATE.md'], 'inserted')
            self.assertEqual(statuses['docs/INDEX.md'], 'inserted')
            for rel in ('docs/STATE.md', 'docs/INDEX.md'):
                text = (root / rel).read_text(encoding='utf-8')
                self.assertEqual(text.count('第十九批'), 1)
            again = batch_close.write_state_index(root, payload)
            self.assertEqual(again['docs/STATE.md'], 'skipped')
            self.assertEqual(again['docs/INDEX.md'], 'skipped')

    def test_detects_arabic_and_marker_batch_lines(self):
        text = '2026-10-07 顶部\n\n2026-10-07 ITEM-0091 batch19：旧\n\n'
        payload = facts()
        self.assertEqual(batch_close.find_existing_batch_line(text, 19), 2)
        self.assertIsNone(batch_close.find_existing_batch_line(text, 20))
        marked = '2026-10-07 顶部\n\n2026-10-07 ITEM-0091 第十九批：旧\n\n'
        self.assertEqual(batch_close.find_existing_batch_line(marked, 19), 2)
        custom = '2026-10-07 顶部\n\n2026-10-07 ITEM-0091 release-19-x：自定义标记\n\n'
        self.assertIsNone(batch_close.find_existing_batch_line(custom, 19))
        self.assertEqual(
            batch_close.find_existing_batch_line(custom, 19, marker='release-19-x'), 2)


class RegistryTests(unittest.TestCase):
    def test_parse_header_and_locate(self):
        lines = registry_text().split('\n')
        header = batch_close.parse_registry_header(lines)
        self.assertIsNotNone(header)
        _, colmap = header
        self.assertEqual(colmap['id'], 1)
        self.assertEqual(colmap['evidence'], HEADER.split('|').index(' evidence '))
        row = batch_close.locate_registry_row(lines, colmap)
        self.assertTrue(lines[row].startswith('| ITEM-0091 |'))

    def test_update_appends_evidence_and_preserves_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            payload = facts()
            result = batch_close.write_registry(root, payload)
            self.assertTrue(result['changed'])
            self.assertEqual(result['evidence'], 'appended')
            self.assertEqual(result['acceptance'], 'unchanged')
            lines = (root / 'docs/工作项登记册.md').read_text(encoding='utf-8').split('\n')
            _, colmap = batch_close.parse_registry_header(lines)
            row = batch_close.locate_registry_row(lines, colmap)
            cells = lines[row].split('|')
            self.assertEqual(len(cells), len(HEADER.split('|')), '改写不得增删列')
            self.assertEqual(cells[colmap['acceptance']].strip(), '旧验收口径')
            self.assertEqual(cells[colmap['evidence']].strip(),
                             '第九批：旧证据；第十九批：夹具追加证据')
            self.assertIn('| ITEM-0001 | 夹具甲', '\n'.join(lines))

    def test_update_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            payload = facts()
            batch_close.write_registry(root, payload)
            after_first = (root / 'docs/工作项登记册.md').read_bytes()
            second = batch_close.write_registry(root, payload)
            self.assertFalse(second['changed'])
            self.assertEqual(second['evidence'], 'skipped(已存在)')
            self.assertEqual(second['acceptance'], 'unchanged')
            self.assertEqual((root / 'docs/工作项登记册.md').read_bytes(), after_first)

    def test_missing_row_refuses_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            text = registry_text(['| ITEM-0001 | 夹具甲 | product | epic | 完成 | — | 否 | — '
                                  '| 旧条款 | 旧证据 | Codex | DIR-0004 | 旧验收 |'])
            (root / 'docs/工作项登记册.md').write_text(text, encoding='utf-8')
            before = snapshot(root)
            with self.assertRaises(batch_close.CloseError):
                batch_close.write_registry(root, facts())
            self.assertEqual(snapshot(root), before, '定位失败必须拒绝而不是盲写')

    def test_header_without_acceptance_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            text = registry_text().replace('| acceptance |', '| note |')
            (root / 'docs/工作项登记册.md').write_text(text, encoding='utf-8')
            before = snapshot(root)
            with self.assertRaises(batch_close.CloseError):
                batch_close.write_registry(root, facts())
            self.assertEqual(snapshot(root), before)

    def test_row_with_wrong_cell_count_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            text = registry_text(['| ITEM-0091 | 夹具乙 | simulation | epic | 进行中 | — | 否 '
                                  '| ITEM-0018 | 旧条款 | 旧证据 |'])
            (root / 'docs/工作项登记册.md').write_text(text, encoding='utf-8')
            with self.assertRaises(batch_close.CloseError):
                batch_close.write_registry(root, facts())


class PipelineTests(unittest.TestCase):
    """用桩命令验证执行顺序与中止语义：真实脚本（含写 docs 的门禁）一律不在测试里跑。"""

    def setUp(self):
        self._env = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)

    def test_full_pipeline_order_and_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_exec_root(tmp)
            os.environ['BC_STUB_LOG'] = str(pathlib.Path(tmp) / 'calls.log')
            path = write_facts(root, facts())
            code, out = run_main(['--facts', str(path), '--root', str(root)])
            self.assertEqual(code, batch_close.EXIT_OK, out)
            self.assertEqual(read_calls(tmp), [
                'test_sim_fixture.py', 'receipt_effect_coverage.py', 'receipt_death_clause.py',
                'receipt_death_coverage.py', 'gates.py', 'manifest.py', 'l4_cli.py'])
            tests = json.loads((root / 'artifacts/sim/batch19-tests.json').read_text(encoding='utf-8'))
            self.assertEqual((tests['suites'], tests['tests'], tests['skipped'], tests['passed']),
                             (1, 3, 0, True))
            self.assertEqual(tests['item'], 'ITEM-0091')
            gates = json.loads((root / 'artifacts/sim/batch19-gates.json').read_text(encoding='utf-8'))
            self.assertTrue(gates['passed'])
            self.assertEqual([c['name'] for c in gates['commands']],
                             ['gates', 'manifest', 'l4_cli.report'])
            for rel in ('docs/STATE.md', 'docs/INDEX.md'):
                text = (root / rel).read_text(encoding='utf-8')
                self.assertEqual(text.count('第十九批'), 1)
                self.assertEqual(text.split('\n')[2], batch_close.record_line(facts()))
            registry = (root / 'docs/工作项登记册.md').read_text(encoding='utf-8')
            self.assertIn('第九批：旧证据；第十九批：夹具追加证据', registry)
            self.assertIn('旧验收口径', registry)
            self.assertIn('以下内容本脚本不代写', out)
            self.assertIn('写任务文档正文', out)

    def test_rerun_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_exec_root(tmp)
            os.environ['BC_STUB_LOG'] = str(pathlib.Path(tmp) / 'calls.log')
            path = write_facts(root, facts())
            self.assertEqual(run_main(['--facts', str(path), '--root', str(root)])[0],
                             batch_close.EXIT_OK)
            first_docs = {rel: (root / rel).read_bytes() for rel in DOC_RELS}
            code, out = run_main(['--facts', str(path), '--root', str(root)])
            self.assertEqual(code, batch_close.EXIT_OK, out)
            self.assertEqual({rel: (root / rel).read_bytes() for rel in DOC_RELS}, first_docs,
                             '重复执行不得再改 docs')
            self.assertIn('skipped', out)
            self.assertEqual((root / 'docs/STATE.md').read_text(encoding='utf-8').count('第十九批'), 1)

    def test_receipt_failure_aborts_before_gates_and_docs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_exec_root(tmp)
            os.environ['BC_STUB_LOG'] = str(pathlib.Path(tmp) / 'calls.log')
            os.environ['BC_STUB_FAIL'] = 'receipt_death_clause.py'
            path = write_facts(root, facts())
            before_docs = {rel: (root / rel).read_bytes() for rel in DOC_RELS}
            code, out = run_main(['--facts', str(path), '--root', str(root)])
            self.assertEqual(code, batch_close.EXIT_STEP_FAILED, out)
            self.assertEqual(read_calls(tmp), ['test_sim_fixture.py', 'receipt_effect_coverage.py',
                                               'receipt_death_clause.py'])
            self.assertFalse((root / 'artifacts/sim/batch19-gates.json').exists())
            self.assertEqual({rel: (root / rel).read_bytes() for rel in DOC_RELS}, before_docs)
            tests = json.loads((root / 'artifacts/sim/batch19-tests.json').read_text(encoding='utf-8'))
            self.assertTrue(tests['passed'], '测试真实通过就必须如实落盘')

    def test_gate_failure_writes_truthful_receipt_and_aborts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_exec_root(tmp)
            os.environ['BC_STUB_LOG'] = str(pathlib.Path(tmp) / 'calls.log')
            os.environ['BC_STUB_FAIL'] = 'manifest.py'
            path = write_facts(root, facts())
            before_docs = {rel: (root / rel).read_bytes() for rel in DOC_RELS}
            code, out = run_main(['--facts', str(path), '--root', str(root)])
            self.assertEqual(code, batch_close.EXIT_STEP_FAILED, out)
            self.assertEqual(read_calls(tmp), ['test_sim_fixture.py', 'receipt_effect_coverage.py',
                                               'receipt_death_clause.py', 'receipt_death_coverage.py',
                                               'gates.py', 'manifest.py'])
            gates = json.loads((root / 'artifacts/sim/batch19-gates.json').read_text(encoding='utf-8'))
            self.assertFalse(gates['passed'])
            self.assertEqual(gates['stopped_at'], 'manifest')
            self.assertEqual({rel: (root / rel).read_bytes() for rel in DOC_RELS}, before_docs)

    def test_failing_suite_aborts_before_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_exec_root(tmp)
            os.environ['BC_STUB_LOG'] = str(pathlib.Path(tmp) / 'calls.log')
            os.environ['BC_STUB_TEST_FAIL'] = '1'
            path = write_facts(root, facts())
            before_docs = {rel: (root / rel).read_bytes() for rel in DOC_RELS}
            code, out = run_main(['--facts', str(path), '--root', str(root)])
            self.assertEqual(code, batch_close.EXIT_STEP_FAILED, out)
            self.assertEqual(read_calls(tmp), ['test_sim_fixture.py'])
            tests = json.loads((root / 'artifacts/sim/batch19-tests.json').read_text(encoding='utf-8'))
            self.assertFalse(tests['passed'])
            self.assertEqual({rel: (root / rel).read_bytes() for rel in DOC_RELS}, before_docs)


class RealRootReadOnlyTests(unittest.TestCase):
    """对真实仓库只做只读断言：证明脚本能在当前仓库根工作。"""

    def test_suites_include_batch_close_test(self):
        names = [p.name for p in batch_close.collect_suites(REAL_ROOT)]
        self.assertIn('test_sim_batch_close.py', names)
        self.assertGreater(len(names), 1)

    def test_precheck_on_real_root_has_no_problems(self):
        payload = facts(summary_lines=['ITEM-0091 夹具摘要（只读校验，不写文件）。'],
                        evidence=[{'path': 'tools/sim/batch_close.py', 'note': '只读存在性'}],
                        task_doc='docs/STATE.md', rollback_dir='tools/sim')
        lines = (REAL_ROOT / batch_close.REGISTRY_REL).read_text(encoding='utf-8').splitlines()
        _, colmap = batch_close.parse_registry_header(lines)
        row = batch_close.locate_registry_row(lines, colmap)
        payload['registry_acceptance'] = lines[row].split('|')[colmap['acceptance']].strip()
        # The real protected project requires the revision read with the fixture.
        import workpool
        payload['expected_revision'] = workpool.status(REAL_ROOT)['revision']
        problems, ctx = batch_close.precheck(REAL_ROOT, payload)
        self.assertEqual(problems, [], '真实仓库前置校验应通过: %s' % problems)
        self.assertIn('registry', ctx)
        self.assertTrue(ctx['suites'])

    def test_real_docs_keep_item0091_row_locatable(self):
        lines = (REAL_ROOT / 'docs/工作项登记册.md').read_text(encoding='utf-8').split('\n')
        header = batch_close.parse_registry_header(lines)
        self.assertIsNotNone(header)
        _, colmap = header
        row = batch_close.locate_registry_row(lines, colmap)
        self.assertTrue(lines[row].split('|')[1].strip() == 'ITEM-0091')


if __name__ == '__main__':
    unittest.main(verbosity=2)
