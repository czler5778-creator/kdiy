# -*- coding: utf-8 -*-
"""「权限／限制位」族批 第 3 片（ITEM-0091，2026-10-16；族批 sweep-permission-batch3）。

## 本片接的是什么（与第 2 片的分工）

第 2 片（`effects_permission_batch2.py`）把「有读取方的 flag」列清了：只有 5 条
（`无法撤退`／`无法被抑制`／`无法被压制`／`无法攻击敌方总部`／`无法被敌方指令指向`），
其余限制词**没有读取方**。第 2 片接的是两张**整卡没命中**的牌。

本片接的是**另一种缺口**：牌文里有**压制／抑制子句**、但它被静默丢掉的多子句牌——
既有执行路径只跑 `compile_effect` 选中的**那一条**模板，于是：

  · `blackout`「压制 1 个敌方空军，抽 1 张牌。」→ 选中的是历史 `draw` ⇒ **压制没了**；
  · `desert_dust`「压制 1 个单位。将 2 个"卫戍"加入支援阵线。」→ 选中 `add_named_to_support`
    ⇒ **压制没了**；
  · `the_desert_rats`「对 1 个敌方单位造成 1 点伤害，将其压制。」→ 选中 `suppress_target`
    ⇒ **伤害没了**；
  · `naval_operation`「压制所有敌方陆军，对其造成 1 点伤害。」→ 选中 `suppress_all_typed`
    ⇒ **伤害没了**；
  · …（9 张，逐卡见下）

修法与第 2 片同一纪律：**整句锚定 ＋ `declare_combined`**（命中即丢弃同文本的其它子句命中），
每个子句都交给**既有写点／既有模板**，一条都不新造判定通道。

## 逐卡（模板 → 卡；测试逐卡 pin）

  1. `suppress_filtered_target_then_draw` ——「压制 1 个<筛选>单位[，。]抽 N 张牌。」
       · `blackout`（指令）「压制 1 个敌方空军，抽 1 张牌。」
       · `enemy_contact`（指令）「压制 1 个单位。抽 1 张牌。」
  2. `suppress_target_then_named_to_support` ——「压制 1 个<筛选>单位。将 N 个“X”加入支援阵线。」
       · `desert_dust`「压制 1 个单位。将 2 个“卫戍”加入支援阵线。」
       · `strike_from_the_woods`「压制 1 个单位。将 1 个“游击队员”加入支援阵线。」
  3. `damage_then_suppress_target` ——「（部署：）对 1 个<筛选>目标造成 N 点伤害[，。]将其压制。」
       · `the_desert_rats`「对 1 个敌方单位造成 1 点伤害，将其压制。」
       · `albacore_mk_i`（部署）「部署：对 1 个敌方陆军造成 1 点伤害，将其压制。」
  4. `suppress_all_filtered_then_damage_all` ——「压制所有<筛选>单位，对其造成 N 点伤害。」
       · `naval_operation`「压制所有敌方陆军，对其造成 1 点伤害。」
  5. `suppress_target_then_hq_defense` ——「压制 1 个<筛选>单位。使友方总部获得 +N 防御力。」
       · `naval_power`「压制 1 个敌方单位。使友方总部获得 +3 防御力。」
  6. `suppress_all_enemy_then_hand_cost` ——「压制所有<筛选>单位，使对手手牌获得 +N 花费。」
       · `active_sonar`「压制所有敌方单位，使对手手牌获得 +3 花费。」

## 消费者（只读复用，本层不新建）

  · **压制**：写 `Instance.pin(gs)`；读取方＝`movement.Movement.can_act`（`inst.suppressed`
    ⇒ 不能移动/攻击）、`facts.Instance.pin` 的期限、`turn_flow` 的 `expire_pin`。
  · 伤害：`damage.damage_unit`（唯一伤害入口，含免疫/重甲/被动）。
  · 抽牌／加入具名单位／总部防御力／对手手牌花费：分别**复用**既有模板
    `draw`／`add_named_to_support`／`hq_defense`／`hand_cost_delta`
    （`build(...)` 取计划再跑；构造期取不到就整条拒绝，不做半执行）。

## 筛选词纪律（"有卡池依据"）

筛选词一律交给**拒绝优先**的 `effect_lang._parse_unit_filter`（兵种／阵营；卡池无字段的词
解析不出即整条拒绝），归属词只认 `友方`／`敌方`。**筛选不匹配的目标 ⇒ 拒绝、零改动**。

## 明确**不接**（测试逐条钉住；理由一句话）

  · `shelling`「压制所有敌方单位，对其造成 1 点伤害。**敌方失去 1 个指挥点槽。**」
    —— 既有 `lose_cp` 只认"失去 N 个指挥点"（**指挥点槽**是另一个字段 `player.slots`），
    用它会算错；第 3 句没有可靠写点 ⇒ 整条不接。
  · `sally`「…**若是**坦克，将其压制；…」／`pummel`／`surprise_attack`／`b6n_tenzan`／
    `fortified_position`／`the_dagger_strikes`／`suppression`／`recuperation`／`desert_push`
    —— 含 若/如果，被 `actions.play_order` 的 `_UNMODELED_COND_RE` ＋
    `_CONDITION_AWARE_TEMPLATES` fail-closed；模板名不在那张**共享**白名单里就永远执行不到。
  · `rally`（选中模板被既有测试冻结为历史 `draw`）／`the_white_death`（`inhibit_all_typed`
    被既有测试 pin）／`exhaust_all_options`（peer 的 HARD_PIN 钉住 `suppress`）⇒ 不抢。
  · `scorching_sun`（"将手中所有单位加入战场"未建模）／`ijn_mikura`（"回合结束时"延迟抽）／
    `ijn_shirakumo`（若＋移除）／`sexton`（回合开始再压制，无挂账）／`cruiser_scouts`（预报＋若）
    ／`resistance_b`（"抽取：使用"前缀）／`the_white_death`／`ski_troops`（反制白名单路径已接）。
  · `3rd_maizuru_snlf`／`fokker_d_xxi`／`74th_silesian_regiment`／`type_88_aa_gun`／
    `wirbelwind`／`matilda_mk_iv_vet` 等**触发型**（观察者/事件钩子不在本层）。

约束：本层不修改任何既有文件；只 `declare_priority` ＋ `declare_combined` 自己的 6 条模板。
"""
import re

