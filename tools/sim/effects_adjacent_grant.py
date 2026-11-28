"""被授予的**相邻光环**（W-02 余量，轮 142）：`support_column`。

`support_column`「使 1 个单位获得：“相邻陆军具有 +1 攻击力和 -1 行动花费。”」
—— 这是"被授予的**相邻**光环"：光环来源是**被授予的那个单位**，作用对象是它的**相邻陆军**
（同一阵线相邻格；陆军＝坦克/步兵/炮兵，不含空军）。

轮 34 曾把 `auras` 切到 grant-aware 以图看见被授予的光环，但那条路径**回退**了（见 auras.py 注释）；
轮 121 的 W-02 核对把它登记为"缺相邻光环消费者"。本层补这个消费者：不改 `auras` 的既有规格契约，
而是在**读取时**按"目标实例的相邻来源是否持有该授予片段"累加。

口径（assumption，未核实项不猜）：
  · 相邻＝同一阵线紧邻格（index ±1，与既有 `adjacent` 计数同一口径）；
  · "陆军"＝type ∈ {tank, infantry, artillery}（空军 `aircraft` 不计）；
  · 光环**不作用于来源自身**（"相邻"=别人）；双方单位都可成为来源（按牌文"相邻陆军"无限定）。
"""
import re

PLAN_RE = re.compile(
    r'^相邻陆军具有\s*\+\s*(?P<a>\d+)\s*攻击力和\s*-\s*(?P<m>\d+)\s*(?:行动)?花费。?$')

LAND_TYPES = ('tank', 'infantry', 'artillery')

ASSUMPTION = ('相邻＝同一阵线紧邻格（index ±1，与既有 adjacent 计数同口径）；陆军＝tank/infantry/artillery；'
              '光环不作用于来源自身；双方单位都可作为来源（牌文"相邻陆军"无限定，未核实）')


def plan_inner(text):
    """识别「相邻陆军具有 +A 攻击力和 -M 行动花费」这一被授予光环；其余返回 None。"""
    match = PLAN_RE.match((text or '').strip())
    if match is None:
        return None
    return {'kind': 'adjacent_aura', 'attack': int(match.group('a')),
            'op_cost': -int(match.group('m')), 'assumption': ASSUMPTION,
            'consumers': ['auras.attack_delta／op_cost_delta（读取时累加相邻授予光环）',
                          'effects_adjacent_grant.grants']}


def _plan_for(facts, inst):
    for fragment in (getattr(inst, 'granted_ability_text', None) or []):
        plan = plan_inner(fragment)
        if plan is not None:
            return plan
    return None


def grants(gs, inst):
    """目标实例从**相邻来源**获得的被授予光环计划列表（去重按来源实例）。"""
    if gs is None or inst is None:
        return []
    zone = getattr(inst, 'zone', None)
    if zone not in ('support', 'frontline'):
        return []
    player = gs.players.get(getattr(inst, 'owner', None))
    if player is None:
        return []
    lane = player.lane(zone)
    if inst not in lane:
        return []
    index = lane.index(inst)
    found = []
    for neighbor_index in (index - 1, index + 1):
        if not 0 <= neighbor_index < len(lane):
            continue
        neighbor = lane[neighbor_index]
        if neighbor is None or neighbor is inst:
            continue
        if (gs.facts.get(neighbor.card_id).get('type') or '') not in LAND_TYPES:
            continue
        plan = _plan_for(gs.facts, neighbor)
        if plan is not None:
            found.append((neighbor, plan))
    return found


def attack_bonus(gs, inst):
    return sum(plan['attack'] for _source, plan in grants(gs, inst))


def op_cost_bonus(gs, inst):
    return sum(plan['op_cost'] for _source, plan in grants(gs, inst))
