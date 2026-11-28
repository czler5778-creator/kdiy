"""**移动观察者**（goal 轮 69 建立、轮 70 推广）：处理「移至前线时，<从句>」这一**触发时机**。

为什么单独一层：`compile_effect` 认的是"效果"，而「移至前线时」是**触发时机**（发生在回合中任意移动时，
不是打出/部署）。轮 70 实测：族内 **16 张"纯触发"单位卡在部署时毫无反应**——不是时机提前，而是
**编译到模板却没有任何执行路径**（效果从未触发）⇒ 本层就是那条执行路径。

判定与执行：
  · `pure_move_trigger(text)`：牌文**只有一句**且以「移至前线时，」／「被移至前线时，」开头；
  · `on_move(...)`：**进入前线**时，取该句正文 → 先试轮 68 的**时限限制层**（`timed_restriction`），
    否则用 `compile_effect` 单独编译正文并执行（目标传本单位实例，供自指模板使用）；
  · 从句不可编译 ⇒ **记日志**（不静默）；不是纯触发卡／不是进前线 ⇒ 一律不动。
"""
import re

SELF_CLAUSE_RE = re.compile(r'^(?:被)?移至前线时[，,]\s*(?P<body>.+?)。?$')

ASSUMPTION = ('只处理"**牌文仅一句**且自指移动"的卡（实测 16 张）；'
              '"其他友方/敌方单位移至前线时"的观察者形态（12 张）另属一批；'
              '从句正文按 `compile_effect` 单独编译执行，目标传本单位实例')


def self_clause(text):
    """抽出本单位牌文里的「移至前线时，<从句>」正文；没有则 None。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = SELF_CLAUSE_RE.match(sentence + '。')
        if match is not None:
            return match.group('body').strip() + '。'
    return None


def pure_move_trigger(text):
    """牌文是否**只有一句**自指移动触发。"""
    if not text:
        return False
    sentences = [s.strip() for s in text.split('。') if s.strip()]
    if len(sentences) != 1:
        return False
    return bool(re.match(r'^(?:被)?移至前线时[，,]', sentences[0]))


def on_move(actions, side, inst, zone, front_zone=None):
    """自指纯触发（轮 69/70）与观察者形态（轮 71）都从这里进入。"""
    self_receipt = _self_trigger(actions, side, inst, zone, front_zone)
    observers = run_observers(actions, side, inst, zone if front_zone is None else zone)
    if self_receipt is None and not observers:
        return None
    receipt = self_receipt if self_receipt is not None else {'card_id': inst.card_id}
    if observers:
        receipt['observers'] = observers
    return receipt


def _self_trigger(actions, side, inst, zone, front_zone=None):
    """单位移动后调用；**进入前线**且为纯触发卡时才执行从句。返回回执或 None。"""
    gs = actions.gs
    front = front_zone if front_zone is not None else 'frontline'
    if zone != front:
        return None
    text = gs.facts.effective_text(inst) or ''
    if not pure_move_trigger(text):
        return None
    clause = self_clause(text)
    if clause is None:
        gs.log.append(('move_observer_clause_missing', getattr(inst, 'card_id', None), None))
        return None
    receipt = {'card_id': inst.card_id, 'clause': clause, 'zone': zone, 'assumption': ASSUMPTION}

    # ① 时限限制层优先（`panther_a` 的「下个敌方回合开始时，敌方无法抽牌。」本身不是效果模板）
    import timed_restriction as _tres
    flags = _tres.plan(clause)
    if flags is not None:
        added = _tres.add(actions, side, flags)
        receipt.update({'handler': 'timed_restriction', 'target_side': added['target_side'],
                        'no_slot_gain': added['no_slot_gain'], 'no_draw': added['no_draw'],
                        'scheduled_turn': added['scheduled_turn']})
        gs.log.append(('move_observer_fired', inst.card_id, side, 'timed_restriction'))
        return receipt

    # ② 通用：从句正文单独编译成模板后执行（目标＝本单位实例，供自指模板使用）
    import effect_lang as _el
    compiled = _el.compile_effect(clause)
    if compiled is None or not compiled.get('run'):
        gs.log.append(('move_observer_clause_uncompiled', inst.card_id, clause[:28]))
        receipt['handler'] = None
        receipt['uncompiled'] = True
        return receipt
    try:
        out = compiled['run'](actions, side, target=inst)
    except TypeError:
        out = compiled['run'](actions, side)
    except Exception as exc:                                  # noqa: BLE001
        out = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
    receipt.update({'handler': 'body_template', 'template': compiled['name'], 'result': out})
    gs.log.append(('move_observer_fired', inst.card_id, side, compiled['name']))
    return receipt

# ── 观察者形态（goal 轮 71）：其他友方/敌方单位移至前线时 ─────────────────────────
# `watching`：移动者的阵营相对**本观察者拥有者**（'friendly'＝同侧／'enemy'＝对侧）；
# `other_only`：同侧时排除"移动者就是自己"；`faction`：移动者的阵营必须匹配（读卡池 `faction`）；
# `target_mover`：从句模板是否需要把"移动者"作为目标传入。
OBSERVERS = {
    '37mm_bofors_gun': {'watching': 'enemy', 'target_mover': True},
    '74th_silesian_regiment': {'watching': 'enemy', 'target_mover': True},
    '109th_combat_engineers': {'watching': 'friendly', 'other_only': True, 'target_mover': True},
    '36_kradschtzen': {'watching': 'friendly', 'other_only': True, 'faction': 'Germany',
                       'target_mover': True},
    '35th_infantry_regiment': {'watching': 'enemy', 'target_mover': False},
}

OBSERVER_ASSUMPTION = ('观察者形态按"移动者的阵营相对观察者拥有者"过滤；`other_only` 排除自身；'
                       '`faction` 读卡池 `faction`；从句正文单独编译后执行（需要时把**移动者**作为目标传入）')


def observer_clause(text):
    """抽出观察者从句正文（「(其他)友方…单位移至前线时，…」／「敌方单位移至前线时，…」）。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = re.match(r'^(?:其他)?(?:友方|敌方)(?:[\u4e00-\u9fff]{0,4})?单位移至前线时[，,]\s*(?P<body>.+?)。?$',
                         sentence + '。')
        if match is not None:
            return match.group('body').strip() + '。'
        match = re.match(r'^单位移至前线时[，,]\s*(?P<body>.+?)。?$', sentence + '。')
        if match is not None:
            return match.group('body').strip() + '。'
    return None


