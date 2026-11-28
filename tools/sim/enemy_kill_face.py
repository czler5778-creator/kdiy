"""**「友方回合中消灭敌方单位时」触发面**（goal 轮 81），服务 `158_nachschub`。

牌文：「一回合一次，**友方回合中消灭敌方单位时**，获得 2 个指挥点。」
生产点＝`damage.destroy_unit`（所有消灭的唯一漏斗，含 `killer` 与 `kills_by_turn` 账本）。
本层在销毁完成后触发：对**每一方**场上持该面的单位判定——
`单位拥有者 != 被消灭者拥有者`（＝敌方单位）且 `gs.active == 单位拥有者`（＝友方回合中）。

未核实（写进 assumption）："消灭"不区分手段（战斗/效果都算，与 `destroy_unit` 的漏斗一致）；
"友方回合中"取 `gs.active`（回合开始处设置）；限频为每实例每回合一次。
"""
import re

FACE_RE = re.compile(r'^(?:一回合一次[，,]\s*)?友方回合中消灭敌方单位时[，,]\s*(?P<body>.+?)。?$')

ASSUMPTION = ('"消灭"不区分战斗/效果（与 `destroy_unit` 漏斗一致）；"友方回合中"取 `gs.active`；'
              '限频为每实例每回合一次；正文以该单位拥有者为施放方')


def plan(text):
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = FACE_RE.match(sentence + '。')
        if match is not None:
            return {'once_per_turn': sentence.strip().startswith('一回合一次'),
                    'body': match.group('body').strip() + '。'}
    return None


def fire(actions, victim):
    """一个单位被消灭后调用（`victim`＝被消灭实例）。返回回执列表。"""
    gs = actions.gs
    import effect_lang as _el
    receipts = []
    for owner_side in ('self', 'opp'):
        for inst in gs.players[owner_side].units_on_board():
            plan_ = plan(gs.facts.effective_text(inst) or '')
            if plan_ is None:
                continue
            if inst.owner == victim.owner:
                continue                              # 必须是**敌方**单位被消灭
            if getattr(gs, 'active', None) != inst.owner:
                continue                              # 必须是该方（施放方）的回合
            limit = getattr(gs, 'once_per_turn', None)
            if limit is None:
                limit = {}
                gs.once_per_turn = limit
            key = '%s|enemy_kill_face' % inst.inst
            if limit.get(key) == gs.turn:
                receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                                 'skipped': 'once_per_turn'})
                gs.log.append(('enemy_kill_face_limited', inst.inst, gs.turn))
                continue
            compiled = _el.compile_effect(plan_['body'])
            if compiled is None or not compiled.get('run'):
                receipts.append({'card_id': inst.card_id, 'source': inst.inst, 'uncompiled': True,
                                 'body': plan_['body']})
                gs.log.append(('enemy_kill_face_uncompiled', inst.inst, plan_['body'][:24]))
                continue
            try:
                out = compiled['run'](actions, inst.owner)
            except Exception as exc:                          # noqa: BLE001
                out = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
            limit[key] = gs.turn
            gs.log.append(('enemy_kill_face_fired', inst.inst, compiled['name']))
            receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                             'template': compiled['name'], 'result': out,
                             'victim': getattr(victim, 'inst', None), 'assumption': ASSUMPTION})
    return receipts
