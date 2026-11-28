# -*- coding: utf-8 -*-
"""**编译模板层**：11 张「本回合／时限持续效果」（task-40，共享任务板）。

本轮起改走**编译尺**：本模块只补 `@pattern` 模板，让这 11 张卡的**整卡文本**能编译出
plans（`compile_all` 非空）且 `semantics_complete` 为 True；**不接执行观察者、不 play 牌、不改共享文件**。
结算登记复用既有口径：`timed_restriction.add_to`（有明确「直到…」时限的 5 张）＋ 本层账本
`gs.turnmod_marks`（「本回合」类；不叠加、只刷新，`expire_turnmod_marks` 回收）。

## 匹配口径（为什么用"整卡文本"而不是宽正则）

这 11 张牌此前 `compile_all(text) == []`（无任何模板命中），牌文形状彼此差异大
（部署触发／攻击触发／死亡触发／行动计数／时限限制），宽正则会互相吞卡。因此每个模板
**只认自己那张卡的整卡文本**：期望文本在**首次调用时从卡池读**（`facts.CardFacts()` 单例缓存，
代码不手抄牌面），并同时接受 `effect_lang.mask_trigger_clauses` 产出的**掩码形态**
（`_matches` 要求"原文∧掩码"都要命中；实测 `out_of_the_sun`／`35th_rifle_regiment` 会被掩码）。
⇒ 天然**不可能抢别的卡的模板**（文本逐字相等）。

## 11 张卡 → 模板名

  | 卡 | 模板 | 时限口径 |
  | -- | ---- | -------- |
  | `provence_landing`「本回合，友方单位部署时，移至前线。」 | `turnmod_deploy_move_to_frontline` | this_turn |
  | `overrun`「本回合，陆军攻击时，造成等同于其防御力的伤害。」 | `turnmod_land_attack_damage_by_defense` | this_turn |
  | `claim_objective`「本回合，单位行动每花费过 1 个指挥点，使所有友方单位获得一次 +1 攻击力。」 | `turnmod_cp_spent_scaled_attack` | this_turn |
  | `for_the_emperor`「使所有友方日本单位具有 +1 攻击力和 -1 行动花费，直到回合结束。」 | `turnmod_japan_attack_and_op_cost` | until_turn_end |
  | `rush_production`「本回合，友方德国单位部署时，使其获得 +2-1。」 | `turnmod_german_deploy_buff` | this_turn |
  | `do_or_die`「本回合，友方单位被消灭时，将 1 张“爆破”和 1 张“生产”加入手中。」 | `turnmod_friendly_death_add_named_pair` | this_turn |
  | `desert_raid`「所有单位造成的对战伤害为 1，直到下个友方回合开始。」 | `turnmod_combat_damage_set_one` | next_friendly_turn_start |
  | `snowstorm`「使所有单位的行动花费为 4，直到下个友方回合开始。」 | `turnmod_op_cost_set_four` | next_friendly_turn_start |
  | `out_of_the_sun`「使所有友方空军获得 -1 行动花费。若本回合使用过晴天牌，使其获得 +2 攻击力。」 | `turnmod_air_op_cost_then_sunny_attack` | 牌文未写 |
  | `grim_day`「直到下个友方回合开始，敌方指向或攻击友方单位时，+2 花费。」 | `turnmod_enemy_targeting_surcharge` | next_friendly_turn_start |
  | `35th_rifle_regiment`「若有友方单位被消灭，部署花费为 0，直到回合结束。」 | `turnmod_deploy_cost_zero_after_death` | until_turn_end |

## 边界（assumption）

  · 本层**只做编译登记**：`run` 把"这张卡的持续效果已登记"写进账本并**如实返回已登记的标记，
    不重写结算**——真正的数值消费点（战斗伤害／行动花费／部署落点／指向加费…）仍由各自既有层读；
    为避免与既有消费者误撞，本层所有 flag/amount 键一律加前缀 `turnmod_`。
  · `timed_restriction` 的生效窗口语义是"**登记回合之后**的目标方回合"（`_in_window`），与本批
    「本回合／直到回合结束」不同 ⇒ 有明确时限的 5 张只借用它的**登记/日志**通道，窗口判定由
    本层 `expire_turnmod_marks`（按登记回合比较）负责，返回值里如实标注 `window="ledger_only"`。
  · 同一张卡同方同回合重复登记 ⇒ **刷新**（不叠加），与项目"本回合标记不叠加只刷新"同口径。
"""
import re

from effect_registry import declare_priority, pattern

TEMPLATE_NAMES = (
    'turnmod_deploy_move_to_frontline',
    'turnmod_land_attack_damage_by_defense',
    'turnmod_cp_spent_scaled_attack',
    'turnmod_japan_attack_and_op_cost',
    'turnmod_german_deploy_buff',
    'turnmod_friendly_death_add_named_pair',
    'turnmod_combat_damage_set_one',
    'turnmod_op_cost_set_four',
    'turnmod_air_op_cost_then_sunny_attack',
    'turnmod_enemy_targeting_surcharge',
    'turnmod_deploy_cost_zero_after_death',
)
declare_priority(TEMPLATE_NAMES)