from effect_lang import _filter_ok, _parse_unit_filter
from effect_registry import build, declare_combined, declare_priority, pattern
from facts import ON_BOARD

TEMPLATES = ('suppress_filtered_target_then_draw',
             'suppress_target_then_named_to_support',
             'damage_then_suppress_target',
             'suppress_all_filtered_then_damage_all',
             'suppress_target_then_hq_defense',
             'suppress_all_enemy_then_hand_cost')
declare_priority(TEMPLATES)
declare_combined(TEMPLATES)

_HEAD = r'^(?:部署：)?\s*'
_TAIL = r'\s*$'
_SPEC = r'(?P<spec>[^，。]{0,10}?)'
_UNIT_SUFFIX = r'(?:单位|目标)?'

SUPPRESS_DRAW_RE = re.compile(
    _HEAD + r'压制 *1 *个 *' + _SPEC + _UNIT_SUFFIX + r' *[，,。] *抽 *(?P<draw>\d+) *张牌。'
    + _TAIL)
SUPPRESS_NAMED_RE = re.compile(
    _HEAD + r'压制 *1 *个 *' + _SPEC + _UNIT_SUFFIX + r' *。 *将 *(?P<count>\d+) *个 *'
    r'[“"](?P<name>[^”"]{1,20})[”"]加入支援阵线。' + _TAIL)
DAMAGE_SUPPRESS_RE = re.compile(
    _HEAD + r'对 *1 *个 *' + _SPEC + _UNIT_SUFFIX + r' *造成 *(?P<value>\d+) *点伤害 *[，,。] *'
    r'将其压制。' + _TAIL)
SUPPRESS_ALL_DAMAGE_RE = re.compile(
    _HEAD + r'压制 *所有 *' + _SPEC + _UNIT_SUFFIX + r' *[，,] *对其造成 *(?P<value>\d+) *点伤害。'
    + _TAIL)
SUPPRESS_HQ_DEFENSE_RE = re.compile(
    _HEAD + r'压制 *1 *个 *' + _SPEC + _UNIT_SUFFIX + r' *。 *使友方总部获得 *\+(?P<value>\d+)'
    r' *防御力。' + _TAIL)
SUPPRESS_ALL_HAND_COST_RE = re.compile(
    _HEAD + r'压制 *所有 *' + _SPEC + _UNIT_SUFFIX + r' *[，,] *使对手手牌获得 *\+(?P<value>\d+)'
    r' *花费。' + _TAIL)

