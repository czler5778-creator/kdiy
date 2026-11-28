"""召唤原语：按**卡名**造一个全新实例入场（单位生成／召唤的唯一入口）。

为什么需要（ITEM-0091 第 18 轮实测）
------------------------------------
effects 层此前**没有任何 `Instance(...)` 构造**——凡「将 1 个“X”加入同一阵线／相邻处」这类
牌文都无处落地。本模块把"按卡名造实例并落位"收成**一个**原语，供 `effects_spawn.py` 的模板调用；
落点计算**复用** `position_rules.py`（相邻口径的唯一读取点，所有者裁定 R11），不另写一套。

实例 id 约定（**查证后照抄**，不发明新格式）
--------------------------------------------
`state.GameState.new_instance(card_id, owner, zone)`：

    self._inst_counter += 1
    inst = Instance('%s#%d' % (card_id, self._inst_counter), card_id, owner, zone)

即实例号＝`<卡号>#<全局递增计数>`（`deck.load`／`scenario.build_state`／
`effect_lang._add_named`／`effects_named_battlefield._put` 全都走这一个入口）。本模块**只调用
`gs.new_instance`**，不自己拼字符串，也不碰 `_inst_counter`——这样实例号与既有路径同源、可回放。

口径（未核实项一律写进返回值 `assumption`，不当作已核实）
----------------------------------------------------------
  · **落点**由调用方给定：`zone` ＋（同阵线/相邻）`index`。不擅自改落点、不挤掉既有单位。
  · **不扣指挥点**：牌文没有花费字样（同池对照 Ki-61「花费…指挥点加入战场」显式写出花费）。
  · **不发 `deploy` 事件**：牌文用"加入"而非"部署"；与 `effect_lang.add_named_to_support`、
    `effects_named_battlefield` 同口径。是否触发"部署"能力未核实。
  · 记 `deployed_turn`＝当前回合（召唤失调口径，见 `movement.py`）。
  · 卡池里**没有**该卡名、或那张卡**不是单位** → 不生效并给理由（不猜）。
  · **前线独占**：目标为前线且对方已占线时 → 不生效并给理由（单一战线口径，
    见 `state.preferred_slots`；支援阵线不受此限）。
  · **不使用随机**：本模块不消费 `actions.rng`（调用序列固定），随机生成属另一族。

「若可能」类措辞的两种语义（调用方选）
--------------------------------------
  · `on_full='refuse'`（默认）：空位不足 → **整条拒绝、零状态改动**（最保守，用于牌文写死了落点）。
  · `on_full='stop'`：能放几张放几张、如实回报 `shortfall`（用于牌文含"若可能／直到已满"）。
两种都不挤掉既有单位、都不改落点。
"""
import dataclasses

import named_target
import position_rules
from actions import Mutation
from facts import FRONTLINE, ON_BOARD, SUPPORT
from state import frontline_joinable, preferred_slots

INSTANCE_ID_CONVENTION = 'gs.new_instance → Instance("<card_id>#<全局递增计数>")（state.GameState）'
SPAWN_ASSUMPTION = (
    '召唤＝按卡名在卡池解析**唯一**同名卡（按 NAMED-1：基础版优先、再取卡 id 字典序最小；'
    '规范见 docs/rules/ITEM-0091-牌文取牌口径.md），'
    '用 gs.new_instance 造全新实例并直接置入指定格位；不扣指挥点；不发 deploy 事件、'
    '只记 deployed_turn＝当前回合；不消费随机；"加入"是否等同"部署"未核实')
NAME_AMBIGUITY_NOTE = named_target.NOTE


@dataclasses.dataclass(frozen=True)
class SpawnRequest:
    """一次召唤请求的解析结果（`card_id` 为空表示卡池里没有该卡名）。"""

    ok: bool
    reason: str
    card_id: str = ''
    card_name: str = ''
    candidate_ids: tuple = ()


