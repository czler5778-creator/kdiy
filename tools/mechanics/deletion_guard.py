# -*- coding: utf-8 -*-
"""删除前引用检查（ITEM-0097-DELETE-SAFETY）。

批量删除/归档任何文件前先跑本工具；四类引用全不命中才允许删：
  1. 工作项文本（acceptance/clause/evidence/title/note）
  2. 文档正文与 docs/INDEX.md
  3. 交付物哈希清单（artifacts/mechanics/deliverables.json 的 hashes）
  4. 代码引用：tools/**/*.py|*.cjs 与 collab-system/**/*.py 中的字面路径与 **glob 模式**
     （2026-10-26 的误删事故就是漏了 glob：`combo-*-spec.json`）

产物：`artifacts/audit/deletion-guard-<tag>.json`（逐条 deletable / blocked_by）

跑：
  python -X utf8 tools/mechanics/deletion_guard.py --list artifacts/audit/orphan-d3-423.csv --tag d3-replay
  python -X utf8 tools/mechanics/deletion_guard.py --path a.json --path b.json --tag manual
"""
import argparse
import fnmatch
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
OUT_DIR = ROOT / 'artifacts' / 'audit'
CODE_ROOTS = ('tools', 'collab-system')
CODE_SUFFIXES = ('.py', '.cjs', '.js')
GLOB_PATTERN = re.compile(r"""['"]([^'"]*\*[^'"]*)['"]""")


def _read_code():
    rows = []
    for base in CODE_ROOTS:
        for path in (ROOT / base).rglob('*'):
            if path.suffix not in CODE_SUFFIXES or not path.is_file():
                continue
            try:
                rows.append((path.relative_to(ROOT).as_posix(),
                             path.read_text(encoding='utf-8', errors='replace')))
            except OSError:
                continue
    return rows


def _corpus():
    import core
    parts = []
    for item in core.registry():
        for key in ('acceptance', 'clause', 'evidence', 'title', 'note'):
            parts.append(str(item.get(key) or ''))
    for path in (ROOT / 'docs').rglob('*.md'):
        parts.append(path.read_text(encoding='utf-8', errors='replace'))
    manifest = ROOT / 'artifacts' / 'mechanics' / 'deliverables.json'
    if manifest.exists():
        parts.append(json.dumps(json.loads(manifest.read_text(encoding='utf-8')).get('hashes') or {}))
    return '\n'.join(parts)


def blocked_by(rel, corpus, code, globs):
    matched = []
    name = pathlib.Path(rel).name
    if rel in corpus or name in corpus:
        matched.append('工作项/文档/交付物')
    for code_rel, text in code:
        if rel in text or name in text:
            matched.append('代码字面:' + code_rel)
            break
    for code_rel, pattern in globs:
        # 带目录的 glob 只按完整相对路径匹配；纯文件名 glob 才按 basename 匹配
        hit = fnmatch.fnmatch(rel, pattern)
        if not hit and '/' not in pattern and fnmatch.fnmatch(name, pattern):
            hit = True
        if hit:
            matched.append('代码glob:%s:%s' % (code_rel, pattern))
            break
    return matched


def check(paths):
    corpus = _corpus()
    code = _read_code()
    globs = [(rel, pattern) for rel, text in code
             for pattern in GLOB_PATTERN.findall(text)
             # 只认“文件路径形态”的 glob：'*'、正则字符类、含空格的字符串都不算引用
             if ('*' in pattern and len(pattern.replace('*', '').strip()) >= 3
                 and ('/' in pattern or '.' in pattern)
                 and '[' not in pattern and ' ' not in pattern)]
    rows = []
    for rel in paths:
        exists = (ROOT / rel).exists()
        matched = blocked_by(rel, corpus, code, globs) if exists else []
        # 已不存在的文件无需删除（missing=True），只有存在的才需要引用检查
        rows.append({'path': rel, 'exists': exists, 'missing': not exists,
                     'deletable': (not matched) if exists else True,
                     'blocked_by': matched})
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--list', default='', help='CSV（含 path 列）或每行一个路径')
    parser.add_argument('--path', action='append', default=[])
    parser.add_argument('--tag', default='manual')
    args = parser.parse_args(argv)
    paths = list(args.path)
    if args.list:
        lines = (ROOT / args.list).read_text(encoding='utf-8', errors='replace').splitlines()
        start = 1 if lines and ',' in lines[0] else 0
        for line in lines[start:]:
            value = line.split(',')[0].strip().strip('"')
            if value:
                paths.append(value)
    if not paths:
        print('需要 --path 或 --list', file=sys.stderr)
        return 2
    rows = check(paths)
    payload = {'schema': 1, 'task': 'deletion-guard', 'round': 423, 'tag': args.tag,
               'checked': len(rows),
               'deletable': [row for row in rows if row['deletable']],
               'blocked': [row for row in rows if not row['deletable']],
               'rule': '四类引用全不命中才可删：工作项/文档/交付物哈希/代码（字面+glob）'}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / ('deletion-guard-%s.json' % args.tag)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'tag': args.tag, 'checked': len(rows),
                      'deletable': len(payload['deletable']),
                      'blocked': len(payload['blocked']),
                      'artifact': out.relative_to(ROOT).as_posix()}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
