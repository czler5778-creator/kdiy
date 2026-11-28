"""Adopt L4 into the shot-game collaboration system, then migrate its runtime-contract.

What is filled in here is only what was verified from that project's own files: its ledger vocabulary (read
from its ledger), its closure rule (read from its governance document), its entry document and its section
anchors (read from AGENTS.md), its runtime-state directory and suites (detected). What is deliberately NOT
filled in is its deliverable registry: which artifacts count as deliverables and what each proves is that
project's editorial decision, and the command now names that as the remaining item instead of guessing.
"""
import json, pathlib, subprocess, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
sys.path.insert(0, str(ROOT / 'collab-system/platform/l4'))
import l4
import l4.facts

SHOT = pathlib.Path(r'D:\godot_game\shot-game')

detected = l4.facts._read  # noqa: F841  (kept explicit: detection lives in l4_cli)
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
import l4_cli

d = l4_cli.detect(SHOT)
print('detected:', {k: v for k, v in d.items() if k not in ('suites', 'release', 'prefixes')})
print('suites:', len(d['suites']), '| prefixes:', d['prefixes'])

suites = [s for s in d['suites'] if 'test_' in s or s.endswith(('smoke.cjs', 'acceptance_list.cjs'))]
decl = dict(
    schema=1,
    note=('shot-game 的 L4 采纳声明。已填的是从该项目自身文件核实到的值；deliverables 故意留空——'
          '哪些产物算交付物、每份证明什么，是该项目的编辑决定，不由外部代填。'),
    closure_rule='RULE-0010',
    facts=dict(sources={'snapshot_generated_at': {'path': 'platform/data.json', 'at': 'generated_at'}},
               pins={}),
    deliverables=[],
    gates=['l4.facts-invariants', 'l4.declaration-sufficient', 'l4.evidence-for-completion',
           'l4.acceptance-self-consistent', 'l4.runtime-state-preserved', 'l4.scratch-not-evidence',
           'l4.destination-registered', 'l4.authority-vs-derived', 'l4.entry-document',
           'l4.rule-metadata', 'l4.criteria-registry', 'l4.criteria-enforcement', 'l4.gates-registry',
           'l4.negver-recorded'],
    rules=['RULE-L4-%04d' % n for n in range(1, 13)],
    records=dict(manifest='artifacts/l4/deliverables.json'),
    pointer_records=['artifacts/l4/deliverables.json'],
    path_prefixes=d['prefixes'],
    ledger=dict(done=['完成', '关闭'], awaiting_owner=['待用户验收'], defect=['待修复', '缺陷'],
                owner_value='所有者'),
    runtime_state=dict(dirs=['sessions'], suites=suites, guard='platform/test_core.py',
                       root_names=['ROOT', 'root', 'project_root', 'REPO', 'repo']),
    scratch=dict(dir='scratch', evidence_fields=['evidence']),
    task_docs=dict(glob='docs/tasks/*.md',
                   destination_markers=['登记为', '并入', '归入', '记入', '挂到', '挂入']),
    entry_docs=[dict(path='AGENTS.md', max_lines=200,
                     required_anchors=['项目与当前状态', '红线', '读取地图', '任务流程', '权限与回滚'])],
    consistency_pairs=[dict(id='registry-vs-snapshot', authority_kind='registry',
                            authority='docs/工作项登记册.md', derived='platform/data.json',
                            derived_key='items', derived_item_key='id',
                            regenerate='python platform/build_data.py',
                            note='登记册是权威、data.json 是派生快照；与其自审 DG-22 同口径')],
    verification_verdicts=dict(keys=['result', 'status', 'verdict'],
                               ok=['PASS', 'PARTIAL', 'IDENTICAL', '*_OK', 'ready', 'ok'],
                               warn=['degraded'],
                               fail=['FAIL', '*_FAILED', 'error']),
)
target = SHOT / 'platform/l4.json'
if target.exists():
    print('declaration already exists; leaving it alone')
else:
    target.write_text(json.dumps(decl, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('wrote', target)

# migrate its runtime-contract: it now declares a closure rule, so preview() will accept it
preview_file = ROOT / 'artifacts/collab-upgrade/shot-game-upgrade-preview.json'
r = subprocess.run([sys.executable, '-X', 'utf8', 'platform/project_upgrade.py', 'preview',
                    '--preview-file', str(preview_file)], cwd=str(SHOT),
                   capture_output=True, text=True, encoding='utf-8')
print('preview rc', r.returncode, (r.stdout or r.stderr).strip()[-400:])
if r.returncode == 0:
    r2 = subprocess.run([sys.executable, '-X', 'utf8', 'platform/project_upgrade.py', 'apply',
                         '--preview-file', str(preview_file)], cwd=str(SHOT),
                        capture_output=True, text=True, encoding='utf-8')
    print('apply rc', r2.returncode)
    payload = json.loads(r2.stdout) if r2.returncode == 0 and r2.stdout.strip() else {}
    print('migrated:', payload.get('migrated'), '| after:', json.dumps(payload.get('after'), ensure_ascii=False))
marker = SHOT / 'platform/runtime-contract.json'
if marker.exists():
    print('shot-game runtime-contract:', marker.read_text(encoding='utf-8').strip().replace('\n', ' '))
