"""**R54：随机目标池＝敌方单位 ∪ 敌方总部**（轮 254，workerC；共享任务 task-3）。

所有者裁定 **R54**（2026-10-20，原文见 `docs/rules/ITEM-0091-轮次提速作业法.md` 的裁定表）：
牌文写「随机对 1 个**敌方目标**造成 N 点伤害」时，「目标」**一律＝单位＋总部**；抽到总部时
**只造成伤害、不压制**。此前（轮 248）按"只选敌方单位"实现 ⇒ 目标池偏小、总部永远不会被随机到。

## 本模块只提供**原语**（不改任何既有层、不注册模板）

  · `plan_random_target(actions, side, include_hq=True)` —— 目标池**描述**（不消费 RNG）；
  · `choose_random_target(actions, side, include_hq=True)` —— 按引擎种子化 RNG 抽 1 个；
  · `apply_damage_to_random_target(actions, side, amount, suppress=False)` —— 抽到单位走
    `damage.damage_unit`、抽到总部走 `damage.damage_hq`；`suppress=True` 时对单位调
    `inst.pin(gs)`（压制），对总部**跳过压制并记日志**（R54）。

RNG 口径＝既有 `random_ops.effect_rng(actions)`：**优先 `actions.deck.rng`**（会话状态的一部分，
`SimulationSession._clone` 会连 deck 一起深拷贝 ⇒ 同种子同动作序列 ⇒ 同结果，裁定 R2），
没有 deck 时才退回挂在 `gs` 上的 `effect_rng`；候选顺序按实例名（`inst.inst`）排序、总部固定排最后，
因此**同种子回放逐字段一致**。

## 未核实（写进 assumption，不假装确定）

  · 总部在目标池里与单位**等权**（官方是否按单位数加权未核实）；
  · 压制被跳过时**不转移到其他目标**（R54 只说"只造成伤害、不压制"）；
  · 单位被这次伤害消灭时不再压制（已离场，压制无意义）；
  · 「目标」含总部的口径按 R54 只用于"随机对 1 个敌方目标"这类写法；带筛选词
    （「随机对 1 个敌方**单位**」）的写法**不含总部**，应走 `include_hq=False`。
"""
import random_ops

RULING = ('owner_ruling R54（2026-10-20）：「随机对 1 个敌方目标造成 N 点伤害」的目标池'
          '＝敌方单位 ∪ 敌方总部；抽到总部只造成伤害、不压制；「目标」一律＝单位＋总部')
ASSUMPTION = ('总部与单位等权、压制跳过不转移、被消灭的单位不再压制；'
              'RNG＝random_ops.effect_rng（优先 actions.deck.rng，裁定 R2）；'
              '候选顺序＝实例名排序、总部固定最后')
UNIT = 'unit'
HQ = 'hq'


def opponent_of(side):
    return 'opp' if side == 'self' else 'self'


def _rng_name(actions):
    """如实标出本次用的是哪个随机源（便于复盘与测试断言）。"""
    deck = getattr(actions, 'deck', None)
    return 'actions.deck.rng' if getattr(deck, 'rng', None) is not None else 'gs.effect_rng'


def target_pool(actions, side, include_hq=True):
    """敌方目标池：单位（按实例名排序）＋（可选）敌方总部，总部**固定最后**。"""
    if actions is None or getattr(actions, 'gs', None) is None:
        return []
    opponent = opponent_of(side)
    if opponent not in actions.gs.players:
        return []
    pool = []
    for inst in random_ops.enemy_targets(actions, side):
        pool.append({'kind': UNIT, 'inst': inst.inst, 'card_id': inst.card_id,
                     'target': inst, 'side': opponent})
    if include_hq:
        pool.append({'kind': HQ, 'inst': None, 'card_id': None, 'target': None,
                     'side': opponent})
    return pool


def plan_random_target(actions, side, include_hq=True):
    """目标池**描述**（纯读数、不消耗 RNG）：谁在池里、池多大、随机源是什么。"""
    pool = target_pool(actions, side, include_hq=include_hq)
    unit_count = len([row for row in pool if row['kind'] == UNIT])
    return {'ok': True, 'side': opponent_of(side), 'include_hq': bool(include_hq),
            'size': len(pool), 'unit_count': unit_count,
            'hq_included': any(row['kind'] == HQ for row in pool),
            'pool': [{'kind': row['kind'], 'inst': row['inst'],
                      'card_id': row['card_id'], 'side': row['side']} for row in pool],
            'rng': _rng_name(actions), 'ruling': RULING, 'assumption': ASSUMPTION}


