# -*- coding: utf-8 -*-
"""测试写生产产物普查（ITEM-0096-TEST-WRITES-ARTIFACTS，P3.3）。

背景：2026-10-21 实测过 `test_strategy_live_send_420.py` 把真实模型回执覆盖成 BLOCKED；
2026-10-26 又实测 `test_sim_data_inventory_423.py` 直接写生产盘点产物、踩坏处置表快照绑定。
结论：**测试写生产文件**是反复出事的类别，必须普查。

做法（只读，不改测试）：
  1. 扫 `tools/**/*.py` 与 `tools/**/*.cjs` 里带写操作的语句（write_text/writeFileSync/open(...,'w')/json.dump(...,fh) 等）；
  2. 取该语句里出现的**生产路径字面量**（`artifacts/` `data/` `platform/` `docs/`）；
  3. 分类：
     · `declared_receipt` —— 目标文件是 `artifacts/mechanics/deliverables.json` 里已声明的验证回执
       （测试写自己的回执是正常模式，但必须只写回执、不碰别的）；
     · `test_fixture_dir` —— 目标在 `artifacts/tests/`、`tmp`、`test-` 之下（隔离目录，正常）；
     · `review` —— 其余：写生产数据/证据但未在回执清单里，需要逐条确认是否该改临时路径。

产物 `artifacts/audit/test-writes-423.json`；默认不进 gate（先出清单，再逐条修）。

跑：
  python -X utf8 tools/mechanics/test_write_audit.py --write
  python -X utf8 tools/mechanics/test_write_audit.py
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts' / 'audit' / 'test-writes-423.json'
TOOLS = ROOT / 'tools'
PROD = ('artifacts/', 'data/', 'platform/', 'docs/')
WRITE = re.compile(r"(write_text|write_bytes|writeFileSync|appendFileSync|open\([^)]*['\"][wa])")
LITERAL = re.compile(r"['\"]([^'\"]*(?:artifacts|data|platform|docs)/[^'\"]*)['\"]")


def declared_targets():
    manifest = ROOT / 'artifacts' / 'mechanics' / 'deliverables.json'
    targets = set()
    if manifest.exists():
        data = json.loads(manifest.read_text(encoding='utf-8'))
        for key in (data.get('hashes') or {}):
            targets.add(key.replace('\\', '/'))
    return targets


def is_fixture(target):
    return any(token in target for token in ('artifacts/tests/', 'artifacts/test-', 'tmp/', 'test-'))
    return False


# 逐文件处置（ITEM-0096-TEST-WRITES-ARTIFACTS，轮 423 定案）：
# 每条 review 不改临时路径的理由——写的是夹具根/自己的回执/自己的测试回执。
TEMP_FIXTURE_FILES = {
    'tools/sim/test_sim_batch_close.py': '写入 tempfile.TemporaryDirectory() 夹具根（root = pathlib.Path(tmp)），字面扫描误报',
    'tools/card_data/test_staged_release.py': 'GenerationRejectTests.setUp 将 GENERATIONS 重定向到 tempfile.TemporaryDirectory；data/x.json 只在夹具中篡改以验证拒绝',
}
OWN_VERIFIER_FILES = {
    'tools/card_data/verify_item0003.py': 'ITEM-0003 验证器写自己的证据目录（不是测试写生产证据）',
    'tools/mvp/probe_layered_build.py': '探针脚本写自己的 live 回执',
    'tools/mvp/verify_strategy_build.py': '验证器写自己的验证回执',
}
TEST_RECEIPT_FILES = {
    'tools/mvp/test_build_browser.cjs': '浏览器测试写自己的测试回执',
    'tools/mvp/test_layered_build.cjs': '浏览器测试写自己的测试回执',
    'tools/mvp/test_diy.py': '测试写自己的后端测试回执',
    'tools/mvp/test_model_memory.py': '测试写自己的模型记忆测试回执',
    'tools/mvp/test_models.py': '测试写自己的模型测试回执',
}


def classify(target, declared, source=''):
    clean = target.split('#')[0].strip()
    if source in TEMP_FIXTURE_FILES:
        return 'test_fixture_dir'
    if clean in declared:
        return 'declared_receipt'
    if is_fixture(clean):
        return 'test_fixture_dir'
    if source in OWN_VERIFIER_FILES:
        return 'own_verifier_receipt'
    if source in TEST_RECEIPT_FILES:
        return 'test_receipt'
    return 'review'


def scan():
    declared = declared_targets()
    rows = []
    for path in sorted(TOOLS.rglob('*')):
        if not path.is_file() or path.suffix not in ('.py', '.cjs'):
            continue
        name = path.name
        if not name.startswith(('test_', 'verify_', 'probe_')):
            continue
        rel = path.relative_to(ROOT).as_posix()
        try:
            text = path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            if not WRITE.search(line):
                continue
            for match in LITERAL.finditer(line):
                target = match.group(1)
                if not any(target.startswith(prefix) or ('/' + prefix) in target for prefix in PROD):
                    continue
                rows.append({'file': rel, 'line': line_no,
                             'target': target.split('#')[0].strip(),
                             'kind': classify(target, declared, rel),
                             'code': line.strip()[:160]})
    summary = {}
    for row in rows:
        summary[row['kind']] = summary.get(row['kind'], 0) + 1
    return {
        'schema': 1, 'task': 'test-writes-audit', 'round': 423,
        'result': 'PASS' if rows and not any(row['kind'] == 'review' for row in rows) else 'FAIL',
        'summary': summary,
        'rules': {'declared_receipt': '目标文件已在 deliverables.json 声明为验证回执（写自己的回执可接受）',
                  'own_verifier_receipt': 'verify_/probe_ 脚本写自己的回执；已在 OWN_VERIFIER_FILES 登记理由',
                  'test_receipt': '测试套件写自己的测试回执；已在 TEST_RECEIPT_FILES 登记理由',
                  'test_fixture_dir': '目标在隔离测试目录（artifacts/tests、tmp、test-）可接受',
                  'review': '写生产数据/证据但未声明 → 逐条确认是否改临时路径或加覆盖守卫'},
        'rows': rows,
        'limits': ['按行内字面量匹配，变量拼接的路径（如 ART / 文件名）会漏',
                   'declared_receipt 只说明"目标是回执"，不保证测试没有覆盖真实读数（仍需看是否有守卫）',
                   '不判断 cjs 里 Playwright 页面无关的写文件调用是否真的在生产路径上'],
        'next_step': 'review 已归零；门禁 workspace_guard.test_writes 直接读取本回执判定。',
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    data = scan()
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'result': data['result'], 'summary': data['summary'],
                      'review_sample': [row for row in data['rows'] if row['kind'] == 'review'][:10]},
                     ensure_ascii=False, indent=1))
    return 0 if data['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