ASSUMPTION = (
    '整句锚定＋declare_combined：本层命中即"整段牌文已被完整解释"，同文本上的子句命中一律丢弃'
    '（历史头模板排在前面，不丢就会出现"只结算半句"）；每个子句都写既有写点或复用既有模板'
    '（压制＝Instance.pin；伤害＝damage.damage_unit；抽牌/加入具名/总部防御力/对手手牌花费＝'
    'build 既有模板）；筛选词交给拒绝优先的 _parse_unit_filter（卡池无字段即整条拒绝）；'
    '筛选不匹配的目标拒绝且零改动；本层不消费随机'
)
DELEGATE_ASSUMPTION = (
    '子句**复用**既有模板（%s），构造期取不到计划就整条拒绝（不半执行）；'
    '并列子句按牌文顺序执行：先落压制，再跑第二子句'
)


def _parse_target_spec(raw):
    """筛选词 → (ok, side_word, spec)。ok=False＝筛选词没有卡池依据（整条拒绝）。"""
    text = (raw or '').strip()
    side_word = None
    for word in ('友方', '敌方'):
        if text.startswith(word):
            side_word = word
            text = text[len(word):].strip()
            break
    if text.endswith(('单位', '目标')):
        text = text[:-2].strip()
    if not text:
        return True, side_word, None
    spec = _parse_unit_filter(text + '单位')
    if spec is None:
        return False, side_word, None
    if not (spec.get('types') or spec.get('factions') or spec.get('faction')):
        return True, side_word, None          # 裸"单位"＝不筛选
    return True, side_word, spec


def _side_ok(inst, side_, side_word):
    if side_word == '友方':
        return inst.owner == side_
    if side_word == '敌方':
        return inst.owner != side_
    return True


def _matches_target(actions_, inst, side_, side_word, spec):
    if not _side_ok(inst, side_, side_word):
        return False
    if spec is not None and not _filter_ok(actions_, inst, spec):
        return False
    return True


def _owner_of(side_, side_word):
    if side_word == '友方':
        return side_
    if side_word == '敌方':
        return 'opp' if side_ == 'self' else 'self'
    return None


def _delegate(name, actions_, side_, clause):
    """复用既有模板跑一个子句；取不到计划返回 ok=False（不半执行）。"""
    plan = build(name, actions_, side_, clause, None)
    if plan is None or not hasattr(plan, 'get') or plan.get('run') is None:
        return {'ok': False, 'reason': '子句 %r 取不到既有模板 %s 的计划' % (clause, name)}
    return plan['run'](actions_, side_)


def _delegate_available(name, clause):
    """构造期预检：既有模板必须能编译该子句，否则整条拒绝。"""
    plan = build(name, None, None, clause, None)
    return bool(plan and plan.get('run'))


def _suppress(actions_, inst, source):
    from actions import Mutation
    inst.pin(actions_.gs)
    if hasattr(actions_, 'mutations'):
        actions_.mutations.append(Mutation('suppress', inst, source=source))
    actions_.gs.log.append(('suppress', inst.inst))
    return inst.inst


def _damage(actions_, inst, value, source):
    from damage import damage_unit
    return damage_unit(actions_, inst, value, source=source)


def _make_mutation(actions_, kind, inst, **detail):
    from actions import Mutation
    if hasattr(actions_, 'mutations'):
        actions_.mutations.append(Mutation(kind, inst, **detail))


@pattern('suppress_filtered_target_then_draw')
def _suppress_filtered_target_then_draw(actions, side, text, card_id):
    """「压制 1 个<筛选>单位[，。]抽 N 张牌。」（blackout／enemy_contact）"""
    match = SUPPRESS_DRAW_RE.match((text or '').strip())
    if match is None:
        return None
    ok, side_word, spec = _parse_target_spec(match.group('spec'))
    if not ok:
        return None
    draw = int(match.group('draw'))
    clause = '抽 %d 张牌。' % draw
    if not _delegate_available('draw', clause):
        return None
    assumption = ASSUMPTION + '；' + DELEGATE_ASSUMPTION % 'draw'

    def run(actions_, side_, target=None, **_ignored):
        base = {'name': 'suppress_filtered_target_then_draw', 'draw': draw,
                'side_relative': side_word, 'filter': spec, 'assumption': assumption}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标（牌文写"压制 1 个…单位"）')
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上（zone=%r）' % (target.zone,))
        if not _matches_target(actions_, target, side_, side_word, spec):
            return dict(base, ok=False, reason='目标不满足牌文筛选词（零改动）')
        suppressed = _suppress(actions_, target, 'suppress_filtered_target_then_draw')
        drawn = _delegate('draw', actions_, side_, clause)
        return dict(base, ok=bool(drawn.get('ok')), suppressed=[suppressed],
                    drawn=drawn.get('drawn', []), draw_result=drawn,
                    reason=None if drawn.get('ok') else drawn.get('reason'))

    return {'name': 'suppress_filtered_target_then_draw', 'run': run,
            'requires_target': True, 'player_target': True,
            'side_relative': side_word, 'filter': spec, 'draw': draw,
            'assumption': assumption}


