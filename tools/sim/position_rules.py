"""相邻判定（**唯一读取点**）。依据＝所有者裁定 R11（2026-10-08）：

  「同一阵线左右紧邻的单位，不跨空位」

即：`adjacent` ＝ 同一阵线里 **紧邻格**（index−1 / index+1）**且该格有单位**；
**不**跳过空位去找下一个单位，也**不**跨阵线。

依据来源＝所有者裁定（视为官方，`owner_ruling_official`），见
`artifacts/sim/owner-rulings-20261008/rulings.json` 的 R11。
"""

SUPPORT = 'support'
FRONTLINE = 'frontline'


def lane(player, zone):
    """该方某阵线的格子列表（含 None 空位）。"""
    return player.lane(zone)


def neighbor_instances(gs, inst, zone=None):
    """返回 `inst` 的**紧邻**单位实例（左右各一个，空位即止）。"""
    zone = zone or inst.zone
    player = gs.players[inst.owner]
    cells = lane(player, zone)
    try:
        index = cells.index(inst)
    except ValueError:
        return []
    out = []
    for offset in (-1, 1):
        position = index + offset
        if 0 <= position < len(cells) and cells[position] is not None:
            out.append(cells[position])
    return out


def adjacent(gs, inst, other):
    """`other` 是否与 `inst` 紧邻（同阵线、紧邻格、不跨空位）。"""
    if other is inst or other.zone != inst.zone or other.owner != inst.owner:
        return False
    return other in neighbor_instances(gs, inst)


def adjacent_count(gs, inst):
    """紧邻单位数（供「每有 1 个相邻单位」类缩放使用）。"""
    return len(neighbor_instances(gs, inst))
