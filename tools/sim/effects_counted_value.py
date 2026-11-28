"""「等同于…数量」的数值来源层（ITEM-0091，2026-10-16；tier A 第三切片）。

模板名按项目惯例与**规划器的形状名**区分：`scaling_program.SHAPES` 用 `damage_scaled_by_count`／`draw_scaled_by_count` 作 canonical 形状名，
本层实现叫 `damage_counted_value`／`draw_counted_value`，并由 `scaling_program` 的实现映射指向本层。

**为什么要这一层（借客户端接口的逻辑）**：REAA 知识包把客户端「先查棋盘再算数量」的写法摊开了——
`GetCardsOnBoardBySide`／`GetAllUnitsOnBoard`／`GetOppositeSide`＋`Array_Length` 组合出现（见
`item0012-gap-symbol-index.json` 的 call_sites）。我方缺口里有一整簇**同一形状**的卡：

  · `by_the_sword`「抽取等同于敌方单位数的卡牌。」
  · `mass_attack`「对 1 个目标造成等同于友方单位数的伤害。」
  · `brute_force`「对 1 个敌方目标造成等同于友方比敌方多控制单位数量的伤害。」
  · `act_on_the_intel`／`stars_stripes`／`132nd_omsk`（同族，形状或数值源不同，本层暂不接）

以前这些卡只能逐句写正则；现在把「数值来源」抽成**一张共享表** `COUNT_SOURCES`，
模板只声明"用哪个来源"，新增一个来源＝加一行（这也是 `effects_scaling` 之外的独立口径：
那个层处理固定/倍率，本层处理**运行时计数**）。

**未核实（写进返回值 assumption）**：数量在**结算时**读取（不是打出时锁定）——牌文没写时点，
官方条文未覆盖；计数只数**在场单位**（不含手牌/卡组/总部）。

整句锚定：说不清的来源、群体形态、额外子句一律拒绝（不猜）。
"""
import re

from effect_registry import build, declare_priority, pattern
from facts import SUPPORT, FRONTLINE

declare_priority(('damage_counted_value', 'draw_counted_value'))

DAMAGE_RE = re.compile(
    r'^对 *(?P<count>\d+) *个(?:(?P<side>敌方|友方))?目标造成等同于(?P<src>.+?)的伤害。?$')
DRAW_RE = re.compile(r'^抽取等同于(?P<src>.+?)的卡牌。?$')

COUNT_SOURCES = {
    '友方单位数': 'self_units',
    '敌方单位数': 'opp_units',
    '友方比敌方多控制单位数量': 'unit_diff',
}

ASSUMPTION = ('数量在结算时读取（非打出时锁定，未核实）；只数在场单位（不含手牌/卡组/总部）')


def _other(side):
    return 'opp' if side == 'self' else 'self'


def count_value(gs, side, kind):
    """运行时计数（唯一来源，模板只报 kind）。"""
    if gs is None:
        return None
    if kind == 'self_units':
        return len(gs.players[side].units_on_board())
    if kind == 'opp_units':
        return len(gs.players[_other(side)].units_on_board())
    if kind == 'unit_diff':
        own = len(gs.players[side].units_on_board())
        enemy = len(gs.players[_other(side)].units_on_board())
        return max(0, own - enemy)
    return None


@pattern('damage_counted_value')
def _damage_scaled_by_count(actions, side, text, card_id):
    """对（敌方）1 个目标造成等同于<计数来源>的伤害（目标由玩家指定）。"""
    match = DAMAGE_RE.match((text or '').strip())
    if match is None or int(match.group('count')) != 1:
        return None
    kind = COUNT_SOURCES.get(match.group('src').strip())
    if kind is None:
        return None
    relative = match.group('side')

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_unit
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（玩家自选）', 'assumption': ASSUMPTION}
        if relative is not None:
            owner = side_ if relative == '友方' else _other(side_)
            if getattr(target, 'owner', None) != owner:
                return {'ok': False, 'reason': '目标阵营不符（需要%s）' % relative,
                        'assumption': ASSUMPTION}
        amount = count_value(getattr(actions_, 'gs', None), side_, kind)
        if amount is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取数量', 'assumption': ASSUMPTION}
        actual = damage_unit(actions_, target, amount)
        return {'ok': True, 'damage': actual, 'damage_requested': amount,
                'count_source': kind, 'target': target.inst, 'assumption': ASSUMPTION}

    return {'name': 'damage_counted_value', 'count_source': kind, 'value': None,
            'run': run, 'requires_target': True, 'player_target': True, 'limit': 1,
            'assumption': ASSUMPTION}


@pattern('draw_counted_value')
def _draw_scaled_by_count(actions, side, text, card_id):
    """抽取等同于<计数来源>的卡牌（张数在结算时算，抽牌本身复用既有 `draw` 模板）。"""
    match = DRAW_RE.match((text or '').strip())
    if match is None:
        return None
    kind = COUNT_SOURCES.get(match.group('src').strip())
    if kind is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        amount = count_value(getattr(actions_, 'gs', None), side_, kind)
        if amount is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取数量', 'assumption': ASSUMPTION}
        if amount <= 0:
            return {'ok': True, 'drawn': [], 'count_source': kind, 'count': 0,
                    'note': '计数为 0 ⇒ 不抽牌', 'assumption': ASSUMPTION}
        plan = build('draw', None, None, '抽 %d 张牌。' % amount)
        if plan is None:
            return {'ok': False, 'reason': '抽牌模板不可用', 'assumption': ASSUMPTION}
        result = plan['run'](actions_, side_)
        return dict(result, count_source=kind, count=amount, assumption=ASSUMPTION)

    return {'name': 'draw_counted_value', 'count_source': kind, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
