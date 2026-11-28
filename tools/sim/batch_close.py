"""批次收尾一条命令：全量回归 → 回执 → 门禁 → STATE/INDEX/登记册 → 待人工判断清单。

用法：
    python -X utf8 tools/sim/batch_close.py --facts artifacts/sim/batch-<N>-facts.json
    python -X utf8 tools/sim/batch_close.py --facts artifacts/sim/batch-<N>-facts.json --check

治理约束（本脚本按"宁可拒绝也不近似"实现）：
- 字段缺失/类型错误、登记册无法唯一定位、依赖脚本或 docs 不存在 → **拒绝**，退出码非 0，
  且校验全部发生在任何写操作之前（拒绝时一个文件都不写）。
- `--check` 只做校验与预览：不写任何文件，也不运行任何会写文件的子命令。
- 不代写任务文档正文、不代做独立审查、不代填未核实结论；这些只在 `still_manual` 里列出。
- 不读取、不写入项目根的 DIY 资料与压缩包。
- 幂等：STATE/INDEX 已存在同一批次记录则跳过；登记册 evidence 已含本次追加文本则跳过。

facts JSON 必填字段（schema 由本脚本定义）：
    batch                      int，批次号（用于 batch<N>-tests.json / batch<N>-gates.json 与幂等判定）
    date                       str，YYYY-MM-DD 开头，记录行前缀
    title                      str，批次标题（仅用于输出与预览，不代写正文）
    summary_lines              list[str]，STATE/INDEX 记录行正文，按序用空格连接
    task_doc                   str，任务文档路径（本脚本不创建）
    evidence                   list[{"path","note"}]，非空；路径存在性只在预览里如实标注
    rollback_dir               str，回滚目录路径
    registry_evidence_append   str，追加到登记册 ITEM-0091 行 evidence 单元格
    registry_acceptance        str，必须与当前冻结验收相同，只用作并发校验，收尾不得替换验收
    still_manual               list[str]，仍需人或 Lead 判断的事（本脚本不代写）

可选字段：
    batch_marker               str，覆盖幂等判定用的批次标记（默认用"第<中文数字>批"/batch<N>）

退出码：0 成功；2 拒绝（字段/前置校验不过）；3 执行中某一步失败（回执如实落盘后中止）。
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys

EXIT_OK = 0
EXIT_REFUSED = 2
EXIT_STEP_FAILED = 3

ITEM_ID = 'ITEM-0091'
DEFAULT_ROOT = pathlib.Path(__file__).resolve().parents[2]

STATE_REL = 'docs/STATE.md'
INDEX_REL = 'docs/INDEX.md'
REGISTRY_REL = 'docs/工作项登记册.md'

TEST_GLOB = 'test_sim_*.py'
RECEIPT_SCRIPTS = (
    'tools/sim/receipt_effect_coverage.py',
    'tools/sim/receipt_death_clause.py',
    'tools/sim/receipt_death_coverage.py',
)
GATE_SCRIPTS = (
    ('gates', 'tools/mechanics/gates.py'),
    ('manifest', 'tools/mechanics/manifest.py'),
)
L4_CLI = 'collab-system/platform/l4_cli.py'

_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}\b')

FIELD_SPEC = (
    ('batch', 'int'),
    ('date', 'str'),
    ('title', 'str'),
    ('summary_lines', 'list[str]'),
    ('task_doc', 'str'),
    ('evidence', 'list[{"path","note"}]'),
    ('rollback_dir', 'str'),
    ('registry_evidence_append', 'str'),
    ('registry_acceptance', 'str'),
    ('still_manual', 'list[str]'),
)


class CloseError(Exception):
    """拒绝或执行失败；消息即面向用户的如实原因。"""


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_nonempty_str(value):
    return isinstance(value, str) and value.strip() != ''


def _has_layout_break(value):
    """登记册/记录行不得被换行或表格竖线截断。"""
    return '\n' in value or '\r' in value


def _looks_like_relative_path(value):
    if not _is_nonempty_str(value):
        return False
    text = value.strip()
    if _has_layout_break(text):
        return False
    return not pathlib.PurePath(text).is_absolute() and not re.match(r'^[A-Za-z]:', text)


def cn_number(number):
    """整数转中文数字（用于"第<中文>批"的幂等判定）；超出范围回退阿拉伯数字。"""
    digits = '零一二三四五六七八九'
    if not _is_int(number) or number < 1 or number > 9999:
        return str(number)
    if number < 10:
        return digits[number]
    if number < 20:
        return '十' + (digits[number % 10] if number % 10 else '')
    if number < 100:
        out = digits[number // 10] + '十'
        return out + (digits[number % 10] if number % 10 else '')
    if number < 1000:
        out = digits[number // 100] + '百'
        rest = number % 100
        if rest == 0:
            return out
        if rest < 10:
            return out + '零' + digits[rest]
        return out + cn_number(rest)
    out = digits[number // 1000] + '千'
    rest = number % 1000
    if rest == 0:
        return out
    if rest < 100:
        return out + '零' + cn_number(rest)
    return out + cn_number(rest)


# --------------------------------------------------------------------------- 校验

def validate_facts(facts):
    """返回缺失/非法字段清单（空列表＝通过）。不做任何写操作。"""
    problems = []
    if not isinstance(facts, dict):
        return ['facts 顶层必须是 JSON 对象（dict），实际为 %s' % type(facts).__name__]

    for name, expect in FIELD_SPEC:
        if name not in facts:
            problems.append('缺字段: %s（应为 %s）' % (name, expect))
    if problems:
        return problems

    if not _is_int(facts['batch']):
        problems.append('类型错误: batch 应为 int（不是 bool），实际 %r' % (facts['batch'],))
    elif facts['batch'] < 1:
        problems.append('取值错误: batch 应为 >=1 的整数，实际 %r' % (facts['batch'],))

    if not _is_nonempty_str(facts['date']):
        problems.append('类型错误/空值: date 应为非空 str')
    elif not _DATE_RE.match(facts['date'].strip()):
        problems.append('取值错误: date 必须以 YYYY-MM-DD 开头，实际 %r' % (facts['date'],))
    elif _has_layout_break(facts['date']):
        problems.append('取值错误: date 不得含换行')

    if not _is_nonempty_str(facts['title']):
        problems.append('类型错误/空值: title 应为非空 str')

    summary = facts['summary_lines']
    if not isinstance(summary, list) or not summary:
        problems.append('类型错误/空值: summary_lines 应为非空 list[str]')
    else:
        for i, line in enumerate(summary):
            if not _is_nonempty_str(line):
                problems.append('类型错误: summary_lines[%d] 应为非空 str' % i)
            elif _has_layout_break(line):
                problems.append('取值错误: summary_lines[%d] 含换行（记录行必须是单行）' % i)

    for name in ('task_doc', 'rollback_dir'):
        if not _looks_like_relative_path(facts[name]):
            problems.append('取值错误: %s 应为非空、项目根相对的路径，实际 %r'
                            % (name, facts[name]))

    evidence = facts['evidence']
    if not isinstance(evidence, list) or not evidence:
        problems.append('类型错误/空值: evidence 应为非空 list[{"path","note"}]')
    else:
        for i, row in enumerate(evidence):
            if not isinstance(row, dict):
                problems.append('类型错误: evidence[%d] 应为 dict' % i)
                continue
            for key in ('path', 'note'):
                if not _is_nonempty_str(row.get(key)):
                    problems.append('类型错误: evidence[%d].%s 应为非空 str' % (i, key))
            if _is_nonempty_str(row.get('path')) and not _looks_like_relative_path(row['path']):
                problems.append('取值错误: evidence[%d].path 应为项目根相对路径，实际 %r'
                                % (i, row['path']))

    for name in ('registry_evidence_append', 'registry_acceptance'):
        value = facts[name]
        if not _is_nonempty_str(value):
            problems.append('类型错误/空值: %s 应为非空 str' % name)
        elif _has_layout_break(value) or '|' in value:
            problems.append('取值错误: %s 不得含换行或表格竖线 |' % name)

    manual = facts['still_manual']
    if not isinstance(manual, list):
        problems.append('类型错误: still_manual 应为 list[str]')
    else:
        for i, line in enumerate(manual):
            if not _is_nonempty_str(line):
                problems.append('类型错误: still_manual[%d] 应为非空 str' % i)

    marker = facts.get('batch_marker')
    if marker is not None and not _is_nonempty_str(marker):
        problems.append('类型错误: batch_marker 若给出应为非空 str')

    return problems


# --------------------------------------------------------------------------- 记录行

def batch_patterns(batch, marker=None):
    if marker:
        return [re.compile(re.escape(marker), re.IGNORECASE)]
    n = re.escape(str(batch))
    return [
        re.compile(re.escape('第%s批' % cn_number(batch))),
        re.compile(r'第' + n + r'批'),
        re.compile(r'batch[-_ ]?' + n + r'(?!\d)', re.IGNORECASE),
    ]


def find_existing_batch_line(text, batch, marker=None):
    """返回已存在的同一批次记录的行号（0 基），没有则 None。只认以日期开头的行。"""
    patterns = batch_patterns(batch, marker)
    for index, line in enumerate(text.split('\n')):
        if not _DATE_RE.match(line.strip()):
            continue
        for pattern in patterns:
            if pattern.search(line):
                return index
    return None


def record_line(facts):
    return '%s %s' % (facts['date'].strip(), ' '.join(facts['summary_lines']))


def insert_index(lines):
    """记录区插入点：第 1 行区块（首条记录＋其后的空行）之后。"""
    index = 0
    while index < len(lines) and not lines[index].strip():
        index += 1
    index += 1  # 跳过首条记录
    if index < len(lines) and not lines[index].strip():
        index += 1  # 跳过首条记录后的分隔空行
    return index


def insert_record_text(text, facts):
    """返回 (new_text, status)。status: inserted | skipped。"""
    existing = find_existing_batch_line(text, facts['batch'], facts.get('batch_marker'))
    if existing is not None:
        return text, 'skipped'
    lines = text.split('\n')
    index = insert_index(lines)
    block = [record_line(facts), '']
    if index > 0 and lines[index - 1].strip():
        block.insert(0, '')
    lines[index:index] = block
    return '\n'.join(lines), 'inserted'


# --------------------------------------------------------------------------- 登记册

def _cells(line):
    return line.split('|')


def parse_registry_header(lines):
    """返回 (header_index, {列名: 单元格下标})；找不到表头则 None。"""
    for index, line in enumerate(lines):
        if not line.startswith('|'):
            continue
        cells = [cell.strip() for cell in _cells(line)]
        if 'id' in cells and 'evidence' in cells and 'acceptance' in cells:
            return index, {name: cells.index(name) for name in ('id', 'evidence', 'acceptance')}
    return None


def locate_registry_row(lines, colmap):
    """唯一定位 ITEM-0091 行；不唯一/缺列则抛 CloseError。"""
    id_index = colmap['id']
    hits = []
    for index, line in enumerate(lines):
        if not line.startswith('|'):
            continue
        cells = _cells(line)
        if len(cells) <= id_index:
            continue
        if cells[id_index].strip() == ITEM_ID:
            hits.append(index)
    if not hits:
        raise CloseError('登记册中找不到 %s 行（不得盲写）' % ITEM_ID)
    if len(hits) > 1:
        raise CloseError('登记册中 %s 行出现 %d 次（%s），无法唯一定位（不得盲写）'
                         % (ITEM_ID, len(hits), ','.join(str(h + 1) for h in hits)))
    return hits[0]


def render_registry_row(cells, colmap, facts):
    """返回 (new_cells, changed, evidence_action, acceptance_action)。"""
    if len(cells) <= max(colmap.values()):
        raise CloseError('%s 行列数 %d 少于表头列数，无法安全改写（不得盲写）'
                         % (ITEM_ID, len(cells)))
    evidence_index = colmap['evidence']
    acceptance_index = colmap['acceptance']
    append = facts['registry_evidence_append'].strip()
    acceptance = facts['registry_acceptance'].strip()
    if cells[acceptance_index].strip() != acceptance:
        raise CloseError('批次进度不得替换冻结验收；registry_acceptance 与当前验收不同。'
                         '请经平台工作项入口单独修订验收，再以当前验收生成收尾事实。')

    old_evidence = cells[evidence_index].strip()
    if append in old_evidence:
        new_evidence = old_evidence
        evidence_action = 'skipped(已存在)'
    else:
        new_evidence = (old_evidence + '；' + append) if old_evidence else append
        evidence_action = 'appended'

    new_acceptance = acceptance
    acceptance_action = 'unchanged'

    new_cells = list(cells)
    new_cells[evidence_index] = ' ' + new_evidence + ' '
    new_cells[acceptance_index] = ' ' + new_acceptance + ' '
    changed = new_cells != cells
    return new_cells, changed, evidence_action, acceptance_action


# --------------------------------------------------------------------------- 前置校验

def collect_suites(root):
    return sorted((root / 'tools' / 'sim').glob(TEST_GLOB))


def precheck(root, facts):
    """返回 (problems, ctx)。校验全部在写之前；ctx 供预览/执行复用。"""
    problems = list(validate_facts(facts))
    if problems:
        return problems, {}

    sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2] / "collab-system/platform"))
    import workpool
    health=workpool.status(root)
    if health['enabled'] and (not health['healthy'] or facts.get('expected_revision')!=health['revision']):
        problems.append('工作项池修订冲突/旁路改写；先读取最新revision并审阅facts，预检拒绝且零写入')
    ctx = {'root': root}
    suites = collect_suites(root)
    if not suites:
        problems.append('tools/sim 下没有 %s，无回归可跑' % TEST_GLOB)
    ctx['suites'] = suites

    for rel in RECEIPT_SCRIPTS:
        if not (root / rel).is_file():
            problems.append('缺少回执脚本: %s' % rel)
    for _, rel in GATE_SCRIPTS:
        if not (root / rel).is_file():
            problems.append('缺少门禁脚本: %s' % rel)
    if not (root / L4_CLI).is_file():
        problems.append('缺少 L4 入口: %s' % L4_CLI)

    for rel in (STATE_REL, INDEX_REL, REGISTRY_REL):
        if not (root / rel).is_file():
            problems.append('缺少文档: %s' % rel)

    if (root / REGISTRY_REL).is_file():
        lines = (root / REGISTRY_REL).read_text(encoding='utf-8').split('\n')
        header = parse_registry_header(lines)
        if header is None:
            problems.append('%s 表头无法解析出 evidence/acceptance 列（不得盲写）' % REGISTRY_REL)
        else:
            header_index, colmap = header
            row_index = None
            try:
                row_index = locate_registry_row(lines, colmap)
            except CloseError as exc:
                problems.append(str(exc))
            if row_index is not None:
                header_cells = _cells(lines[header_index])
                row_cells = _cells(lines[row_index])
                if len(row_cells) != len(header_cells):
                    problems.append('%s 行有 %d 列，表头有 %d 列，列数不一致（不得盲写）'
                                    % (ITEM_ID, len(row_cells), len(header_cells)))
                else:
                    try:
                        render_registry_row(row_cells, colmap, facts)
                    except CloseError as exc:
                        problems.append(str(exc))
                    else:
                        ctx['registry'] = {'lines': lines, 'colmap': colmap,
                                           'row_index': row_index}
    return problems, ctx


# --------------------------------------------------------------------------- 预览

def _evidence_status(root, facts):
    rows = []
    for row in facts['evidence']:
        path = root / row['path']
        rows.append({'path': row['path'], 'exists': path.exists(), 'note': row['note']})
    return rows


def render_preview(root, facts, ctx):
    out = []
    out.append('== --check 预览：不会写任何文件，也不会运行会写文件的子命令 ==')
    out.append('批次: %s  %s' % (facts['batch'], facts['title']))
    out.append('')
    out.append('[将插入 STATE/INDEX 的记录行]')
    out.append('  ' + record_line(facts))
    for rel in (STATE_REL, INDEX_REL):
        path = root / rel
        if not path.is_file():
            out.append('  %s: 文件不存在（校验不过）' % rel)
            continue
        existing = find_existing_batch_line(path.read_text(encoding='utf-8'),
                                            facts['batch'], facts.get('batch_marker'))
        if existing is None:
            index = insert_index(path.read_text(encoding='utf-8').split('\n'))
            out.append('  %s: 将插入到第 %d 行（0 基第 %d 行之后）' % (rel, index + 1, index))
        else:
            out.append('  %s: 已存在同一批次行（第 %d 行）→ 跳过（幂等）' % (rel, existing + 1))
    out.append('')
    out.append('[登记册 %s 的 %s 行]' % (REGISTRY_REL, ITEM_ID))
    registry = ctx.get('registry')
    if not registry:
        out.append('  未定位到 %s 行 → 拒绝改写' % ITEM_ID)
    else:
        lines = registry['lines']
        colmap = registry['colmap']
        row_index = registry['row_index']
        cells = _cells(lines[row_index])
        new_cells, changed, evidence_action, acceptance_action = render_registry_row(
            cells, colmap, facts)
        out.append('  行号: %d' % (row_index + 1))
        out.append('  evidence: %s' % evidence_action)
        out.append('    追加文本: %s' % facts['registry_evidence_append'].strip())
        out.append('    before 末尾: ...%s' % cells[colmap['evidence']].strip()[-120:])
        out.append('    after  末尾: ...%s' % new_cells[colmap['evidence']].strip()[-120:])
        out.append('  acceptance: %s' % acceptance_action)
        out.append('    before: %s' % cells[colmap['acceptance']].strip()[:160])
        out.append('    after : %s' % new_cells[colmap['acceptance']].strip()[:160])
        out.append('  整行变化: %s' % ('有' if changed else '无（幂等跳过）'))
    out.append('')
    out.append('[引用路径存在性（不存在不阻断，缺失项请自行核实）]')
    out.append('  task_doc   : %s  exists=%s' % (facts['task_doc'], (root / facts['task_doc']).exists()))
    out.append('  rollback_dir: %s  exists=%s' % (facts['rollback_dir'], (root / facts['rollback_dir']).exists()))
    for row in _evidence_status(root, facts):
        out.append('  evidence   : %s  exists=%s  (%s)' % (row['path'], row['exists'], row['note']))
    out.append('')
    out.append('[本次会写入/重写的文件]')
    out.append('  artifacts/sim/batch%s-tests.json（本脚本）' % facts['batch'])
    out.append('  artifacts/sim/{effect-coverage,death-clause,death-coverage}.json（三个回执 --write）')
    out.append('  artifacts/mechanics/gates.json、docs/GATES.md（gates.py --write）')
    out.append('  artifacts/mechanics/deliverables.json、docs/DELIVERABLES.md（manifest.py --write）')
    out.append('  artifacts/sim/batch%s-gates.json（本脚本）' % facts['batch'])
    out.append('  %s、%s、%s（本脚本）' % (STATE_REL, INDEX_REL, REGISTRY_REL))
    out.append('  collab-system/platform/l4_cli.py report 为只读，不写文件')
    out.append('')
    out.append('[回归套件] %d 套: %s' % (len(ctx.get('suites', [])),
                                        ', '.join(p.name for p in ctx.get('suites', []))))
    return '\n'.join(out)


# --------------------------------------------------------------------------- 执行

def run_command(root, command, name):
    proc = subprocess.run(command, cwd=str(root), capture_output=True,
                          text=True, encoding='utf-8', errors='replace')
    return {'name': name, 'command': ' '.join(command), 'exit_code': proc.returncode,
            'stdout': proc.stdout or '', 'stderr': proc.stderr or ''}


def run_tests(root, batch):
    rows = []
    for path in collect_suites(root):
        proc = subprocess.run([sys.executable, '-X', 'utf8', str(path)], cwd=str(root),
                              capture_output=True, text=True, encoding='utf-8', errors='replace')
        output = (proc.stdout or '') + (proc.stderr or '')
        ran = re.search(r'Ran (\d+) tests?', output)
        skipped = re.search(r'skipped=(\d+)', output)
        rows.append({'suite': path.name, 'exit_code': proc.returncode,
                     'tests': int(ran.group(1)) if ran else None,
                     'skipped': int(skipped.group(1)) if skipped else 0,
                     'output': output})
    return {'item': ITEM_ID, 'batch': batch, 'suites': len(rows),
            'tests': sum(row['tests'] or 0 for row in rows),
            'skipped': sum(row['skipped'] for row in rows),
            'passed': all(row['exit_code'] == 0 for row in rows), 'rows': rows}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def run_receipts(root):
    results = []
    for rel in RECEIPT_SCRIPTS:
        result = run_command(root, [sys.executable, '-X', 'utf8', rel, '--write'], rel)
        results.append(result)
        if result['exit_code'] != 0:
            raise CloseError('回执失败: %s exit=%d\n%s' % (rel, result['exit_code'],
                                                        result['stderr'][-1500:]))
    return results


def run_gates(root, batch):
    commands = []
    plan = [('gates', [sys.executable, '-X', 'utf8', 'tools/mechanics/gates.py', '--write']),
            ('manifest', [sys.executable, '-X', 'utf8', 'tools/mechanics/manifest.py', '--write']),
            ('l4_cli.report', [sys.executable, '-X', 'utf8', L4_CLI, 'report',
                               '--root', str(root)])]
    receipt_path = root / 'artifacts' / 'sim' / ('batch%s-gates.json' % batch)
    for name, command in plan:
        result = run_command(root, command, name)
        commands.append(result)
        if result['exit_code'] != 0:
            write_json(receipt_path, {
                'item': ITEM_ID, 'batch': batch, 'generated_by': 'tools/sim/batch_close.py',
                'order': 'gates → manifest → l4_cli report（顺序固定，gates 必须在 manifest 之前）',
                'passed': False,
                'stopped_at': name,
                'commands': [{k: c[k] for k in ('name', 'command', 'exit_code', 'stdout', 'stderr')}
                             for c in commands]})
            raise CloseError('门禁失败: %s exit=%d\n%s' % (name, result['exit_code'],
                                                        (result['stderr'] or result['stdout'])[-1500:]))
    write_json(receipt_path, {
        'item': ITEM_ID, 'batch': batch, 'generated_by': 'tools/sim/batch_close.py',
        'order': 'gates → manifest → l4_cli report（顺序固定，gates 必须在 manifest 之前）',
        'passed': True, 'stopped_at': None,
        'commands': [{k: c[k] for k in ('name', 'command', 'exit_code', 'stdout', 'stderr')}
                     for c in commands]})
    return commands, receipt_path


def write_state_index(root, facts):
    statuses = {}
    for rel in (STATE_REL, INDEX_REL):
        path = root / rel
        text = path.read_text(encoding='utf-8')
        new_text, status = insert_record_text(text, facts)
        if status == 'inserted':
            path.write_text(new_text, encoding='utf-8')
        statuses[rel] = status
    return statuses


def write_registry(root, facts):
    sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2] / "collab-system/platform"))
    import workpool
    with workpool.transaction(root,facts.get("expected_revision")):
        return _write_registry(root,facts)

def _write_registry(root, facts):
    path = root / REGISTRY_REL
    text = path.read_text(encoding='utf-8')
    lines = text.split('\n')
    header = parse_registry_header(lines)
    if header is None:
        raise CloseError('%s 表头无法解析出 evidence/acceptance 列（不得盲写）' % REGISTRY_REL)
    _, colmap = header
    row_index = locate_registry_row(lines, colmap)
    cells = _cells(lines[row_index])
    new_cells, changed, evidence_action, acceptance_action = render_registry_row(
        cells, colmap, facts)
    if changed:
        lines[row_index] = '|'.join(new_cells)
        path.write_text('\n'.join(lines), encoding='utf-8')
    return {'row': row_index + 1, 'changed': changed,
            'evidence': evidence_action, 'acceptance': acceptance_action}


def print_still_manual(facts):
    lines = ['', '以下内容本脚本不代写（仍需人或 Lead 判断）:']
    if facts['still_manual']:
        for index, item in enumerate(facts['still_manual'], 1):
            lines.append('  %d. %s' % (index, item))
    else:
        lines.append('  （facts 未列出，本脚本也不代为判断）')
    lines.append('任务文档正文: %s（本脚本只登记路径，不写正文）' % facts['task_doc'])
    lines.append('回滚目录: %s（本脚本只登记路径，不做回滚）' % facts['rollback_dir'])
    print('\n'.join(lines))


def execute(root, facts):
    batch = facts['batch']
    out = []
    tests = run_tests(root, batch)
    tests_path = root / 'artifacts' / 'sim' / ('batch%s-tests.json' % batch)
    write_json(tests_path, tests)
    out.append('① 回归: %d 套 / %d 项 / 跳过 %d / passed=%s → %s'
               % (tests['suites'], tests['tests'], tests['skipped'], tests['passed'],
                  tests_path.relative_to(root).as_posix()))
    if not tests['passed']:
        failed = [row['suite'] for row in tests['rows'] if row['exit_code'] != 0]
        raise CloseError('全量回归未通过，中止收尾（不回执、不跑门禁、不改 docs）: %s'
                         % ', '.join(failed))

    receipts = run_receipts(root)
    out.append('② 回执: ' + ', '.join('%s exit=%d' % (r['name'], r['exit_code'])
                                      for r in receipts))

    gate_commands, gates_path = run_gates(root, batch)
    out.append('③ 门禁: ' + ', '.join('%s exit=%d' % (c['name'], c['exit_code'])
                                      for c in gate_commands)
               + ' → ' + gates_path.relative_to(root).as_posix())

    statuses = write_state_index(root, facts)
    out.append('④ STATE/INDEX: ' + ', '.join('%s=%s' % (k, v) for k, v in statuses.items()))

    registry = write_registry(root, facts)
    out.append('⑤ 登记册 %s 行 %d: evidence=%s, acceptance=%s'
               % (ITEM_ID, registry['row'], registry['evidence'], registry['acceptance']))

    print('== 批次 %s 收尾完成 ==' % batch)
    print('标题: %s' % facts['title'])
    for line in out:
        print(line)
    print_still_manual(facts)
    return EXIT_OK


# --------------------------------------------------------------------------- 入口

def load_facts(path):
    raw = pathlib.Path(path)
    if not raw.is_file():
        raise CloseError('facts 文件不存在: %s' % path)
    try:
        # utf-8-sig：容忍 PowerShell 等工具写出的 UTF-8 BOM，内容语义不变
        return json.loads(raw.read_text(encoding='utf-8-sig'))
    except json.JSONDecodeError as exc:
        raise CloseError('facts 不是合法 JSON: %s (%s)' % (path, exc))


def main(argv=None):
    parser = argparse.ArgumentParser(description='批次收尾一条命令（跑回归→回执→门禁→STATE/INDEX/登记册）')
    parser.add_argument('--facts', required=True, help='batch facts JSON 路径')
    parser.add_argument('--check', action='store_true', help='只校验与预览，不写任何文件')
    parser.add_argument('--root', default=str(DEFAULT_ROOT),
                        help='项目根（默认脚本所在仓库根；仅用于测试/干跑副本）')
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root).resolve()

    try:
        facts = load_facts(args.facts)
    except CloseError as exc:
        print('拒绝: %s' % exc)
        return EXIT_REFUSED

    problems, ctx = precheck(root, facts)
    if problems:
        print('拒绝: facts/前置校验未通过，未写任何文件。缺项与问题清单:')
        for item in problems:
            print('  - %s' % item)
        return EXIT_REFUSED

    if args.check:
        print(render_preview(root, facts, ctx))
        print('校验通过（--check 未写任何文件，也未运行会写文件的子命令）。')
        return EXIT_OK

    try:
        return execute(root, facts)
    except CloseError as exc:
        print('中止: %s' % exc)
        return EXIT_STEP_FAILED


if __name__ == '__main__':
    raise SystemExit(main())
