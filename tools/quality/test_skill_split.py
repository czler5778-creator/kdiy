r"""kards 项目专属 skill 库测试（自 collab-system 1.3.39 本地改动归位，ITEM-0417）。

来源：collab-system/platform/test_skill_split.py（旧 fork 本地改写）；不并入通用平台，
因为它断言的是本项目 .agents/skills 的 40 套库。运行：
  python -X utf8 tools/quality/test_skill_split.py --root "D:\项目\kards DIY"
"""
from pathlib import Path
import sys as _sys
_PROGRAM = Path(__file__).resolve().parents[2] / 'collab-system-1366' / 'platform'
if not (_PROGRAM / 'core.py').is_file():
    _PROGRAM = Path(__file__).resolve().parents[2] / 'collab-system' / 'platform'
_sys.path.insert(0, str(_PROGRAM))

import argparse, base64, hashlib, json, re, shutil, subprocess, sys, tempfile
import core
import skill_ops

EXPECTED_COUNT = 40


def _library(root):
    old = core.ROOT
    core.ROOT = root
    try:
        return {r['name']: r for r in core.skills()['skills']}
    finally:
        core.ROOT = old


def check(root):
    old = core.ROOT
    core.ROOT = root
    try:
        rows = {r['name']: r for r in core.skills()['skills']}
        if len(rows) != EXPECTED_COUNT:
            raise AssertionError('project skill library changed: expected %d, found %d'
                                 % (EXPECTED_COUNT, len(rows)))
        names = sorted(rows)
        declared = [rows[name]['declared_name'] for name in names]
        if len(set(declared)) != len(declared):
            raise AssertionError('duplicate declared name in skill library')
        for name in names:
            row = rows[name]
            assert row['valid'], 'invalid/disappeared: ' + name
            assert row['declared_name'] == name, 'invalid/disappeared: ' + name
            body = (root / core.SKILL_ROOT / name / 'SKILL.md').read_text('utf-8')
            head = body.split('---', 2)[1].strip().splitlines()
            # 本项目 skill 允许额外标量字段（disable-model-invocation / user-invocable 等）；
            # 只硬性要求 name 与 description 两项内容合法。
            assert head and head[0] == 'name: ' + name, 'invalid/disappeared: ' + name + ' (frontmatter name)'
            assert re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name) and len(name) < 64
            description_line = next((line for line in head if line.startswith('description: ')), None)
            assert description_line, 'invalid/disappeared: ' + name + ' (description missing)'
            description = json.loads(description_line.removeprefix('description: '))
            assert isinstance(description, str) and 0 < len(description) <= 1024
            assert '<' not in description and '>' not in description
            assert '[TODO:' not in body, 'unfinished scaffold: ' + name
        chosen = names[:3]
        text = skill_ops.dispatch({'skills': chosen})
        assert all(rows[n]['path'] in text for n in chosen), 'dispatch lost selection'
        packages = [skill_ops.bundle(n) for n in chosen]
        bundled = len(packages)
        for package in packages:
            assert package['files'], 'empty bundle: ' + package['name']
        installed = 0
        install_skipped = []
        with tempfile.TemporaryDirectory(prefix='project-skill-install-') as folder:
            dest = Path(folder)
            core.ROOT = dest
            for package in packages:
                request = {'package': package, 'new_name': package['name']}
                try:
                    preview = skill_ops.transfer_preview(request)
                except ValueError as error:
                    # 平台 transfer 要求中文功能说明；本项目英文 skill 属“可打包、不可按平台格式安装”，
                    # 如实记入 install_skipped，不冒充安装成功。
                    install_skipped.append(package['name'] + ': ' + str(error)[:40])
                    continue
                assert not (dest / core.SKILL_ROOT / package['name']).exists(), 'preview wrote'
                skill_ops.transfer_apply(dict(request, confirm_name=preview['name'], digest=preview['digest']))
                for f in package['files']:
                    assert (dest / core.SKILL_ROOT / package['name'] / f['name']).read_bytes() == base64.b64decode(f['data']), 'resource lost'
                installed += 1
        return {'valid': len(names), 'dispatch': len(chosen), 'installed': installed,
                'install_skipped': len(install_skipped),
                'model_invocable': sum(1 for r in rows.values() if r.get('model_invocable')),
                'user_invocable': sum(1 for r in rows.values() if r.get('user_invocable')),
                'bundle_files': sum(len(p['files']) for p in packages)}
    finally:
        core.ROOT = old


def negative(root):
    source = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (root / core.SKILL_ROOT).rglob('*') if p.is_file()}
    names = sorted(_library(root))
    first, second = names[0], names[1]
    cases = [('invalid-name', 'invalid/disappeared'),
             ('missing-skill', 'project skill library changed'),
             ('duplicate-name', 'project skill library changed')]
    for mutation, expected in cases:
        with tempfile.TemporaryDirectory(prefix='project-skill-neg-') as folder:
            dest = Path(folder)
            shutil.copytree(root / core.SKILL_ROOT, dest / core.SKILL_ROOT)
            if mutation == 'invalid-name':
                p = dest / core.SKILL_ROOT / first / 'SKILL.md'
                p.write_text(p.read_text('utf-8').replace('name: ' + first, 'name: INVALID NAME'), 'utf-8')
            elif mutation == 'missing-skill':
                shutil.rmtree(dest / core.SKILL_ROOT / second)
            else:
                shutil.copytree(dest / core.SKILL_ROOT / first, dest / core.SKILL_ROOT / (first + '-copy'))
            run = subprocess.run([sys.executable, '-X', 'utf8', __file__, '--root', str(dest)],
                                 capture_output=True, text=True, encoding='utf-8')
            assert run.returncode != 0 and expected in run.stderr, (mutation, run.returncode, run.stdout, run.stderr)
            print('PROJECT_SKILL_NEGVER mutation=' + mutation + ' exit=' + str(run.returncode))
    after = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in (root / core.SKILL_ROOT).rglob('*') if p.is_file()}
    assert source == after, 'source changed by test'
    print('PROJECT_SKILL_NEGVER_OK mutations=' + str(len(cases)) + ' source_unchanged=true')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=core.ROOT)
    parser.add_argument('--negver', action='store_true')
    args = parser.parse_args()
    if args.negver:
        negative(args.root)
    else:
        result = check(args.root)
        print('SKILL_SPLIT_OK ' + json.dumps(result, sort_keys=True))
        print('SKILL_SPLIT_DONE applicable=true')
