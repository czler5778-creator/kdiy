"""「控制 N 个<筛选>敌方单位」＝取得控制权（ITEM-0091，goal 第 19 批）。

实测两张（全量分析缺口，**此前后完全没有该机制**）：

  · `39th_rifle_regiment`「部署：控制 1 个花费不大于 2 的敌方单位。」（永久）
  · `confusion`「控制 1 个花费不大于 3 的敌方单位，直到回合结束。」（临时）

语义与写点（不猜，全部写进 assumption）：
  · 控制＝把该单位**移到我方同一战线**并把归属改成我方（`inst.owner`）；
  · **临时**控制登记到 `gs.controlled_units`（回合号自键），到期由 `expire_controlled(gs)` 归还——
    归还目标＝**原控制者的同一战线**；单位已离场则不再处理（不猜测"回到手牌"）；
  · 目标须在场上、属于指定阵营、并满足「花费/攻击力不大于 N」这类限定词（复用 `effect_lang`
    的限定词与筛选词解析，不另写一份）；
  · 我方该战线满员 ⇒ **拒绝执行**（不擅自换战线；前线/支援上限由官方规则给出，见 `facts` 常量）。
"""
import re

from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

declare_priority(('control_unit',))

CONTROL_RE = re.compile(r'^(?:部署：|亡计：|指令：)?控制 *(?P<count>\d+) *个'
                        r'(?P<rest>[^，。]{0,24}?)单位(?P<temp>，直到回合结束)?。?$')

ASSUMPTION = ('控制＝移到我方**同一战线**并改归属；临时控制在回合结束时归还**原控制者的同一战线**'
              '（单位已离场则不处理）；我方该战线满员时拒绝执行')


def _parse_target_spec(rest):
    """复用 `effect_lang` 的限定词／筛选词解析（把「敌方」从筛选词里剥出来当阵营）。"""
    import effect_lang
    rest = (rest or '').strip()
    side = None
    for word in ('敌方', '友方'):
        if word in rest:
            side = word
            rest = rest.replace(word, '')
    rest = rest.strip()
    qualifier = effect_lang._parse_qualifier(rest) if rest else {}
    unit_filter = None
    if rest and not qualifier:
        unit_filter = effect_lang._parse_unit_filter(rest + '单位')
        if unit_filter is None:
            return None
    return {'side': side, 'qualifier': qualifier or {}, 'filter': unit_filter}


@pattern('control_unit')
def _control_unit(actions, side, text, card_id):
    match = CONTROL_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None                      # 只实现"1 个"（多目标未建模 → 拒绝）
    spec = _parse_target_spec(match.group('rest'))
    if spec is None:
        return None
    temporary = bool(match.group('temp'))

    def run(actions_, side_, target=None, **_ignored):
        import effect_lang
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        gs = actions_.gs
        if target.zone not in (SUPPORT, FRONTLINE):
            return {'ok': False, 'reason': '目标不在场上'}
        wanted = 'opp' if side_ == 'self' else 'self'
        if spec['side'] == '敌方' and target.owner != wanted:
            return {'ok': False, 'reason': '目标阵营不符（要求敌方）'}
        if spec['side'] == '友方' and target.owner != side_:
            return {'ok': False, 'reason': '目标阵营不符（要求友方）'}
        if spec['qualifier']:
            probe = dict(spec['qualifier'])
            probe.setdefault('side', None)
            if not effect_lang._qualifier_ok(actions_, target, probe):
                return {'ok': False, 'reason': '目标不满足限定条件'}
        if spec['filter'] is not None and not effect_lang._filter_ok(actions_, target,
                                                                     spec['filter']):
            return {'ok': False, 'reason': '目标不满足筛选词'}
        mine = gs.players[side_]
        # 满员判据沿用既有写点（`Player.free_slots`，与移动/召唤同口径），不另立一份上限
        if mine.free_slots(target.zone) <= 0:
            return {'ok': False, 'reason': '我方该战线已满，无法接管（不擅自换战线）'}
        original_owner = target.owner
        old_player = gs.players[original_owner]
        if old_player.remove_from_board(target) is None:
            return {'ok': False, 'reason': '目标已不在原控制者场上'}
        target.owner = side_
        mine.lane(target.zone).append(target)
        if temporary:
            store = getattr(gs, 'controlled_units', None)
            if store is None:
                store = []
                gs.controlled_units = store
            store.append({'inst': target.inst, 'original_owner': original_owner,
                          'zone': target.zone, 'expires_turn': gs.turn})
        actions_.mutations.append(__import__('actions').Mutation('control', target,
                                                                 to=side_))
        gs.log.append(('control', side_, target.inst, original_owner, temporary))
        return {'ok': True, 'target': target.inst, 'from': original_owner, 'to': side_,
                'temporary': temporary, 'assumption': ASSUMPTION}

    return {'name': 'control_unit', 'temporary': temporary, 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


def expire_controlled(gs):
    """回合结束时归还**临时**控制的单位（返回归还读数，供 turn_flow 记录）。"""
    store = getattr(gs, 'controlled_units', None) or []
    restored = []
    keep = []
    for row in store:
        if row['expires_turn'] >= gs.turn:
            keep.append(row)
            continue
        inst = gs.find(row['inst'])
        current = gs.players.get(inst.owner) if inst is not None else None
        if inst is None or current is None or inst.zone not in (SUPPORT, FRONTLINE):
            continue                      # 离场或找不到 ⇒ 不处理
        if current.remove_from_board(inst) is None:
            continue
        original = gs.players[row['original_owner']]
        original.lane(inst.zone).append(inst)
        inst.owner = row['original_owner']
        gs.log.append(('control_expired', row['original_owner'], inst.inst))
        restored.append(inst.inst)
    gs.controlled_units = keep
    return restored