def _faction(gs, inst):
    return (gs.facts.get(inst.card_id) or {}).get('faction')


def observer_units(gs, mover_side):
    """扫描双方场上、属于 `OBSERVERS` 且过滤条件命中的观察者单位（含 `(unit, spec)`）。"""
    found = []
    other_side = 'opp' if mover_side == 'self' else 'self'
    for owner_side in ('self', 'opp'):
        for unit in gs.players[owner_side].units_on_board():
            spec = OBSERVERS.get(unit.card_id)
            if spec is None:
                continue
            want = spec.get('watching')
            if want == 'friendly' and owner_side != mover_side:
                continue
            if want == 'enemy' and owner_side != other_side:
                continue
            found.append((unit, spec, owner_side))
    return found


def run_observers(actions, mover_side, mover, zone):
    """任意单位移动后调用；仅当**进入前线**时检查场上观察者。返回回执列表。"""
    if zone != 'frontline':
        return []
    gs = actions.gs
    import effect_lang as _el
    fired = []
    for unit, spec, owner_side in observer_units(gs, mover_side):
        if spec.get('other_only') and unit.inst == mover.inst:
            continue
        want_faction = spec.get('faction')
        if want_faction and _faction(gs, mover) != want_faction:
            continue
        text = gs.facts.effective_text(unit) or ''
        clause = observer_clause(text)
        if clause is None:
            gs.log.append(('move_observer_clause_missing', unit.card_id, 'observer-form'))
            continue
        compiled = _el.compile_effect(clause)
        if compiled is None or not compiled.get('run'):
            gs.log.append(('move_observer_clause_uncompiled', unit.card_id, clause[:28]))
            fired.append({'card_id': unit.card_id, 'observer': True, 'uncompiled': True,
                          'clause': clause, 'assumption': OBSERVER_ASSUMPTION})
            continue
        try:
            if spec.get('target_mover'):
                out = compiled['run'](actions, owner_side, target=mover)
            else:
                out = compiled['run'](actions, owner_side)
        except TypeError:
            out = compiled['run'](actions, owner_side)
        except Exception as exc:                                  # noqa: BLE001
            out = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        gs.log.append(('move_observer_fired', unit.card_id, owner_side, compiled['name']))
        fired.append({'card_id': unit.card_id, 'observer': True, 'owner_side': owner_side,
                      'mover': mover.inst, 'mover_side': mover_side, 'template': compiled['name'],
                      'result': out, 'clause': clause, 'assumption': OBSERVER_ASSUMPTION})
    return fired
