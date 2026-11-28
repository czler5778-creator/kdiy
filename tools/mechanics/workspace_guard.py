# -*- coding: utf-8 -*-
"""工作区与派生快照一致性检查（轮 423，挂进 `items.pointers` 门禁，不新增门禁编号）。

检查五件事（都是本轮体检发现、此前**声明未检查**或无人检查的）：

  1. `platform/data.json` 派生快照与权威登记册状态逐项一致（陈旧即红）；
  2. `docs/COUNTS.md` 与 `tools/mechanics/current_counts.py` 现算一致（陈旧即红）；
  3. `scratch/` 只允许当前轮次目录（`r<数字>`），其余必须归档；
  4. 仓库根目录不得留 `_*.py` / `_*.txt` 之类临时脚本；
  5. `artifacts/kb/feedback-log.jsonl` 的历史前缀未被改写、且新行必须带 `source`
     （`live` / `probe` / `test`），sidecar 见 `artifacts/kb/feedback-log-sources.json`。

跑：
  python -X utf8 tools/mechanics/workspace_guard.py            # 检查（PASS/FAIL + 问题列表）
  python -X utf8 tools/mechanics/workspace_guard.py --rebind   # 重建 feedback sidecar 前缀绑定
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
MECH = ROOT / 'tools' / 'mechanics'
DATA_JSON = ROOT / 'platform' / 'data.json'
COUNTS_DOC = ROOT / 'docs' / 'COUNTS.md'
COUNTS_JSON = ROOT / 'artifacts' / 'mechanics' / 'current-counts.json'
FEEDBACK_LOG = ROOT / 'artifacts' / 'kb' / 'feedback-log.jsonl'
FEEDBACK_SIDECAR = ROOT / 'artifacts' / 'kb' / 'feedback-log-sources.json'
SCRATCH = ROOT / 'scratch'
SCRATCH_ALLOWED = re.compile(r'^r\d{3,4}$')
ROOT_TEMP = re.compile(r'^_.*\.(py|txt|json|log|tmp)$')
VALID_SOURCES = ('live', 'probe', 'test', 'unknown_legacy')


def _sha_of_lines(lines):
    return hashlib.sha256(('\n'.join(lines) + '\n').encode('utf-8')).hexdigest()


def check_platform_snapshot(problems, checks):
    """1) data.json 是派生物：状态必须与登记册逐项相同。"""
    if not DATA_JSON.exists():
        problems.append('platform/data.json 不存在（派生物缺失）')
        checks['platform_snapshot'] = False
        return
    sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
    import core
    live = {row['id']: row.get('status') for row in core.registry()}
    try:
        data = json.loads(DATA_JSON.read_text(encoding='utf-8'))
    except Exception as error:                                    # noqa: BLE001
        problems.append('platform/data.json 无法解析：%s' % error)
        checks['platform_snapshot'] = False
        return
    cached = {row.get('id'): row.get('status') for row in data.get('items') or []}
    drift = [(ident, cached.get(ident), live.get(ident)) for ident in live
             if cached.get(ident) != live.get(ident)]
    if drift:
        problems.append('platform/data.json 与登记册状态不一致 %d 项（先跑 '
                        'python -X utf8 collab-system/platform/build_data.py）：%s'
                        % (len(drift), ', '.join('%s:%s->%s' % row for row in drift[:6])))
    checks['platform_snapshot'] = not drift


def check_doc_counts(problems, checks):
    """2) docs/COUNTS.md 与现算必须一致（文档计数是宣称口径的来源）。"""
    sys.path.insert(0, str(MECH))
    try:
        import current_counts
        counts = current_counts._counts()
    except Exception as error:                                    # noqa: BLE001
        problems.append('无法现算 current_counts：%s: %s' % (type(error).__name__, error))
        checks['doc_counts'] = False
        return
    stale = []
    if COUNTS_JSON.exists():
        saved = json.loads(COUNTS_JSON.read_text(encoding='utf-8')).get('counts') or {}
        for key, value in counts.items():
            if saved.get(key) != value:
                stale.append('%s: 文件=%s 现算=%s' % (key, saved.get(key), value))
    else:
        stale.append('artifacts/mechanics/current-counts.json 缺失')
    if COUNTS_DOC.exists():
        text = COUNTS_DOC.read_text(encoding='utf-8')
        for key, value in counts.items():
            if '`%s`: %s' % (key, value) not in text:
                stale.append('docs/COUNTS.md 缺或不符：`%s`: %s' % (key, value))
    else:
        stale.append('docs/COUNTS.md 缺失')
    if stale:
        problems.append('文档计数陈旧（跑 python -X utf8 tools/mechanics/current_counts.py）：'
                        + '；'.join(stale[:5]))
    checks['doc_counts'] = not stale


def check_scratch(problems, checks):
    """3) scratch 只允许当前轮次目录。"""
    if not SCRATCH.exists():
        checks['scratch_clean'] = True
        return
    stray = sorted(p.name for p in SCRATCH.iterdir() if not SCRATCH_ALLOWED.match(p.name))
    if stray:
        problems.append('scratch/ 有 %d 项非轮次目录（应移入 artifacts/archive/scratch/）：%s'
                        % (len(stray), ', '.join(stray[:6])))
    checks['scratch_clean'] = not stray


def check_root_temp(problems, checks):
    """4) 根目录不得留临时脚本。"""
    stray = sorted(p.name for p in ROOT.iterdir() if p.is_file() and ROOT_TEMP.match(p.name))
    if stray:
        problems.append('根目录残留 %d 个临时文件：%s' % (len(stray), ', '.join(stray[:6])))
    checks['root_no_temp'] = not stray


def check_feedback_sources(problems, checks):
    """5) 学习回路日志：历史前缀不得改写，新行必须带 source。"""
    if not FEEDBACK_LOG.exists():
        checks['feedback_sources'] = True
        return
    lines = FEEDBACK_LOG.read_text(encoding='utf-8').splitlines()
    sidecar = {}
    if FEEDBACK_SIDECAR.exists():
        try:
            sidecar = json.loads(FEEDBACK_SIDECAR.read_text(encoding='utf-8'))
        except Exception as error:                                # noqa: BLE001
            problems.append('feedback sidecar 无法解析：%s' % error)
            checks['feedback_sources'] = False
            return
    bound = int(sidecar.get('line_count') or 0)
    ok = True
    if not sidecar:
        problems.append('缺少 feedback 来源 sidecar：python -X utf8 tools/mechanics/workspace_guard.py --rebind')
        ok = False
    elif bound and _sha_of_lines(lines[:bound]) != sidecar.get('prefix_sha256'):
        problems.append('feedback-log 历史前 %d 行被改写（sidecar 前缀哈希不符）' % bound)
        ok = False
    new_rows = lines[bound:]
    missing = [index + bound + 1 for index, line in enumerate(new_rows)
               if line.strip() and not (json.loads(line).get('source') in VALID_SOURCES)]
    if missing:
        problems.append('feedback-log 新行缺 source（行号 %s）：写入方须传 source 或设 CKB_FEEDBACK_SOURCE'
                        % missing[:8])
        ok = False
    checks['feedback_sources'] = ok


def rebind_sidecar(source_for_legacy='unknown_legacy'):
    """把当前日志的**现有行**绑定为历史前缀，并给未标注行补 source=unknown_legacy 的记录。"""
    lines = FEEDBACK_LOG.read_text(encoding='utf-8').splitlines() if FEEDBACK_LOG.exists() else []
    rows = []
    for index, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            row = {}
        rows.append({'line': index, 'ts': row.get('ts'), 'kind': row.get('kind'),
                     'source': row.get('source') or source_for_legacy})
    payload = {
        'schema': 1,
        'task': 'feedback-log-sources',
        'log': str(FEEDBACK_LOG.relative_to(ROOT)).replace('\\', '/'),
        'line_count': len(lines),
        'prefix_sha256': _sha_of_lines(lines),
        'sources_valid': list(VALID_SOURCES),
        'rule': ('历史前缀只读（前缀哈希绑定）；新行必须带 source=live/probe/test；'
                 '测试与探针写入必须经 CKB_FEEDBACK_LOG 指向临时文件'),
        'rows': rows,
        'note': ('历史行在写入时没有 source 字段，无法事后凭空判定，故统一记 unknown_legacy 并绑定前缀哈希；'
                 '不修改任何历史字节。'),
    }
    FEEDBACK_SIDECAR.parent.mkdir(parents=True, exist_ok=True)
    FEEDBACK_SIDECAR.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n',
                                encoding='utf-8')
    return payload


def check_data_catalog(problems, checks):
    """5b) 数据目录必须存在、可解析、且与当前条目一致（未重跑 --write 即红）。"""
    import importlib
    if 'data_catalog' not in sys.modules:
        sys.path.insert(0, str(MECH))
        importlib.import_module('data_catalog')
    data_catalog = sys.modules['data_catalog']
    result = data_catalog.check()
    if result['problems']:
        problems.append('数据目录：' + '；'.join(result['problems']))
    checks['data_catalog'] = not result['problems']


def check_orphan_ceiling(problems, checks):
    """5e) 孤儿数上限（P4.3 D4）：只降不升；新增未登记孤儿会被拦。"""
    import importlib
    if 'orphan_ceiling' not in sys.modules:
        sys.path.insert(0, str(MECH))
        importlib.import_module('orphan_ceiling')
    orphan_ceiling = sys.modules['orphan_ceiling']
    result = orphan_ceiling.check()
    if result['result'] != 'PASS':
        problems.append('孤儿上限：' + '；'.join(result.get('problems') or []))
    checks['orphan_ceiling'] = result['result'] == 'PASS'


def check_backup_retention(problems, checks):
    """5g) 数据库备份保留上限（ITEM-0097-ARCHIVE-RETENTION-RULES）：超限即红。"""
    import importlib
    if 'backup_retention' not in sys.modules:
        sys.path.insert(0, str(MECH))
        importlib.import_module('backup_retention')
    backup_retention = sys.modules['backup_retention']
    result = backup_retention.check()
    if result['result'] != 'PASS':
        problems.append('备份保留超限：' + '；'.join(result.get('problems') or []))
    checks['backup_retention'] = result['result'] == 'PASS'


def check_delete_receipts(problems, checks):
    """5h) 删除执行报告必须附 deletion_guard 回执（ITEM-0097-DELETE-RECEIPT-GATE）。

    规则：`artifacts/audit/orphan-<tag>-executed-*.json` 必须同时存在
    `artifacts/audit/deletion-guard-<tag>.json`，且回执里逐条包含被删路径（blocked 或 deletable）。
    """
    audit = ROOT / 'artifacts' / 'audit'
    reports = sorted(audit.glob('orphan-*-executed-*.json'))
    ok = True
    for report_path in reports:
        name = report_path.name
        tag = name.split('-')[1] if name.startswith('orphan-') else ''
        receipt = audit / ('deletion-guard-%s.json' % tag)
        if not receipt.exists():
            problems.append('删除执行报告 %s 缺少 deletion_guard 回执（应为 %s）' % (name, receipt.name))
            ok = False
            continue
        payload = json.loads(receipt.read_text(encoding='utf-8'))
        covered = {row['path'] for row in (payload.get('blocked') or []) + (payload.get('deletable') or [])}
        report = json.loads(report_path.read_text(encoding='utf-8'))
        deleted = [row.get('path') for row in (report.get('deleted') or []) if isinstance(row, dict)]
        uncovered = [path for path in deleted if path not in covered]
        if uncovered:
            problems.append('%s 有 %d 条删除路径不在回执里（例：%s）' % (name, len(uncovered), uncovered[0]))
            ok = False
        if '四类引用' not in (payload.get('rule') or ''):
            problems.append('%s 回执未写明四类引用规则' % receipt.name)
            ok = False
    checks['delete_receipts'] = ok


def check_verifier_registry(problems, checks):
    """5i) tools/mvp 验证器全量纳管（ITEM-0096-UNTRACKED-VERIFIERS）。"""
    sys.path.insert(0, str(MECH))
    import verifier_registry
    data = verifier_registry.scan()
    checks['verifier_registry'] = data['result'] == 'PASS'
    if data['result'] != 'PASS':
        problems.append('存在未纳管验证器：%s' % data['problems'][:5])
    artifact = ROOT / 'artifacts' / 'audit' / 'verifier-registry-423.json'
    if not artifact.exists():
        problems.append('artifacts/audit/verifier-registry-423.json 不存在（先跑 verifier_registry.py --write）')
        checks['verifier_registry'] = False
    else:
        saved = json.loads(artifact.read_text(encoding='utf-8'))
        if saved.get('counts') != data['counts']:
            problems.append('验证器纳管回执与现场不一致（重跑 verifier_registry.py --write）')
            checks['verifier_registry'] = False


def check_test_writes(problems, checks):
    """5j) 测试写生产产物普查 review 归零（ITEM-0096-TEST-WRITES-ARTIFACTS）。"""
    artifact = ROOT / 'artifacts' / 'audit' / 'test-writes-423.json'
    if not artifact.exists():
        problems.append('artifacts/audit/test-writes-423.json 不存在（先跑 test_write_audit.py --write）')
        checks['test_writes'] = False
        return
    data = json.loads(artifact.read_text(encoding='utf-8'))
    checks['test_writes'] = data.get('result') == 'PASS' and data.get('summary', {}).get('review', 0) == 0
    if not checks['test_writes']:
        problems.append('测试写生产产物仍有 review：%s' % data.get('summary'))


def check_docs_orphans(problems, checks):
    """5f) 文档孤儿数（indexOrphans）：docs/**/*.md 必须能被 INDEX/STATE/AGENTS 检索到，孤儿数必须为 0。"""
    import importlib
    if 'docs_links' not in sys.modules:
        sys.path.insert(0, str(MECH))
        importlib.import_module('docs_links')
    docs_links = sys.modules['docs_links']
    report = docs_links.scan()
    orphans = report['counts']['orphans']
    if orphans:
        problems.append('文档孤儿 %d 篇（未出现在 INDEX/STATE/AGENTS 文本）：%s'
                        % (orphans, '；'.join(report.get('orphans') or [])[:300]))
    checks['docs_orphans'] = orphans == 0


def check_data_unity(problems, checks):
    """5d) 数据统一性（P4.4）：主库唯一/CKB 差异可解释/派生有来源绑定/无旧源权威。"""
    import importlib
    if 'data_unity' not in sys.modules:
        sys.path.insert(0, str(MECH))
        importlib.import_module('data_unity')
    data_unity = sys.modules['data_unity']
    report = data_unity.report()
    if report['result'] != 'PASS':
        failed = [key for key, value in report['checks'].items() if not value]
        problems.append('数据统一性检查未过：%s（跑 python -X utf8 tools/mechanics/data_unity.py 看明细）'
                        % '、'.join(failed))
    checks['data_unity'] = report['result'] == 'PASS'


def check_docs_refs(problems, checks):
    """5c) 文档相对链接必须可解析（brokenRefs）：历史里 33 条"死链"实测是路径写法差异，已修正判定口径。"""
    import importlib
    if 'docs_links' not in sys.modules:
        sys.path.insert(0, str(MECH))
        importlib.import_module('docs_links')
    docs_links = sys.modules['docs_links']
    report = docs_links.scan()
    broken = report['broken_links']
    if broken:
        problems.append('文档坏引用 %d 条：%s' % (
            len(broken),
            '；'.join('%s:%d→%s' % (row['from'], row['line'], row['target']) for row in broken[:5])))
    checks['docs_refs'] = not broken


def check():
    problems, checks = [], {}
    check_platform_snapshot(problems, checks)
    check_doc_counts(problems, checks)
    check_scratch(problems, checks)
    check_root_temp(problems, checks)
    check_feedback_sources(problems, checks)
    check_data_catalog(problems, checks)
    check_docs_refs(problems, checks)
    check_data_unity(problems, checks)
    check_orphan_ceiling(problems, checks)
    check_docs_orphans(problems, checks)
    check_backup_retention(problems, checks)
    check_delete_receipts(problems, checks)
    check_verifier_registry(problems, checks)
    check_test_writes(problems, checks)
    return {'result': 'PASS' if not problems else 'FAIL',
            'checks': checks, 'problems': problems,
            'scope': ('派生快照/文档计数/scratch/根目录临时文件/学习回路来源/数据目录/文档相对链接/数据统一性/孤儿上限/文档孤儿/备份保留/删除回执/验证器纳管/测试写产物；'
                      '不检查数据语义正确性（由 ITEM-0097 数据大审查负责）')}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--rebind', action='store_true')
    args = parser.parse_args(argv)
    if args.rebind:
        payload = rebind_sidecar()
        print(json.dumps({'rebound': True, 'line_count': payload['line_count'],
                          'prefix_sha256': payload['prefix_sha256']}, ensure_ascii=False))
        return 0
    report = check()
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
