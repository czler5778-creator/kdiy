"""Gate registry: which checks actually run, what each enforces, and what it does NOT cover.

The platform audit gate (`kards-project-audit-v1`) declares `证据内容真实性` under not_checked, so the
standing `formal_gates='未配置未执行'` line in every verification output was accurate about content
integrity: nothing was checking it. These gates now do, and registering them is what makes that line
truthful instead of merely cautious.

Every gate is: named, backed by a command, recorded in an artifact, and scoped -- with an explicit
not_checked list, because a gate that overstates its coverage is worse than no gate.

Outputs:
  artifacts/mechanics/gates.json   (per-gate result + aggregate + scopes)

Run: python -X utf8 tools/mechanics/gates.py [--json]
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path('.')


def _library_artifact():
    """当前机制库的相对路径：按 tools/provenance/layout.py 的 library_path() 派生，避免写死版本号。"""
    repo = pathlib.Path(__file__).resolve().parents[2]
    try:
        sys.path.insert(0, str(repo / 'tools' / 'provenance'))
        import layout
        path = pathlib.Path(layout.library_path())
        if not path.is_absolute():
            return path.as_posix()
        return path.relative_to(repo).as_posix()
    except Exception:
        # 兜底：按 data/mechanics/library-v<N>.json 的最大版本号派生（不写死 N）
        found = sorted((repo / 'data' / 'mechanics').glob('library-v*.json'),
                       key=lambda p: int(''.join(c for c in p.stem if c.isdigit()) or 0))
        if not found:
            raise
        return found[-1].relative_to(repo).as_posix()


LIBRARY_ARTIFACT = _library_artifact()
sys.path.insert(0, str(ROOT / 'tools/mechanics'))
import domain

OUT = ROOT / 'artifacts/mechanics/gates.json'
OUT_MD = ROOT / 'docs/GATES.md'
PY = sys.executable

GATES = [
 dict(id='facts.single-source', enforces='代码中不存在派生事实的重复字面量（唯一写死处在 domain.py）',
      command=[PY, '-X', 'utf8', 'tools/mechanics/fact_guard.py', '--json'],
      artifact='tools/mechanics/domain.py',
      covers=['tools/ 下的断言与比较中的 pin 字面量', 'pin 与产物的漂移'],
      not_checked=['docs/ 与 artifacts/ 中的历史计数（有日期的记录，按不改写历史处理）',
                   '小于 10 的 pin 值（与无关整数无法区分）', '非断言语境中的提及']),
 dict(id='domain.invariants', enforces='结构不变式成立：分项之和可重建总数、时序覆盖等于开放子项、owner 答复不得升级为 resolved',
      command=[PY, '-X', 'utf8', 'tools/mechanics/domain.py'],
      artifact=LIBRARY_ARTIFACT,
      covers=['卡/从句/机制状态/来源分桶的可重建性', '时序契约的 resolved 与 source_kind 一致性',
              'owner 答复的 officially_verified=false 与 role=regression'],
      not_checked=['机制条目语义是否正确（只查结构与内部一致）', '未归档来源的可用性']),
 dict(id='tools.ownership', enforces='tools/ 下每个模块都被某个工作项或承接记录归属',
      command=[PY, '-X', 'utf8', 'tools/mechanics/tool_ownership.py', '--json'],
      artifact='platform/tool-ownership.json',
      covers=['tools/ 五个目录下全部 .py 模块', '归属规则指向的工作项是否存在', '规则是否匹配到任何模块'],
      not_checked=['归属是否“恰当”（只查是否存在与是否命中）']),
 dict(id='deliverables.manifest', enforces='每个交付物都有产物、验证命令与校验记录，且校验记录不报失败',
      command=[PY, '-X', 'utf8', 'tools/mechanics/manifest.py', '--json'],
      artifact='artifacts/mechanics/deliverables.json',
      covers=['交付物产物存在性', '校验记录的 result/status/verdict', '交付物哈希'],
      not_checked=['交付物内容的正确性（由各自的验证脚本负责）']),
 dict(id='answers.no-promotion', enforces='用户报告直接作为官方报告；原话、条件及未说明范围保持，历史客户端核实读数不作为验收门槛',
      command=[PY, '-X', 'utf8', 'tools/mechanics/check_answer_integrity.py', '--json'],
      artifact='data/mechanics/player-reports.json',
      covers=['player-reports 全量', '时序契约中引用 owner_answered 的行', '不得外推的声明是否存在'],
      not_checked=['答复内容是否与客户端实际行为一致（需要客户端轨迹）']),
 dict(id='items.pointers', enforces='修改了工作项引用的东西后，必须同步修改工作项的指向：引用必须可解析、记录的哈希必须与当前字节一致',
      command=[PY, '-X', 'utf8', 'tools/mechanics/check_item_pointers.py', '--json'],
      artifact='platform/data.json', freshness=True,
      covers=['工作项 clause/evidence/acceptance 中全部仓库内路径引用与 @L4 引用',
              '已记录产物的 hashes 块与当前字节的一致性',
              '文件名重命名/删除后工作项仍指向旧路径的情形'],
      not_checked=['仓库外路径（如游戏客户端目录）', '明确标注为历史快照的产物（-before/versions/snapshot-）',
                   '引用内容的正确性（只查指向是否有效与新鲜）']),
 dict(id='owner.asks-readable', enforces='向所有者提问/裁决必须写清“是什么/要做什么/不做的后果”，不许只给编号或状态',
      command=[PY, '-X', 'utf8', 'tools/mechanics/owner_asks.py', '--json'],
      artifact='platform/owner-asks.json',
      covers=['platform/followups.json 中 ask_owner=true 的记录', '五项字段齐全性与内容长度', '工作项指向是否存在'],
      not_checked=['消息发出后的沟通效果', '非 ask_owner 记录的口吻与质量']),
 dict(id='chain.reproducible', enforces='证据链可重跑：全部校验脚本逐一通过且哈希入档',
      command=[PY, '-X', 'utf8', 'tools/mechanics/verify_continuation.py'],
      artifact='artifacts/mechanics/item0017-continuation.json',
      covers=['链上 10 个校验脚本', '链上断言（缺口覆盖、无伪造轨迹、owner 答复边界、NEXT 与承接记录一致）'],
      not_checked=['客户端执行', '卡池语义正确性']),
 dict(id='platform.archive', enforces='平台档案核查：必需档案、工作项字段、完成项证据、未完成点闭环契约',
      command=[PY, '-c', 'import sys;sys.path.insert(0,"collab-system/platform");import core,json;'
                         'print(json.dumps({k:v for k,v in core.gate().items() if k!="reports"},ensure_ascii=False))'],
      artifact='platform/data.json',
      covers=['档案存在性', '工作项必需字段', '完成项证据非空', '未完成点闭环'],
      not_checked=['全库引用有效性', '索引孤儿', '外部来源可用性', '证据内容真实性', '原生分析组件']),
 dict(id='data.integration', enforces='数据单一入口：data/cards 只剩当前权威；旧代只允许可解释引用；退役归档有清单且 sha256 对得上',
      command=[PY, '-X', 'utf8', 'tools/mechanics/data_audit.py', '--check'],
      artifact='data-audit.json',
      covers=['官方库份数与归档清单一致性', '旧代运行时可读路径（注释/文档不计）', '归档文件 sha256 与清单对账'],
      not_checked=['卡表字段与规则语义正确性', '归档后的业务回归', '非 sqlite 大文件完整性']),
 dict(id='data.maintain', enforces='数据维护断言成立：维护脚本只读检查通过，且不静默改写权威数据',
      command=[PY, '-X', 'utf8', 'tools/mechanics/data_maintain.py', '--repo-root', '.'],
      artifact='artifacts/data-maintain/report.json',
      covers=['维护脚本对权威数据的前置断言', '维护动作的只读检查（--json 输出 result/verdict）'],
      not_checked=['卡表字段与规则语义正确性', '真实维护写入后的业务回归', '仓库外数据（如游戏客户端目录）']),
]


def run_gate(g):
    try:
        r = subprocess.run(g['command'], cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', timeout=600,
                           env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    except subprocess.TimeoutExpired:
        return dict(id=g['id'], result='FAIL', exit_code=None, detail='timeout', artifact_exists=None)
    detail = ''
    reported = None
    for chunk in (r.stdout or '', r.stderr or ''):
        if not chunk.strip():
            continue
        try:
            payload = json.loads(chunk)
            if isinstance(payload, dict):
                reported = payload.get('result') or payload.get('verdict')
                if reported:
                    detail = 'reported %s' % reported
                break
        except json.JSONDecodeError:
            detail = (r.stderr or r.stdout).strip().splitlines()[-1][:200] if (r.stderr or r.stdout).strip() else ''
    ok = r.returncode == 0 and reported not in ('FAIL',)
    return dict(id=g['id'], result='PASS' if ok else 'FAIL', exit_code=r.returncode,
                reported=reported, detail=detail, artifact_exists=(ROOT / g['artifact']).exists())


def render_md(data):
    lines = ['# 门禁登记（生成文件，请勿手改）', '',
             '由 `tools/mechanics/gates.py` 生成。**每个门禁都必须声明它不查什么**——',
             '夸大覆盖范围的门禁比没有门禁更糟：平台档案门禁已声明 `证据内容真实性` 不在其范围内，',
             '下列门禁正是补这一块，因此必须写明各自仍然不覆盖的部分。', '',
             f"总计 **{data['gates']}** 个门禁，通过 **{data['passed']}**，结果 **{data['result']}**。", '',
             '| 门禁 | 结果 | 强制什么 | 校验记录 |', '|---|---|---|---|']
    for r in data['rows']:
        lines.append('| `%s` | %s | %s | `%s` |' % (r['id'], r['result'], r['enforces'], r['artifact']))
    lines += ['', '## 逐个门禁', '']
    for r in data['rows']:
        lines += [f"### `{r['id']}`", '', r['enforces'], '',
                  f"- 重跑：`{r['command']}`",
                  f"- 校验记录：`{r['artifact']}`　结果：**{r['result']}**（exit {r['exit_code']}）", '',
                  '覆盖：', '']
        lines += ['- ' + c for c in r['covers']]
        lines += ['', '**不查**：', '']
        lines += ['- ' + c for c in r['not_checked']]
        lines += ['']
    if data['failed']:
        lines += ['## 失败门禁', ''] + ['- `%s`' % f for f in data['failed']] + ['']
    OUT_MD.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--write', action='store_true', help='write gates.json and docs/GATES.md')
    ap.add_argument('--exclude', default='', help='comma-separated gate ids to skip (e.g. the chain itself)')
    a = ap.parse_args()
    skip = {x for x in a.exclude.split(',') if x}
    selected = [g for g in GATES if g['id'] not in skip]
    # Render the definitions before running anything: a work item may point at docs/GATES.md, and the
    # chain gate inside this run would fail on that dangling pointer if the file did not exist yet.
    OUT.parent.mkdir(parents=True, exist_ok=True)
    provisional = dict(schema_version=1, result='PENDING', gates=len(selected), passed=0, failed=[],
                       excluded=sorted(skip), registered_total=len(GATES),
                       scope='内容一致性与事实单一来源门禁；平台档案门禁单列',
                       note='每个门禁都声明 not_checked：门禁不得夸大自己的覆盖范围',
                       rows=[dict(id=g['id'], result='PENDING', exit_code=None, enforces=g['enforces'],
                                  command=' '.join(g['command'][2:]), artifact=g['artifact'],
                                  covers=g['covers'], not_checked=g['not_checked']) for g in selected])
    render_md(provisional)
    # Freshness gates judge whether a recorded hash still matches reality, so they can only be honest
    # after every writing step has finished (RULE-L4-0006). Run them last, behind a record refresh.
    deferred = [g for g in selected if g.get('freshness')]
    immediate = [g for g in selected if not g.get('freshness')]
    # 提速（2026-10-17）：8 个门禁是**互相独立**的子进程 ⇒ 并发跑；`map` 保序，
    # 判据、覆盖声明、失败集合口径都不变（实测串行 93.6s）。
    with ThreadPoolExecutor(max_workers=max(1, min(len(immediate), 8))) as pool:
        results = list(pool.map(run_gate, immediate))
    if deferred:
        for script in ('manifest.py', 'l4_cli.py'):
            path = ROOT / ('tools/mechanics/' + script if script == 'manifest.py'
                           else 'collab-system/platform/' + script)
            if path.exists():
                subprocess.run([PY, '-X', 'utf8', str(path),
                                '--write' if script == 'manifest.py' else 'write'], cwd=ROOT,
                               capture_output=True, text=True, encoding='utf-8')
        # freshness 门禁必须**在写完之后**跑（顺序不变），但它们彼此也可并发。
        with ThreadPoolExecutor(max_workers=max(1, len(deferred))) as pool:
            results += list(pool.map(run_gate, deferred))
    by_id = {g['id']: g for g in GATES}
    rows = []
    for r in results:
        g = by_id[r['id']]
        rows.append(dict(r, enforces=g['enforces'], command=' '.join(g['command'][2:]),
                         artifact=g['artifact'], covers=g['covers'], not_checked=g['not_checked']))
    failed = [r['id'] for r in rows if r['result'] != 'PASS']
    data = dict(generated='生成文件，请勿手改（由 tools/mechanics/gates.py --write 生成）',
                schema_version=1, result='PASS' if not failed else 'FAIL',
                gates=len(rows), passed=len(rows) - len(failed), failed=failed,
                excluded=sorted(skip), registered_total=len(GATES),
                scope='内容一致性与事实单一来源门禁；平台档案门禁单列',
                note='每个门禁都声明 not_checked：门禁不得夸大自己的覆盖范围',
                rows=rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    # The provisional document was written for pointer checks; always finalize it.
    render_md(data)
    if a.json:
        print(json.dumps({k: v for k, v in data.items() if k != 'rows'}, ensure_ascii=False, indent=1))
    else:
        print('gates: %d | passed: %d | result: %s' % (data['gates'], data['passed'], data['result']))
        for r in rows:
            print('  %-24s %-5s exit=%-4s %s' % (r['id'], r['result'], r['exit_code'], r['enforces'][:64]))
        for f in failed:
            print('  !', f)
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
