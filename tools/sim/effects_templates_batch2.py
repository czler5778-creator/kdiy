"""P3 编译批 2（task-9 / worker I）：**unmatched 最短卡**的第二组模板层。

写域：本文件 ＋ `test_effects_templates_batch2.py` ＋ `scratch/r268-workerI.json`；
**不改**任何既有文件／既有测试／pin（共享文件里的派发点全部**已存在**，本层只补模板）。

## 覆盖的 6 张真实卡（审计 `audit_uncredited.py` ③ 段 unmatched 最短列表）

| 卡号 | 牌文 | 模板 | 既有派发（本层不改） |
|---|---|---|---|
| `dornier_do_18g` | 其他友方单位部署时，使其移至前线。 | `deploy_move_other_friendly_to_frontline`（编译桥） | `dispatch_verified` 白名单 → `event_program.plan_deploy` → 从句 `move_target_to_frontline`（`effects_zone_move`） |
| `m3_lee` | 移至前线时，使卡组中的所有单位获得 +1 攻击力。 | `deck_units_attack_on_frontline_move` | `event_hooks.on_unit_moved`（整卡编译出即走本模板） |
| `isolation` | 移除 1 个单位，下个友方回合开始时，将其返回战场。 | `remove_target_until_next_friendly_turn` | `Actions.play_order` → 本模板；归还走 `removal_rules.RETURN_NEXT_FRIENDLY_TURN`（`state.start_turn` 消费） |
| `evasive_action` | 敌方部署单位部署时，反制其部署。 | `cancel_deploy_effect_counter`（编译桥） | `Actions.deploy` 的反制取消分支（`cancel_deploy_effect`，唯一写点） |
| `km_prinz_eugen` | 敌方单位部署时，将其返回卡组顶并转换为“生产”。 | `bounce_deploy_to_deck_top_counter`（编译桥） | `Actions.deploy` 的 `POST_DEPLOY_COUNTER_TEXT` → `km_prinz_eugen` 分支（唯一写点） |
| `panther_a` | 移至前线时，下个敌方回合开始时，敌方无法抽牌。 | `no_draw_next_enemy_turn_on_frontline_move` | `event_hooks.on_unit_moved` → 本模板 → `timed_restriction`（`turn_flow.begin` 消费 `no_draw`） |

**「编译桥」是什么意思**：这 3 张卡的**执行**早已接线（反制取消／部署观察者程序），
缺的只是「整卡牌文能被 `compile_effect` 解释」（编译尺把它们算成 unmatched）。本层的模板让整卡可编译；
`run` 对能直接执行的形状给**真实执行**（`dornier` 直接移动、`km_prinz_eugen`/`evasive_action`
只能是标记——它们的执行在 `Actions.deploy` 的 card_id 分支里，无法从模板入口触发，已在返回值
`dispatch_ref` 里写明唯一派发点）。

## 掩码形态（硬要求）

`effect_lang._matches` 会掩掉句首触发从句（`〇+`）后**再跑一遍**同一模板：原文命中 ⇒ 掩码后也必须命中。
本层六条正则都显式接受 `〇+[，,]` 掩码头（测试用 `_matches` 逐卡断言原文＋掩码两种形态）。

## 复用既有写点（不写第二份）

  · 移至前线＝`effects_zone_move._push_to_frontline`（内部就是 `movement.Movement.move(..., as_action=False)`）。
  · 移除＋归还＝`removal_rules.remove_unit(..., RETURN_NEXT_FRIENDLY_TURN)`（R27／R28／R30）。
  · 时限限制＝`timed_restriction.plan()/add()`（唯一账本，`turn_flow.begin` 与 `resolve_turn_end` 消费）。
  · 面板修正＝`inst.attack_delta += N`（与 `attack_delta` 模板同写点）。
  · 消灭／反制取消／转换为卡组顶：**不实现**（既有 card_id 分支是唯一写点，见上表）。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, ON_BOARD, SUPPORT

MASK_HEAD = r'〇+[，,]'
# 句首触发头的两种形态：原文触发头 或 掩码头
MOVE_HEAD = r'(?:移至前线时[，,]|' + MASK_HEAD + r')'

PRIORITY = ('deploy_move_other_friendly_to_frontline',
            'deck_units_attack_on_frontline_move',
            'remove_target_until_next_friendly_turn',
            'cancel_deploy_effect_counter',
            'bounce_deploy_to_deck_top_counter',
            'no_draw_next_enemy_turn_on_frontline_move')
declare_priority(PRIORITY)

MINE = frozenset(PRIORITY)

BRIDGE_NOTE = ('编译桥：执行由既有派发承担（见 dispatch_ref），本模板让**整卡牌文**可编译；'
               '直接调用 run 时按下面说明处理')

# ── ① dornier_do_18g「其他友方单位部署时，使其移至前线。」──────────────────
DEPLOY_MOVE_FRONTLINE_RE = re.compile(
    r'^(?:其他友方单位部署时[，,]|' + MASK_HEAD + r')\s*使其移至前线。?$')

DEPLOY_MOVE_ASSUMPTION = (
    '「使其」＝被部署的那个单位（`event_program` 的 actor 绑定）；执行由 '
    '`dispatch_verified` 白名单 → `event_program.plan_deploy` → 从句模板 '
    '`effects_zone_move.move_target_to_frontline` 承担（本层不改该链路）；'
    '直接调用本模板 run 时用 `effects_zone_move._push_to_frontline` 做同一移动'
    '（`movement.Movement.move(as_action=False)`，不耗行动）；'
    '前线被对方独占／满员 ⇒ 移动被拒、零改动（fail-closed）')


@pattern('deploy_move_other_friendly_to_frontline')
def _deploy_move_other_friendly_to_frontline(actions, side, text, card_id):
    if DEPLOY_MOVE_FRONTLINE_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        if getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文',
                    'assumption': DEPLOY_MOVE_ASSUMPTION}
        if target is None or getattr(target, 'inst', None) is None:
            return {'ok': False, 'reason': '该效果需要被部署单位的实例（使其＝被部署者）',
                    'dispatch_ref': 'deploy_program:event_program.plan_deploy → '
                                    'move_target_to_frontline',
                    'assumption': DEPLOY_MOVE_ASSUMPTION}
        from effects_zone_move import _push_to_frontline
        result = _push_to_frontline(actions_, target)
        actions_.gs.log.append(('deploy_move_to_frontline', side_, target.inst,
                                result.get('ok'), target.zone))
        return dict(result, dispatch_ref='deploy_program:event_program.plan_deploy → '
                                        'move_target_to_frontline',
                    assumption=DEPLOY_MOVE_ASSUMPTION)

    return {'name': 'deploy_move_other_friendly_to_frontline', 'run': run,
            'requires_target': False, 'note': BRIDGE_NOTE,
            'dispatch_ref': 'deploy_program:event_program.plan_deploy → '
                            'move_target_to_frontline（effects_zone_move）',
            'assumption': DEPLOY_MOVE_ASSUMPTION}


# ── ② m3_lee「移至前线时，使卡组中的所有单位获得 +1 攻击力。」────────────────
DECK_ATTACK_ON_MOVE_RE = re.compile(
    r'^' + MOVE_HEAD + r'\s*使卡组中的所有单位获得 *\+(?P<value>\d+) *攻击力。?$')

DECK_ATTACK_ASSUMPTION = (
    '「卡组中的所有单位」＝该方牌库里 `facts.is_unit` 的**实例**（含同名多卡号），逐个 '
    '`attack_delta += N`（与 `attack_delta` 同写点）；非单位牌不动；'
    '作用是实例级永久修正（部署后仍带该加成）；不发事件、不洗切（牌文未说明，未核实）')


@pattern('deck_units_attack_on_frontline_move')
def _deck_units_attack_on_frontline_move(actions, side, text, card_id):
    match = DECK_ATTACK_ON_MOVE_RE.match((text or '').strip())
    if match is None:
        return None
    value = int(match.group('value'))

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': DECK_ATTACK_ASSUMPTION}
        if side_ not in gs.players:
            return {'ok': False, 'reason': '未知阵营：%r' % (side_,),
                    'assumption': DECK_ATTACK_ASSUMPTION}
        player = gs.players[side_]
        buffed = []
        for inst in list(player.deck):
            if not gs.facts.is_unit(inst.card_id):
                continue
            inst.attack_delta += value
            actions_.mutations.append(Mutation('attack_delta', inst, value=value,
                                               source='移至前线:卡组全体'))
            buffed.append({'inst': inst.inst, 'card': inst.card_id})
        gs.log.append(('deck_units_attack_on_frontline_move', side_, value,
                       [row['inst'] for row in buffed]))
        return {'ok': True, 'value': value, 'buffed': buffed, 'count': len(buffed),
                'assumption': DECK_ATTACK_ASSUMPTION}

    return {'name': 'deck_units_attack_on_frontline_move', 'value': value, 'run': run,
            'requires_target': False, 'assumption': DECK_ATTACK_ASSUMPTION}


# ── ③ isolation「移除 1 个单位，下个友方回合开始时，将其返回战场。」──────────
REMOVE_UNTIL_NEXT_FRIENDLY_RE = re.compile(
    r'^移除 *(?P<count>\d+) *个(?P<who>敌方|友方)?单位'
    r'[，,] *下个友方回合开始时，将其返回(?P<dest>战场|手牌)。?$')

REMOVE_RETURN_ASSUMPTION = (
    '「移除」＝`removal_rules.remove_unit`（唯一写点，进移除区、不发死亡事件）；'
    '「下个友方回合开始时返回」＝`removal_rules.RETURN_NEXT_FRIENDLY_TURN`，由 '
    '`GameState.start_turn` 的 `on_turn_start` 消费（R27／R28／R30：新建同名实例、'
    '回支援阵线最右侧、未行动）；「战场」⇔目的地 support、「手牌」⇔hand；'
    '只有目标在场上才移除，条件不成立时零改动拒绝')


@pattern('remove_target_until_next_friendly_turn')
def _remove_target_until_next_friendly_turn(actions, side, text, card_id):
    match = REMOVE_UNTIL_NEXT_FRIENDLY_RE.match((text or '').strip())
    if match is None:
        return None
    if int(match.group('count')) != 1:
        return None                                   # 只实现「1 个」
    who = match.group('who')
    destination = 'hand' if match.group('dest') == '手牌' else 'support'

    def run(actions_, side_, target=None, **_ignored):
        import removal_rules
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': REMOVE_RETURN_ASSUMPTION}
        if target is None or getattr(target, 'inst', None) is None:
            return {'ok': False, 'reason': '该效果需要指定目标',
                    'assumption': REMOVE_RETURN_ASSUMPTION}
        opponent = 'opp' if side_ == 'self' else 'self'
        if who == '敌方' and target.owner != opponent:
            return {'ok': False, 'reason': '目标阵营不符（要求敌方）',
                    'assumption': REMOVE_RETURN_ASSUMPTION}
        if who == '友方' and target.owner != side_:
            return {'ok': False, 'reason': '目标阵营不符（要求友方）',
                    'assumption': REMOVE_RETURN_ASSUMPTION}
        if target.zone not in ON_BOARD:
            return {'ok': False, 'reason': '目标不在场上（无法移除）',
                    'assumption': REMOVE_RETURN_ASSUMPTION}
        result = removal_rules.remove_unit(
            actions_, target, return_rule=removal_rules.RETURN_NEXT_FRIENDLY_TURN,
            destination=(removal_rules.DEST_HAND if destination == 'hand'
                         else removal_rules.DEST_SUPPORT),
            reason='效果:移除并下个友方回合返回')
        return dict(result, return_at='下个友方回合开始',
                    assumption=REMOVE_RETURN_ASSUMPTION)

    return {'name': 'remove_target_until_next_friendly_turn', 'run': run,
            'requires_target': True, 'player_target': True, 'limit': 1,
            'destination': destination, 'assumption': REMOVE_RETURN_ASSUMPTION}


# ── ④ evasive_action「敌方部署单位部署时，反制其部署。」（编译桥）──────────
CANCEL_DEPLOY_RE = re.compile(
    r'^(?:敌方部署单位部署时[，,]|' + MASK_HEAD + r')\s*反制其部署。?$')

CANCEL_ASSUMPTION = (
    '反制的**执行**在 `Actions.deploy` 的取消分支（`cancel_deploy_effect`）：'
    '已激活的 `evasive_action` 消耗自身、让本次部署的「部署：…」效果不结算（单位仍入场）；'
    '该分支按 `card_id` 命中，模板无法从入口触发 ⇒ 本模板只让整卡可编译（编译桥），'
    'run 返回标记与唯一派发点')


@pattern('cancel_deploy_effect_counter')
def _cancel_deploy_effect_counter(actions, side, text, card_id):
    if CANCEL_DEPLOY_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        # 唯一派发点在 `Actions.deploy` 的 card_id 分支；这里不重复执行（避免双取消）。
        return {'ok': True, 'state_changed': False,
                'dispatch_ref': 'actions.deploy: cancel_deploy_effect（evasive_action 分支）',
                'note': '反制取消由部署路径执行；本模板只作编译标记',
                'assumption': CANCEL_ASSUMPTION}

    return {'name': 'cancel_deploy_effect_counter', 'run': run,
            'requires_target': False, 'state_changed': False,
            'dispatch_ref': 'actions.deploy: cancel_deploy_effect（evasive_action 分支）',
            'note': BRIDGE_NOTE, 'assumption': CANCEL_ASSUMPTION}


# ── ⑤ km_prinz_eugen「敌方单位部署时，将其返回卡组顶并转换为“生产”。」（编译桥）──
BOUNCE_DECKTOP_CONVERT_RE = re.compile(
    r'^(?:敌方单位部署时[，,]|' + MASK_HEAD + r')\s*将其返回卡组顶并转换为'
    r'[“「](?P<name>[^”」]+)[”」]。?$')

BOUNCE_ASSUMPTION = (
    '反制的**执行**在 `Actions.deploy` 的 `POST_DEPLOY_COUNTER_TEXT`→`km_prinz_eugen` 分支：'
    '把被部署单位移出战场（进移除区）并在部署方卡组顶放 1 张具名转换牌（本卡的“生产”）；'
    '该分支按 `card_id`＋牌文精确匹配命中，模板无法从入口触发 ⇒ 本模板只让整卡可编译，'
    'run 返回标记与唯一派发点')


@pattern('bounce_deploy_to_deck_top_counter')
def _bounce_deploy_to_deck_top_counter(actions, side, text, card_id):
    match = BOUNCE_DECKTOP_CONVERT_RE.match((text or '').strip())
    if match is None:
        return None
    named = match.group('name').strip()

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'state_changed': False, 'named': named,
                'dispatch_ref': 'actions.deploy: POST_DEPLOY_COUNTER_TEXT → km_prinz_eugen 分支',
                'note': '返回卡组顶＋转换为具名牌由部署路径执行；本模板只作编译标记',
                'assumption': BOUNCE_ASSUMPTION}

    return {'name': 'bounce_deploy_to_deck_top_counter', 'run': run,
            'requires_target': False, 'state_changed': False, 'named': named,
            'dispatch_ref': 'actions.deploy: POST_DEPLOY_COUNTER_TEXT → km_prinz_eugen 分支',
            'note': BRIDGE_NOTE, 'assumption': BOUNCE_ASSUMPTION}


# ── ⑥ panther_a「移至前线时，下个敌方回合开始时，敌方无法抽牌。」────────────
NO_DRAW_ON_MOVE_RE = re.compile(
    r'^' + MOVE_HEAD + r'\s*(?P<clause>下个敌方回合开始时[，,]敌方无法抽牌)。?$')

NO_DRAW_ASSUMPTION = (
    '时限限制复用 `timed_restriction.plan()/add()`（唯一账本）：add 把 `no_draw` 作用于'
    '**对手**的下一个回合（窗口＝登记回合之后），`turn_flow.begin` 的回合开始抽牌检查 '
    '`timed_restriction.active(gs, side, no_draw)`、`resolve_turn_end` 到期清除；'
    '本模板不另写到期逻辑')


@pattern('no_draw_next_enemy_turn_on_frontline_move')
def _no_draw_next_enemy_turn_on_frontline_move(actions, side, text, card_id):
    match = NO_DRAW_ON_MOVE_RE.match((text or '').strip())
    if match is None:
        return None
    clause = match.group('clause')

    def run(actions_, side_, target=None, **_ignored):
        import timed_restriction
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': NO_DRAW_ASSUMPTION}
        flags = timed_restriction.plan(clause)
        if not flags:
            return {'ok': False, 'reason': '时限限制从句无法解析', 'clause': clause,
                    'assumption': NO_DRAW_ASSUMPTION}
        added = timed_restriction.add(actions_, side_, flags)
        gs.log.append(('no_draw_on_frontline_move', side_, added.get('target_side'),
                       added.get('no_draw')))
        return {'ok': True, 'target_side': added.get('target_side'),
                'no_draw': added.get('no_draw'),
                'no_slot_gain': added.get('no_slot_gain'),
                'scheduled_turn': added.get('scheduled_turn'),
                'assumption': NO_DRAW_ASSUMPTION}

    return {'name': 'no_draw_next_enemy_turn_on_frontline_move', 'clause': clause, 'run': run,
            'requires_target': False, 'assumption': NO_DRAW_ASSUMPTION}
