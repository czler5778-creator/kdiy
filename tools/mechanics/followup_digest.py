"""**承接 digest 重建工具**（ITEM-0091，goal 轮 118，W-11）。

背景：`ITEM-0091-FULL-POOL-ROUTE` 的 `gap` 是"逐批滚动摘要"，但历次直接写入用的切分正则只认
`（goal 第 N 批）` 标记，而近几轮摘要写成 `（轮 NNN·日期）` ⇒ 重建时把历史条目全丢了
（停轮盘点时 gap 只剩 501 字、仅最后一轮；完整历史仍在 `evidence` 里，约 25 万字）。

本工具从 `evidence` **重建**紧凑 digest：
  · 按 `；YYYY-MM-DD **轮 NNN（…）：标题…**` 切段 ⇒ 每轮一行；
  · 每行 ≤120 字（标题 + 关键读数），保留**最近 N 轮**（默认 14）；
  · 输出 `<HEADER> + 行 + 可选 tail`，总长 ≤3990（承接字段上限）。

用法：
  · 库调用：`build_digest(evidence, tail=None, keep=14)`；
  · CLI 干跑：`python -X utf8 tools/mechanics/followup_digest.py --dry-run`（打印行数与预览，不写库）。
写库请走工作项池事务（`workpool_cli.py apply`），不要直接覆盖 followups。
"""
import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
HEADER = '（ITEM-0091 全量实现路线，逐批滚动摘要；每批完整证据见工作项 evidence 的「goal 第 N 批」段落）'
LIMIT = 3990

# evidence 里的每批段落：以一个分号+日期+粗体轮次开头（也兼容行首无分号）。
# 2026-10-17 轮 119 修正：evidence 里实际存在**两种**写法——`**轮 N（…）：`（粗体，轮 85~111）
# 与 `轮 N（…）：`（无粗体，轮 112 起）。旧正则只认粗体 ⇒ 轮 112~118 被吞进上一段、digest 缺窗。
# 这里把日期与「轮」之间的粗体标记改为可选，兼容两种写法（不改任何已有语义）。
SEGMENT_RE = re.compile(r'(?:^|；)\s*(?:\*\*)?(\d{4}-\d{2}-\d{2})\s*(?:\*\*)?\s*(?:轮|第)\s*(\d+)'
                        r'\s*（(?:新目标第\s*(\d+)\s*批)?[^）]*）\s*(?:\*\*)?\s*[:：]?')
ROUND_RE = re.compile(r'轮\s*(\d+)')
TITLE_RE = re.compile(r'[:：]\s*([^，。]{4,60})')


def split_segments(evidence):
    """把 evidence 切成 [(date, round_no, goal_batch, body), ...]。"""
    matches = list(SEGMENT_RE.finditer(evidence or ''))
    segments = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(evidence)
        body = (evidence[start:end] or '').strip()
        segments.append((match.group(1), match.group(2), match.group(3), body))
    return segments


def summarize(date, round_no, goal_batch, body):
    """一轮一行摘要：标题（≤60 字）+ 两把尺读数（若出现）。"""
    title = ''
    title_match = TITLE_RE.search(body[:160])
    if title_match:
        title = title_match.group(1).strip()
    if not title:
        # 无「：标题」写法（轮 112 起的纯文本段落）⇒ 取第一句，别让整轮只剩「（轮 N）」。
        first = re.split(r'[。；\n]', body.strip(), maxsplit=1)[0]
        title = re.sub(r'\*\*|`', '', first).strip()
    title = re.sub(r'\s+', ' ', title)[:60]
    bits = []
    for label, pattern in (
        ('编译', r'unmatched\s*(\d+)\s*→\s*(\d+)'),
        ('complete', r'complete\s*(\d+)\s*→\s*(\d+)'),
        ('未接线', r'未接线\s*(\d+)\s*→\s*(\d+)'),
    ):
        found = re.search(pattern, body)
        if found:
            bits.append('%s %s→%s' % (label, found.group(1), found.group(2)))
    label = '（轮 %s' % round_no
    if goal_batch:
        label += '·第 %s 批' % goal_batch
    label += '）'
    line = label + title
    if bits:
        line += '｜' + '，'.join(bits)
    return line[:120]


def build_digest(evidence, tail=None, keep=14, header=HEADER, limit=LIMIT):
    """从 evidence 重建 digest 文本（总长受 limit 约束）。"""
    segments = split_segments(evidence)
    lines = [summarize(*segment) for segment in segments]
    # 去重（同一轮可能被追加过多次：只保留最后一条）
    deduped = {}
    for line in lines:
        key = re.match(r'（轮 (\d+)', line)
        if key:
            deduped[key.group(1)] = line
    ordered = [deduped[key] for key in sorted(deduped, key=lambda value: int(value))]
    kept = ordered[-keep:] if keep and len(ordered) > keep else ordered
    head = header + '\n'
    tail_text = ('\n' + tail.strip()) if tail else ''
    budget = limit - len(head) - len(tail_text) - 2
    while kept and sum(len(line) + 1 for line in kept) > budget:
        kept.pop(0)
    return head + '\n'.join(kept) + tail_text


def main(argv=None):
    parser = argparse.ArgumentParser(description='重建 ITEM-0091 承接 digest（干跑）')
    parser.add_argument('--dry-run', action='store_true', help='只打印统计与预览，不写库')
    parser.add_argument('--keep', type=int, default=14)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT / 'collab-system' / 'platform'))
    import core  # noqa: E402
    core.ROOT = ROOT
    row = [item for item in core.registry() if item['id'] == 'ITEM-0091'][0]
    evidence = str(row.get('evidence') or '')
    segments = split_segments(evidence)
    digest = build_digest(evidence, keep=args.keep)
    print('evidence_len:', len(evidence))
    print('识别批次段:', len(segments))
    print('digest_len:', len(digest), '(上限 %d)' % LIMIT)
    print('--- 预览 ---')
    print(digest[:1200])
    if not args.dry_run:
        print('\n（本工具只干跑；写库请用工作项池事务）')


if __name__ == '__main__':
    main()
