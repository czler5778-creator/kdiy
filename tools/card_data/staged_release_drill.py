"""验收演练：在**独立临时数据根**里跑完 staged release 的成功/分层失败/中断恢复/回滚。

演练不碰生产 `data/`、`artifacts/kb`、`active.json`：它先用 `staged_release.populate()`
把代码与只读输入复制到一个临时根，再在临时根里调用**同一份** `staged_release.py`
（代码在演练开始时复制，`generation.json` 记录其指纹）。

覆盖矩阵：
  0  基线：现役 = 旧版，6 个消费入口一致
  1  分层注入失败：release / db / profile / semantics / library / ckb / bundle / validate / assembly
     —— 每次都要证明：工具失败、现役指针字节不变、旧版仍可读、没有新增可用 generation
  2  成功 stage：generation 装配完成，但指针仍未发布，旧版仍是现役
  3  激活前注入失败（before-pointer）→ 指针不变、旧版可读
  4  recover：发布未生效 → 撤掉日志，旧版仍是现役
  5  发布成功：6 个消费入口一致读到新版
  6  激活后中断（after-pointer）→ recover 收口，不暴露混版
  7  回滚到物理层：指针移除，旧版可读；generation 哈希与版本绑定不变
  8  回滚复跑：already-at-target，仍 PASS
  9  两个 generation 之间切换：发布 gen1 → 发布 gen2 → rollback --to previous 回到 gen1（可复跑）
 10  不完整 generation 不被当成现役（`.partial`/未标 complete 的目录不可用）

跑：
  python -X utf8 tools/card_data/staged_release_drill.py [--root <临时根父目录>] [--keep]
  python -X utf8 tools/card_data/staged_release_drill.py --skip-injections   # 只跑成功/发布/回滚
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
sys.path.insert(0, str(ROOT / 'tools' / 'card_data'))
import layout  # noqa: E402
import staged_release  # noqa: E402

REPORTS = ROOT / 'artifacts/releases/drills'
PY = sys.executable
INJECTIONS = ('release', 'db', 'profile', 'semantics', 'library', 'ckb', 'bundle',
              'validate', 'assembly')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def sha256_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def run(root, *args, timeout=7200):
    started = time.time()
    completed = subprocess.run([PY, '-X', 'utf8', *[str(item) for item in args]],
                               cwd=str(root), capture_output=True, text=True,
                               encoding='utf-8', errors='replace',
                               env={**dict(os.environ), 'PYTHONIOENCODING': 'utf-8'},
                               timeout=timeout)
    payload = None
    try:
        payload = json.loads((completed.stdout or '').strip() or 'null')
    except ValueError:
        payload = None
    return {'command': ' '.join([str(item) for item in args]),
            'exit': completed.returncode,
            'seconds': round(time.time() - started, 2),
            'json': payload,
            'stdout_tail': (completed.stdout or '')[-3000:],
            'stderr_tail': (completed.stderr or '')[-3000:]}


def pointer_bytes(root):
    path = Path(root) / 'data/provenance/active.json'
    return path.read_bytes() if path.is_file() else None


def pointer_sha(root):
    raw = pointer_bytes(root)
    return None if raw is None else sha256_bytes(raw)


def complete_generations(root):
    base = Path(root) / 'artifacts/releases/generations'
    rows = []
    for path in sorted(base.glob('gen-*')):
        try:
            meta = read_json(path / 'generation.json')
        except (OSError, ValueError):
            continue
        if meta.get('status') == 'complete' and meta.get('generation') == path.name:
            rows.append(path.name)
    return rows


def probes(root, expected):
    result = run(root, 'tools/card_data/staged_release.py', 'probes', '--expect', str(expected))
    payload = result.get('json') or {}
    observed = {row.get('name'): row.get('observed_game_version')
                for row in payload.get('probes') or []}
    return {'result': payload.get('result'), 'exit': result['exit'],
            'observed': observed,
            'failed': [row.get('name') for row in payload.get('probes') or [] if not row.get('ok')],
            'detail': payload.get('probes'), 'seconds': result['seconds']}


def wait_live_version(port, expected, timeout=15):
    """Observe the actual bound HTTP service, not a new --verify-startup process."""
    deadline = time.monotonic() + timeout
    seen = None
    while time.monotonic() < deadline:
        try:
            request = Request('http://127.0.0.1:%s/api/config' % port,
                              headers={'Host': '127.0.0.1:%s' % port})
            with urlopen(request, timeout=1) as response:
                seen = json.load(response)
            if seen.get('game_version') == expected:
                return seen
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    return seen


def live_service_roundtrip(root, generation, old_version, new_version):
    """Keep one real HTTP service running across publish and rollback."""
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    log = Path(root) / 'live-service.log'
    started = time.monotonic()
    checks = []
    process = None
    try:
        with log.open('w', encoding='utf-8') as output:
            process = subprocess.Popen([PY, '-X', 'utf8', 'tools/mvp/server.py',
                                        '--port', str(port)], cwd=str(root),
                                       stdout=output, stderr=output)
        old = wait_live_version(port, old_version)
        checks.append(('运行中的服务读旧版', bool(old and old.get('game_version') == old_version), old))
        published = run(root, 'tools/card_data/staged_release.py', 'publish',
                        '--generation', generation)
        checks.append(('发布成功', published['exit'] == 0, published['stderr_tail'][-300:]))
        new = wait_live_version(port, new_version)
        checks.append(('同一端口自动切到新版', bool(new and new.get('game_version') == new_version), new))
        rolled = run(root, 'tools/card_data/staged_release.py', 'rollback', '--to', 'legacy')
        checks.append(('回滚成功', rolled['exit'] == 0, rolled['stderr_tail'][-300:]))
        old_again = wait_live_version(port, old_version)
        checks.append(('同一端口自动切回旧版',
                       bool(old_again and old_again.get('game_version') == old_version), old_again))
        restart_pids = [int(value) for value in re.findall(r'restarted pid=(\d+)',
                                                            log.read_text(encoding='utf-8'))]
        checks.append(('发布与回滚都重启了服务', len(restart_pids) >= 2, restart_pids))
    except Exception as error:  # noqa: BLE001 - cleanup and report a failed drill
        checks.append(('运行中的服务演练无异常', False, '%s: %s' % (type(error).__name__, error)))
    finally:
        if pointer_bytes(root) is not None:
            run(root, 'tools/card_data/staged_release.py', 'rollback', '--to', 'legacy')
        if process is not None:
            process.poll()
            if process.returncode is None:
                process.kill()
                process.wait(timeout=5)
        if log.is_file():
            for value in re.findall(r'restarted pid=(\d+)', log.read_text(encoding='utf-8')):
                try:
                    os.kill(int(value), signal.SIGTERM)
                except (OSError, ProcessLookupError):
                    pass
    return {'exit': 0 if all(ok for _, ok, _ in checks) else 1,
            'seconds': round(time.monotonic() - started, 2)}, checks


def phase(title, action, result, checks):
    rows = [{'check': name, 'ok': bool(ok), 'detail': detail} for name, ok, detail in checks]
    return {'phase': title, 'action': action, 'command': result.get('command'),
            'exit': result.get('exit'), 'seconds': result.get('seconds'),
            'error': (result.get('json') or {}).get('error') if isinstance(result.get('json'), dict) else None,
            'checks': rows, 'ok': all(row['ok'] for row in rows)}


def make_fixture_release(root, source_release, new_version):
    """Synthetic next-version snapshot: identical cards, version bumped, content-addressed.

    It is a *drill fixture*, not official data: no card text/attribute is changed, so the
    generation proves the switching mechanism instead of inventing game content.
    """
    source = read_json(Path(root) / 'data/provenance/releases' / ('%s.json' % source_release))
    payload = {'game_version': new_version,
               'cards': source['cards'],
               'source': 'drill fixture: version-bump-only copy of release %s（卡片内容未改）' % source_release,
               'captured_at': date.today().isoformat()}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    ident = sha256_bytes(raw)
    target = Path(root) / 'data/provenance/releases' / ('%s.json' % ident)
    target.write_bytes(raw)
    return ident


def write_fixture_note(root, payload):
    path = Path(root) / 'artifacts/releases/drill-fixture.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description='staged release 验收演练（独立临时数据根）')
    parser.add_argument('--root', default=None, help='临时根父目录（默认系统 TEMP）')
    parser.add_argument('--keep', action='store_true', help='保留临时根（默认演练后删除）')
    parser.add_argument('--keep-staging', action='store_true', help='保留每次 stage 的隔离根（便于复核）')
    parser.add_argument('--skip-injections', action='store_true')
    args = parser.parse_args(argv)

    current_version = layout.game_version()
    current_release = layout.release_id()
    target_version = int(current_version) + 1
    additions = read_json(ROOT / 'data/mechanics/text-sources-additions.json')
    entry = additions.get(str(current_version)) or {}
    if not entry.get('sources'):
        raise SystemExit('当前版本没有登记在线卡表快照 SHA，演练无法声明语义层来源：%s' % current_version)

    base = Path(args.root).resolve() if args.root else Path(tempfile.mkdtemp(prefix='kdiy-staged-drill-'))
    base.mkdir(parents=True, exist_ok=True)
    root = base / ('root-' + stamp())
    report = {'schema': 'kdiy.staged_release.drill/1', 'started_at': now(),
              'factory_root': str(root), 'current_version': current_version,
              'target_version': target_version, 'phases': [], 'injection_points': [],
              'boundaries': []}
    print('[drill] 复制隔离根到 %s（约 300MB）…' % root, flush=True)
    staged_release.populate(root)
    declaration = {'version': target_version, 'sources': entry['sources'],
                   'provenance': 'drill_fixture_version_bump_only',
                   'release': None,
                   'note': ('演练夹具：目标版本只提升版本号、卡片内容与当前版本逐字相同，'
                            '因此沿用当前版本的在线卡表快照 SHA；不是官方新版快照，'
                            '真实升级必须换成该期快照')}
    staged_release.apply_text_sources(root, declaration)
    fixture_release = make_fixture_release(root, current_release, target_version)
    write_fixture_note(root, {'schema': 'kdiy.staged_release.drill_fixture/1',
                              'drill_root': str(root), 'release': fixture_release,
                              'game_version': target_version,
                              'source_release': current_release,
                              'text_sources': declaration,
                              'limit': '仅演练：卡片内容逐字沿用当前 release，不声称是官方下一版数据'})
    report['fixture'] = {'release': fixture_release, 'game_version': target_version,
                         'source_release': current_release,
                         'text_sources': declaration['sources']}

    baseline_pointer = pointer_sha(root)
    baseline_generations = complete_generations(root)

    # 0) 基线
    reading = probes(root, current_version)
    report['phases'].append(phase(
        'baseline', 'probes --expect %s' % current_version, reading,
        [('旧版 6 个消费入口一致', reading['result'] == 'PASS' and reading['exit'] == 0, reading['observed']),
         ('现役指针为空（物理层口径）', baseline_pointer is None, baseline_pointer),
         ('无 generation', baseline_generations == [], baseline_generations)]))

    # 1) 分层注入失败
    if not args.skip_injections:
        for index, point in enumerate(INJECTIONS, 1):
            workdir = root / 'staging' / ('inject-%02d-%s' % (index, point))
            before_pointer = pointer_sha(root)
            before_generations = complete_generations(root)
            result = run(root, 'tools/card_data/staged_release.py', 'stage',
                         '--release', fixture_release, '--workdir', str(workdir),
                         '--fail-at', point)
            error = (result.get('json') or {}).get('error') or ''
            after = probes(root, current_version)
            report['injection_points'].append(point)
            report['phases'].append(phase(
                'injection-%s' % point, 'stage --fail-at %s' % point, result,
                [('工具按注入点失败', result['exit'] != 0 and '注入失败' in error,
                  {'exit': result['exit'], 'error': error[:200]}),
                 ('现役指针字节不变', pointer_sha(root) == before_pointer,
                  {'before': before_pointer, 'after': pointer_sha(root)}),
                 ('没有新增可用 generation', complete_generations(root) == before_generations,
                  {'before': before_generations, 'after': complete_generations(root)}),
                 ('旧版仍可读', after['result'] == 'PASS' and after['exit'] == 0, after['observed'])]))

    # 2) 成功 stage（不发布）
    result = run(root, 'tools/card_data/staged_release.py', 'stage',
                 '--release', fixture_release, '--workdir', str(root / 'staging' / 'success'),
                 *(['--keep-staging'] if args.keep_staging else []))
    payload = result.get('json') or {}
    generation = payload.get('generation')
    after_stage = probes(root, current_version)
    verify = run(root, 'tools/card_data/staged_release.py', 'verify',
                 '--generation', str(generation)) if generation else {'exit': 1}
    report['phases'].append(phase(
        'stage-success', 'stage（无注入）', result,
        [('stage 成功', result['exit'] == 0 and payload.get('result') == 'PASS', payload.get('result')),
         ('generation 已装配并自校验', bool(generation) and verify.get('exit') == 0,
          {'generation': generation, 'verify_exit': verify.get('exit')}),
         ('激活前仍读旧版', after_stage['result'] == 'PASS' and after_stage['exit'] == 0,
          after_stage['observed']),
         ('现役指针仍为空', pointer_sha(root) == baseline_pointer,
          {'before': baseline_pointer, 'after': pointer_sha(root)})]))
    report['generation'] = generation
    report['generation_probes'] = after_stage['detail']

    # 3) 激活前注入失败
    before_pointer = pointer_sha(root)
    result = run(root, 'tools/card_data/staged_release.py', 'publish',
                 '--generation', str(generation), '--fail-at', 'before-pointer')
    error = (result.get('json') or {}).get('error') or ''
    old_reading = probes(root, current_version)
    journal = (root / 'data/provenance/publish-journal.json').is_file()
    report['phases'].append(phase(
        'publish-before-pointer', 'publish --fail-at before-pointer', result,
        [('工具在写指针前失败', result['exit'] != 0 and '注入失败' in error,
          {'exit': result['exit'], 'error': error[:200]}),
         ('现役指针字节不变', pointer_sha(root) == before_pointer,
          {'before': before_pointer, 'after': pointer_sha(root)}),
         ('发布日志保留待恢复', journal, journal),
         ('旧版仍可读', old_reading['result'] == 'PASS' and old_reading['exit'] == 0,
          old_reading['observed'])]))

    # 4) recover：发布未生效
    result = run(root, 'tools/card_data/staged_release.py', 'recover')
    payload = result.get('json') or {}
    report['phases'].append(phase(
        'recover-not-applied', 'recover（指针未切）', result,
        [('status=publication-not-applied', payload.get('status') == 'publication-not-applied',
          payload.get('status')),
         ('日志已清除', not (root / 'data/provenance/publish-journal.json').is_file(), None),
         ('仍读旧版', (payload.get('game_version')) == current_version, payload.get('game_version'))]))

    # 5) 发布成功
    result = run(root, 'tools/card_data/staged_release.py', 'publish', '--generation', str(generation))
    payload = result.get('json') or {}
    new_reading = probes(root, target_version)
    status = run(root, 'tools/card_data/staged_release.py', 'status', '--probe')
    report['phases'].append(phase(
        'publish-success', 'publish', result,
        [('publish 成功', result['exit'] == 0 and payload.get('result') == 'PASS', payload.get('result')),
         ('6 个消费入口一致读新版', new_reading['result'] == 'PASS' and new_reading['exit'] == 0,
          new_reading['observed']),
         ('status --probe 一致', (status.get('json') or {}).get('ok') is True,
          (status.get('json') or {}).get('active_version')),
         ('激活指针版本正确', pointer_sha(root) is not None, pointer_sha(root))]))
    report['new_version_probes'] = new_reading['detail']

    # 6) 激活后中断 → recover 收口
    result = run(root, 'tools/card_data/staged_release.py', 'publish',
                 '--generation', str(generation), '--fail-at', 'after-pointer')
    mid_reading = probes(root, target_version)
    recover = run(root, 'tools/card_data/staged_release.py', 'recover')
    recover_payload = recover.get('json') or {}
    settled = probes(root, target_version)
    report['phases'].append(phase(
        'publish-after-pointer', 'publish --fail-at after-pointer + recover', result,
        [('工具在写指针后中止', result['exit'] != 0, result['exit']),
         ('中止瞬间不暴露混版（仍全绿读新版）', mid_reading['result'] == 'PASS', mid_reading['observed']),
         ('recover 完成收口', recover_payload.get('status') == 'publication-completed',
          recover_payload.get('status')),
         ('收口后仍读新版', settled['result'] == 'PASS' and settled['exit'] == 0, settled['observed']),
         ('日志已清除', not (root / 'data/provenance/publish-journal.json').is_file(), None)]))

    # 7) 回滚到物理层
    before_verify = run(root, 'tools/card_data/staged_release.py', 'verify',
                        '--generation', str(generation))
    result = run(root, 'tools/card_data/staged_release.py', 'rollback', '--to', 'legacy')
    old_reading = probes(root, current_version)
    after_verify = run(root, 'tools/card_data/staged_release.py', 'verify',
                       '--generation', str(generation))
    same_bundle = ((before_verify.get('json') or {}).get('bundle_sha256')
                   == (after_verify.get('json') or {}).get('bundle_sha256'))
    report['phases'].append(phase(
        'rollback-legacy', 'rollback --to legacy', result,
        [('回滚成功', result['exit'] == 0 and (result.get('json') or {}).get('result') == 'PASS',
          (result.get('json') or {}).get('result')),
         ('指针已移除', pointer_sha(root) is None, pointer_sha(root)),
         ('旧版仍可读且入口一致', old_reading['result'] == 'PASS' and old_reading['exit'] == 0,
          old_reading['observed']),
         ('generation 哈希与版本绑定不变', same_bundle and after_verify.get('exit') == 0,
          {'bundle_sha256': (after_verify.get('json') or {}).get('bundle_sha256')})]))

    # 8) 回滚复跑
    result = run(root, 'tools/card_data/staged_release.py', 'rollback', '--to', 'legacy')
    payload = result.get('json') or {}
    report['phases'].append(phase(
        'rollback-rerun', 'rollback --to legacy（第二次）', result,
        [('复跑仍 PASS', result['exit'] == 0 and payload.get('result') == 'PASS', payload.get('status')),
         ('状态为 already-at-target', payload.get('status') == 'already-at-target', payload.get('status'))]))

    # 9) 两个 generation 之间切换：发布 gen1 → 发布 gen2 → 回滚到上一版 generation
    second_release = make_fixture_release(root, fixture_release, target_version + 1)
    staged_release.apply_text_sources(root, {
        'version': target_version + 1, 'sources': entry['sources'],
        'provenance': 'drill_fixture_version_bump_only',
        'note': '演练夹具：第二代（只把版本号再 +1，卡片内容仍逐字沿用）；不是官方数据'})
    stage2 = run(root, 'tools/card_data/staged_release.py', 'stage',
                 '--release', second_release, '--workdir', str(root / 'staging' / 'success2'),
                 *(['--keep-staging'] if args.keep_staging else []))
    generation2 = (stage2.get('json') or {}).get('generation')
    first_publish = run(root, 'tools/card_data/staged_release.py', 'publish',
                        '--generation', str(generation))
    second_publish = run(root, 'tools/card_data/staged_release.py', 'publish',
                         '--generation', str(generation2)) if generation2 else {'exit': 1, 'json': {}}
    newest = probes(root, target_version + 1)
    back = run(root, 'tools/card_data/staged_release.py', 'rollback', '--to', 'previous')
    back_probes = probes(root, target_version)
    back_again = run(root, 'tools/card_data/staged_release.py', 'rollback', '--to', 'previous')
    verify_first = run(root, 'tools/card_data/staged_release.py', 'verify',
                       '--generation', str(generation))
    verify_second = run(root, 'tools/card_data/staged_release.py', 'verify',
                        '--generation', str(generation2)) if generation2 else {'exit': 1, 'json': {}}
    distinct = ((verify_first.get('json') or {}).get('bundle_sha256')
                != (verify_second.get('json') or {}).get('bundle_sha256'))
    report['phases'].append(phase(
        'generation-switch', 'stage 第二代 + publish gen1 + publish gen2', stage2,
        [('第二代 stage 成功', stage2['exit'] == 0 and bool(generation2), generation2),
         ('两个 generation 互不相同', distinct and verify_first.get('exit') == 0
          and verify_second.get('exit') == 0,
          {'first': (verify_first.get('json') or {}).get('bundle_sha256'),
           'second': (verify_second.get('json') or {}).get('bundle_sha256')}),
         ('发布 gen1 成功', first_publish['exit'] == 0, first_publish['exit']),
         ('发布 gen2 成功', second_publish['exit'] == 0, second_publish['exit']),
         ('现役读到第二代', newest['result'] == 'PASS' and newest['exit'] == 0, newest['observed'])]))
    report['phases'].append(phase(
        'rollback-previous-generation', 'rollback --to previous（gen2 → gen1）', back,
        [('回滚到上一版 generation 成功', back['exit'] == 0, back['exit']),
         ('现役读回第一代', back_probes['result'] == 'PASS' and back_probes['exit'] == 0,
          back_probes['observed']),
         ('复跑仍是 already-at-target', (back_again.get('json') or {}).get('status') == 'already-at-target',
          (back_again.get('json') or {}).get('status')),
         ('两代哈希与版本绑定仍可校验', verify_first.get('exit') == 0 and verify_second.get('exit') == 0,
          {'first': (verify_first.get('json') or {}).get('game_version'),
           'second': (verify_second.get('json') or {}).get('game_version')})]))
    report['generation2'] = generation2
    final_legacy = run(root, 'tools/card_data/staged_release.py', 'rollback', '--to', 'legacy')
    final_probes = probes(root, current_version)
    report['phases'].append(phase(
        'final-legacy', 'rollback --to legacy（收尾回到物理层）', final_legacy,
        [('回到物理层成功', final_legacy['exit'] == 0 and pointer_sha(root) is None,
          {'exit': final_legacy['exit'], 'pointer': pointer_sha(root)}),
         ('旧版仍可读', final_probes['result'] == 'PASS' and final_probes['exit'] == 0,
          final_probes['observed'])]))

    # A new --verify-startup process cannot prove that an already running service
    # noticed the pointer switch. Exercise the bound HTTP port across both changes.
    live_result, live_checks = live_service_roundtrip(root, generation, current_version,
                                                      target_version)
    report['phases'].append(phase('live-service-switch',
                                  '运行中的 HTTP 服务：旧版 → 发布新版 → 回滚旧版',
                                  live_result, live_checks))

    # 10) 不完整 generation 不可用
    broken = root / 'artifacts/releases/generations' / ('gen-%s-crashpartial' % target_version)
    broken.mkdir(parents=True, exist_ok=True)
    (broken / 'generation.json').write_text(json.dumps(
        {'schema': layout.GENERATION_SCHEMA, 'status': 'incomplete',
         'generation': broken.name, 'game_version': target_version}, ensure_ascii=False),
        encoding='utf-8')
    status = run(root, 'tools/card_data/staged_release.py', 'status')
    listed = (status.get('json') or {}).get('generations') or []
    report['phases'].append(phase(
        'incomplete-generation', 'status（存在未完成 generation 目录）', status,
        [('未完成目录不被列为可用', broken.name not in listed, listed),
         ('现役仍是无指针的物理层', pointer_sha(root) is None, pointer_sha(root)),
         ('status 仍 ok', (status.get('json') or {}).get('ok') is True, (status.get('json') or {}).get('ok'))]))

    report['finished_at'] = now()
    report['result'] = 'PASS' if all(row['ok'] for row in report['phases']) else 'FAIL'
    report['checks_total'] = sum(len(row['checks']) for row in report['phases'])
    report['checks_passed'] = sum(1 for row in report['phases'] for item in row['checks'] if item['ok'])
    report['boundaries'] = [
        '目标版本是演练夹具：只提升 game_version，卡片内容逐字沿用现役 release；不声称是官方下一版数据，也不写生产 data/。',
        '语义层沿用现役版本的在线卡表快照 SHA（夹具声明）；真实升级必须换成该期官方快照，缺快照时 stage 会 fail-closed。',
        'CKB 的组合证据仍带现役版本号（组合验证未重跑）；报告把它们逐条列出（combos_on_other_versions），不静默混版。',
        '目标版本未登记 domain.PINS_BY_VERSION：pin_drift 会逐项报出；登记锚点/重跑两把尺与门禁是发布后的必做动作，不在本演练内。',
        '演练不覆盖：生产环境的发布（本次没有新版本官方数据），以及发布后 data_catalog/current_page/manifest·L4 记录的重生成。',
        '临时根默认删除；报告保留在 artifacts/releases/drills/<时间>/，可用 --keep 保留整根复核。',
    ]

    out = REPORTS / stamp()
    out.mkdir(parents=True, exist_ok=True)
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n',
                                     encoding='utf-8')
    receipts = root / 'artifacts/releases/receipts'
    if receipts.is_dir():
        shutil.copytree(receipts, out / 'receipts', dirs_exist_ok=True)
    lines = ['# staged release 演练报告', '',
             f'- 生成时间：{report["finished_at"]}',
             f'- 结果：**{report["result"]}**（{report["checks_passed"]}/{report["checks_total"]} 检查通过）',
             f'- 隔离根：`{report["factory_root"]}`（演练结束{"保留" if args.keep else "删除"}）',
             f'- 现役→目标版本：{current_version} → {target_version}（夹具 release `{fixture_release}`）',
             f'- 生成 generation：`{generation}`', '', '## 阶段', '',
             '| 阶段 | 动作 | exit | 检查 | 结果 |', '|---|---|---|---|---|']
    for row in report['phases']:
        lines.append('| %s | `%s` | %s | %s | %s |' % (
            row['phase'], row['action'], row['exit'], len(row['checks']),
            'PASS' if row['ok'] else 'FAIL'))
    failed = []
    for row in report['phases']:
        for item in row['checks']:
            if not item['ok']:
                failed.append((row['phase'], item))
    if failed:
        lines += ['', '## 未通过检查', '']
        for name, item in failed:
            lines.append('- %s / %s：%s' % (name, item['check'],
                                            json.dumps(item['detail'], ensure_ascii=False)[:300]))
    lines += ['', '## 未覆盖边界', ''] + ['- ' + item for item in report['boundaries']]
    (out / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'result': report['result'], 'checks': '%d/%d' % (report['checks_passed'], report['checks_total']),
                      'report': str(out / 'report.json'), 'temp_root': str(root)},
                     ensure_ascii=False, indent=1))
    if not args.keep:
        shutil.rmtree(base, ignore_errors=True)
    return 0 if report['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
