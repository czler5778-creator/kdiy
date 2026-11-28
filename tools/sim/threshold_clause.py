"""**阈值计数器通道**（goal 轮 74）：「第 N 次后，<body>」。

`iron_division`：「友方回合开始时，抽 1 张牌。**第三次后，消灭本单位。**」——
第一句由回合开始触发面每回合执行；第二句需要**逐实例计数**，到第 3 次才结算。

`the_silent_seventh` 形状相同（「一回合一次，友方使用最左侧手牌时，抽 1 张牌。**第三次后，升为老兵。**」），
但它的触发面是"使用最左侧手牌"，属另一层 ⇒ 本层先只接**已存在触发面**的卡（回合开始），其余记承接。

未核实（写进 assumption）：计数的**粒度**按"该触发面每结算一次算一次"；
牌文若另有"一回合一次"限制，由触发面自己保证（本层不重复限制）。
"""
import re

AFTER_N_RE = re.compile(r'第 *(?P<n>[一二三四五六七八九十\d]+) *次后[，,]\s*(?P<body>.+?)。?$')

_CN = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}

ASSUMPTION = ('按"该触发面每结算一次算一次"计数（逐实例）；阈值正文以**本单位自身**为目标执行；'
              '本层只服务触发面已存在的卡')


def _number(raw):
    if raw.isdigit():
        return int(raw)
    return _CN.get(raw)


def plan(text):
    """阈值句 → `{'n': int, 'body': str}`；没有则 None。"""
    if not text:
        return None
    for sentence in [s.strip() for s in text.split('。') if s.strip()]:
        match = AFTER_N_RE.match(sentence + '。')
        if match is None:
            continue
        n = _number(match.group('n'))
        if n:
            return {'n': n, 'body': match.group('body').strip() + '。', 'sentence': sentence + '。'}
    return None


def tick(actions, inst, text, executed_ok=True):
    """该触发面结算一次后调用：计数 +1；到阈值时执行正文。返回回执或 None。"""
    plan_ = plan(text)
    if plan_ is None or inst is None:
        return None
    if not executed_ok:
        return None
    gs = actions.gs
    # `Instance` 定义了 `__slots__`（实测：无 `__dict__`）⇒ 计数器必须放在 **state 级**字典里
    ledger = getattr(gs, 'threshold_counts', None)
    if ledger is None:
        ledger = {}
        gs.threshold_counts = ledger
    key = '%s|after_%d:%s' % (inst.inst, plan_['n'], plan_['sentence'][:14])
    ledger[key] = ledger.get(key, 0) + 1
    count = ledger[key]
    receipt = {'card_id': inst.card_id, 'n': plan_['n'], 'count': count, 'key': key,
               'body': plan_['body'], 'assumption': ASSUMPTION}
    if count < plan_['n']:
        receipt['fired'] = False
        gs.log.append(('threshold_counted', inst.inst, count, plan_['n']))
        return receipt
    import effect_lang as _el
    compiled = _el.compile_effect(plan_['body'])
    if compiled is None or not compiled.get('run'):
        receipt['fired'] = False
        receipt['uncompiled'] = True
        gs.log.append(('threshold_body_uncompiled', inst.inst, plan_['body'][:24]))
        return receipt
    try:
        out = compiled['run'](actions, inst.owner, target=inst)
    except TypeError:
        out = compiled['run'](actions, inst.owner)
    except Exception as exc:                                  # noqa: BLE001
        out = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
    receipt.update({'fired': True, 'template': compiled['name'], 'result': out})
    gs.log.append(('threshold_fired', inst.inst, count, compiled['name']))
    return receipt