@pattern('suppress_target_then_named_to_support')
def _suppress_target_then_named_to_support(actions, side, text, card_id):
    """「压制 1 个<筛选>单位。将 N 个“X”加入支援阵线。」（desert_dust／strike_from_the_woods）"""
    match = SUPPRESS_NAMED_RE.match((text or '').strip())
    if match is None:
        return None
    ok, side_word, spec = _parse_target_spec(match.group('spec'))
    if not ok:
        return None
    count, name = int(match.group('count')), match.group('name')
    clause = '将 %d 个“%s”加入支援阵线。' % (count, name)
    if not _delegate_available('add_named_to_support', clause):
        return None
    assumption = ASSUMPTION + '；' + DELEGATE_ASSUMPTION % 'add_named_to_support'

    def run(actions_, side_, target=None, **_ignored):
        base = {'name': 'suppress_target_then_named_to_support', 'count': count,
                'card_name': name, 'side_relative': side_word, 'filter': spec,
                'assumption': assumption}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标（牌文写"压制 1 个…单位"）')
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上（zone=%r）' % (target.zone,))
        if not _matches_target(actions_, target, side_, side_word, spec):
            return dict(base, ok=False, reason='目标不满足牌文筛选词（零改动）')
        suppressed = _suppress(actions_, target, 'suppress_target_then_named_to_support')
        added = _delegate('add_named_to_support', actions_, side_, clause)
        return dict(base, ok=bool(added.get('ok')), suppressed=[suppressed],
                    added=added.get('placed', added.get('made', [])), add_result=added,
                    reason=None if added.get('ok') else added.get('reason'))

    return {'name': 'suppress_target_then_named_to_support', 'run': run,
            'requires_target': True, 'player_target': True, 'count': count,
            'card_name': name, 'side_relative': side_word, 'filter': spec,
            'assumption': assumption}


@pattern('damage_then_suppress_target')
def _damage_then_suppress_target(actions, side, text, card_id):
    """「（部署：）对 1 个<筛选>目标造成 N 点伤害[，。]将其压制。」（the_desert_rats／albacore_mk_i）"""
    match = DAMAGE_SUPPRESS_RE.match((text or '').strip())
    if match is None:
        return None
    ok, side_word, spec = _parse_target_spec(match.group('spec'))
    if not ok:
        return None
    value = int(match.group('value'))
    assumption = (ASSUMPTION + '；伤害走唯一入口 damage.damage_unit；'
                  '伤害致目标离场时不再压制（零残留）；压制写点＝Instance.pin')

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        base = {'name': 'damage_then_suppress_target', 'value': value,
                'side_relative': side_word, 'filter': spec, 'assumption': assumption}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标（牌文写"对 1 个…目标"）')
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上（zone=%r）' % (target.zone,))
        if not _matches_target(actions_, target, side_, side_word, spec):
            return dict(base, ok=False, reason='目标不满足牌文筛选词（零改动）')
        dealt = _damage(actions_, target, value, 'damage_then_suppress_target')
        still = getattr(target, 'zone', None) in ON_BOARD
        suppressed = _suppress(actions_, target, 'damage_then_suppress_target') if still else None
        return dict(base, ok=True, damaged=target.inst, damage=dealt, suppressed=suppressed,
                    destroyed=not still)

    return {'name': 'damage_then_suppress_target', 'run': run, 'requires_target': True,
            'player_target': True, 'value': value, 'side_relative': side_word,
            'filter': spec, 'assumption': assumption}


@pattern('suppress_all_filtered_then_damage_all')
def _suppress_all_filtered_then_damage_all(actions, side, text, card_id):
    """「压制所有<筛选>单位，对其造成 N 点伤害。」（naval_operation）"""
    match = SUPPRESS_ALL_DAMAGE_RE.match((text or '').strip())
    if match is None:
        return None
    ok, side_word, spec = _parse_target_spec(match.group('spec'))
    if not ok or side_word is None:
        return None                      # 群体句必须写清归属（友方/敌方）
    value = int(match.group('value'))
    assumption = (ASSUMPTION + '；群体口径＝结算时该方场上满足筛选词的单位；'
                  '先按牌文顺序逐个落压制，再逐个结算伤害；伤害走 damage.damage_unit；'
                  '目标在伤害后离场属正常结算')

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        owner = _owner_of(side_, side_word)
        base = {'name': 'suppress_all_filtered_then_damage_all', 'value': value,
                'side_relative': side_word, 'target_side': owner, 'filter': spec,
                'assumption': assumption}
        targets = [inst for inst in gs.players[owner].units_on_board()
                   if _matches_target(actions_, inst, side_, side_word, spec)]
        if not targets:
            return dict(base, ok=True, suppressed=[], damaged=[], count=0,
                        reason='该方场上没有满足筛选词的单位（零改动）')
        suppressed = [_suppress(actions_, inst, 'suppress_all_filtered_then_damage_all')
                      for inst in targets]
        damaged = []
        for inst in targets:                     # 逐个结算：前一个可能已被消灭
            if getattr(inst, 'zone', None) not in ON_BOARD:
                continue
            damaged.append({'inst': inst.inst, 'damage': _damage(
                actions_, inst, value, 'suppress_all_filtered_then_damage_all')})
        return dict(base, ok=True, suppressed=suppressed, damaged=damaged,
                    count=len(targets))

    return {'name': 'suppress_all_filtered_then_damage_all', 'run': run,
            'requires_target': False, 'value': value, 'side_relative': side_word,
            'filter': spec, 'assumption': assumption}


