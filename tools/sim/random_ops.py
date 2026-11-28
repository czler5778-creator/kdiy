"""效果层的**随机源**与「随机分配伤害」原语。

依据：**所有者裁定 R2（2026-10-08）**原话「用引擎种子化 RNG，同种子可复现即可」
（`basis_kind=owner_ruling_official`，见 `artifacts/sim/owner-rulings-20261008/rulings.json`）。

**确定性来源**：优先用 `actions.deck.rng`（引擎 RNG，属于会话状态的一部分，
`SimulationSession._clone` 会连同 `deck` 一起深拷贝 ⇒ 同种子、同动作序列 ⇒ 同结果）。
没有 deck 时退回到挂在 `gs` 上的 `effect_rng`（同样随状态深拷贝）——
**不使用 `id()` 或系统随机**，否则批量对局与回放会不可复现。

**假设（未核实、写进结果）**：`随机分配至所有敌方目标` 的分配算法未由裁定给出算法细节，
本层按最直白的读法实现：把 N 点伤害**逐点**分配给"当前仍存活的敌方目标"里**均匀随机**的一个；
目标全部被消灭后剩余点数不再生效（不转移、不溢出到总部）。
"""

from randomness import Rng

ASSUMPTION = ('逐点均匀随机分配给当前仍存活的敌方目标；目标清空后剩余点数不生效（算法细节未核实）')


def effect_rng(actions):
    """取本局的随机源（可复现）。"""
    deck = getattr(actions, 'deck', None)
    rng = getattr(deck, 'rng', None)
    if rng is not None:
        return rng
    gs = actions.gs
    if getattr(gs, 'effect_rng', None) is None:
        gs.effect_rng = Rng(0)
    return gs.effect_rng


def enemy_targets(actions, side):
    """该方的敌方目标（按实例名排序，保证候选顺序确定）。"""
    opponent = 'opp' if side == 'self' else 'self'
    units = list(actions.gs.players[opponent].units_on_board())
    # 轮 334：`royal_scots`「本单位在手中或场上时，始终是随机效果的目标」——强制并入候选。
    try:
        import residual_family_e as _rfe_pick
        units = _rfe_pick.on_random_target_pick(actions, side, units)
    except Exception:                                # noqa: BLE001
        pass
    return sorted(units, key=lambda inst: inst.inst)


def split_defense_random(actions, side, amount, side_relative='友方'):
    """把 `amount` 点**防御力**随机分配至（友方/敌方）目标；与伤害分配同一口径。

    goal 第 8 批：`deluge`「增加 6 点防御力，随机分配至所有友方目标。」需要这个对称原语；
    逐点分配、目标清空后剩余不生效（与 `split_damage_random` 的假设一致）。
    """
    from facts import SUPPORT, FRONTLINE

    wanted = side if side_relative == '友方' else ('opp' if side == 'self' else 'self')
    rng = effect_rng(actions)
    remaining = int(amount)
    landed = {}
    sequence = []
    while remaining > 0:
        alive = [inst for inst in sorted(actions.gs.players[wanted].units_on_board(),
                                         key=lambda inst: inst.inst)
                 if inst.zone in (SUPPORT, FRONTLINE)]
        if not alive:
            break
        target = rng.choose(alive)
        target.defense_delta += 1
        landed[target.inst] = landed.get(target.inst, 0) + 1
        sequence.append(target.inst)
        remaining -= 1
    return {'ok': True, 'defense': int(amount), 'assigned': int(amount) - remaining,
            'unassigned': remaining, 'landed': landed, 'sequence': sequence,
            'side_relative': side_relative, 'assumption': ASSUMPTION,
            'basis': 'owner_ruling_official（2026-10-08）：随机用引擎种子化 RNG，同种子可复现'}


def split_damage_random(actions, side, amount, source='随机分配'):
    """把 `amount` 点伤害**逐点独立随机**分配到「敌方单位＋敌方总部」。

    所有者 R65（2026-10-22，与 R54 一致）：每一点独立随机、可重复命中；"目标"始终＝单位＋总部；
    抽到总部只造成伤害、不压制。返回逐点落点读数（单位记实例名，总部记 `'hq'`）。
    """
    from damage import damage_unit, damage_hq
    from facts import SUPPORT, FRONTLINE

    rng = effect_rng(actions)
    opponent = 'opp' if side == 'self' else 'self'
    remaining = int(amount)
    landed = {}
    sequence = []
    while remaining > 0:
        alive = [inst for inst in enemy_targets(actions, side)
                 if inst.zone in (SUPPORT, FRONTLINE)]
        candidates = list(alive) + ['hq']
        target = rng.choose(candidates)
        if target == 'hq':
            damage_hq(actions, opponent, 1, source=source)
            landed['hq'] = landed.get('hq', 0) + 1
            sequence.append('hq')
        else:
            damage_unit(actions, target, 1, source=source)
            landed[target.inst] = landed.get(target.inst, 0) + 1
            sequence.append(target.inst)
        remaining -= 1
    return {'ok': True, 'damage': int(amount), 'assigned': int(amount) - remaining,
            'unassigned': remaining, 'landed': landed, 'sequence': sequence,
            'assumption': ASSUMPTION,
            'basis': 'owner_ruling R65（2026-10-22）：逐点独立随机；目标＝单位+总部；总部只伤害不压制'}