def resolve_named_unit(facts, card_name):
    """卡名 → 卡号。卡池里没有 → `ok=False`；有但不是单位 → `ok=False`（都不猜）。"""
    name = (card_name or '').strip()
    if not name:
        return SpawnRequest(False, '卡名为空', card_name=name)
    found = named_target.same_name_ids(facts, name)
    if not found:
        return SpawnRequest(False, '卡池里没有“%s”' % name, card_name=name)
    unit_ids = [cid for cid in found if facts.is_unit(cid)]
    if not unit_ids:
        return SpawnRequest(False, '“%s”不是单位，无法入场' % name, card_name=name,
                            candidate_ids=tuple(found))
    return SpawnRequest(True, '', card_id=unit_ids[0], card_name=name,
                        candidate_ids=tuple(unit_ids))


def _free_lane_index(player, zone, wanted):
    """在 `wanted` 里挑第一个真正的空格（**不覆盖**既有单位）。没有则 None。"""
    cells = position_rules.lane(player, zone)
    for index in wanted:
        if not (0 <= index < len(cells)):
            continue
        if cells[index] is None:
            return index
    return None


def adjacent_free_index(gs, source_inst, zone=None):
    """`source_inst` 的**紧邻空格**（复用 position_rules 的相邻口径：index−1 / index+1、不跨空位）。

    相邻**判定**复用 `position_rules.neighbor_instances`／`lane`；本函数只在此基础上找空格，
    不另写一套"相邻"定义（见 position_rules 的所有者裁定 R11）。
    """
    zone = zone or source_inst.zone
    player = gs.players[source_inst.owner]
    cells = position_rules.lane(player, zone)
    try:
        index = cells.index(source_inst)
    except ValueError:
        return None
    return _free_lane_index(player, zone, (index - 1, index + 1))


def same_lane_free_index(gs, source_inst, zone=None):
    """`source_inst` **所在阵线**的第一个空格（按格位从小到大）。"""
    zone = zone or source_inst.zone
    player = gs.players[source_inst.owner]
    cells = position_rules.lane(player, zone)
    return _free_lane_index(player, zone, tuple(range(len(cells))))


