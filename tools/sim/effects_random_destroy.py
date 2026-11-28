"""随机消灭族（ITEM-0091，2026-10-15；**tier A 首切片**）。

**为什么先做这一族**：REAA ITEM-0011 交付包给出了逐卡客户端**语句级有序 op**，我方 438 缺口里
tier A（图序可判定）200 张。按 `tools/analysis/reaa_tier_a_workorder.py` 的施工清单挑出
「随机消灭」这一小簇——三张卡都命中 `DestroyCard`，且 `p47d25re` 另含 `GetRandomCard`＋
`EnumCompareCardLocation`（前线），与牌文逐字对应：

  · `high_altitude_bombing`「随机消灭 2 个敌方单位。」（指令，op：DestroyCard）
  · `p47d25re`「部署：随机消灭前线 1 个敌方单位。」（op：DestroyCard＋GetRandomCard＋阵线判定）
  · `little_cobra`「部署：随机消灭另 1 个友方单位。」（op：DestroyCard＋GetRandomCard）

**随机口径**：所有者裁定 **R2**（种子化 RNG，同种子可复现）——沿用 `random_ops.effect_rng`，
不用 `id()` 或系统随机，保证批量对局与回放可复现。

**整句锚定**（多一个子句、多一个限定词一律拒绝，绝不半编译）：
  `随机消灭 N 个敌方单位。` / `（部署：）随机消灭前线 N 个敌方单位。` / `（部署：）随机消灭另 N 个友方单位。`

**未核实（写进返回值 assumption）**：候选不足 N 个时**整条拒绝、零状态改动**——
「能消灭多少算多少」的读法没有来源，宁可拒绝也不执行半条。
"""
import re

from effect_registry import declare_priority, pattern
from random_ops import effect_rng

declare_priority(('random_destroy_multi',))

RANDOM_DESTROY_RE = re.compile(r'^(?:部署：)?随机消灭(?P<rest>[^。]+?)单位。?$')
REST_RE = re.compile(r'^(?P<exclude>另)?\s*(?P<zone>前线)?\s*(?P<count>\d+)\s*个\s*(?P<side>敌方|友方)$')

ASSUMPTION = ('候选不足 N 个时整条拒绝且零状态改动（"能消灭多少算多少"的读法无来源）；'
              '随机目标用引擎种子化 RNG（所有者裁定 R2），同种子可复现')


def _owner(side, spec_side):
    """牌文里的阵营词 → 实际归属方（side 是执行方）。"""
    if spec_side == '敌方':
        return 'opp' if side == 'self' else 'self'
    return side


@pattern('random_destroy_multi')
def _random_destroy(actions, side, text, card_id):
    """随机消灭 N 个（前线）敌方/友方单位；来源实例用于「另 1 个」的排除。"""
    match = RANDOM_DESTROY_RE.match((text or '').strip())
    if match is None:
        return None
    rest = REST_RE.match(match.group('rest').strip())
    if rest is None:
        return None
    count = int(rest.group('count'))
    if count < 1:
        return None
    spec = {'side': rest.group('side'), 'zone': rest.group('zone'),
            'exclude_source': bool(rest.group('exclude')), 'count': count}

    def run(actions_, side_, target=None, *, source=None, **_ignored):
        from damage import destroy_unit
        from facts import FRONTLINE

        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'spec': spec, 'destroyed': [],
                    'reason': '缺少对局上下文，无法随机消灭'}
        gs = actions_.gs
        owner = _owner(side_, spec['side'])
        pool = list(gs.players[owner].units_on_board())
        if spec['zone'] == '前线':
            pool = [inst for inst in pool if inst.zone == FRONTLINE]
        if spec['exclude_source'] and source is not None:
            pool = [inst for inst in pool if inst.inst != source.inst]
        base = {'spec': spec, 'owner': owner, 'candidates': len(pool),
                'assumption': ASSUMPTION}
        if len(pool) < count:
            return dict(base, ok=False, destroyed=[],
                        reason='候选不足（需要 %d 个，实际 %d 个）' % (count, len(pool)))
        rng = effect_rng(actions_)
        victims = rng.pick(sorted(pool, key=lambda inst: inst.inst), count)
        destroyed = []
        for victim in sorted(victims, key=lambda inst: inst.inst):
            if destroy_unit(actions_, victim, reason='random_destroy'):
                destroyed.append(victim.inst)
        return dict(base, ok=len(destroyed) == count, destroyed=destroyed,
                    requested=count, rng_calls=rng.calls)

    plan = {'name': 'random_destroy_multi', 'spec': spec, 'count': count, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
    if spec['exclude_source']:
        # 「另 1 个」需要来源实例才能把本单位排除在候选之外
        plan['requires_source'] = True
    return plan
