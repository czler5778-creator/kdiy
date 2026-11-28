"""**"友方洗切卡组时"触发面**（goal 轮 79），服务 `3rd_mixed_regiment`／`sabae_regiment`。

触发面：`(一回合一次，)?友方洗切(友方)?卡组时，<正文>`——由**游戏内洗切**的生产者
（`effect_lang._shuffle_named`，"将 N 张…洗入卡组"）在洗牌完成后调用；
只观察**洗切方**场上单位；限频复用 `gs.once_per_turn`（每实例每回合一次）。

未核实（写进 assumption）：起手发牌的初始洗牌**不算**触发（对局开始前不触发效果）；
正文以该单位拥有者为施放方。
"""
import re

# 轮 269：扩到「每回合，友方首次洗切（友方）卡组时，…」族（la_division_leclerc／
# 110e_rgiment_motoris／3rd_kure_snlf）——`first_only` 由洗切序号的 `first` 判定。
FACE_RE = re.compile(
    r'^(?:(?P<once>一回合一次)|(?P<per_turn>每回合))?[，,]?\s*友方(?P<first>首次)?洗切(?:友方)?卡组时[，,]\s*(?P<body>.+?)。?$')

ASSUMPTION = '只认**游戏内**洗切（起手发牌的初始洗牌不触发）；限频为每实例每回合一次；正文以该单位拥有者为施放方'


def plan(text):
    """触发面 → `{'once_per_turn': bool, 'body': str}`；没有则 None。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = FACE_RE.match(sentence + '。')
        if match is not None:
            return {'once_per_turn': bool(match.group('once')) or bool(match.group('per_turn')),
                    'first_only': bool(match.group('first')),
                    'body': match.group('body').strip() + '。'}
    return None


def fire(actions, side, ordinal=None):
    """该方卡组被洗切后调用。返回回执列表。"""
    gs = actions.gs
    import effect_lang as _el
    receipts = []
    for inst in gs.players[side].units_on_board():
        text = gs.facts.effective_text(inst) or ''
        plan_ = plan(text)
        if plan_ is None:
            continue
        if plan_.get('first_only') and ordinal not in (None, 1):
            receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                             'skipped': 'not_first_shuffle'})
            continue
        limit = getattr(gs, 'once_per_turn', None)
        if limit is None:
            limit = {}
            gs.once_per_turn = limit
        key = '%s|shuffled_face' % inst.inst
        if plan_['once_per_turn'] and limit.get(key) == gs.turn:
            receipts.append({'card_id': inst.card_id, 'source': inst.inst, 'skipped': 'once_per_turn'})
            gs.log.append(('shuffle_trigger_limited', inst.inst, gs.turn))
            continue
        compiled = _el.compile_effect(plan_['body'])
        if compiled is None or not compiled.get('run'):
            receipts.append({'card_id': inst.card_id, 'source': inst.inst, 'uncompiled': True,
                             'body': plan_['body']})
            gs.log.append(('shuffle_body_uncompiled', inst.inst, plan_['body'][:24]))
            continue
        try:
            # 轮 269：「获得 +N/+M」这类正文的 target 是观察者自身（此前不传 ⇒ self_buff 拒绝）。
            if compiled.get('requires_target'):
                out = compiled['run'](actions, inst.owner, target=inst)
            else:
                out = compiled['run'](actions, inst.owner)
        except Exception as exc:                              # noqa: BLE001
            out = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        limit[key] = gs.turn
        gs.log.append(('shuffle_trigger_fired', inst.inst, compiled['name']))
        receipts.append({'card_id': inst.card_id, 'source': inst.inst,
                         'template': compiled['name'], 'result': out, 'assumption': ASSUMPTION})
    return receipts