ASSUMPTION = (
    '本层只补**编译模板**（让整卡文本能编译、semantics_complete 为真），不接执行观察者、不 play 牌；'
    '匹配＝与卡池牌文逐字相等（或其在 mask_trigger_clauses 下的掩码形态），因此不会命中别的卡；'
    'run 只做"持续效果已登记"的账本登记（gs.turnmod_marks；有明确「直到…」时限的 5 张另抄送 '
    'timed_restriction.add_to 的登记/日志通道），所有键加 turnmod_ 前缀以免被既有消费者误读；'
    '同卡同方同回合重复登记＝刷新不叠加；数值消费点仍在各既有层（本层不重写结算）')

# (卡号, 模板名, 时限, 标记, 作用方, 条件)
SPECS = (
    {'card_id': 'provence_landing',
     'name': 'turnmod_deploy_move_to_frontline',
     'duration': 'this_turn', 'target_sides': 'self',
     'marks': {'turnmod_deploy_move_to_frontline': 1},
     'condition': '友方单位部署时'},
    {'card_id': 'overrun',
     'name': 'turnmod_land_attack_damage_by_defense',
     'duration': 'this_turn', 'target_sides': 'both',
     'marks': {'turnmod_land_attack_damage_by_defense': 1},
     'condition': '陆军攻击时'},
    {'card_id': 'claim_objective',
     'name': 'turnmod_cp_spent_scaled_attack',
     'duration': 'this_turn', 'target_sides': 'self',
     'marks': {'turnmod_cp_spent_scaled_attack': 1},
     'condition': '单位行动每花费过 1 个指挥点'},
    {'card_id': 'for_the_emperor',
     'name': 'turnmod_japan_attack_and_op_cost',
     'duration': 'until_turn_end', 'target_sides': 'self',
     'marks': {'turnmod_japan_attack': 1, 'turnmod_japan_op_cost': -1},
     'condition': '友方日本单位'},
    {'card_id': 'rush_production',
     'name': 'turnmod_german_deploy_buff',
     'duration': 'this_turn', 'target_sides': 'self',
     'marks': {'turnmod_german_deploy_attack': 2, 'turnmod_german_deploy_defense': -1},
     'condition': '友方德国单位部署时'},
    {'card_id': 'do_or_die',
     'name': 'turnmod_friendly_death_add_named_pair',
     'duration': 'this_turn', 'target_sides': 'self',
     'marks': {'turnmod_friendly_death_named_pair': 1},
     'condition': '友方单位被消灭时', 'named': ('爆破', '生产')},
    {'card_id': 'desert_raid',
     'name': 'turnmod_combat_damage_set_one',
     'duration': 'next_friendly_turn_start', 'target_sides': 'both',
     'marks': {'turnmod_combat_damage_set': 1},
     'condition': None},
    {'card_id': 'snowstorm',
     'name': 'turnmod_op_cost_set_four',
     'duration': 'next_friendly_turn_start', 'target_sides': 'both',
     'marks': {'turnmod_op_cost_set': 4},
     'condition': None},
    {'card_id': 'out_of_the_sun',
     'name': 'turnmod_air_op_cost_then_sunny_attack',
     'duration': 'unspecified', 'target_sides': 'self',
     'marks': {'turnmod_air_op_cost': -1, 'turnmod_sunny_attack_bonus': 2},
     'condition': '若本回合使用过晴天牌'},
    {'card_id': 'grim_day',
     'name': 'turnmod_enemy_targeting_surcharge',
     'duration': 'next_friendly_turn_start', 'target_sides': 'opp',
     'marks': {'turnmod_targeting_surcharge': 2},
     'condition': '敌方指向或攻击友方单位时'},
    {'card_id': '35th_rifle_regiment',
     'name': 'turnmod_deploy_cost_zero_after_death',
     'duration': 'until_turn_end', 'target_sides': 'self',
     'marks': {'turnmod_deploy_cost_zero': 1},
     'condition': '若有友方单位被消灭'},
)
# 有明确「直到…」时限、可抄送 timed_restriction 登记通道的卡
_TIMED_CARDS = frozenset({'for_the_emperor', 'desert_raid', 'snowstorm', 'grim_day',
                          '35th_rifle_regiment'})

_FACTS = None
_ACCEPTED = {}


def _facts():
    """卡池单例（只在首次解析牌文时构造一次；run 路径一律用 actions.gs.facts）。"""
    global _FACTS
    if _FACTS is None:
        from facts import CardFacts
        _FACTS = CardFacts()
    return _FACTS


def _accepted(card_id):
    """该卡可接受的**整卡文本集合**＝原文 ∪ 掩码形态（`_matches` 要求两种形态都命中）。"""
    if card_id not in _ACCEPTED:
        import effect_lang
        raw = (_facts().get(card_id)['effect'] or '').strip()
        masked = effect_lang.mask_trigger_clauses(raw).strip()
        _ACCEPTED[card_id] = frozenset(form for form in (raw, masked) if form)
    return _ACCEPTED[card_id]


