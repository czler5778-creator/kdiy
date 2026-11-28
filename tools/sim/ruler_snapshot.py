"""**ruler 快照：pin 数字的唯一来源**（ITEM-0091，goal 轮 175；v2 提速改造核心）。

问题（轮 165–174 实测）：10 轮 273 分钟、只交付 4 张卡；每个新卡牵动 3–5 个数字、散在 5+ 个测试文件，
`pin_registry` 靠"跑套件→解析失败断言→改字面量→再跑"迭代，慢套件（caliber 150–200s／deploy 210s）被反复运行
⇒ 每轮 6–10 分钟耗在 pin 上，且常触发第 2 次全量。

本模块把**所有可快速计算的 ruler 数字**收敛到一个 JSON：
  · `compute()`：直接调用产尺模块（`effect_lang.coverage_multi`／`receipt_execution_coverage.audit`／
    `card_rule_layer.claims`／`machine_turn_support.turn_support_manifest`／`receipt_order_execution.probe`），
    **不运行任何测试套件**（约 20–40 秒）；
  · `--update`：重算并写 `artifacts/sim/full-pool-20261016/ruler-snapshot.json`，打印逐键变化；
  · `expected(key)`：测试从这里读期望值 ⇒ 数字变化只改这一处。
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

SNAPSHOT = ROOT / 'artifacts' / 'sim' / 'full-pool-20261016' / 'ruler-snapshot.json'
# 不变的历史基准（不是尺读数，改动需显式理由）
CONSTANTS = {
    'claims_before': 30,
    'turn_manifest_before': 418,
    'play_and_resolve_before': 299,
    'compile_gap_before': 472,
    'unwired_before': 423,
}


def compute():
    """返回全部可快速计算尺读数（不跑测试套件）。"""
    from facts import CardFacts
    import card_rule_layer
    import effect_lang
    import receipt_execution_coverage as receipt
    import receipt_order_execution as order_probe
    import machine_turn_support as mts

    facts = CardFacts()
    coverage = effect_lang.coverage_multi(facts)
    report = receipt.audit(facts)
    by_state = report['by_state']
    multi = by_state.get(receipt.MULTI_TRIGGER_UNWIRED_STATE, 0)
    categorized = by_state.get('触发已归类但未接线', 0)
    unknown = by_state.get('触发未知', 0)
    summary = order_probe.probe(facts)['summary']
    out = {
        'cards_with_text': coverage['cards_with_text'],
        'compile_complete': coverage['complete'],
        'compile_partial': coverage['partial'],
        'compile_unmatched': coverage['unmatched'],
        'compile_gap': coverage['partial'] + coverage['unmatched'],
        # 轮 190：`grant_ability` 通道计数（此前 8 个套件各自硬编码，改一处要同步 8 处）。
        'grant_channel': (coverage.get('channel_matched') or {}).get('grant_ability', 0),
        'claims': len(card_rule_layer.card_rule_layer(facts)[0]),
        'turn_manifest': len(mts.turn_support_manifest(facts)),
        'unwired_total': categorized + multi + unknown,
        'unwired_categorized': categorized,
        'unwired_multi_trigger': multi,
        'unwired_unknown': unknown,
        'unwired_split': [categorized, multi, unknown],
        'play_and_resolve': by_state.get('打出即结算', 0),
        'deploy_wired': by_state.get('部署已接线', 0),
        'grant_wired': by_state.get('卡片规则已接线（授予）', 0),
        'counter_refused': by_state.get('拒绝（随机分配细则未核实）', 0),
        'receipt_total': len(report['rows']),
        'order_total': summary.get('合计'),
        'order_need_target': summary.get('需要目标或抉择'),
        'order_need_target_given': summary.get('需要目标或抉择（给目标就能结算）'),
    }
    out.update(CONSTANTS)
    return out


def load():
    if not SNAPSHOT.exists():
        return {}
    return json.loads(SNAPSHOT.read_text(encoding='utf-8'))


def expected(key):
    """测试用：从快照读期望值（缺失即报错，避免静默回退到硬编码）。"""
    data = load()
    if key not in data:
        raise KeyError('ruler-snapshot 缺键 %r；先运行 python -X utf8 tools/sim/ruler_snapshot.py --update' % key)
    return data[key]


def update(verbose=True):
    fresh = compute()
    old = load()
    if verbose:
        changed = {key: (old.get(key), value) for key, value in fresh.items() if old.get(key) != value}
        if changed:
            print('[快照变化]')
            for key, (before, after) in sorted(changed.items()):
                print('  %-28s %s → %s' % (key, before, after))
        else:
            print('[快照变化] 无（全键一致）')
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps(fresh, ensure_ascii=False, indent=2, sort_keys=True) + '\n',
                        encoding='utf-8')
    print('ruler-snapshot 已写入：%s（%d 键）' % (SNAPSHOT, len(fresh)))
    return fresh


def check():
    fresh = compute()
    old = load()
    diffs = {key: (old.get(key), value) for key, value in fresh.items() if old.get(key) != value}
    extra = {key for key in old if key not in fresh}
    if diffs or extra:
        print('[不一致]')
        for key, (before, after) in sorted(diffs.items()):
            print('  %-28s 快照=%s 实际=%s' % (key, before, after))
        for key in sorted(extra):
            print('  %-28s 快照有、计算器无（陈旧键）' % key)
        return 1
    print('ruler-snapshot 与实测一致（%d 键）' % len(fresh))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='ruler 快照（pin 数字唯一来源）')
    parser.add_argument('--update', action='store_true')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    if args.update:
        update()
        return 0
    return check()


if __name__ == '__main__':
    sys.exit(main())
