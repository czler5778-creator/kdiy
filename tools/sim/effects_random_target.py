"""随机选靶／随机分配层（ITEM-0091，2026-10-16；goal 第 8 批）。

**依据**：所有者裁定 **R2**（`artifacts/sim/owner-rulings-20261008/rulings.json`）——
「用引擎种子化 RNG，同种子可复现即可」。随机源统一走 `random_ops.effect_rng`（引擎 RNG，
随 `deck` 深拷贝 ⇒ 同种子同动作序列同结果），**不引入系统随机**。

本层补的是卡池里「**随机** + 既有原语」的一簇（全量分析里含「随机」的缺口 49 张中，
形状与本层同名的一簇）：

  · `327th_pathfinders_vet`「友方回合开始时，随机使 1 个敌方单位撤退。」  → `retreat_random_unit`
  · `matilda_mk_iv_vet`「友方回合开始时，随机压制 1 个敌方单位。」          → `suppress_random_unit`
  · `tbf1_avenger`「部署：随机消灭 1 个防御力不小于 5 的敌方单位。」         → `destroy_random_filtered`
  · `ijn_shinano`「造成等同于所有单位数的伤害，随机分配至所有敌方目标。」     → `damage_distribute_random`
  · `deluge`「增加 6 点防御力，随机分配至所有友方目标。」                  → `defense_distribute_random`

复用既有原语，不另写第二份语义：撤退＝`effect_lang._bounce(..., 'hand')`、压制＝`inst.pin(gs)`、
消灭＝`damage.destroy_unit`、随机分配＝`random_ops.split_damage_random`（本层只为"防御力分配"
补一个对称的 `split_defense_random`）。

**未核实（写进返回值 assumption）**：随机分配采用 `random_ops` 的"逐点均匀随机、目标清空后剩余不生效"；
随机选靶在**当前仍存活的候选**里均匀取一个，候选顺序先按实例名排序（保证同种子可复现）。
"""
import re

from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT
import random_ops

declare_priority(('retreat_random_unit', 'suppress_random_unit', 'destroy_random_filtered',
                  'damage_distribute_random', 'defense_distribute_random'))

# 触发前缀容忍：原文可能有「友方回合开始时，」「部署：」，掩码后是「〇〇〇，」——
# 与 `effects_copy` 同一写法（`_matches` 要求掩码后仍命中）。
MASKED_PREFIX = r'^(?:[^，。]{0,20}[，,]\s*|部署：|亡计：|指令：)?'
RETREAT_RE = re.compile(MASKED_PREFIX + r'随机使 *1 *个(?P<side>敌方|友方)?单位撤退。?$')
SUPPRESS_RE = re.compile(MASKED_PREFIX + r'随机(?P<kind>压制|抑制) *1 *个(?P<side>敌方|友方)?单位。?$')
DESTROY_RE = re.compile(MASKED_PREFIX + r'随机消灭 *1 *个(?P<rest>[^，。]{1,16}?)单位。?$')
DAMAGE_DIST_RE = re.compile(r'^造成等同于(?P<src>.+?)的伤害，随机分配至所有(?P<side>敌方|友方)目标。?$')
DEFENSE_DIST_RE = re.compile(r'^增加 *(?P<n>\d+) *点防御力，随机分配至所有(?P<side>敌方|友方)目标。?$')

# 计数来源（与 `effects_counted_value.COUNT_SOURCES` 同口径；「所有单位数」＝双方合计）
COUNT_SOURCES = {
    '友方单位数': 'self_units',
    '敌方单位数': 'opp_units',
    '友方比敌方多控制单位数量': 'unit_diff',
    '所有单位数': 'all_units',
}

ASSUMPTION = ('随机＝引擎种子化 RNG（裁定 R2），同种子可复现；分配按逐点均匀随机、'
              '目标清空后剩余点数不生效；候选顺序按实例名排序')


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _target_side(side, relative):
    """相对方 → 本局某方（None ＝ 任意）。"""
    if relative == '敌方':
        return _other(side)
    if relative == '友方':
        return side
    return None


def _candidates(actions, side, relative):
    gs = actions.gs
    wanted = _target_side(side, relative)
    sides = (wanted,) if wanted else ('self', 'opp')
    out = []
    for one in sides:
        out.extend(inst for inst in gs.players[one].units_on_board()
                   if inst.zone in (SUPPORT, FRONTLINE))
    return sorted(out, key=lambda inst: inst.inst)


def count_value(gs, side, kind):
    if kind == 'self_units':
        return len(gs.players[side].units_on_board())
    if kind == 'opp_units':
        return len(gs.players[_other(side)].units_on_board())
    if kind == 'unit_diff':
        return max(0, len(gs.players[side].units_on_board())
                   - len(gs.players[_other(side)].units_on_board()))
    if kind == 'all_units':
        return (len(gs.players['self'].units_on_board())
                + len(gs.players['opp'].units_on_board()))
    return None


