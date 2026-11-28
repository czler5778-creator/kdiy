"""**多句丢句探针**（goal 轮 96）：把 `multi_sentence_audit` 的 66 张读数变成**真实缺陷清单**。

为什么需要：轮 95 抽验发现审计有**误报**——部分整卡模板本身覆盖多句（名字里就含两句），
逐句判定会把已覆盖的句子也标成"丢句"。所以**审计读数不能直接当施工清单**。

做法（每张候选卡）：
  1. 按卡类型构造最小局面（指令=手牌+指挥点+双方单位；单位=从手牌部署；反制=不做 ⇒ 无法自动判定）；
  2. 真实入口打出/部署（需要目标就选一个敌方单位）；
  3. 对审计列出的每个"丢句"，按 `template` 映射到**可观测状态**（抽牌→手牌数、压制→suppressed、
     伤害→damage、总部防御→hq、槽→slots、增益→attack_delta、消灭→场上单位数…）；
  4. 输出三档：`real_defect`（该句可观测量未变）/ `false_positive`（已变＝其实执行了）/ `undecidable`。

用法：`python -X utf8 tools/analysis/multi_sentence_probe.py [--json PATH]`
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'sim'))

from actions import Actions                # noqa: E402
from triggers import RuleRegistry          # noqa: E402
from facts import CardFacts                # noqa: E402
from scenario import build_state           # noqa: E402

AUDIT = ROOT / 'artifacts/sim/full-pool-20261016/multi-sentence-audit.json'
OUT = ROOT / 'artifacts/sim/full-pool-20261016/multi-sentence-probe.json'


def build_actions(facts, card_id, card_type):
    gs = build_state(facts, {
        'self': {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 8,
                 'hand': [card_id] if card_type == 'order' else [],
                 'support': ['101_infantry_regiment', '1005th_rifles'] if card_type != 'order' else ['101_infantry_regiment'],
                 'frontline': []},
        'opp': {'cp': 60, 'slots': 10, 'deck': ['102nd_rifles'] * 8,
                'support': ['1005th_rifles', '101_infantry_regiment'],
                'frontline': []},
    })
    gs.active = 'self'
    return gs, Actions(gs, RuleRegistry().as_actions_rules())


def snapshot(gs):
    """**实例级**快照：按 `inst` id 记录关键字段（离场后仍可读该实例自身字段）。"""
    state = {}
    for side in ('self', 'opp'):
        player = gs.players[side]
        for unit in player.units_on_board():
            state[unit.inst] = {
                'side': side, 'card': unit.card_id, 'zone': unit.zone,
                'damage': unit.damage,
                'suppressed': bool(getattr(unit, 'suppressed', False)),
                'inhibited': bool(getattr(unit, 'inhibited', False)),
                'attack_delta': unit.attack_delta, 'defense_delta': unit.defense_delta,
                'keywords': tuple(sorted(getattr(unit, 'granted_keywords', ()) or ())),
            }
        state['hand|%s' % side] = len(player.hand)
        state['slots|%s' % side] = player.slots
        state['hq|%s' % side] = player.hq
        state['deck|%s' % side] = len(player.deck)
    return state


def _changed(before, after, key, field):
    """某实例的某字段是否变化（实例可能已离场：仍从其快照里读）。"""
    b = before.get(key)
    a = after.get(key)
    if b is None:
        return None
    if a is None:
        return None
    return a[field] - b[field]


# 模板 → 可观测量（判断"这句是否真的执行了"）
OBSERVABLE = {
    'draw': [('self', 'hand', +1)],
    'draw_filtered_by_word': [('self', 'hand', +1)],
    'suppress': [('opp', 'suppressed', +1)],
    'suppress_filtered': [('opp', 'suppressed', +1)],
    'suppress_target': [('opp', 'suppressed', +1)],
    'inhibit_adjacent_of_target': [('opp', 'inhibited', +1)],
    'damage_any_unit': [('opp', 'damage', +1)],
    'damage_hq': [('self', 'hq', -1)],
    'damage_own_hq': [('self', 'hq', -1)],
    'hq_defense': [('self', 'hq', +1)],
    'grant_cp_slot': [('self', 'slots', +1)],
    'lose_cp_slot': [('self', 'slots', -1)],
    'heal_or_repair': [('self', 'damage', -1)],
    'aoe_buff_friendly': [('self', 'attack_delta', +1)],
    'self_buff': [('self', 'attack_delta', +1)],
    'retreat_target': [('opp', 'units', -1)],
    'destroy_target': [('opp', 'units', -1)],
    'shuffle_named_into_deck': [],          # 无通用可观测量 ⇒ 不判定
}


def _draw_count(text):
    """从丢句里读「抽 N 张牌」的 N（默认 1）。"""
    match = re.search(r'抽 *(\d+) *张', text or '')
    return int(match.group(1)) if match else 1


def judge(before, after, template, sentence='', card_type=None):
    """判定该丢句是否**真的执行**（实例级看相关字段是否变化）。"""
    if template in ('draw', 'draw_filtered_by_word'):
        drawn = _draw_count(sentence)
        played_delta = -1 if card_type == 'order' else 0
        delta = after['hand|self'] - before['hand|self']
        return 'false_positive' if delta == played_delta + drawn else 'real_defect'
    if template in ('damage_any_unit', 'damage_hq', 'damage_own_hq'):
        side = 'self' if template in ('damage_hq', 'damage_own_hq') else 'opp'
        for key in before:
            item = before.get(key)
            if not isinstance(item, dict) or item['side'] != side:
                continue
            after_item = after.get(key)
            if after_item is None:
                return 'false_positive'          # 实例离场 ⇒ 必然挨过伤害（被打死/撤退）
            if after_item['damage'] != item['damage']:
                return 'false_positive'
        hq_delta = after['hq|%s' % side] - before['hq|%s' % side]
        return 'false_positive' if hq_delta < 0 else 'real_defect'
    if template in ('suppress', 'suppress_filtered', 'suppress_target'):
        return 'false_positive' if any(
            after.get(key, {}).get('suppressed') and not before.get(key, {}).get('suppressed')
            for key in before if isinstance(before.get(key), dict)) else 'real_defect'
    if template == 'inhibit_adjacent_of_target':
        return 'false_positive' if any(
            after.get(key, {}).get('inhibited') and not before.get(key, {}).get('inhibited')
            for key in before if isinstance(before.get(key), dict)) else 'real_defect'
    if template == 'hq_defense':
        return 'false_positive' if after['hq|self'] > before['hq|self'] else 'real_defect'
    if template == 'grant_cp_slot':
        return 'false_positive' if after['slots|self'] > before['slots|self'] else 'real_defect'
    if template == 'lose_cp_slot':
        return 'false_positive' if after['slots|self'] < before['slots|self'] else 'real_defect'
    if template in ('aoe_buff_friendly', 'self_buff'):
        return 'false_positive' if any(
            (after.get(key, {}).get('attack_delta') or 0) > (before.get(key, {}).get('attack_delta') or 0)
            for key in before if isinstance(before.get(key), dict)
            and before[key]['side'] == 'self') else 'real_defect'
    if template in ('retreat_target', 'destroy_target'):
        return 'false_positive' if any(
            before.get(key, {}).get('zone') != after.get(key, {}).get('zone')
            for key in before if isinstance(before.get(key), dict)
            and before[key]['side'] == 'opp') else 'real_defect'
    if template == 'shuffle_named_into_deck':
        return 'false_positive' if after['deck|self'] > before['deck|self'] else 'real_defect'
    return 'undecidable'


def probe(facts, row):
    card_id = row['card_id']
    card_type = row.get('type')
    if card_type == 'countermeasure':
        return {'card_id': card_id, 'verdict': 'undecidable', 'reason': '反制需要激活流程，未自动构造'}
    gs, actions = build_actions(facts, card_id, card_type)
    before = snapshot(gs)
    if card_type == 'order':
        order = next((i for i in gs.players['self'].hand if i.card_id == card_id), None)
        if order is None:
            return {'card_id': card_id, 'verdict': 'undecidable', 'reason': '夹具里找不到该指令'}
        target = next(iter(gs.players['opp'].units_on_board()), None)
        result = actions.play_order('self', order, target=target)
    else:
        # 部署要求卡在该方**手牌**里 ⇒ 先放进手牌（不能直接塞支援阵线）
        inst = gs.new_instance(card_id, 'self', 'hand')
        gs.players['self'].hand.append(inst)
        result = actions.deploy('self', inst)
        if result.get('event'):
            actions.drain_events(result['event'])
    actions.drain_events()
    if not result.get('ok'):
        return {'card_id': card_id, 'verdict': 'undecidable', 'reason': str(result.get('reason'))[:60]}
    after = snapshot(gs)
    verdicts = {item['template']: judge(before, after, item['template'], item.get('sentence'),
                                        row.get('type')) for item in row['dropped']}
    if 'real_defect' in verdicts.values():
        overall = 'real_defect'
    elif all(v == 'false_positive' for v in verdicts.values()):
        overall = 'false_positive'
    else:
        overall = 'undecidable'
    return {'card_id': card_id, 'type': card_type, 'whole_template': row['whole_template'],
            'text': row['text'], 'verdict': overall, 'clauses': verdicts,
            'dropped': [item['sentence'] for item in row['dropped']]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', default=str(OUT))
    args = parser.parse_args()
    rows = json.loads(AUDIT.read_text(encoding='utf-8'))['rows']
    rows = [r for r in rows if r.get('dropped')]
    facts = CardFacts()
    results = []
    for row in rows:
        try:
            results.append(probe(facts, row))
        except Exception as exc:                     # noqa: BLE001
            results.append({'card_id': row['card_id'], 'verdict': 'undecidable',
                            'reason': '%s: %s' % (type(exc).__name__, exc)})
    counts = {}
    for item in results:
        counts[item['verdict']] = counts.get(item['verdict'], 0) + 1
    summary = {'total': len(results), 'counts': counts,
               'real_defects': [r['card_id'] for r in results if r['verdict'] == 'real_defect'],
               'basis': '逐卡真实入口执行 + 丢句对应可观测量是否变化（真缺陷/误报/无法自动判定三档）'}
    pathlib.Path(args.json).write_text(json.dumps({'summary': summary, 'rows': results},
                                                  ensure_ascii=False, indent=2), encoding='utf-8')
    print('探针完成：', counts)
    print('真缺陷清单（%d 张）：%s' % (len(summary['real_defects']), summary['real_defects']))


if __name__ == '__main__':
    main()
