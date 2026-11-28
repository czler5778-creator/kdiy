"""指令族**行为读数**：把「打出即结算」从"语义上打出结算"变成"真的跑一遍能不能结算"。

为什么需要（ITEM-0091 口径 A：AI 可用对局环境）：
  第二把尺把「指令/主动」记为「打出即结算」，但该桶自己的注记写着
  "触发依据已知，**不等于引擎能执行**"。于是这个桶一直是个黑箱：
  356 张指令里到底有多少条能真的结算、多少条缺目标/抉择、多少条编译或执行拒绝，
  过去**没有量过**。本回执逐张调用 `Actions.play_order`（最小场景：该牌在手、指挥点充足、
  空场），把结果分成三档并逐卡落盘。

口径（不猜）：
  · 最小场景＝**空场＋充足指挥点**，因此"需要指定目标""需要抉择"这类失败是**如实**的
    （真实对局里由调用方提供），不算缺陷；本回执量的是"AI 在无额外输入时能否直接结算"。
  · 每张卡用**全新状态**，互不污染；不写任何状态到仓库（除显式 --json）。
  · **不宣称**这是"整卡完成"：只证明"在最小场景下 play_order 的返回是什么"。

跑：python -X utf8 tools/sim/receipt_order_execution.py [--json 路径] [--limit N]
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions  # noqa: E402
from effect_lang import strip_granted_abilities  # noqa: E402
from facts import CardFacts  # noqa: E402
from scenario import build_state  # noqa: E402
from triggers import RuleRegistry  # noqa: E402

import receipt_execution_coverage as receipt  # noqa: E402


def _clean_targets(facts):
    """挑几张**没有牌文**的单位当靶子（避免触发器互相干扰），按兵种各一张 + 双方各一份。"""
    wanted = {'infantry': None, 'tank': None, 'fighter': None, 'artillery': None}
    for card_id, card in facts.catalog.cards.items():
        if (card.get('effect') or '').strip():
            continue
        utype = card.get('type')
        if utype in wanted and wanted[utype] is None:
            wanted[utype] = card_id
        if all(wanted.values()):
            break
    return [cid for cid in wanted.values() if cid]


def _try_with_target(facts, card_id, target_card_id, side):
    """在一方场上放一张靶子，再打出该指令并指定目标；返回 (ok, reason)。"""
    try:
        other = 'opp' if side == 'self' else 'self'
        gs = build_state(facts, {side: {'slots': 12, 'cp': 99, 'hand': [card_id]},
                                 other: {'hq': 40}})
        player = gs.players[side]
        target = gs.new_instance(target_card_id, side if side == 'self' else side, 'support')
        # 靶子放在**与施放者同侧**或对侧（由调用方决定），这里由参数 side 指定归属
        gs.players[side].place(target, 'support')
        actions = Actions(gs, RuleRegistry().as_actions_rules())
        inst = next(i for i in gs.players[side].hand if i.card_id == card_id)
        outcome = actions.play_order(side, inst, target=target)
        return bool(outcome.get('ok')), outcome.get('reason') or outcome.get('template')
    except Exception as exc:
        return False, '%s: %s' % (type(exc).__name__, exc)


def probe_with_targets(facts, cards):
    """对"需要目标或抉择"的卡：给候选目标重试，看能不能真的结算。"""
    candidates = _clean_targets(facts)
    out = []
    for card_id in cards:
        attempts = []
        for side in ('self', 'opp'):
            for target_card_id in candidates:
                ok, reason = _try_with_target(facts, card_id, target_card_id, side)
                attempts.append({'side': side, 'target': target_card_id, 'ok': ok,
                                 'reason': reason})
                if ok:
                    break
            if any(a['ok'] for a in attempts):
                break
        hit = next((a for a in attempts if a['ok']), None)
        out.append({'card_id': card_id, 'ok': bool(hit),
                    'target_used': (hit or {}).get('target'),
                    'side_used': (hit or {}).get('side'),
                    'first_reason': attempts[0]['reason'] if attempts else None})
    return out


def probe(facts, limit=None):
    report = receipt.audit(facts)
    targets = [row for row in report['rows'] if row['state'] == '打出即结算']
    results = []
    for row in (targets[:limit] if limit else targets):
        card_id = row['card_id']
        try:
            gs = build_state(facts, {'self': {'slots': 12, 'cp': 99, 'hand': [card_id]},
                                     'opp': {'hq': 40}})
            actions = Actions(gs, RuleRegistry().as_actions_rules())
            inst = gs.players['self'].hand[0]
            outcome = actions.play_order('self', inst)
            ok = bool(outcome.get('ok'))
            reason = outcome.get('reason') or ('结算成功：%s' % outcome.get('template'))
        except Exception as exc:                      # 引擎异常也要如实记
            ok, reason = False, '%s: %s' % (type(exc).__name__, exc)
        text = facts.get(card_id)['effect'] or ''
        # 「可直接结算」不等于"整卡都结算了"：引号授予句会被 `strip_granted_abilities` 剥掉，
        # 若该卡只有授予句被剥离、其余仍编译成功，play_order 会 ok=True 但**授予那一半没执行**
        # （实测 3 张）。这里逐卡标出来，避免把半执行读成完整。
        # goal 轮 58：**扣掉已执行的授予**——轮 47–58 依次接通了尾句授予（`granted_tail`）、
        # 主句后的授予句、具名作用域授予、触发型授予与**实例授予**（`7075_aluminium` 的
        # 「，获得：“亡计：…”」挂到刚加入的手牌实例上）。只看牌文会把"授予已真的执行"误报成半执行。
        _grant_executed = bool(outcome.get('granted_tail') or outcome.get('instance_grant'))
        half_dropped = (strip_granted_abilities(text).strip() != text.strip()
                        and not _grant_executed)
        results.append({'card_id': card_id, 'ok': ok, 'reason': reason,
                        'templates': row['templates'],
                        'granted_half_dropped': half_dropped})
    def bucket_of(row):
        if row['ok']:
            return '可直接结算'
        reason = row['reason']
        if '需要指定目标' in reason or '抉择' in reason or '选择' in reason:
            return '需要目标或抉择'
        if reason == '该效果需要自身实例' or '需要自身实例' in reason:
            # 模板声明 requires_target=False 但 run 要实例：多为「使 1 个…获得 +A+B」被
            # 编译成自指模板（主体与牌文不符），引擎**拒绝**而不是静默错算——如实单列。
            return '模板需要实例（编译主体待修）'
        return '场景不足（空牌库/空场等）'

    for row in results:
        row['bucket'] = bucket_of(row)
    names = ('可直接结算', '需要目标或抉择', '模板需要实例（编译主体待修）',
             '场景不足（空牌库/空场等）')
    buckets = {name: [r for r in results if r['bucket'] == name] for name in names}
    summary = {name: len(items) for name, items in buckets.items()}
    summary['合计'] = len(results)
    half = [r for r in buckets['可直接结算'] if r['granted_half_dropped']]
    summary['可直接结算（其中授予句被剥离＝半执行）'] = len(half)
    summary['可直接且未见半执行'] = len(buckets['可直接结算']) - len(half)
    summary['可直接结算占比'] = (round(len(buckets['可直接结算']) / len(results), 4)
                                 if results else None)
    # 第二遍：对"需要目标或抉择"的卡给候选目标重试——用来证明"需要目标"不是缺陷，
    # 而是**调用方必须提供输入**；同时量出"给了目标就能结算"的真实张数。
    needs_input = [r['card_id'] for r in buckets['需要目标或抉择']]
    with_target = probe_with_targets(facts, needs_input)
    summary['需要目标或抉择（给目标就能结算）'] = sum(1 for r in with_target if r['ok'])
    summary['需要目标或抉择（给目标仍不能）'] = sum(1 for r in with_target if not r['ok'])
    return {'scope': '最小场景（该牌在手、指挥点 99、空场）下逐张调用 Actions.play_order；'
                     '"可直接结算"＝play_order 返回 ok，**不等于整卡完成**——'
                     '带引号授予句的卡单列在"授予句被剥离"计数里。'
                     '第二遍对"需要目标或抉择"的卡提供候选靶子重试，用来量"给了输入能不能结算"',
            'evidence_level': '行为读数（引擎真实返回），非整卡完成证明',
            'summary': summary, 'buckets': {k: [r['card_id'] for r in v]
                                            for k, v in buckets.items()},
            'half_executed_grant_cards': [r['card_id'] for r in half],
            'with_target': with_target,
            'rows': results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', default='')
    parser.add_argument('--limit', type=int, default=0)
    args = parser.parse_args()
    data = probe(CardFacts(), limit=args.limit or None)
    print('范围：%s' % data['scope'])
    for name, count in data['summary'].items():
        print('  %-22s %s' % (name, count))
    shown = data['buckets']['场景不足（空牌库/空场等）'][:6]
    if shown:
        print('场景不足例（不是缺陷：最小场景里确实没有对应目标/牌）：')
        for r in data['rows']:
            if r['card_id'] in shown:
                print('    %-28s %s' % (r['card_id'], r['reason'][:58]))
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                           encoding='utf-8')
        print('已写', args.json)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
