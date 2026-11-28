"""**「使用最左侧手牌」触发面**（goal 轮 75），服务 `the_silent_seventh`。

触发面：`(一回合一次，)?友方使用最左侧手牌时，<正文>`——"使用"指该方**打出/部署**了一张牌，
且该牌在**使用前**位于手牌最左侧。正文单独编译执行；若牌文另有「第 N 次后，<阈值正文>」，
由 `threshold_clause.tick` 计数（轮 74 的层，直接复用）。

未核实（写进 assumption）："使用"覆盖 `play_order`（指令）；单位部署是否计入由调用方决定
（本轮只在指令路径挂钩，单位部署记承接）；"一回合一次"按**每个实例每个回合一次**。
"""
import re

FACE_RE = re.compile(r'^(?:一回合一次[，,]\s*)?友方使用最左侧手牌时[，,]\s*(?P<body>.+?)。?$')

ASSUMPTION = ('"使用"本轮只在**指令**路径（`play_order`）挂钩，单位部署是否计入记承接；'
              '"一回合一次"按"每实例每回合一次"计；正文以**该单位拥有者**为施放方执行')


def plan(text):
    """触发面 → `{'once_per_turn': bool, 'body': str}`；没有则 None（逐句搜，容忍句首「一回合一次，」）。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = FACE_RE.match(sentence + '。')
        if match is not None:
            return {'once_per_turn': sentence.strip().startswith('一回合一次'),
                    'body': match.group('body').strip() + '.' if False else match.group('body').strip() + '。',
                    'sentence': sentence + '。'}
    return None


def _faces_on_board(gs, side):
    """该方场上带此触发面的单位（印刷文本或授予片段），返回 `(inst, text, plan)`。"""
    out = []
    for inst in gs.players[side].units_on_board():
        texts = [(gs.facts.effective_text(inst) or '').strip()]
        texts.extend((frag or '').strip() for frag in (getattr(inst, 'granted_ability_text', None) or []))
        for text in texts:
            plan_ = plan(text)
            if plan_ is not None:
                out.append((inst, text, plan_))
                break
    return out


def fire(actions, side, played_inst, was_leftmost):
    """一张牌被使用后调用；返回回执列表（未命中则空）。"""
    gs = actions.gs
    if not was_leftmost:
        return []
    receipts = []
    import effect_lang as _el
    import threshold_clause as _tc
    for inst, text, plan_ in _faces_on_board(gs, side):
        limit = getattr(gs, 'once_per_turn', None)
        if limit is None:
            limit = {}
            gs.once_per_turn = limit
        key = '%s|leftmost_face' % inst.inst
        if plan_['once_per_turn'] and limit.get(key) == gs.turn:
            receipts.append({'card_id': inst.card_id, 'source': inst.inst, 'skipped': 'once_per_turn'})
            gs.log.append(('leftmost_trigger_limited', inst.inst, gs.turn))
            continue
        compiled = _el.compile_effect(plan_['body'])
        if compiled is None or not compiled.get('run'):
            receipts.append({'card_id': inst.card_id, 'source': inst.inst, 'uncompiled': True,
                             'body': plan_['body']})
            gs.log.append(('leftmost_body_uncompiled', inst.inst, plan_['body'][:24]))
            continue
        try:
            out = compiled['run'](actions, inst.owner)
        except Exception as exc:                              # noqa: BLE001
            out = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        limit[key] = gs.turn
        tick = _tc.tick(actions, inst, text, executed_ok=bool(out.get('ok')))
        gs.log.append(('leftmost_trigger_fired', inst.inst, compiled['name']))
        receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                         'template': compiled['name'], 'result': out,
                         'played': getattr(played_inst, 'inst', None),
                         'threshold': tick, 'assumption': ASSUMPTION})
    return receipts
