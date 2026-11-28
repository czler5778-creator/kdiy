# -*- coding: utf-8 -*-
"""历史文档归档减重（所有者 2026-10-27「批准」；ITEM-0096-DOC-BLOAT）。

规则：
  · 只处理 `docs/STATE.md` 与 `docs/INDEX.md`（每轮前插的流水日志）；
  · `docs/工作项登记册.md` 是**权威登记册**，不归档（归档会让登记册与平台数据脱节）；
  · 保留最近 30 轮（按“轮 NNN”解析），更早的整块移动到 `docs/history/<name>-archive-<日期>.md`；
  · 只移动、不改写：保留部分按原始字节切出来，不重排不删改；
  · 主文件顶部加一行指针；INDEX 同时引用两个归档文件，满足文档引用检查。

用法：
  python -X utf8 tools/mechanics/doc_archive.py            # dry-run，只打印计划
  python -X utf8 tools/mechanics/doc_archive.py --write     # 执行
"""
import argparse
import datetime
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
TARGETS = ('docs/STATE.md', 'docs/INDEX.md')
KEEP_ROUNDS = 30
ROUND = re.compile(r'轮\s*(\d{3})|round\s*(\d{3})', re.I)


def _round_of(block):
    match = ROUND.search(block)
    if not match:
        return None
    return int(match.group(1) or match.group(2))


def _blocks(text):
    """按空行切块，返回 [(start, end)] 字符区间（end 不含），保持原字节。"""
    spans = []
    start = None
    for match in re.finditer(r'\n[ \t]*\n', text):
        if start is None:
            start = 0
        spans.append((start, match.start()))
        start = match.end()
    if start is None:
        return [(0, len(text))]
    if start < len(text):
        spans.append((start, len(text)))
    return spans


def plan(path):
    text = path.read_text(encoding='utf-8')
    spans = _blocks(text)
    rounds = [_round_of(text[a:b]) for a, b in spans]
    known = [value for value in rounds if value is not None]
    if not known:
        return None
    max_round = max(known)
    cutoff = max_round - (KEEP_ROUNDS - 1)
    keep_end = None
    for index, value in enumerate(rounds):
        if value is not None and value < cutoff:
            keep_end = index
            break
    if keep_end is None:
        return {'path': path, 'kept': len(spans), 'moved': 0, 'cutoff': cutoff}
    kept = text[:spans[keep_end - 1][1]] if keep_end else ''
    moved_blocks = [text[a:b] for a, b in spans[keep_end:]]
    return {'path': path, 'kept': keep_end, 'moved': len(moved_blocks),
            'cutoff': cutoff, 'kept_text': kept, 'moved_text': '\n\n'.join(moved_blocks),
            'max_round': max_round}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    stamp = datetime.date.today().strftime('%Y%m%d')
    history = ROOT / 'docs' / 'history'
    history.mkdir(parents=True, exist_ok=True)
    reports = []
    pointers = []
    for rel in TARGETS:
        path = ROOT / rel
        info = plan(path)
        if not info or not info['moved']:
            reports.append({'path': rel, 'action': 'noop', 'moved': 0,
                            'note': '不足 30 轮可归档' if info else '无可解析轮次'})
            continue
        archive = history / ('%s-archive-%s.md' % (path.stem or 'doc', stamp))
        if args.write:
            header = ('# %s 历史归档（%s）\n\n> 由 `tools/mechanics/doc_archive.py --write` 从 `%s` 移动而来；'
                      '只移动、不改写。保留主文件最近 %d 轮（截止轮 %d）。\n\n'
                      % (path.name, stamp, rel, KEEP_ROUNDS, info['cutoff']))
            archive.write_text(header + info['moved_text'], encoding='utf-8')
            pointer = ('- 历史归档（轮 ≤ %d）：[docs/history/%s](history/%s)\n'
                       % (info['cutoff'], archive.name, archive.name))
            path.write_text(pointer + info['kept_text'], encoding='utf-8')
            pointers.append((rel, archive.name))
        reports.append({'path': rel, 'action': 'archived', 'moved_blocks': info['moved'],
                        'kept_blocks': info['kept'], 'cutoff': info['cutoff'],
                        'archive': archive.relative_to(ROOT).as_posix()})
    if args.write:
        # INDEX 必须引用所有历史归档（docs_orphans 检查）：把 STATE 的指针补进 INDEX。
        index = ROOT / 'docs' / 'INDEX.md'
        text = index.read_text(encoding='utf-8')
        for rel, name in pointers:
            if rel == 'docs/INDEX.md':
                continue
            target = 'docs/history/' + name
            if target not in text:
                text = '- 历史归档：%s\n' % name + text
        index.write_text(text, encoding='utf-8')
    import json as _json
    print(_json.dumps(reports, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