def choose_random_target(actions, side, include_hq=True):
    """按引擎种子化 RNG 抽 1 个目标；池空 ⇒ `picked=None`（零改动）。"""
    plan = plan_random_target(actions, side, include_hq=include_hq)
    if not plan['size']:
        return {'ok': True, 'picked': None, 'plan': plan, 'ruling': RULING,
                'assumption': ASSUMPTION}
    pool = target_pool(actions, side, include_hq=include_hq)
    picked = random_ops.effect_rng(actions).choose(pool)
    return {'ok': True, 'picked': picked, 'plan': plan, 'ruling': RULING,
            'assumption': ASSUMPTION}


def apply_damage_to_random_target(actions, side, amount, suppress=False,
                                  source='随机目标伤害', include_hq=True):
    """R54 落地：随机 1 个敌方目标（单位∪总部）受到 `amount` 点伤害；可选压制。

    返回可观察读数：`kind`／`inst`／`card_id`／`dealt`（实际伤害或总部失去的防御力）／
    `suppressed`（是否真的压制了）／`suppress_skipped`（抽到总部而跳过压制，R54）／
    `destroyed`／`picks`（证据：抽到了什么）／`pool_size`／`unit_count`／`hq_included`／`rng`。
    """
    from damage import damage_hq, damage_unit

    if actions is None or getattr(actions, 'gs', None) is None:
        return {'ok': False, 'reason': '缺少对局上下文，无法结算随机目标伤害',
                'ruling': RULING, 'assumption': ASSUMPTION}
    amount = int(amount or 0)
    if amount <= 0:
        return {'ok': False, 'reason': '伤害量必须为正（0/负不做随机、零改动）',
                'amount': amount, 'ruling': RULING, 'assumption': ASSUMPTION}
    chosen = choose_random_target(actions, side, include_hq=include_hq)
    picked = chosen['picked']
    plan = chosen['plan']
    base = {'actor': side, 'target_side': plan['side'], 'amount': amount,
            'pool_size': plan['size'], 'unit_count': plan['unit_count'],
            'hq_included': plan['hq_included'], 'rng': plan['rng'],
            'ruling': RULING, 'assumption': ASSUMPTION}
    if picked is None:
        return dict(base, ok=True, hits=[], picks=[], kind=None, dealt=0,
                    suppressed=False, suppress_skipped=False, destroyed=False,
                    note='敌方没有目标（零改动）')
    gs = actions.gs
    if picked['kind'] == HQ:
        # R54：抽到总部 ⇒ 只造成伤害、**不压制**（并记日志，便于复盘"压制被跳过"）
        dealt = damage_hq(actions, picked['side'], amount, source=source)
        gs.log.append(('random_target_hq', side, picked['side'], amount, dealt))
        if suppress:
            gs.log.append(('random_target_hq_suppress_skipped', side, picked['side'], amount))
        return dict(base, ok=True, kind=HQ, inst=None, card_id=None,
                    dealt=dealt, picks=['hq'], suppressed=False,
                    suppress_skipped=bool(suppress), destroyed=False)
    inst = picked['target']
    from facts import FRONTLINE, SUPPORT
    on_board = getattr(inst, 'zone', None) in (SUPPORT, FRONTLINE)
    dealt = damage_unit(actions, inst, amount, source=source)
    still_on_board = getattr(inst, 'zone', None) in (SUPPORT, FRONTLINE)
    destroyed = on_board and not still_on_board
    suppressed = False
    suppress_skipped = False
    if suppress:
        if still_on_board:
            inst.pin(gs)
            suppressed = bool(getattr(inst, 'suppressed', False))
            gs.log.append(('random_target_suppressed', side, inst.inst))
        else:
            # 已被这次伤害消灭 ⇒ 压制无意义（不转移，R54 未涉及）
            suppress_skipped = True
            gs.log.append(('random_target_suppress_skipped_dead', side, inst.inst))
    gs.log.append(('random_target_unit', side, inst.inst, amount, dealt, destroyed))
    return dict(base, ok=True, kind=UNIT, inst=inst.inst, card_id=inst.card_id,
                dealt=dealt, picks=[inst.inst], suppressed=suppressed,
                suppress_skipped=suppress_skipped, destroyed=destroyed)
