"""分阶段版本发布（staged release）：先在一个隔离根里生成并校验**全部必需层**，
全部通过后才发布唯一的现役激活指针。

为什么不是"先写主库、失败再回滚"：
  · `stage` 只写隔离根（默认 `artifacts/releases/staging/<版本>-<时间>`），
    不碰 `data/cards`、`data/rules`、`artifacts/kb`，更不碰指针；
  · 通过后把每个层文件按仓库相对路径装进 `artifacts/releases/generations/<id>/`，
    逐文件 SHA256 写进 `generation.json`，目录整体原子改名（`.partial` → 正式名）；
  · `publish` 只做一件事：原子替换 `data/provenance/active.json`。旧 generation 与旧物理层
    原样保留 ⇒ 回滚是"再改一次指针"，不是"把写坏的文件倒回去"；
  · 任何一步失败都不写指针；中断后 `recover` 只按"指针是否已切"决定完成收口或撤回意图。

层清单（`Layers`）：release 快照 → 官方库/上下文/规则档/校验报告/consumer → 逐卡语义 →
机制库 → CKB（+来源元数据） → 版本包清单。语义层锚定的在线卡表快照按 SHA 固定，
新版本必须显式供给（`--text-sources`），不能由卡池补丁推导。

用法：
  python -X utf8 tools/card_data/staged_release.py plan --release <id>
  python -X utf8 tools/card_data/staged_release.py stage --release <id> [--text-sources <json>]
  python -X utf8 tools/card_data/staged_release.py verify --generation <id>
  python -X utf8 tools/card_data/staged_release.py publish --generation <id>
  python -X utf8 tools/card_data/staged_release.py rollback [--to previous|legacy|<id>]
  python -X utf8 tools/card_data/staged_release.py recover
  python -X utf8 tools/card_data/staged_release.py status [--probe]
  python -X utf8 tools/card_data/staged_release.py probes [--expect <version>]

`--fail-at` 只用于演练/测试的故障注入，不是生产参数：
  stage:   release | db | profile | semantics | library | ckb | bundle | validate | assembly
  publish: before-pointer | after-pointer
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
sys.path.insert(0, str(ROOT / 'tools' / 'card_data'))
import layout  # noqa: E402
import version_bundle  # noqa: E402

PROVENANCE = ROOT / 'data/provenance'
POINTER = PROVENANCE / 'active.json'
JOURNAL = PROVENANCE / 'publish-journal.json'
HISTORY = PROVENANCE / 'history'
RELEASES = PROVENANCE / 'releases'
GENERATIONS = ROOT / 'artifacts/releases/generations'
STAGING = ROOT / 'artifacts/releases/staging'
RECEIPTS = ROOT / 'artifacts/releases/receipts'

STAGE_FAILPOINTS = ('release', 'db', 'profile', 'semantics', 'library', 'ckb',
                    'bundle', 'validate', 'assembly')
PUBLISH_FAILPOINTS = ('before-pointer', 'after-pointer')

# 隔离根里要有的代码与只读输入（生成器一律在隔离根内运行，不写主仓）。
COPY_DIRS = (
    'tools',
    'platform',
    'data/cards',
    'data/rules',
    'data/mechanics',
    'data/feedback',
    'data/kb',
    'artifacts/mechanics',
    'artifacts/client/online-cards',
    'artifacts/item-0003',
    'artifacts/kb',
    'artifacts/learning',
)
COPY_FILES = (
    'docs/工作项登记册.md',
    'docs/GATES.md',
    'docs/DATA-CATALOG.md',
    'docs/项目现状一页纸.md',
    'docs/COUNTS.md',
)
# 不进入隔离根：历史库归档（1.3G）、模拟产物（3.4G）、以及发布机制自身的状态。
SKIP_DIR_NAMES = {'__pycache__', 'versions', 'node_modules', '.git', 'generations',
                  'staging', 'receipts'}
COMBO_GLOB = 'artifacts/sim/full-pool-20261016/combo-*.json'


class StageError(RuntimeError):
    """A layer could not be built/verified, or a failpoint was injected."""


# ------------------------------------------------------------------ 基础工具
def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def write_json_atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def rel(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def _current_version():
    try:
        return layout.game_version()
    except Exception:                                            # noqa: BLE001 - 状态探测不能抛
        return None


def _raw_pointer():
    """Read the pointer without validating the generation (recovery must still work)."""
    try:
        value = read_json(POINTER)
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _pointer_snapshot():
    value = _raw_pointer()
    if not value:
        return None
    return {key: value.get(key) for key in
            ('generation', 'game_version', 'release', 'bundle_sha256')}


def _run(argv, cwd, timeout=3600, keep_stdout=False):
    started = time.time()
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    completed = subprocess.run([str(item) for item in argv], cwd=str(cwd),
                               capture_output=True, text=True, encoding='utf-8',
                               errors='replace', env=env, timeout=timeout)
    value = {'command': ' '.join(str(item) for item in argv),
             'cwd': str(cwd),
             'exit': completed.returncode,
             'seconds': round(time.time() - started, 2),
             'stdout_tail': (completed.stdout or '')[-4000:],
             'stderr_tail': (completed.stderr or '')[-4000:]}
    if keep_stdout:
        value['stdout_full'] = completed.stdout or ''
    return value


def _must(step, report, note=''):
    report['steps'].append(step)
    if step['exit'] != 0:
        raise StageError('%s 失败（exit %s）%s\n%s\n%s' % (
            note or step['command'], step['exit'], '' if not note else '',
            step['stdout_tail'], step['stderr_tail']))
    return step


def _failpoint(name, fail_at, expected):
    if fail_at == name:
        raise StageError('注入失败（演练）：%s 已完成/进行到 %s 即中止' % (expected, name))


# ------------------------------------------------------------------ plan
def plan(release_id):
    path = RELEASES / ('%s.json' % release_id)
    if not path.is_file():
        raise StageError('release 快照不存在：%s' % path.relative_to(ROOT))
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    release = json.loads(raw.decode('utf-8'))
    version = release.get('game_version')
    current = _current_version()
    layers = [
        {'layer': 'release', 'kind': 'input', 'source': rel(path),
         'content_address_ok': digest == release_id},
        {'layer': 'database', 'generator': 'tools/card_data/upgrade_release.py --apply'},
        {'layer': 'context', 'generator': 'tools/card_data/upgrade_release.py --apply'},
        {'layer': 'profile', 'generator': 'tools/card_data/upgrade_release.py --apply'},
        {'layer': 'verification-report', 'generator': 'tools/card_data/upgrade_release.py --apply'},
        {'layer': 'consumer', 'generator': 'tools/card_data/upgrade_release.py --apply'},
        {'layer': 'card-semantics', 'generator': 'tools/mechanics/card_semantics.py',
         'external_input': '按 SHA 固定的在线卡表快照（EN/ZH）；新版本必须显式供给'},
        {'layer': 'library', 'generator': 'tools/mechanics/library.py build + verify'},
        {'layer': 'ckb', 'generator': 'tools/kb/build_ckb.py（含 ckb_meta 刷新）'},
        {'layer': 'bundle', 'generator': 'tools/card_data/version_bundle.py --write + --check'},
    ]
    return {'schema': 'kdiy.staged_release.plan/1',
            'release': release_id, 'release_sha256': digest,
            'release_content_addressed': digest == release_id,
            'game_version': version, 'current_game_version': current,
            'cards': len(release.get('cards') or {}),
            'layers': layers,
            'target_generation_prefix': 'artifacts/releases/generations/gen-%s-' % version,
            'activation': '原子替换 data/provenance/active.json；旧层与旧 generation 原样保留',
            'notes': ['stage 只写隔离根，不写现役层与指针',
                      'post-activate 动作（本工具不做，必须由发布流程跟进）：登记 domain.PINS_BY_VERSION、'
                      '重跑两把尺/门禁、data_catalog/current_page/manifest·L4 记录刷新']}


# ------------------------------------------------------------------ 隔离根
def _ignore(directory, names):
    return [name for name in names if name in SKIP_DIR_NAMES]


def populate(proj, text_sources=None):
    """Copy code + read-only inputs into an isolated root; never writes the factory repo."""
    proj = Path(proj)
    if proj.exists():
        raise StageError('隔离根已存在，拒绝覆盖：%s' % proj)
    proj.mkdir(parents=True, exist_ok=False)
    for name in COPY_DIRS:
        source = ROOT / name
        if not source.exists():
            raise StageError('隔离根缺少输入：%s' % name)
        # `platform/local` 是本机凭据/运行态，不属于构建输入，也不该离开本机。
        ignore = (shutil.ignore_patterns('local', '__pycache__') if name == 'platform'
                  else _ignore)
        shutil.copytree(source, proj / name, ignore=ignore, dirs_exist_ok=True)
    for name in COPY_FILES:
        source = ROOT / name
        if source.is_file():
            target = proj / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    # data/provenance：快照与物理绑定要进隔离根；发布机制自己的状态不进。
    shutil.copytree(PROVENANCE, proj / 'data/provenance', dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('active.json', 'publish-journal.json',
                                                  'history', 'generations', 'staging'))
    for name in ('data/cards', 'data/rules'):
        (proj / name).mkdir(parents=True, exist_ok=True)
    # 组合 spec/验证工件是 CKB 的只读输入（artifacts/sim 本体不进隔离根）。
    for path in sorted(ROOT.glob(COMBO_GLOB)):
        target = proj / rel(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    if text_sources:
        apply_text_sources(proj, text_sources)
    return proj


def apply_text_sources(proj, declaration):
    """Register the per-version online card-table snapshot SHAs the semantics layer needs.

    `declaration` = {version, sources: [en_sha, zh_sha], provenance, note, release?}
    This is the documented external input: the semantics layer cannot be derived from a
    card-pool patch, so a new version must name the snapshot it was built from.
    """
    path = Path(proj) / 'data/mechanics/text-sources-additions.json'
    value = {}
    if path.is_file():
        value = read_json(path)
    version = declaration.get('version')
    sources = declaration.get('sources') or []
    if not version or len(sources) != 2 or any(not isinstance(item, str) or not item for item in sources):
        raise StageError('--text-sources 需要 {version, sources: [EN_SHA, ZH_SHA]}')
    entry = {'sources': sources,
             'provenance': declaration.get('provenance') or 'declared_for_staged_release',
             'release': declaration.get('release'),
             'note': declaration.get('note') or '由 staged_release 声明；不是官方在线卡表重抓'}
    value[str(version)] = {key: item for key, item in entry.items() if item is not None}
    write_json_atomic(path, value)
    return entry


def code_fingerprint(proj):
    rows = []
    base = Path(proj) / 'tools'
    for path in sorted(base.rglob('*.py')):
        if SKIP_DIR_NAMES & set(path.parts):
            continue
        rows.append([path.relative_to(base).as_posix(), sha256_file(path)])
    payload = hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()
    return {'sha256': payload, 'files': len(rows)}


# ------------------------------------------------------------------ stage
def _open_db_version(db_path):
    import sqlite3
    connection = sqlite3.connect('file:%s?mode=ro' % Path(db_path).as_posix(), uri=True)
    try:
        row = connection.execute('SELECT version, metadata_json FROM versions').fetchone()
        count = connection.execute('SELECT count(*) FROM cards').fetchone()[0]
    finally:
        connection.close()
    meta = json.loads(row[1]) if row and row[1] else {}
    return {'version': row[0] if row else None, 'cards': count,
            'game_version_id': meta.get('game_version_id')}


def build_layers(proj, info, report, fail_at=None):
    version = info['game_version']
    proj = Path(proj)
    python = sys.executable

    # 1) 卡池库/上下文/规则档/校验报告/consumer：一次数据到系统的重建。
    step = _run([python, '-X', 'utf8', 'tools/card_data/upgrade_release.py',
                 '--release', info['release'], '--apply'], proj)
    report['steps'].append(step)
    if step['exit'] != 0:
        raise StageError('upgrade_release 失败（exit %s）：%s' % (step['exit'], step['stderr_tail']))
    _failpoint('db', fail_at, '官方库/规则档/consumer 已写入')

    binding = read_json(proj / 'data/provenance/consumer.json')
    if binding.get('game_version') != version or binding.get('release') != info['release']:
        raise StageError('consumer 绑定与目标版本不一致：%s' % binding)
    report_row = read_json(proj / 'artifacts/item-0003/official-verification.json')
    db_rel = report_row['database'].replace('\\', '/')
    db_path = proj / db_rel
    db_info = _open_db_version(db_path)
    if db_info['game_version_id'] != version or db_info['cards'] != info['cards']:
        raise StageError('官方库与 release 不一致：%s' % db_info)
    _failpoint('profile', fail_at, '官方库已验证、规则档/报告尚未校验')
    profile = read_json(proj / ('data/rules/kards-v%s.json' % version))
    if (profile.get('game_version') != version
            or profile.get('catalog_version') != report_row['version']
            or profile.get('catalog_sha256') != sha256_file(db_path)):
        raise StageError('规则档/校验报告与官方库不一致')
    report['core'] = {'profile_version': profile.get('profile_version'),
                      'catalog_version': profile.get('catalog_version'),
                      'catalog_sha256': profile.get('catalog_sha256'),
                      'database': db_rel, 'cards': db_info['cards']}

    # 2) 逐卡语义（外部输入：按 SHA 固定的在线卡表快照）。
    step = _run([python, '-X', 'utf8', 'tools/mechanics/card_semantics.py'], proj)
    report['steps'].append(step)
    if step['exit'] != 0:
        raise StageError('card_semantics 失败（exit %s）：%s' % (step['exit'], step['stderr_tail']))
    _failpoint('semantics', fail_at, '逐卡语义已生成')
    semantics = proj / ('data/mechanics/card-semantics-v%s' % version)
    latest = (semantics / 'LATEST').read_text(encoding='utf-8').strip()
    summary = read_json(semantics / ('summary-%s.json' % latest))
    if summary.get('game_version') != version or summary.get('cards') != info['cards']:
        raise StageError('语义层与目标版本不一致：%s' % {k: summary.get(k) for k in ('game_version', 'cards')})
    report['semantics'] = {'version': latest, 'cards': summary['cards'],
                           'clauses': summary.get('clauses'),
                           'source_en_sha': summary.get('source_en_sha'),
                           'source_zh_sha': summary.get('source_zh_sha'),
                           'files': len([p for p in semantics.glob('*') if p.is_file()])}
    if not list(semantics.glob('difference-review-sheet-*.json')):
        report['warnings'].append(
            '语义层只重建了 LATEST/summary/clauses；差异分类与逐卡复核表（classify_differences/'
            'review_differences 的人工复核产物）未在本工具内重新生成')

    # 3) 机制库（build 后再独立 verify：重跑必须逐字节可复现）。
    step = _run([python, '-X', 'utf8', 'tools/mechanics/library.py', 'build'], proj)
    report['steps'].append(step)
    if step['exit'] != 0:
        raise StageError('library build 失败（exit %s）：%s' % (step['exit'], step['stderr_tail']))
    _failpoint('library', fail_at, '机制库 json/sqlite 已生成')
    verify = _must(_run([python, '-X', 'utf8', 'tools/mechanics/library.py', 'verify'], proj),
                   report, 'library verify 失败')
    library = read_json(proj / ('data/mechanics/library-v%s.json' % version))
    if (library.get('game_version') != version
            or library.get('input_sha256') != sha256_file(db_path)):
        raise StageError('机制库与官方库/版本不一致')
    report['library'] = {'library_version': library['library_version'],
                         'counts': library.get('counts'), 'verify_exit': verify['exit']}

    # 4) CKB（覆盖 pool → 组合/裁定/角色；建库后自动刷新来源元数据）。
    step = _run([python, '-X', 'utf8', 'tools/kb/build_ckb.py'], proj)
    report['steps'].append(step)
    if step['exit'] != 0:
        raise StageError('build_ckb 失败（exit %s）：%s' % (step['exit'], step['stderr_tail']))
    _failpoint('ckb', fail_at, 'CKB 已重建')
    ckb_meta = read_json(proj / 'artifacts/kb/ckb-meta.json')
    coverage = read_json(proj / 'artifacts/kb/ckb-coverage-v1.json')
    if not (ckb_meta.get('game_version') == coverage.get('version') == version):
        raise StageError('CKB 版本不一致：meta=%s coverage=%s 目标=%s'
                         % (ckb_meta.get('game_version'), coverage.get('version'), version))
    if ckb_meta.get('catalog_sha256') != report['core']['catalog_sha256']:
        raise StageError('CKB 元数据绑定的 catalog 与官方库不一致')
    if ckb_meta.get('ckb_sha256') != sha256_file(proj / 'artifacts/kb/ckb-v1.sqlite3'):
        raise StageError('CKB 字节哈希与元数据不一致')
    report['ckb'] = {'cards': ckb_meta.get('counts', {}).get('cards'),
                     'clauses': ckb_meta.get('counts', {}).get('clauses'),
                     'library_version': coverage.get('library_version'),
                     'semantics_sha': coverage.get('semantics_sha'),
                     'combos_on_other_versions': _combos_on_other_versions(proj, version)}

    # 5) 版本包清单（全层哈希绑定）。
    step = _run([python, '-X', 'utf8', 'tools/card_data/version_bundle.py', '--write'], proj)
    report['steps'].append(step)
    if step['exit'] != 0:
        raise StageError('version_bundle --write 失败（exit %s）：%s' % (step['exit'], step['stderr_tail']))
    _failpoint('bundle', fail_at, '版本包清单已写入')
    verify = _must(_run([python, '-X', 'utf8', 'tools/card_data/version_bundle.py', '--check'], proj),
                   report, 'version_bundle --check 失败')
    bundle = read_json(proj / 'data/provenance/current-bundle.json')
    if bundle.get('game_version') != version:
        raise StageError('版本包版本与目标不一致')
    report['bundle'] = {'game_version': bundle['game_version'], 'files': len(bundle['files']),
                        'catalog_version': bundle['catalog_version'],
                        'library_version': bundle['library_version'],
                        'semantics_version': bundle['semantics_version'],
                        'sha256': sha256_file(proj / 'data/provenance/current-bundle.json'),
                        'check_exit': verify['exit']}
    return bundle


def _combos_on_other_versions(proj, version):
    """CKB 里的组合证据带 `version` 列；与目标版本不同的要在报告里点名（不是静默混版）。"""
    import sqlite3
    connection = sqlite3.connect('file:%s?mode=ro' % (Path(proj) / 'artifacts/kb/ckb-v1.sqlite3').as_posix(),
                                 uri=True)
    try:
        rows = connection.execute('SELECT combo_id, version FROM combos').fetchall()
    finally:
        connection.close()
    return [{'combo_id': combo, 'version': item} for combo, item in rows if str(item) != str(version)]


def _domain_drift(proj):
    """New-version readiness: pins are intentionally not auto-written. Report the drift."""
    result = _run([sys.executable, '-X', 'utf8', 'tools/mechanics/domain.py'], proj,
                  keep_stdout=True)
    text = result.get('stdout_full') or ''
    start, end = text.find('{'), text.rfind('}')
    payload = json.loads(text[start:end + 1]) if 0 <= start < end else {}
    return {'exit': result['exit'],
            'invariants_ok': payload.get('invariants_ok'),
            'invariant_failures': payload.get('invariant_failures'),
            'pin_drift': payload.get('pin_drift') or [],
            'pins_registered_for_version': result['exit'] == 0}


# ------------------------------------------------------------------ probes
_PROBE_BUNDLE = ("import json,sys;sys.path.insert(0,'tools/card_data');"
                 "import version_bundle;b=version_bundle.verify();"
                 "print(json.dumps({'game_version':b['game_version'],'files':len(b['files'])}))")
_PROBE_CATALOG = ("import json,sys;sys.path.insert(0,'tools/mvp');from engine import Catalog;"
                  "c=Catalog();print(json.dumps({'game_version':c.profile['game_version'],"
                  "'release':c.release_id,'catalog_version':c.profile['catalog_version'],"
                  "'cards':len(c.cards)}))")
_PROBE_LIBRARY = ("import json,sys;sys.path.insert(0,'tools/mechanics');import library;"
                  "d=library.load();print(json.dumps({'game_version':d['game_version'],"
                  "'library_version':d['library_version'],'input_sha256':d['input_sha256'],"
                  "'input_database':d['input_database']}))")
_PROBE_CKB = ("import json,sys,sqlite3;sys.path.insert(0,'tools/kb');import ckb_query;"
              "db=sqlite3.connect('file:%s?mode=ro'%ckb_query.DB.as_posix(),uri=True);"
              "n=db.execute('select count(*) from cards').fetchone()[0];db.close();"
              "cov=ckb_query._coverage();print(json.dumps({'game_version':cov['version'],"
              "'library_version':cov['library_version'],'cards':n,'db':ckb_query.CKB_REL}))")


def _scan_json(run):
    """Last JSON object printed on stdout (probes print exactly one line)."""
    for line in reversed((run.get('stdout_tail') or '').splitlines()):
        line = line.strip()
        if line.startswith('{') and line.endswith('}'):
            return json.loads(line)
    raise ValueError('探针没有打印 JSON：exit=%s %s' % (run.get('exit'), (run.get('stderr_tail') or '')[-300:]))


def _probe_bundle(root, expect):
    run = _run([sys.executable, '-X', 'utf8', 'tools/card_data/version_bundle.py', '--check'], root)
    value = {}
    match = re.search(r'VERSION_BUNDLE_OK (\d+) (\d+)', run['stdout_tail'] or '')
    if run['exit'] == 0 and match:
        value = {'game_version': int(match.group(1)), 'files': int(match.group(2))}
    return run, value


def _probe_catalog(root, expect):
    run = _run([sys.executable, '-X', 'utf8', '-c', _PROBE_CATALOG], root)
    return run, (_scan_json(run) if run['exit'] == 0 else {})


def _probe_library(root, expect):
    run = _run([sys.executable, '-X', 'utf8', '-c', _PROBE_LIBRARY], root)
    return run, (_scan_json(run) if run['exit'] == 0 else {})


def _probe_ckb(root, expect):
    run = _run([sys.executable, '-X', 'utf8', '-c', _PROBE_CKB], root)
    return run, (_scan_json(run) if run['exit'] == 0 else {})


def _probe_service(root, expect):
    run = _run([sys.executable, '-X', 'utf8', 'tools/mvp/server.py', '--verify-startup'], root)
    return run, (_scan_json(run) if run['exit'] == 0 else {})


def _probe_status(root, expect):
    write = _run([sys.executable, '-X', 'utf8', 'tools/status/current_page.py', '--write'], root)
    check = _run([sys.executable, '-X', 'utf8', 'tools/status/current_page.py', '--check'], root)
    run = {'command': write['command'] + ' && ' + check['command'],
           'cwd': str(root), 'exit': check['exit'],
           'seconds': round(write['seconds'] + check['seconds'], 2),
           'stdout_tail': (write['stdout_tail'] + check['stdout_tail'])[-4000:],
           'stderr_tail': (write['stderr_tail'] + check['stderr_tail'])[-4000:]}
    value = {}
    page = Path(root) / 'docs/项目现状一页纸.md'
    if page.is_file():
        match = re.search(r'现役游戏版本：\*\*(\d+)\*\*', page.read_text(encoding='utf-8'))
        if match:
            value['game_version'] = int(match.group(1))
    return run, value


PROBES = (
    ('version-bundle', _probe_bundle, lambda v: v.get('game_version')),
    ('catalog-engine', _probe_catalog, lambda v: v.get('game_version')),
    ('mechanics-library', _probe_library, lambda v: v.get('game_version')),
    ('ckb-query', _probe_ckb, lambda v: v.get('game_version')),
    ('player-service', _probe_service, lambda v: v.get('game_version')),
    ('status-page', _probe_status, lambda v: v.get('game_version')),
)


def run_probes(root, expected):
    rows = []
    for name, function, extract in PROBES:
        entry = {'name': name, 'expected_game_version': expected}
        try:
            run, value = function(Path(root), expected)
            entry.update({'command': run['command'], 'exit': run['exit'],
                          'seconds': run['seconds'], 'detail': value,
                          'stdout_tail': run['stdout_tail'][-1200:]})
            entry['observed_game_version'] = extract(value)
            entry['ok'] = bool(run['exit'] == 0 and entry['observed_game_version'] == expected)
            if not entry['ok']:
                entry['stderr_tail'] = run['stderr_tail'][-1200:]
        except Exception as error:                               # noqa: BLE001 - 探针失败要记录不中断
            entry.update({'ok': False, 'error': '%s: %s' % (type(error).__name__, error)})
        rows.append(entry)
    return rows


def _probes_ok(rows):
    return all(row.get('ok') for row in rows)


# ------------------------------------------------------------------ generation
def generation_name(version, bundle_sha):
    return 'gen-%s-%s' % (version, bundle_sha[:12])


def assemble(proj, info, report, fail_at=None):
    """Turn a fully validated isolated root into an immutable generation directory."""
    proj = Path(proj)
    bundle_path = proj / 'data/provenance/current-bundle.json'
    bundle_bytes = bundle_path.read_bytes()
    bundle = json.loads(bundle_bytes.decode('utf-8'))
    bundle_sha = hashlib.sha256(bundle_bytes).hexdigest()
    name = generation_name(bundle['game_version'], bundle_sha)
    target = GENERATIONS / name
    if target.is_dir():
        _verify_generation(target)
        report['generation_reused'] = True
        return target
    partial = GENERATIONS / ('%s.partial-%s' % (name, stamp()))
    files = bundle.get('files') or {}
    try:
        for index, (path_rel, digest) in enumerate(sorted(files.items())):
            source = proj / path_rel
            if not source.is_file():
                raise StageError('版本包声明的层文件不存在：%s' % path_rel)
            if sha256_file(source) != digest:
                raise StageError('层文件哈希与版本包不符：%s' % path_rel)
            destination = partial / path_rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            if fail_at == 'assembly' and index == len(files) // 2:
                raise StageError('注入失败（演练）：generation 装配到一半即中止')
        meta = {'schema': layout.GENERATION_SCHEMA, 'status': 'complete',
                'generation': name, 'game_version': bundle['game_version'],
                'release': bundle['release'], 'catalog_version': bundle['catalog_version'],
                'library_version': bundle['library_version'],
                'semantics_version': bundle['semantics_version'],
                'bundle_sha256': bundle_sha, 'file_count': len(files), 'files': files,
                'created_at': now(), 'created_by': 'tools/card_data/staged_release.py',
                'source': {'release': info['release'], 'staging_root': str(proj)},
                'builder_code': code_fingerprint(proj),
                'warnings': report.get('warnings') or []}
        # 版本包清单本身不在 files 里（它不能把自己算进去），但要随 generation 一起不可变。
        manifest_destination = partial / 'data/provenance/current-bundle.json'
        manifest_destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bundle_path, manifest_destination)
        write_json_atomic(partial / 'generation.json', meta)
        _verify_generation(partial, allow_partial_name=True)
        os.replace(partial, target)
    finally:
        if partial.exists():
            shutil.rmtree(partial, ignore_errors=True)
    _verify_generation(target)
    return target


def _verify_generation(generation, allow_partial_name=False):
    generation = Path(generation)
    manifest = generation / 'generation.json'
    if not manifest.is_file():
        raise StageError('generation 缺 generation.json：%s' % generation)
    meta = read_json(manifest)
    if meta.get('schema') != layout.GENERATION_SCHEMA or meta.get('status') != 'complete':
        raise StageError('generation 未标记 complete：%s' % generation)
    if not allow_partial_name:
        if meta.get('generation') != generation.name:
            raise StageError('generation 目录名与声明不一致：%s' % generation)
    files = meta.get('files') or {}
    missing, broken = [], []
    for path_rel, digest in files.items():
        path = generation / path_rel
        if not path.is_file():
            missing.append(path_rel)
        elif sha256_file(path) != digest:
            broken.append(path_rel)
    if missing or broken:
        raise StageError('generation 文件不全或哈希不符：missing=%s broken=%s'
                         % (missing[:5], broken[:5]))
    bundle_file = generation / 'data/provenance/current-bundle.json'
    if not bundle_file.is_file():
        raise StageError('generation 缺版本包清单：%s' % bundle_file)
    if sha256_file(bundle_file) != meta.get('bundle_sha256'):
        raise StageError('generation 的版本包字节哈希与声明不符')
    recomputed = version_bundle.build(generation)
    manifest_bundle = read_json(bundle_file)
    if recomputed != manifest_bundle:
        raise StageError('generation 的版本包不能从层文件重建（清单与内容不一致）')
    if recomputed['files'] != files:
        raise StageError('generation 声明的文件集与版本包不一致')
    for key in ('game_version', 'release', 'catalog_version', 'library_version', 'semantics_version'):
        if recomputed.get(key) != meta.get(key):
            raise StageError('generation 声明与版本包的 %s 不一致' % key)
    binding = read_json(generation / 'data/provenance/consumer.json')
    if binding.get('game_version') != meta['game_version'] or binding.get('release') != meta['release']:
        raise StageError('generation 内 consumer 与声明不一致')
    return meta


# ------------------------------------------------------------------ publish / rollback
def _journal(phase, **extra):
    value = {'schema': 1, 'phase': phase, 'created_at': now(), 'pid': os.getpid(),
             'previous': _pointer_snapshot()}
    value.update(extra)
    write_json_atomic(JOURNAL, value)
    return value


def _receipt(name, value):
    write_json_atomic(RECEIPTS / ('%s.json' % name), value)


def publish(generation=None, fail_at=None):
    if fail_at and fail_at not in PUBLISH_FAILPOINTS:
        raise StageError('未知发布注入点：%s' % fail_at)
    gen = _resolve_generation(generation)
    meta = _verify_generation(gen)
    journal = _journal('publishing', generation=gen.name,
                       game_version=meta['game_version'], bundle_sha256=meta['bundle_sha256'])
    if fail_at == 'before-pointer':
        raise StageError('注入失败（演练）：已写发布日志、尚未写激活指针')
    pointer = {'schema': layout.POINTER_SCHEMA, 'generation': gen.name,
               'game_version': meta['game_version'], 'release': meta['release'],
               'bundle_sha256': meta['bundle_sha256'],
               'catalog_version': meta['catalog_version'],
               'library_version': meta['library_version'],
               'semantics_version': meta['semantics_version'],
               'published_at': now(), 'previous': journal['previous'],
               'rollback_of': None}
    write_json_atomic(POINTER, pointer)
    if fail_at == 'after-pointer':
        raise StageError('注入失败（演练）：激活指针已写、发布后校验前中止（重启由 recover 收口）')
    probes = run_probes(ROOT, meta['game_version'])
    receipt = {'schema': 'kdiy.staged_release.receipt/1', 'action': 'publish',
               'generation': gen.name, 'pointer': pointer, 'probes': probes,
               'result': 'PASS' if _probes_ok(probes) else 'FAIL', 'finished_at': now()}
    _receipt(gen.name + '-publish-' + stamp(), receipt)
    if not _probes_ok(probes):
        # 不用"自动回滚"掩饰：保留指针与日志，明确失败，由 rollback 处理。
        raise StageError('发布后消费入口不一致：%s（指针与日志保留，先 rollback 再修）'
                         % ','.join(row['name'] for row in probes if not row['ok']))
    JOURNAL.unlink(missing_ok=True)
    return receipt


def _complete_generations():
    rows = []
    for path in sorted(GENERATIONS.glob('gen-*')):
        try:
            meta = read_json(path / 'generation.json')
        except (OSError, ValueError):
            continue
        if meta.get('status') == 'complete' and meta.get('generation') == path.name:
            rows.append(path)
    return rows


def _resolve_generation(generation=None):
    if generation:
        path = GENERATIONS / generation
        if not path.is_dir():
            raise StageError('generation 不存在：%s' % generation)
        return path
    complete = _complete_generations()
    if len(complete) != 1:
        raise StageError('必须显式 --generation（现有完整 generation：%d 个）' % len(complete))
    return complete[0]


def _verify_legacy():
    """The physical layers must still be one complete version set before we point back at them."""
    try:
        bundle = version_bundle.verify(ROOT)
    except (OSError, ValueError) as error:
        raise StageError('物理层（无指针口径）版本包不可用：%s' % error)
    return {'game_version': bundle['game_version'], 'release': bundle['release'],
            'bundle_sha256': sha256_file(ROOT / 'data/provenance/current-bundle.json'),
            'files': len(bundle['files'])}


def rollback(target='previous', fail_at=None):
    if fail_at and fail_at not in PUBLISH_FAILPOINTS:
        raise StageError('未知发布注入点：%s' % fail_at)
    current = _raw_pointer()
    idempotent = False
    if target == 'previous' and current and current.get('rollback_of'):
        # 上一次动作就是回滚：`--to previous` 再跑一次必须幂等，不能往回再跳一版。
        # 想继续回退请显式给 `--to legacy` 或具体 generation。
        target = current.get('generation') or 'legacy'
        idempotent = True
    elif target == 'previous':
        previous = (current or {}).get('previous') or {}
        target = previous.get('generation') or 'legacy'
    if target == 'legacy':
        meta = _verify_legacy()
        name = None
        expected = meta['game_version']
        already = current is None
    else:
        path = GENERATIONS / target
        if not path.is_dir():
            raise StageError('回滚目标 generation 不存在：%s' % target)
        meta = _verify_generation(path)
        name = target
        expected = meta['game_version']
        already = bool(current and current.get('generation') == target) or idempotent
    if already:
        probes = run_probes(ROOT, expected)
        receipt = {'schema': 'kdiy.staged_release.receipt/1', 'action': 'rollback',
                   'target': target, 'result': 'PASS' if _probes_ok(probes) else 'FAIL',
                   'status': 'already-at-target', 'probes': probes, 'finished_at': now()}
        _receipt('rollback-%s-%s' % (target, stamp()), receipt)
        if not _probes_ok(probes):
            raise StageError('已处于目标状态但消费入口不一致：%s'
                             % ','.join(row['name'] for row in probes if not row['ok']))
        return receipt
    journal = _journal('rollback', target=name or 'legacy', game_version=expected)
    if fail_at == 'before-pointer':
        raise StageError('注入失败（演练）：回滚已写日志、尚未切指针')
    if name is None:
        HISTORY.mkdir(parents=True, exist_ok=True)
        os.replace(POINTER, HISTORY / ('active-%s.json' % stamp()))
    else:
        pointer = {'schema': layout.POINTER_SCHEMA, 'generation': name,
                   'game_version': meta['game_version'], 'release': meta['release'],
                   'bundle_sha256': meta['bundle_sha256'],
                   'catalog_version': meta.get('catalog_version'),
                   'library_version': meta.get('library_version'),
                   'semantics_version': meta.get('semantics_version'),
                   'published_at': now(), 'previous': journal['previous'],
                   'rollback_of': journal['previous']}
        write_json_atomic(POINTER, pointer)
    probes = run_probes(ROOT, expected)
    receipt = {'schema': 'kdiy.staged_release.receipt/1', 'action': 'rollback',
               'target': name or 'legacy', 'expected_game_version': expected,
               'probes': probes, 'result': 'PASS' if _probes_ok(probes) else 'FAIL',
               'finished_at': now()}
    _receipt('rollback-%s-%s' % (name or 'legacy', stamp()), receipt)
    if not _probes_ok(probes):
        raise StageError('回滚后消费入口不一致：%s'
                         % ','.join(row['name'] for row in probes if not row['ok']))
    JOURNAL.unlink(missing_ok=True)
    return receipt


def recover():
    if not JOURNAL.is_file():
        return {'schema': 'kdiy.staged_release.receipt/1', 'action': 'recover',
                'result': 'PASS', 'status': 'nothing-to-recover'}
    journal = read_json(JOURNAL)
    pointer = _raw_pointer()
    applied = bool(pointer and journal.get('generation')
                   and pointer.get('generation') == journal['generation'])
    if applied:
        path = GENERATIONS / journal['generation']
        meta = _verify_generation(path)
        probes = run_probes(ROOT, meta['game_version'])
        status = 'publication-completed'
    else:
        version = _current_version()
        probes = run_probes(ROOT, version)
        meta = {'game_version': version}
        status = 'publication-not-applied'
    receipt = {'schema': 'kdiy.staged_release.receipt/1', 'action': 'recover',
               'status': status, 'journal': journal, 'active_generation': (pointer or {}).get('generation'),
               'game_version': meta.get('game_version'), 'probes': probes,
               'result': 'PASS' if _probes_ok(probes) else 'FAIL', 'finished_at': now()}
    _receipt('recover-' + stamp(), receipt)
    if not _probes_ok(probes):
        raise StageError('恢复后消费入口不一致（保留日志与指针，先 rollback 再修）')
    JOURNAL.unlink(missing_ok=True)
    return receipt


# ------------------------------------------------------------------ stage orchestration
def stage(release_id, workdir=None, fail_at=None, text_sources=None, allow_same=False,
          keep_staging=False):
    if fail_at and fail_at not in STAGE_FAILPOINTS:
        raise StageError('未知 stage 注入点：%s' % fail_at)
    info = plan(release_id)
    report = {'schema': 'kdiy.staged_release.stage/1', 'release': release_id,
              'game_version': info['game_version'], 'current_game_version': info['current_game_version'],
              'started_at': now(), 'fail_at': fail_at, 'steps': [],
              'result': 'PENDING', 'warnings': []}
    if not info['release_content_addressed']:
        raise StageError('release 文件名与内容哈希不符，拒绝使用（快照必须内容寻址）')
    if info['game_version'] == info['current_game_version'] and not allow_same:
        raise StageError('当前现役版本已是 %s：同版本重建请改版本或显式 --allow-same-version'
                         % info['game_version'])
    if fail_at == 'release':
        raise StageError('注入失败（演练）：release 快照已校验、尚未开始生成各层')
    proj = Path(workdir).resolve() if workdir else STAGING / ('%s-%s' % (info['game_version'], stamp()))
    report['staging'] = str(proj)
    try:
        populate(proj, text_sources)
        report['text_sources'] = (read_json(proj / 'data/mechanics/text-sources-additions.json')
                                  .get(str(info['game_version'])) if text_sources else None)
        build_layers(proj, info, report, fail_at=fail_at)
        # 层都建完后，先在隔离根里跑一遍全部消费入口：这是"发布前必须全绿"的那道闸。
        probes = run_probes(proj, info['game_version'])
        report['staging_probes'] = probes
        drift = _domain_drift(proj)
        report['domain'] = {'pins_registered_for_version': drift['pins_registered_for_version'],
                            'invariants_ok': drift['invariants_ok'],
                            'pin_drift_count': len(drift['pin_drift']),
                            'pin_drift': drift['pin_drift'][:40]}
        if drift['pin_drift']:
            report['warnings'].append(
                '本版本尚未登记 domain.PINS_BY_VERSION（锚点漂移 %d 项）：发布后必须逐项登记再跑门禁，'
                '否则 domain.invariants 会红（有意 fail-closed）' % len(drift['pin_drift']))
        if not _probes_ok(probes):
            raise StageError('隔离根里的消费入口不一致：%s'
                             % ','.join(row['name'] for row in probes if not row['ok']))
        _failpoint('validate', fail_at, '隔离根全部消费入口已验证')
        generation = assemble(proj, info, report, fail_at=fail_at)
        report['generation'] = generation.name
        report['generation_meta'] = _verify_generation(generation)
        report['result'] = 'PASS'
    except Exception as error:
        report['result'] = 'FAIL'
        report['error'] = '%s: %s' % (type(error).__name__, error)
        report['finished_at'] = now()
        _receipt('stage-%s-%s' % (info['game_version'], stamp()), report)
        if not keep_staging:
            shutil.rmtree(proj, ignore_errors=True)
        raise
    report['finished_at'] = now()
    _receipt('stage-%s-%s' % (info['game_version'], stamp()), report)
    if not keep_staging:
        shutil.rmtree(proj, ignore_errors=True)
    return report


# ------------------------------------------------------------------ status
def status(probe=False):
    pointer = _raw_pointer()
    value = {'schema': 'kdiy.staged_release.status/1',
             'pointer': pointer,
             'active_version': _current_version(),
             'active_source': 'generation' if pointer else 'legacy-physical',
             'journal_pending': JOURNAL.is_file(),
             'generations': [path.name for path in _complete_generations()],
             'incomplete_generation_dirs': sorted(
                 path.name for path in GENERATIONS.glob('gen-*')
                 if path.name not in {complete.name for complete in _complete_generations()})}
    if pointer:
        try:
            directory = layout.active_generation()
            meta = _verify_generation(directory)
            value['generation'] = {'name': directory.name, 'game_version': meta['game_version'],
                                   'files': meta['file_count'],
                                   'builder_code': meta.get('builder_code')}
        except Exception as error:                               # noqa: BLE001
            value['generation_error'] = '%s: %s' % (type(error).__name__, error)
            value['ok'] = False
    else:
        try:
            value['legacy_bundle'] = _verify_legacy()
        except Exception as error:                               # noqa: BLE001
            value['legacy_bundle_error'] = '%s: %s' % (type(error).__name__, error)
            value['ok'] = False
    value.setdefault('ok', 'generation_error' not in value)
    if probe and value.get('ok'):
        rows = run_probes(ROOT, value['active_version'])
        value['probes'] = rows
        value['probes_ok'] = _probes_ok(rows)
        value['ok'] = value['ok'] and value['probes_ok']
    return value


# ------------------------------------------------------------------ CLI
def main(argv=None):
    parser = argparse.ArgumentParser(description='分阶段版本发布：隔离生成 → 全层校验 → 单一激活指针')
    sub = parser.add_subparsers(dest='command', required=True)

    item = sub.add_parser('plan', help='只读：列出要生成的层与目标版本')
    item.add_argument('--release', required=True)

    item = sub.add_parser('stage', help='在隔离根生成并校验全部层，装配 generation（不发布）')
    item.add_argument('--release', required=True)
    item.add_argument('--workdir', default=None, help='隔离根位置（默认 artifacts/releases/staging/<版本>-<时间>）')
    item.add_argument('--text-sources', default=None, help='JSON 文件：{version, sources:[EN_SHA, ZH_SHA], ...}')
    item.add_argument('--allow-same-version', action='store_true')
    item.add_argument('--keep-staging', action='store_true', help='保留隔离根以便复核（默认成功后删除）')
    item.add_argument('--fail-at', default=None, choices=list(STAGE_FAILPOINTS),
                      help='演练用故障注入：在该层之后中止')

    item = sub.add_parser('verify', help='只读：校验一个 generation 的完整性与版本绑定')
    item.add_argument('--generation', default=None)

    item = sub.add_parser('publish', help='发布唯一的现役激活指针（原子替换）')
    item.add_argument('--generation', default=None)
    item.add_argument('--fail-at', default=None, choices=list(PUBLISH_FAILPOINTS))

    item = sub.add_parser('rollback', help='按指针回滚到上一个 generation 或物理层（可复跑）')
    item.add_argument('--to', default='previous')
    item.add_argument('--fail-at', default=None, choices=list(PUBLISH_FAILPOINTS))

    sub.add_parser('recover', help='收口中断的发布/回滚（按指针是否已切判定）')

    item = sub.add_parser('status', help='只读：现役指针/ generation / 物理层一致性')
    item.add_argument('--probe', action='store_true')

    item = sub.add_parser('probes', help='只读：跑一遍全部数据消费入口')
    item.add_argument('--expect', type=int, default=None)

    args = parser.parse_args(argv)
    try:
        if args.command == 'plan':
            result = plan(args.release)
        elif args.command == 'stage':
            declaration = read_json(args.text_sources) if args.text_sources else None
            result = stage(args.release, workdir=args.workdir, fail_at=args.fail_at,
                           text_sources=declaration, allow_same=args.allow_same_version,
                           keep_staging=args.keep_staging)
        elif args.command == 'verify':
            meta = _verify_generation(_resolve_generation(args.generation))
            result = {'result': 'PASS', 'generation': meta['generation'],
                      'game_version': meta['game_version'], 'files': meta['file_count'],
                      'bundle_sha256': meta['bundle_sha256']}
        elif args.command == 'publish':
            result = publish(args.generation, fail_at=args.fail_at)
        elif args.command == 'rollback':
            result = rollback(args.to, fail_at=args.fail_at)
        elif args.command == 'recover':
            result = recover()
        elif args.command == 'status':
            result = status(probe=args.probe)
        elif args.command == 'probes':
            expected = args.expect if args.expect is not None else _current_version()
            rows = run_probes(ROOT, expected)
            result = {'result': 'PASS' if _probes_ok(rows) else 'FAIL',
                      'expected_game_version': expected, 'probes': rows}
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return 0 if result.get('result', 'PASS') == 'PASS' else 1
    except Exception as error:                                   # noqa: BLE001 - CLI 统一成 JSON 失败
        print(json.dumps({'result': 'FAIL', 'error': '%s: %s' % (type(error).__name__, error)},
                         ensure_ascii=False, indent=1))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
