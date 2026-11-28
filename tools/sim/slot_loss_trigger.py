"""**"友方失去指挥点槽时"触发面**（goal 轮 78），服务 `murase_battalion`。

触发面：`(一回合一次，)?友方失去指挥点槽时，<正文>`——由 `lose_cp_slot` 的生产者（`effects_cp_slot_loss`）
在**槽位真的减少之后**调用；仅观察**失去方**场上的单位；限频复用 `gs.once_per_turn`（每实例每回合一次）。

未核实（写进 assumption）：只有"**数量真的减少**"才算触发（值被下限截断、未减少 ⇒ 不触发）；正文以该单位为施放方。
"""
import re

FACE_RE = re.compile(r'^(?:一回合一次[，,]\s*)?友方失去指挥点槽时[，,]\s*(?P<body>.+?)。?$')

ASSUMPTION = '只有槽位**数量真的减少**才触发；限频为每实例每回合一次；正文以该单位拥有者为施放方'


def plan(text):
    """触发面 → `{'once_per_turn': bool, 'body': str}`；没有则 None。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = FACE_RE.match(sentence + '。')
        if match is not None:
            return {'once_per_turn': sentence.strip().startswith('一回合一次'),
                    'body': match.group('body').strip() + '。'}
    return None


def fire(actions, side, lost=1):
    """槽位减少后调用（`side`＝失去方，`lost`＝实际减少量）。返回回执列表。"""
    gs = actions.gs
    if lost <= 0:
        return []
    import effect_lang as _el
    receipts = []
    for inst in gs.players[side].units_on_board():
        text = gs.facts.effective_text(inst) or ''
        plan_ = plan(text)
        if plan_ is None:
            continue
        limit = getattr(gs, 'once_per_turn', None)
        if limit is None:
            limit = {}
            gs.once_per_turn = limit
        key = '%s|slot_lost_face' % inst.inst
        if plan_['once_per_turn'] and limit.get(key) == gs.turn:
            receipts.append({'card_id': inst.card_id, 'source': inst.inst, 'skipped': 'once_per_turn'})
            gs.log.append(('slot_loss_trigger_limited', inst.inst, gs.turn))
            continue
        compiled = _el.compile_effect(plan_['body'])
        if compiled is None or not compiled.get('run'):
            receipts.append({'card_id': inst.card_id, 'source': inst.inst, 'uncompiled': True})
            gs.log.append(('slot_loss_body_uncompiled', inst.inst, plan_['body'][:24]))
            continue
        try:
            out = compiled['run'](actions, inst.owner)
        except Exception as exc:                              # noqa: BLE001
            out = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        limit[key] = gs.turn
        gs.log.append(('slot_loss_trigger_fired', inst.inst, compiled['name']))
        receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                         'template': compiled['name'], 'result': out, 'assumption': ASSUMPTION})
    return receipts
