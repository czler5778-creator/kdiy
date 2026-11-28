"""**「本回合，使所有友方的<类型>行动花费为 0。」族**（ITEM-0091，goal 轮 154，A-class 半执行纠正）。

官方 EN（`dawn_operations`）：
「Reduce the cost to operate your air units to 0 this turn. Lose a kredit slot.」
中：「本回合，使所有友方的空军行动花费为 0。失去 1 个指挥点槽。」

**缺陷（半执行）**：此前整卡被**第二句** `lose_cp_slot` 认领 ⇒ 打出后**只失去指挥点槽、空军行动费没归零**
（receipt 仍记已接线）。本层用 `declare_combined` 做**整句锚定**独家结算：
  ① 对**所有友方指定类型单位**写 `action_cost_auras.mark_action_cost_zero(expires_turn=gs.turn)`（当回合有效）；
  ② 再执行「失去 N 个指挥点槽」（复用官方 `lose_cp_slot` 模板的 run）。

未核实（写进 ASSUMPTION）：「行动花费为 0」按**实例级当回合**登记（与既有 `action_cost_auras` 同口径）；
类型词只接牌面写明的闭集（空军/陆军/步兵/坦克/炮兵）；多句尾句只接"失去 N 个指挥点槽"。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

import effect_lang

declare_priority(('group_action_cost_zero_by_type', 'group_action_cost_zero_then_lose_slot'))
declare_combined(('group_action_cost_zero_then_lose_slot',))

TYPE_WORDS = {
    '空军': ('fighter', 'bomber'),
    '陆军': ('infantry', 'tank', 'artillery'),
    '步兵': ('infantry',),
    '坦克': ('tank',),
    '炮兵': ('artillery',),
}
# 「本回合，」在编译前会被 `mask_trigger_clauses` 掩成「〇〇〇〇，」⇒ 两种形态都接受（轮 152/154 实测）
_SCOPE = r'(?:本回合|〇+)[，,]\s*使所有友方的?(?P<kw>空军|陆军|步兵|坦克|炮兵)行动花费为\s*0\s*。?'

CLAUSE_RE = re.compile('^' + _SCOPE + r'$')
COMPOUND_RE = re.compile('^' + _SCOPE + r'\s*失去 *(?P<slots>\d+) *个指挥点槽\s*。?$')

ASSUMPTION = ('行动花费归零按**实例级当回合**登记（与 action_cost_auras 同口径）；'
              '类型词只接闭集（空军/陆军/步兵/坦克/炮兵）；尾句只接「失去 N 个指挥点槽」')


def _mark_units(actions, side, keyword):
    import action_cost_auras
    types = TYPE_WORDS[keyword]
    gs = actions.gs
    marked = []
    for unit in gs.players[side].units_on_board():
        card_type = gs.facts.get(unit.card_id).get('type')
        if card_type not in types:
            continue
        action_cost_auras.mark_action_cost_zero(gs, unit, expires_turn=gs.turn)
        marked.append(unit.inst)
    gs.log.append(('group_action_cost_zero', side, keyword, marked))
    return marked


def _lose_slots(actions, side, count):
    compiled = effect_lang.compile_effect('失去 %d 个指挥点槽。' % count)
    if compiled is None:
        return {'ok': False, 'reason': '失去指挥点槽模板缺失'}
    return compiled['run'](actions, side)


@pattern('group_action_cost_zero_by_type')
def _group_zero(actions, side, text, card_id):
    match = CLAUSE_RE.match((text or '').strip())
    if match is None:
        return None
    keyword = match.group('kw')

    def run(actions_, side_, target=None, **_ignored):
        marked = _mark_units(actions_, side_, keyword)
        return {'ok': True, 'step': 'mark_action_cost_zero', 'keyword': keyword,
                'marked': marked, 'assumption': ASSUMPTION}

    return {'name': 'group_action_cost_zero_by_type', 'keyword': keyword, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('group_action_cost_zero_then_lose_slot')
def _group_zero_then_lose_slot(actions, side, text, card_id):
    match = COMPOUND_RE.match((text or '').strip())
    if match is None:
        return None
    keyword = match.group('kw')
    slots = int(match.group('slots'))

    def run(actions_, side_, target=None, **_ignored):
        marked = _mark_units(actions_, side_, keyword)
        lost = _lose_slots(actions_, side_, slots)
        return {'ok': True, 'steps': [
            {'step': 'mark_action_cost_zero', 'keyword': keyword, 'marked': marked},
            {'step': 'lose_cp_slots', 'count': slots, 'result': lost}],
            'assumption': ASSUMPTION}

    return {'name': 'group_action_cost_zero_then_lose_slot', 'keyword': keyword,
            'slots': slots, 'run': run, 'requires_target': False, 'assumption': ASSUMPTION}
