"""召唤族（引号卡名 → 新单位入场）：形状层，调用 `spawn_ops` 原语落地。

本层只接**实测过、形状无歧义**的两条形状（整句锚定：形状句必须在牌文**末尾**结束）：

  ① `spawn_same_lane` —「将 N 个“X”加入**同一阵线**。」
     真实牌 3 张（卡号见测试 pin 清单；从卡池按卡名取，不手抄）：
       · `25th_infantry_regiment`「友方回合结束时，将 1 个“轻步兵”加入同一阵线。」
       · `bp43_armored_train`「无法攻击。友方回合结束时，将 1 个“轻步兵”加入同一阵线。」
       · `uusimaa_regiment`「友方“游击队员”对总部造成的伤害 +4。友方回合结束时，
         将 1 个“游击队员”加入同一阵线。」
     落点＝**来源单位所在阵线**的第一个空格（同阵线；不指定"相邻"）。

  ② `spawn_adjacent` —「将 N 个“X”加入（本单位）**相邻处**。」
     真实牌 1 张：`tupolev_tb3`「部署：将 2 个“伊-16 毛驴”加入本单位相邻处。」
     另有 `f4f4_wildcat`「**移至前线时**，将 1 个“F2A 水牛”加入相邻处。」——它由既有的
     `event_hooks.on_unit_moved`（移至前线派发点）在移动后调用本模板，落点＝被移动单位的相邻格。
     相邻口径**复用** `position_rules`（所有者裁定 R11：紧邻格、不跨空位），本层不另写。

## 明确**不接**（列名，宁可拒绝也不半编译）

  · `frozen_assets`「将 1 个“游击队员”加入 1 个友方单位相邻处。**使其具有闪击和收缴。**」
    ——第二个子句（授予两个关键词）没做；当前它已被 `grant_keyword` 半编译命中，
    本层若再接就会做成半编译 ⇒ **整条不接**。
  · `decisive_defense`「…将 1 个“第 6 山地团”加入**总部相邻处**，**使其成为攻击目标**。」
    ——落点是"总部相邻处"（不是单位相邻处）且要改攻击目标绑定 ⇒ 不接。
  · `depths_of_winter`「移除所有单位。将**等量**“轻步兵”加入同一阵线。」——数量是"等量"，
    需与上一句结果绑定（结果账本）⇒ 不接。
  · 所有「将 N 张“X”加入**手牌/手中**」——属既有 `add_named_to_hand`，不是入场。
  · 所有「将 N 个“X”加入**支援阵线**」——已由 `effect_lang.add_named_to_support` 接线
    （全库 48 张命中），本层不重复接、也不改它。
  · 「将 N 个“X”加入**战场**，若可能，加入前线」——已由 `effects_named_battlefield` 接线。
  · 「**转换为**“X”」类——属变形机制（改卡号），不是召唤新实例 ⇒ 不接。
  · `airdrop`「…**若前线没有单位**，将 2 个“第 2 伞兵旅”加入**前线**。」——含条件从句且落点
    是前线 ⇒ 本轮不接。

## 口径（未核实项写进返回值 `assumption`）

与 `spawn_ops.SPAWN_ASSUMPTION` 同源：按卡名取卡池第一个同名卡、不扣指挥点、不发 `deploy` 事件、
只记 `deployed_turn`＝当前回合、不消费随机。"加入"是否等同"部署"未核实。

本层只通过 `effect_registry.pattern` 注册，由 `discover()` 按文件名自动发现；
不 import 其它 effects_* 层，也不改任何既有文件。
"""
import re

from effect_registry import declare_priority, pattern
from spawn_ops import (NAME_AMBIGUITY_NOTE, SPAWN_ASSUMPTION, adjacent_free_index,
                       resolve_named_unit, same_lane_free_index, spawn_unit)

PRIORITY = ('spawn_same_lane', 'spawn_adjacent')

# 结算时机前缀（可选）——与既有层同口径
_PREFIX = r'(?:部署：|亡计：|指令：|揭示：|战吼：)?\s*'