def spawn_unit(actions, side, card_id, zone=SUPPORT, index=None):
    """造一个 `card_id` 的全新实例并落位。

    返回 dict；失败为 `{'ok': False, 'reason': ...}` 且**零状态改动**。
    调用方须保证 `card_id` 存在且是单位（本函数仍会复核，避免误用）。
    """
    if actions is None or getattr(actions, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文，无法召唤单位'}
    gs = actions.gs
    if side not in gs.players:
        return {'ok': False, 'reason': '未知阵营：%r' % (side,)}
    if zone not in ON_BOARD:
        return {'ok': False, 'reason': '不是场上区：%r' % (zone,)}
    facts = gs.facts
    if card_id not in facts.catalog.cards:
        return {'ok': False, 'reason': '卡池里没有 %r' % (card_id,), 'card_id': card_id}
    if not facts.is_unit(card_id):
        return {'ok': False, 'reason': '“%s”不是单位，无法入场'
                % facts.get(card_id).get('name'), 'card_id': card_id}
    player = gs.players[side]
    cells = position_rules.lane(player, zone)
    # 前线独占：对方占线时本方**没有**可加入的前线格位（官方单一战线口径，
    # 见 `state.frontline_joinable`）。注意**己方已占线**不在拒绝之列：那时前线
    # 是本方的，复制/召唤仍可落到己方空格上。
    if zone == FRONTLINE and not frontline_joinable(gs, side):
        return {'ok': False, 'reason': '前线已被对方占据（同一时刻仅一方占线）',
                'card_id': card_id, 'zone': zone}
    usable = preferred_slots(gs, side, zone)
    if not usable:
        return {'ok': False, 'reason': '%s 已满员' % ('前线' if zone != SUPPORT else '支援阵线'),
                'card_id': card_id, 'zone': zone}
    if index is None:
        index = _free_lane_index(player, zone, tuple(usable))
        if index is None:
            return {'ok': False, 'reason': '%s 已满员' % ('前线' if zone != SUPPORT else '支援阵线'),
                    'card_id': card_id, 'zone': zone}
    elif not (0 <= index < len(cells)) or cells[index] is not None:
        return {'ok': False, 'reason': '%s 的第 %s 格不可用（越界或已被占用）'
                % (zone, index), 'card_id': card_id, 'zone': zone, 'index': index}
    inst = gs.new_instance(card_id, side, zone)     # ← 实例 id 约定见模块 docstring
    slot = player.place(inst, zone, index)
    if slot is None:                                # 复核后不可达；真出现就如实报错
        return {'ok': False, 'reason': '%s 在置入时已满，召唤失败' % zone,
                'card_id': card_id, 'zone': zone}
    inst.deployed_turn = gs.turn                    # 召唤失调口径
    actions.mutations.append(Mutation('spawn_unit', inst, by=side, card_id=card_id,
                                      zone=zone, slot=slot))
    gs.log.append(('spawn_unit', side, inst.inst, card_id, zone, slot))
    return {'ok': True, 'inst': inst.inst, 'card_id': card_id, 'zone': zone, 'slot': slot,
            'deployed_turn': inst.deployed_turn, 'assumption': SPAWN_ASSUMPTION}


def spawn_adjacent(actions, side, source_inst, card_id):
    """把 `card_id` 放到 `source_inst` 的**紧邻空格**（相邻口径复用 position_rules）。"""
    if actions is None or getattr(actions, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文，无法召唤单位'}
    gs = actions.gs
    if source_inst is None:
        return {'ok': False, 'reason': '没有可参照的相邻来源单位'}
    if source_inst.owner != side:
        return {'ok': False, 'reason': '来源单位不属于 %s' % side}
    index = adjacent_free_index(gs, source_inst)
    if index is None:
        return {'ok': False, 'reason': '来源单位两侧紧邻格都不可用（相邻＝紧邻格、不跨空位）',
                'card_id': card_id, 'zone': source_inst.zone}
    return spawn_unit(actions, side, card_id, zone=source_inst.zone, index=index)


def spawn_same_lane(actions, side, source_inst, card_id):
    """把 `card_id` 放到 `source_inst` **所在阵线**的第一个空格。"""
    if actions is None or getattr(actions, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文，无法召唤单位'}
    gs = actions.gs
    if source_inst is None:
        return {'ok': False, 'reason': '没有可参照的阵线来源单位'}
    if source_inst.owner != side:
        return {'ok': False, 'reason': '来源单位不属于 %s' % side}
    index = same_lane_free_index(gs, source_inst)
    if index is None:
        return {'ok': False, 'reason': '来源单位所在阵线已满',
                'card_id': card_id, 'zone': source_inst.zone}
    return spawn_unit(actions, side, card_id, zone=source_inst.zone, index=index)


def spawn_many(actions, side, card_id, count, *, placer, on_full='refuse'):
    """召唤 `count` 个：`placer(i)` 返回第 i 个的 `spawn_unit(...)` 结果。

    `on_full='refuse'`：**先全部预检**，任何一个放不下就整条拒绝、零状态改动（默认）。
    `on_full='stop'`：能放几个放几个，回报 `shortfall`（用于"若可能／直到已满"措辞）。

    预检与落位分两段：预检阶段只读盘面、不造实例，避免"放了一半才发现放不下"。
    """
    if actions is None or getattr(actions, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文，无法召唤单位'}
    if type(count) is not int or count <= 0:
        return {'ok': False, 'reason': '召唤数量必须是正整数（收到 %r）' % (count,)}
    if on_full not in ('refuse', 'stop'):
        return {'ok': False, 'reason': '未知的满员策略：%r' % (on_full,)}
    if on_full == 'refuse':
        # 预检：拿不到位置就一张都不放
        probe = [placer(i) for i in range(count)]
        blocked = [item for item in probe if not item.get('ok')]
        if blocked:
            return {'ok': False, 'reason': blocked[0].get('reason'),
                    'card_id': card_id, 'placed': [], 'assumption': SPAWN_ASSUMPTION}
        results = []
        for index in range(count):
            result = spawn_unit(actions, side, card_id,
                                zone=probe[index]['zone'], index=probe[index]['slot'])
            results.append(result)
        return {'ok': all(item.get('ok') for item in results), 'card_id': card_id,
                'count': count, 'placed': [item.get('inst') for item in results],
                'shortfall': 0, 'assumption': SPAWN_ASSUMPTION}
    results = []
    for index in range(count):
        result = placer(index)
        if not result.get('ok'):
            break
        results.append(result)
    return {'ok': bool(results), 'card_id': card_id, 'count': count,
            'placed': [item.get('inst') for item in results],
            'shortfall': count - len(results), 'assumption': SPAWN_ASSUMPTION}