def _register(actions, side, spec):
    """登记持续效果标记：本层账本＋（有明确时限的）`timed_restriction` 登记通道。"""
    gs = actions.gs
    store = getattr(gs, 'turnmod_marks', None)
    if store is None:
        store = []
        gs.turnmod_marks = store
    turn = getattr(gs, 'turn', 0)
    # 「不叠加、只刷新」：同卡同方同回合重复登记 ⇒ 覆盖旧条目
    refreshed = False
    for row in list(store):
        if (row.get('card_id') == spec['card_id'] and row.get('side') == side
                and row.get('turn') == turn):
            store.remove(row)
            refreshed = True
    entry = {'card_id': spec['card_id'], 'template': spec['name'], 'side': side,
             'turn': turn, 'duration': spec.get('duration'),
             'marks': dict(spec.get('marks') or {}),
             'condition': spec.get('condition'), 'window': 'ledger_only',
             'assumption': ASSUMPTION}
    store.append(entry)
    timed = None
    if spec['card_id'] in _TIMED_CARDS:
        import timed_restriction
        sides = ('self', 'opp') if spec.get('target_sides') == 'both' else (
            (side,) if spec.get('target_sides') == 'self'
            else ('opp' if side == 'self' else 'self',))
        timed = []
        for target_side in sides:
            timed.append(timed_restriction.add_to(
                actions, target_side, {},
                {key: value for key, value in (spec.get('marks') or {}).items()
                 if isinstance(value, int)}))
    gs.log.append(('turnmod_register', spec['card_id'], side, turn, refreshed))
    return entry, refreshed, timed


def _run(actions, side, spec):
    gs = getattr(actions, 'gs', None) if actions is not None else None
    if gs is None:
        return {'ok': False, 'reason': '缺少对局上下文（actions.gs）',
                'template': spec['name'], 'assumption': ASSUMPTION}
    entry, refreshed, timed = _register(actions, side, spec)
    return {'ok': True, 'card_id': spec['card_id'], 'template': spec['name'],
            'kind': 'turn_modifier', 'duration': spec.get('duration'),
            'marks': dict(spec.get('marks') or {}),
            'condition': spec.get('condition'), 'named': list(spec.get('named') or ()),
            'target_sides': spec.get('target_sides'), 'refreshed': refreshed,
            'ledger': 'gs.turnmod_marks', 'ledger_size': len(gs.turnmod_marks),
            'timed_registered': bool(timed), 'timed_entries': len(timed or ()),
            'window': 'ledger_only', 'assumption': ASSUMPTION}


def expire_turnmod_marks(gs):
    """回收过期的本回合标记（Lead 在回合结束/开始点调用；返回回收明细）。"""
    if gs is None:
        return []
    store = getattr(gs, 'turnmod_marks', None) or []
    current = getattr(gs, 'turn', 0)
    expired = []
    for row in list(store):
        if row.get('duration') == 'until_next_friendly_turn_start':
            stale = row.get('turn') is not None and row.get('turn') < current
        elif row.get('duration') == 'unspecified':
            stale = False
        else:                              # this_turn / until_turn_end：登记回合结束即过期
            stale = row.get('turn') is not None and row.get('turn') < current
        if stale:
            store.remove(row)
            expired.append({'card_id': row.get('card_id'), 'side': row.get('side'),
                            'turn': row.get('turn'), 'marks': row.get('marks')})
    if expired:
        gs.log.append(('turnmod_expired', len(expired), current))
    return expired


def mark_active(gs, side, key):
    """该方此刻是否有带 `key` 标记的本回合持续效果（纯函数，供消费层查询）。"""
    if gs is None:
        return None
    for row in (getattr(gs, 'turnmod_marks', None) or []):
        marks = row.get('marks') or {}
        if key in marks and row.get('side') in (side, None):
            return marks[key]
    return None


def _make_builder(spec):
    def builder(actions, side, text, card_id):
        body = (text or '').strip()
        if not body:
            return None
        try:
            accepted = _accepted(spec['card_id'])
        except Exception:                                    # noqa: BLE001
            return None
        if body not in accepted:
            return None

        def run(actions_, side_, target=None, **_ignored):
            return _run(actions_, side_, spec)

        return {'name': spec['name'], 'run': run, 'requires_target': False,
                'kind': 'turn_modifier', 'card_id': spec['card_id'],
                'duration': spec.get('duration'),
                'marks': dict(spec.get('marks') or {}),
                'condition': spec.get('condition'), 'named': list(spec.get('named') or ()),
                'target_sides': spec.get('target_sides'),
                'assumption': ASSUMPTION}
    builder.__name__ = '_' + spec['name']
    return builder


for _spec in SPECS:
    # 显式注册（模板名唯一性由测试用 effect_registry.BY_NAME 校验）
    pattern(_spec['name'])(_make_builder(_spec))
