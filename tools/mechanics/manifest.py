"""Delivery manifest (project adapter) -- the registry engine lives in the L4 layer.

The deliverable registry used to be a list in this file, which meant two places knew what the project
delivers. It now lives in `platform/l4.json` and is enumerated by
`collab-system/platform/l4/manifest.py`; this adapter renders the project's machine record and the human
document from it, so a deliverable is declared once.
"""
import argparse, json, pathlib, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
import l4

OUT_JSON = ROOT / 'artifacts/mechanics/deliverables.json'
OUT_MD = ROOT / 'docs/DELIVERABLES.md'
RECORD = str(OUT_JSON.relative_to(ROOT)).replace('\\', '/')


def inspect():
    decl = l4.facts.declaration(ROOT)
    rows, problems = l4.manifest.inspect(ROOT, decl)
    return decl, rows, problems


def hashes():
    decl = l4.facts.declaration(ROOT)
    # gates.py rewrites these outputs while running items.pointers, which in
    # turn reads this manifest. Hashing the gate's own report here creates a
    # self-referential freshness cycle. The gate still checks its own result.
    return l4.manifest.hashes(ROOT, decl, exclude=[RECORD,
        'artifacts/mechanics/gates.json', 'docs/GATES.md'])


def evidence(item):
    decl = l4.facts.declaration(ROOT)
    return l4.manifest.evidence(ROOT, decl, item, facts=l4.facts.compute(ROOT, decl))


def render_md(rows, problems, lib_version):
    lines = ['# 交付清单（生成文件，请勿手改）', '',
             '交付物登记在 `platform/l4.json`，由协作系统 L4 层（`collab-system/platform/l4/manifest.py`）枚举；',
             '本文件由 `tools/mechanics/manifest.py` 渲染。工作项以 `@L4:<id>` 指向交付物，不枚举产物与哈希。', '',
             f'当前库版本 `{lib_version}`。', '',
             f'- 交付物：**{len(rows)}**　校验问题：**{len(problems)}**', '',
             '| 交付物 | 工作项 | 验证命令 | 校验结果 | 产物 |', '|---|---|---|---|---|']
    for r in rows:
        arts = '<br>'.join('`%s`' % a for a in r['artifacts'])
        lines.append('| `@L4:%s` | %s | `%s` | %s | %s |'
                     % (r['id'], r['item'], r.get('verified_by', '').replace('python -X utf8 ', '').strip(),
                        r.get('verification_result') or '—', arts))
    lines += ['', '## 每个交付物证明什么', '']
    for r in rows:
        lines += [f"### `@L4:{r['id']}`（{r['item']}）", '', r['proves'], '',
                  f"- 产物：{'、'.join('`%s`' % a for a in r['artifacts'])}",
                  f"- 重跑：`{r.get('verified_by')}`",
                  f"- 校验记录：`{r.get('verification')}`", '']
    if problems:
        lines += ['## 校验问题', ''] + ['- ' + p for p in problems] + ['']
    OUT_MD.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--write', action='store_true')
    a = ap.parse_args()
    import library
    decl, rows, problems = inspect()
    inv = l4.facts.invariant_failures(ROOT, decl)
    drift = l4.facts.pin_drift(ROOT, decl)
    problems = list(problems) + ['domain invariants broken: %s' % '; '.join(inv)] if inv else list(problems)
    if drift:
        problems += ['pinned facts drifted: ' + ', '.join(d['fact'] for d in drift)]
    lib_version = library.load()['library_version']
    data = dict(generated='生成文件，请勿手改（由 tools/mechanics/manifest.py --write 生成）',
                result='PASS' if not problems else 'FAIL', layer='L4', library_version=lib_version,
                deliverables=len(rows), verification_problems=problems, hashes=hashes(),
                items=sorted({r['item'] for r in rows}), rows=rows)
    if a.write:
        # Render the human document first, then record hashes: a record written before its own outputs
        # would describe the previous revision and be stale on arrival.
        OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
        render_md(rows, problems, lib_version)
        data['hashes'] = hashes()
        OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        data['written'] = [RECORD, 'docs/DELIVERABLES.md']
    if a.json:
        print(json.dumps({k: v for k, v in data.items() if k != 'rows'}, ensure_ascii=False, indent=1))
    else:
        print('deliverables: %d | items: %d | hashes: %d | result: %s'
              % (len(rows), len(data['items']), len(data['hashes']), data['result']))
        for p in problems:
            print('  !', p)
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