# ①「将 N 个“X”加入同一阵线。」——`search` 定位形状句、**结尾锚定**在本句结束。
# 为什么不用 `re.match`：真牌在形状句之前还有触发头（「友方回合结束时，」）或另一句牌文
# （「无法攻击。」），整段 `fullmatch` 会把它们挡掉；而"结尾必须在本句结束"这条锚定仍然防住
# 「…加入同一阵线，抽 1 张牌。」这类多子句半编译。
_SAME_LANE_RE = re.compile(
    _PREFIX + r'将 *(?P<count>\d+) *个 *[“"](?P<name>[^”"]+)[”"]加入同一阵线\s*。?\s*$')
# ②「将 N 个“X”加入（本单位）相邻处。」
_ADJACENT_RE = re.compile(
    _PREFIX + r'将 *(?P<count>\d+) *个 *[“"](?P<name>[^”"]+)[”"]'
    r'加入 *(?:本单位)?相邻处\s*。?\s*$')

ASSUMPTION_SUFFIX = SPAWN_ASSUMPTION + '；' + NAME_AMBIGUITY_NOTE


def _source_for(actions, side, card_id):
    """取"来源单位"：优先事件主体（部署/移动的那个实例），否则取该方场上第一个单位。

    来源只用于**落点参照**（同阵线／相邻）；没有来源就没有落点依据（运行期拒绝）。
    """
    gs = actions.gs
    if card_id:
        # 触发路径可能把"当前实例"以实例号或卡号传进来（两种口径都见既有层）
        found = next((i for i in gs.all_instances()
                      if i.inst == card_id or i.card_id == card_id), None)
        if found is not None and found.owner == side:
            return found
    units = gs.players[side].units_on_board()
    return units[0] if units else None


def _plan(actions, side, source, mode, taken=()):
    """预检一个落点：返回 `{'ok','zone','slot'}`。**只读盘面，不造实例**。

    `taken` ＝本轮已经预定的格位（多张召唤时把它们排除，否则第二张会撞同一格）。
    来源不在场上（例如还在手牌）→ 没有落点依据，返回 `ok=False` 而不是抛错。
    """
    gs = actions.gs
    zone = source.zone
    from facts import ON_BOARD
    if zone not in ON_BOARD:
        return {'ok': False, 'reason': '来源单位不在场上（zone=%r）' % (zone,), 'zone': zone}
    cells = gs.players[side].lane(zone)
    if mode == 'same_lane':
        for index in range(len(cells)):
            if cells[index] is None and (zone, index) not in taken:
                return {'ok': True, 'zone': zone, 'slot': index}
        return {'ok': False, 'reason': '来源单位所在阵线已满', 'zone': zone}
    index = adjacent_free_index(gs, source)
    # 相邻口径只给"第一个可用紧邻格"；若该格已被本轮预定，再试另一侧
    if index is not None and (zone, index) not in taken:
        return {'ok': True, 'zone': zone, 'slot': index}
    try:
        position = cells.index(source)
    except ValueError:
        return {'ok': False, 'reason': '来源单位不在场上', 'zone': zone}
    for candidate in (position - 1, position + 1):
        if 0 <= candidate < len(cells) and cells[candidate] is None \
                and (zone, candidate) not in taken:
            return {'ok': True, 'zone': zone, 'slot': candidate}
    return {'ok': False,
            'reason': '来源单位的紧邻格都不可用（相邻＝紧邻格、不跨空位）',
            'zone': zone}