@pattern('suppress_target_then_hq_defense')
def _suppress_target_then_hq_defense(actions, side, text, card_id):
    """「压制 1 个<筛选>单位。使友方总部获得 +N 防御力。」（naval_power）"""
    match = SUPPRESS_HQ_DEFENSE_RE.match((text or '').strip())
    if match is None:
        return None
    ok, side_word, spec = _parse_target_spec(match.group('spec'))
    if not ok:
        return None
    value = int(match.group('value'))
    clause = '使友方总部获得 +%d 防御力。' % value
    if not _delegate_available('hq_defense', clause):
        return None
    assumption = ASSUMPTION + '；' + DELEGATE_ASSUMPTION % 'hq_defense'

    def run(actions_, side_, target=None, **_ignored):
        base = {'name': 'suppress_target_then_hq_defense', 'value': value,
                'side_relative': side_word, 'filter': spec, 'assumption': assumption}
        if target is None:
            return dict(base, ok=False, reason='该效果需要指定目标（牌文写"压制 1 个…单位"）')
        if getattr(target, 'zone', None) not in ON_BOARD:
            return dict(base, ok=False, reason='目标不在场上（zone=%r）' % (target.zone,))
        if not _matches_target(actions_, target, side_, side_word, spec):
            return dict(base, ok=False, reason='目标不满足牌文筛选词（零改动）')
        suppressed = _suppress(actions_, target, 'suppress_target_then_hq_defense')
        hq = _delegate('hq_defense', actions_, side_, clause)
        return dict(base, ok=bool(hq.get('ok')), suppressed=[suppressed], hq_result=hq,
                    reason=None if hq.get('ok') else hq.get('reason'))

    return {'name': 'suppress_target_then_hq_defense', 'run': run,
            'requires_target': True, 'player_target': True, 'value': value,
            'side_relative': side_word, 'filter': spec, 'assumption': assumption}


@pattern('suppress_all_enemy_then_hand_cost')
def _suppress_all_enemy_then_hand_cost(actions, side, text, card_id):
    """「压制所有<筛选>单位，使对手手牌获得 +N 花费。」（active_sonar）"""
    match = SUPPRESS_ALL_HAND_COST_RE.match((text or '').strip())
    if match is None:
        return None
    ok, side_word, spec = _parse_target_spec(match.group('spec'))
    if not ok or side_word is None:
        return None
    value = int(match.group('value'))
    clause = '使对手手牌获得 +%d 花费。' % value
    if not _delegate_available('hand_cost_delta', clause):
        return None
    assumption = ASSUMPTION + '；' + DELEGATE_ASSUMPTION % 'hand_cost_delta'

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        owner = _owner_of(side_, side_word)
        base = {'name': 'suppress_all_enemy_then_hand_cost', 'value': value,
                'side_relative': side_word, 'target_side': owner, 'filter': spec,
                'assumption': assumption}
        targets = [inst for inst in gs.players[owner].units_on_board()
                   if _matches_target(actions_, inst, side_, side_word, spec)]
        suppressed = [_suppress(actions_, inst, 'suppress_all_enemy_then_hand_cost')
                      for inst in targets]
        cost = _delegate('hand_cost_delta', actions_, side_, clause)
        return dict(base, ok=bool(cost.get('ok')), suppressed=suppressed,
                    suppressed_count=len(suppressed), hand_cost_result=cost,
                    reason=None if cost.get('ok') else cost.get('reason'))

    return {'name': 'suppress_all_enemy_then_hand_cost', 'run': run,
            'requires_target': False, 'value': value, 'side_relative': side_word,
            'filter': spec, 'assumption': assumption}
