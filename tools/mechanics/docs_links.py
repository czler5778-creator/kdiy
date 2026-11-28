# -*- coding: utf-8 -*-
"""文档索引体检（ITEM-0096-UNCHECKED-READINGS 的 indexOrphans / brokenRefs 两项）。

平台 gate 之前把这两项**声明为"未检查"**（`missing_readings: indexOrphans, brokenRefs`），
等于没有防线。本工具只做体检、不改文档：

  · **孤儿文档**：`docs/**/*.md` 里没有被 `docs/INDEX.md`（或 `docs/STATE.md`、`AGENTS.md`）提到的文件
    ——"写了但没人能找到"；
  · **坏引用**：`docs/**/*.md`、`AGENTS.md` 里的相对 Markdown 链接 `](path)` / `[x](path)` 解析不到目标
    ——"指向了不存在的东西"；外部链接（http）与页内锚点（#…）不算坏引用，单独计数。

产物：`artifacts/audit/docs-index-423.json`。默认不拦门禁（先把家底量出来）。

跑：
  python -X utf8 tools/mechanics/docs_links.py --write
  python -X utf8 tools/mechanics/docs_links.py           # 打印摘要
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts' / 'audit' / 'docs-index-423.json'
INDEX_FILES = ['docs/INDEX.md', 'docs/STATE.md', 'AGENTS.md']
LINK = re.compile(r'\[[^\]]*\]\(([^)]+)\)')


def docs():
    return sorted(path for path in (ROOT / 'docs').rglob('*.md') if path.is_file())


def index_text():
    parts = []
    for rel in INDEX_FILES:
        path = ROOT / rel
        if path.exists():
            parts.append(path.read_text(encoding='utf-8', errors='replace'))
    # 2026-10-27：历史归档 docs/history/*.md 里的引用仍算数（归档不改写原文），
    # 否则归档后 INDEX 引用池缩小会把大量旧文档误判成孤儿。
    history = ROOT / 'docs' / 'history'
    if history.exists():
        for path in sorted(history.glob('*.md')):
            parts.append(path.read_text(encoding='utf-8', errors='replace'))
    return '\n'.join(parts)


def scan():
    corpus = index_text()
    index_paths = set()
    for rel in INDEX_FILES:
        if (ROOT / rel).exists():
            index_paths.add(rel)
    orphans, broken, external, anchors, absolute = [], [], [], [], []
    checked = 0
    for path in docs():
        rel = path.relative_to(ROOT).as_posix()
        if rel not in index_paths and path.name not in corpus and rel not in corpus:
            orphans.append(rel)
    targets = docs() + [ROOT / 'AGENTS.md']
    for path in targets:
        if not path.exists():
            continue
        rel = path.relative_to(ROOT).as_posix()
        # 归档文件保持原样（相对链接按原位置写下），不参与坏引用判定。
        if rel.startswith('docs/history/'):
            continue
        for line_no, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
            for match in LINK.finditer(line):
                target = match.group(1).strip().strip('<>')
                if not target or target.startswith('#') or target.startswith('mailto:'):
                    anchors.append({'from': rel, 'line': line_no, 'target': target})
                    continue
                if re.match(r'^[a-z]+://', target):
                    external.append({'from': rel, 'line': line_no, 'target': target})
                    continue
                # 本机绝对路径（历史文档里用 <D:/...> 写的）：直接按绝对路径查存在性，不当相对链接
                if re.match(r'^[A-Za-z]:[\\/]', target):
                    exists = pathlib.Path(target).exists()
                    absolute.append({'from': rel, 'line': line_no, 'target': target,
                                     'exists': exists})
                    if not exists:
                        broken.append({'from': rel, 'line': line_no, 'target': target,
                                       'tried': [target]})
                    continue
                checked += 1
                clean = target.split('#')[0]
                candidate = (path.parent / clean).resolve()
                root_candidate = (ROOT / clean).resolve()
                if candidate.exists() or root_candidate.exists():
                    continue
                # 文档里既有"相对本文件"也有"相对仓库根"的写法：两种都试过才判坏引用
                broken.append({'from': rel, 'line': line_no, 'target': target,
                               'tried': [str(candidate), str(root_candidate)]})
    return {
        'schema': 1, 'task': 'docs-index', 'round': 423,
        'result': 'PASS' if docs() else 'FAIL',
        'counts': {'docs': len(docs()), 'orphans': len(orphans), 'checked_links': checked,
                   'broken_links': len(broken), 'external_links': len(external),
                   'anchor_only': len(anchors), 'absolute_local': len(absolute),
                   'absolute_local_missing': sum(1 for row in absolute if not row['exists'])},
        'orphans': orphans[:100],
        'broken_links': broken[:100],
        'scope': ('docs/**/*.md 的孤儿判定（未出现在 docs/INDEX.md、docs/STATE.md、AGENTS.md 文本里）'
                  '与相对 Markdown 链接的可解析性；外部链接只计数不校验'),
        'limits': ['孤儿判定按文件名/路径字符串匹配，索引里改写过的引用可能误判',
                   '坏引用按"相对本文件"与"相对仓库根"两种写法都试过才判坏，仍可能有改写过的路径被误判',
                   '历史文档（docs/history、docs/tasks 旧记录）里的死链也会被列出，修复需逐条判断是否值得改'],
        'next_step': ('按 broken_links/orphans 列表逐类处置：指向已归档文件的改指 artifacts/archive/…，'
                      '确实无用的死链在原文加"（已归档/已失效）"标注而不是删历史；'
                      '处理后再把本检查接进 workspace_guard 门禁。'),
    }


def reindex():
    """把当前孤儿文档补进 docs/INDEX.md 的自动索引段（幂等；直到没有孤儿）。

    为什么需要：手写循环补登容易漏（本轮就出现过"补了 98 条、第 99 条仍漏"）；做成命令后可重复执行。
    """
    index = ROOT / 'docs' / 'INDEX.md'
    marker = '<!-- DOCS-ORPHAN-INDEX:END -->'
    added = 0
    for _attempt in range(5):
        orphans = scan()['orphans']
        if not orphans:
            break
        text = index.read_text(encoding='utf-8')
        if marker not in text:
            raise SystemExit('docs/INDEX.md 缺少自动索引段（<!-- DOCS-ORPHAN-INDEX:START/END -->）')
        block = '\n'.join('- [`%s`](%s)' % (rel.rsplit('/', 1)[-1], rel) for rel in orphans)
        index.write_text(text.replace(marker, block + '\n' + marker, 1), encoding='utf-8')
        added += len(orphans)
    return {'added': added, 'orphans_left': scan()['counts']['orphans']}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--reindex', action='store_true',
                        help='把当前孤儿补进 docs/INDEX.md 自动索引段（幂等）')
    args = parser.parse_args(argv)
    if args.reindex:
        print(json.dumps(reindex(), ensure_ascii=False))
        return 0
    data = scan()
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'result': data['result'], 'counts': data['counts'],
                      'orphan_sample': data['orphans'][:8],
                      'broken_sample': data['broken_links'][:8]},
                     ensure_ascii=False, indent=1))
    return 0 if data['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