def _execute(actions, side, card_id, count, name, source, mode, on_full):
    """公共执行体：解析卡名 → 逐张预检 → 落位。任一预检失败按 `on_full` 处理。"""
    resolved = resolve_named_unit(actions.gs.facts, name)
    if not resolved.ok:
        return {'ok': False, 'reason': resolved.reason, 'card_name': name,
                'assumption': ASSUMPTION_SUFFIX}
    taken = []
    plans = []
    for _ in range(count):
        plan = _plan(actions, side, source, mode, taken=taken)
        if not plan.get('ok'):
            if on_full == 'stop':
                break
            return {'ok': False, 'reason': plan.get('reason'), 'card_name': name,
                    'card_id': resolved.card_id, 'placed': [], 'count': count,
                    'shortfall': count, 'assumption': ASSUMPTION_SUFFIX}
        plans.append(plan)
        taken.append((plan['zone'], plan['slot']))
    placed = []
    for plan in plans:
        result = spawn_unit(actions, side, resolved.card_id, zone=plan['zone'],
                            index=plan['slot'])
        if not result.get('ok'):
            return {'ok': False, 'reason': result.get('reason'), 'card_name': name,
                    'card_id': resolved.card_id, 'placed': placed, 'count': count,
                    'shortfall': count - len(placed), 'assumption': ASSUMPTION_SUFFIX}
        placed.append(result['inst'])
    return {'ok': bool(placed) if on_full == 'stop' else len(placed) == count,
            'card_name': name, 'card_id': resolved.card_id, 'count': count,
            'placed': placed, 'shortfall': count - len(placed),
            'assumption': ASSUMPTION_SUFFIX}


@pattern('spawn_same_lane')
def _spawn_same_lane(actions, side, text, card_id):
    """「将 N 个“X”加入同一阵线。」→ 放到来源单位**所在阵线**的空格。

    满员时按 `on_full='stop'`：能放几张放几张并如实回报 `shortfall`（牌文是"加入 N 个"，
    本层不挤掉既有单位；真实 3 张的 count 都是 1，所以这条路径只在人为场景触发）。
    """
    match = _SAME_LANE_RE.search(text or '')
    if not match:
        return None
    count, name = int(match.group('count')), match.group('name')
    if count <= 0:
        return None

    def run(actions_, side_, target=None, **kwargs):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法召唤单位'}
        source = target if target is not None else _source_for(actions_, side_, card_id)
        if source is None or getattr(source, 'owner', None) != side_:
            return {'ok': False, 'reason': '没有可参照阵线的来源单位', 'card_name': name,
                    'assumption': ASSUMPTION_SUFFIX}
        return _execute(actions_, side_, card_id, count, name, source, 'same_lane', 'stop')

    return {'name': 'spawn_same_lane', 'count': count, 'card_name': name, 'zone': 'same_lane',
            'run': run, 'requires_target': False,
            'assumption': ASSUMPTION_SUFFIX + '；落点＝来源单位所在阵线的空格（格位从小到大）'}


@pattern('spawn_adjacent')
def _spawn_adjacent(actions, side, text, card_id):
    """「将 N 个“X”加入（本单位）相邻处。」→ 放到来源单位的**紧邻空格**。

    满员时按 `on_full='refuse'`：牌文写死了"相邻处"，放不下就**整条拒绝、零状态改动**
    （不改落点、不挤掉既有单位）。
    """
    match = _ADJACENT_RE.search(text or '')
    if not match:
        return None
    count, name = int(match.group('count')), match.group('name')
    if count <= 0:
        return None

    def run(actions_, side_, target=None, **kwargs):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法召唤单位'}
        # 来源优先用 `target`（移至前线时由 event_hooks 传入被移动者）
        source = target if target is not None else _source_for(actions_, side_, card_id)
        if source is None or getattr(source, 'owner', None) != side_:
            return {'ok': False, 'reason': '没有可参照的相邻来源单位', 'card_name': name,
                    'assumption': ASSUMPTION_SUFFIX}
        return _execute(actions_, side_, card_id, count, name, source, 'adjacent', 'refuse')

    return {'name': 'spawn_adjacent', 'count': count, 'card_name': name, 'zone': 'adjacent',
            'run': run, 'requires_target': False,
            'assumption': ASSUMPTION_SUFFIX + '；落点＝来源单位的紧邻空格（position_rules R11）'}


declare_priority(PRIORITY)
