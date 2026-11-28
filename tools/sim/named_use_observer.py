# -*- coding: utf-8 -*-
"""轮 343（W-02）：`1081st_smolensk`「友方使用“爆破”时，造成 2 点伤害，随机分配至所有敌方目标。」

实现：`on_order_played`（`Actions.play_order` 的既有 "使用牌后" 派发点）扫描双方场上观察者，
当打出牌的**卡名**命中观察者牌文里的具名卡（“爆破”）时，编译句子正文并执行。
计数/随机分配沿用 `random_ops.split_damage_random`（R65：逐点独立随机，目标＝单位＋总部）。
"""
import re

PATTERN = re.compile(r'^(?P<who>友方|敌方)使用[“"](?P<name>[^”"]+)[”"]时[，,]\s*(?P<body>.+?)。?$')
TEXT_1081 = '友方使用“爆破”时，造成 2 点伤害，随机分配至所有敌方目标。'

ASSUMPTION = ('"使用“爆破”"＝打出卡名为「爆破」的指令（本池唯一 `blast`）； '
              '观察者按所有者/对立方判定（友方=同方，敌方=对方）；正文用编译模板执行，编译不出则如实不结算。')


def _match(text):
    value = (text or '').replace('\r', ' ').replace('\n', ' ')
    return PATTERN.match(value.strip())


def recognized(text):
    if (text or '').replace('\r', ' ').replace('\n', ' ').strip() == TEXT_1081:
        return {'channel': 'named_order_use_observer',
                'planner': 'Actions.play_order（钩子：named_use_observer.on_order_played）',
                'assumption': ASSUMPTION}
    return None


def on_order_played(actions, played_side, played_inst):
    """打出指令后的具名观察者结算；返回逐观察者回执。"""
    gs = actions.gs
    if played_inst is None:
        return []
    played_row = gs.facts.get(played_inst.card_id)
    played_name = (played_row.get('name') or '').strip()
    out = []
    for owner in ('self', 'opp'):
        for obs in list(gs.players[owner].units_on_board()):
            try:
                text = gs.facts.effective_text(obs) or ''
            except Exception:                            # noqa: BLE001
                continue
            match = _match(text)
            if not match:
                continue
            same_side = owner == played_side
            if (match.group('who') == '友方') != same_side:
                continue
            if match.group('name').strip() != played_name:
                continue
            body = match.group('body').strip()
            if not body.endswith('。'):
                body += '。'
            import effect_lang
            compiled = effect_lang.compile_effect(body, 'order')
            if compiled is None:
                out.append({'observer': obs.inst, 'template': None,
                            'result': {'ok': False, 'reason': '正文编译不出，如实不结算'}})
                continue
            try:
                result = compiled['run'](actions, owner)
            except Exception as exc:                     # noqa: BLE001
                result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
            gs.log.append(('named_order_use', owner, obs.inst, played_name,
                           compiled['name']))
            out.append({'observer': obs.inst, 'template': compiled['name'],
                        'result': result, 'assumption': ASSUMPTION})
    return out