@pattern('retreat_random_unit')
def _retreat_random_unit(actions, side, text, card_id):
    match = RETREAT_RE.match((text or '').strip())
    if match is None:
        return None
    relative = match.group('side')

    def run(actions_, side_, target=None, **_ignored):
        from effect_lang import _bounce
        pool = _candidates(actions_, side_, relative)
        if not pool:
            return {'ok': True, 'hits': [], 'note': '没有候选（零改动）', 'assumption': ASSUMPTION}
        picked = random_ops.effect_rng(actions_).choose(pool)
        result = _bounce(actions_, picked, 'hand')
        return dict(result, picked=picked.inst, picks=[picked.inst], side_relative=relative,
                    assumption=ASSUMPTION)

    return {'name': 'retreat_random_unit', 'run': run, 'requires_target': False,
            'side_relative': relative, 'assumption': ASSUMPTION}


@pattern('suppress_random_unit')
def _suppress_random_unit(actions, side, text, card_id):
    match = SUPPRESS_RE.match((text or '').strip())
    if match is None:
        return None
    kind, relative = match.group('kind'), match.group('side')

    def run(actions_, side_, target=None, **_ignored):
        from effect_lang import _apply_inhibit
        pool = _candidates(actions_, side_, relative)
        if not pool:
            return {'ok': True, 'hits': [], 'note': '没有候选（零改动）', 'assumption': ASSUMPTION}
        picked = random_ops.effect_rng(actions_).choose(pool)
        if kind == '压制':
            picked.pin(actions_.gs)
            result = {'ok': True}
        else:
            result = dict(_apply_inhibit(actions_, picked))
        return dict(result, kind=kind, picked=picked.inst, picks=[picked.inst],
                    side_relative=relative, assumption=ASSUMPTION)

    return {'name': 'suppress_random_unit', 'run': run, 'requires_target': False,
            'kind': kind, 'side_relative': relative, 'assumption': ASSUMPTION}


@pattern('destroy_random_filtered')
def _destroy_random_filtered(actions, side, text, card_id):
    match = DESTROY_RE.match((text or '').strip())
    if match is None:
        return None
    rest = match.group('rest').strip()
    relative = '敌方' if '敌方' in rest else ('友方' if '友方' in rest else None)
    threshold = None
    stat = None
    m = re.search(r'(防御力|攻击力)不小于 *(\d+)', rest)
    if m:
        stat, threshold = m.group(1), int(m.group(2))
    # 只认「（防御力/攻击力不小于 N 的）(敌方|友方)」这一种筛选；其余一律拒绝（不猜）
    allowed = rest
    for token in ('防御力不小于 %d' % threshold if threshold is not None else '',
                  '攻击力不小于 %d' % threshold if threshold is not None else '',
                  '敌方', '友方'):
        if token:
            allowed = allowed.replace(token, '')
    if allowed.strip() not in ('', '的'):
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import destroy_unit
        pool = _candidates(actions_, side_, relative)
        if threshold is not None:
            key = 'defense' if stat == '防御力' else 'attack'
            pool = [inst for inst in pool
                    if inst.current_stats(actions_.gs.facts, actions_.gs)[key] >= threshold]
        if not pool:
            return {'ok': True, 'hits': [], 'note': '没有候选（零改动）', 'assumption': ASSUMPTION}
        picked = random_ops.effect_rng(actions_).choose(pool)
        destroy_unit(actions_, picked, reason='随机消灭', killer=None)
        return {'ok': True, 'picked': picked.inst, 'picks': [picked.inst],
                'filter': {'side': relative, 'stat': stat, 'threshold': threshold},
                'assumption': ASSUMPTION}

    return {'name': 'destroy_random_filtered', 'run': run, 'requires_target': False,
            'filter': {'side': relative, 'stat': stat, 'threshold': threshold},
            'assumption': ASSUMPTION}


@pattern('damage_distribute_random')
def _damage_distribute_random(actions, side, text, card_id):
    match = DAMAGE_DIST_RE.match((text or '').strip())
    if match is None:
        return None
    kind = COUNT_SOURCES.get(match.group('src').strip())
    if kind is None:
        return None
    relative = match.group('side')

    def run(actions_, side_, target=None, **_ignored):
        if relative != '敌方':
            return {'ok': False, 'reason': '本层只接「随机分配至所有敌方目标」的伤害形式',
                    'assumption': ASSUMPTION}
        amount = count_value(actions_.gs, side_, kind)
        result = random_ops.split_damage_random(actions_, side_, amount)
        return dict(result, count_source=kind, side_relative=relative)

    return {'name': 'damage_distribute_random', 'count_source': kind, 'run': run,
            'requires_target': False, 'side_relative': relative, 'assumption': ASSUMPTION}


@pattern('defense_distribute_random')
def _defense_distribute_random(actions, side, text, card_id):
    match = DEFENSE_DIST_RE.match((text or '').strip())
    if match is None:
        return None
    amount, relative = int(match.group('n')), match.group('side')

    def run(actions_, side_, target=None, **_ignored):
        return random_ops.split_defense_random(actions_, side_, amount, side_relative=relative)

    return {'name': 'defense_distribute_random', 'value': amount, 'run': run,
            'requires_target': False, 'side_relative': relative, 'assumption': ASSUMPTION}
