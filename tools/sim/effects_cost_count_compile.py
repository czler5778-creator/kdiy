"""编译模板批次 6：**计数／静态修正族**的编译桥（task-44）。

本层只补 `@pattern` 模板（文件名 `effects_` 前缀 ⇒ 由 `effect_registry.discover()` 自动注册），
**不改任何既有文件、不改变运行路径**：`run` 要么委托既有实现（同一份口径），要么用既有原语
做静态求值/登记，不 play 牌。

## 先判 `semantics_complete`：只接 True 的 7 张

| 卡 | semantics_complete | 本层模板 |
|---|---|---|
| `panther_a_zimmerit` | True | `zimmerit_action_count_growth` |
| `spirit_of_rome` | True | `rome_hq_defense_count_buff` |
| `the_great_expanse` | True | `great_expanse_slot_equalize_buff` |
| `halifax_b_mk_i` | True | `halifax_bomber_deploy_scaled_damage` |
| `supply_shortage` | True | `supply_shortage_grant_turn_damage`（匹配**剥离授予引文后的残留句**） |
| `corps_command` | True | `corps_command_edge_hand_grant`（同上，残留句） |
| `out_with_the_old` | True | `out_with_old_deathrattle_then_convert` |

**放弃的 4 张**（`semantics_complete == False`；接上会把 unmatched 变 partial，方向相反）：
`infantry_regiment_2`／`t19_howitzer`／`c6n_saiun`／`carrier_cover`
（`carrier_cover` 现有 `choice` 也属于"效果已知、触发未知"的旧口径，本层不碰）。

## 匹配纪律（窄）

1. **整卡逐字**：regex 全文锚定（含句末「。」可选），并同时吃 `effect_lang.mask_trigger_clauses`
   的 **`〇+` 掩码形态**（`_matches` 要求"原文命中 ⇒ 掩码后同一构造器也命中"）。
2. **授予族匹配残留句**：`compile_all`/`compile_effect` 的第一步是 `strip_granted_abilities`，
   引号能力已被剥走 ⇒ `supply_shortage`／`corps_command` 只匹配**残留句**（`使所有敌方单位获得：`／
   `使最左侧和最右侧手牌获得：`）。两个残留句在全池**各只有 1 张卡**（测试里逐卡断言）。
3. 不做"前缀模糊"：除了已知的 `〇+` 掩码，不接受任意句首从句。

## 运行口径（委托既有实现，不新增语义）

· `panther_a_zimmerit`：计数账本复用 `action_chain.action_counts(gs)`（**整局**行动次数，唯一存储），
  写回公式与 `action_chain.TankTrackGrowth` 相同（攻防各 `+count`）。既有卡规则仍是执行路径，
  本模板只补编译覆盖。
· `spirit_of_rome`：`count = max(0, 我方总部防御力 − 敌方总部防御力)`；对**目标友方步兵**施加
  `count` 次 `+A+B`（目标由玩家选）。
· `the_great_expanse`：`n = max(0, 敌槽 − 我槽)`；槽位写入**委托 `grant_cp_slot`**（唯一写点，含
  `SLOT_HARD_CAP` 与 `cp_slot_gained` 事件），再按**实际获得**的槽数给所有友方单位 `+N 攻击力`。
  未核实：牌文"与敌方相等"若我方更多是否该**削减**——本实现只补不削（削减友方槽位不可能是收益牌意图）。
· `halifax_b_mk_i`：被部署的轰炸机＝`source`（部署观察者约定）或 `target`；伤害量＝其
  `current_stats(facts, gs)['attack']`；落点＝`random_ops.enemy_targets` 里引擎 RNG 均匀取 1 个。
· `supply_shortage`／`corps_command`：`run` 直接委托既有执行层
  （`persistent_grants_and_surcharge.run` ／ `hand_and_topdeck_choice.run`，同一份账本与日志）。
  注意：这两张在 `Actions.play_order` 里由 `order_target_dispatch` **先于**编译分支派发
  ⇒ 本层只改善编译尺，不改变实战路径。
· `out_with_the_old`：先按 `death_clause.executable_plan` 计划并执行**目标自己的亡计**
  （与 `death_rules` 同一执行口径：条件槽求值 → `self_instance` 传实例），再用
  `effects_transform_batch._convert`（原地替换的唯一写点）转换为「雅克-9」(`yak_9`)。
  亡计不可执行 ⇒ 整条拒绝（不做一半）；亡计若使目标离场 ⇒ 转换失败并如实报告（不做半编译式猜测）。

## assumption（未核实项）

1. "友方总部防御力"＝`player.hq`（引擎里总部防御的唯一字段）；"指挥点槽"＝`player.slots`。
2. `halifax_b_mk_i` 的"其攻击力"＝结算时的 `current_stats(facts, gs)['attack']`（含实例修正与光环）；
   随机落点在**存活敌方单位**里均匀取（`random_ops` 既有口径），不含敌方总部。
3. `spirit_of_rome` 的"1 个友方步兵"由玩家选（`requires_target`）；施加次数＝总部防御力差。
4. `out_with_the_old` 的"触发其亡计"顺序＝先亡计后转换（按牌文语序）；转换的目标限定
   "受伤的苏联空军"（`faction == 'Soviet'` 且 `type ∈ {fighter, bomber}` 且 `damage > 0`）。
5. `supply_shortage`／`corps_command` 的残留句匹配是**编译认领**，执行仍由既有层负责。
"""
import re

from actions import Mutation
from effect_registry import declare_priority, pattern
from facts import ON_BOARD

PRIORITY = ('zimmerit_action_count_growth', 'rome_hq_defense_count_buff',
            'great_expanse_slot_equalize_buff', 'halifax_bomber_deploy_scaled_damage',
            'supply_shortage_grant_turn_damage', 'corps_command_edge_hand_grant',
            'out_with_old_deathrattle_then_convert')

# 句首掩码头（effect_lang.mask_trigger_clauses 的产物）
_MASK = r'〇+[，,]'

KARACHEV_EXCLUDED = ()          # 占位（本层无该卡）

ROME_RE = re.compile(
    r'^(?:' + _MASK + r'\s*)?友方总部防御力每大于敌方总部\s*1\s*点[，,]\s*'
    r'使\s*1\s*个友方步兵获得一次\s*\+(?P<attack>\d+)\+(?P<defense>\d+)。?$')

EXPANSE_RE = re.compile(
    r'^(?:' + _MASK + r'\s*)?使友方指挥点槽数与敌方相等。'
    r'每获得\s*1\s*个指挥点槽[，,]\s*使所有友方单位获得一次\s*\+(?P<attack>\d+)\s*攻击力。?$')

ZIMMERIT_RE = re.compile(
    r'^(?:本单位行动后\s*[，,]|' + _MASK + r')\s*获得等同于本局对战本单位行动次数的数值。?$')

HALIFAX_RE = re.compile(
    r'^(?:友方轰炸机部署时\s*[，,]|' + _MASK + r')\s*'
    r'随机对\s*1\s*个敌方目标造成等同于其攻击力的伤害。?$')

# 授予族：匹配 strip_granted_abilities 之后的**残留句**（全池各唯一）
SUPPLY_RESIDUE_RE = re.compile(r'^使所有敌方单位获得：\s*$')
CORPS_RESIDUE_RE = re.compile(r'^使最左侧和最右侧手牌获得：\s*$')

OUT_OLD_RE = re.compile(
    r'^(?:' + _MASK + r'\s*)?指向\s*1\s*个受伤的苏联空军。'
    r'触发其亡计[，,]\s*将其转换为[“"]雅克-9[”"]。?$')

ASSUMPTION = ('编译桥：只补"牌文→计划"，运行委托既有实现/既有原语，不改变实战派发路径；'
              '总部防御力＝player.hq、指挥点槽＝player.slots；掩码形态＝effect_lang 的统一守卫产物')


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _on_board(inst):
    return getattr(inst, 'zone', None) in ON_BOARD


# ── 1. panther_a_zimmerit：行动次数成长 ───────────────────────────────────
@pattern('zimmerit_action_count_growth')
def _zimmerit_action_count_growth(actions, side, text, card_id):
    """「本单位行动后，获得等同于本局对战本单位行动次数的数值。」（攻防各 +count，与既有卡规则同式）。"""
    if ZIMMERIT_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例（行动的那个单位）',
                    'assumption': ASSUMPTION}
        if not _on_board(target):
            return {'ok': False, 'reason': '该效果只对在场单位生效', 'assumption': ASSUMPTION}
        import action_chain
        counts = action_chain.action_counts(gs)          # 整局行动次数账本（唯一存储）
        key = getattr(target, 'inst', None)
        counts[key] = counts.get(key, 0) + 1
        value = counts[key]
        before = (target.attack_delta, target.defense_delta)
        target.attack_delta += value
        target.defense_delta += value
        mutations = getattr(actions_, 'mutations', None)
        if mutations is not None:
            mutations.append(Mutation('action_count_growth', target, count=value,
                                      value=value, panel=(target.attack_delta,
                                                          target.defense_delta)))
        gs.log.append(('zimmerit_action_count', side_, key, value))
        return {'ok': True, 'count': value, 'before': before,
                'after': (target.attack_delta, target.defense_delta),
                'ledger': 'gs.action_counts', 'assumption': ASSUMPTION}

    return {'name': 'zimmerit_action_count_growth', 'run': run,
            'requires_target': True, 'self_instance': True, 'assumption': ASSUMPTION}


# ── 2. spirit_of_rome：总部防御力差 × 单体 +A+B ──────────────────────────
@pattern('rome_hq_defense_count_buff')
def _rome_hq_defense_count_buff(actions, side, text, card_id):
    """「友方总部防御力每大于敌方总部 1 点，使 1 个友方步兵获得一次 +A+B。」"""
    match = ROME_RE.match((text or '').strip())
    if match is None:
        return None
    attack, defense = int(match.group('attack')), int(match.group('defense'))

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（1 个友方步兵）',
                    'assumption': ASSUMPTION}
        facts = gs.facts
        if getattr(target, 'owner', None) != side_ or not _on_board(target):
            return {'ok': False, 'reason': '目标不是我方在场单位', 'assumption': ASSUMPTION}
        if facts.get(target.card_id).get('type') != 'infantry':
            return {'ok': False, 'reason': '目标不是步兵（牌文限定"1 个友方步兵"）',
                    'assumption': ASSUMPTION}
        count = max(0, gs.players[side_].hq - gs.players[_other(side_)].hq)
        if count:
            target.attack_delta += attack * count
            target.defense_delta += defense * count
            mutations = getattr(actions_, 'mutations', None)
            if mutations is not None:
                mutations.append(Mutation('buff_scaled', target, value=count,
                                          attack=attack * count,
                                          defense=defense * count,
                                          based_on='总部防御力差'))
        gs.log.append(('rome_hq_defense_buff', side_, getattr(target, 'inst', None),
                       count, attack * count, defense * count))
        return {'ok': True, 'count': count, 'attack': attack * count,
                'defense': defense * count, 'target': getattr(target, 'inst', None),
                'assumption': ASSUMPTION}

    return {'name': 'rome_hq_defense_count_buff', 'run': run,
            'requires_target': True, 'player_target': True,
            'attack': attack, 'defense': defense, 'assumption': ASSUMPTION}


# ── 3. the_great_expanse：槽位补齐 + 全体 +N 攻击力 ──────────────────────
@pattern('great_expanse_slot_equalize_buff')
def _great_expanse_slot_equalize_buff(actions, side, text, card_id):
    """「使友方指挥点槽数与敌方相等。每获得 1 个指挥点槽，使所有友方单位获得一次 +N 攻击力。」"""
    match = EXPANSE_RE.match((text or '').strip())
    if match is None:
        return None
    attack = int(match.group('attack'))

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': ASSUMPTION}
        player = gs.players[side_]
        enemy = gs.players[_other(side_)]
        wanted = max(0, int(enemy.slots or 0) - int(player.slots or 0))
        added = 0
        if wanted > 0:
            from effect_registry import build
            plan = build('grant_cp_slot', None, None, '额外获得 %d 个指挥点槽。' % wanted)
            if plan is None:
                return {'ok': False, 'reason': '指挥点槽模板不可用（不猜）',
                        'assumption': ASSUMPTION}
            granted = plan['run'](actions_, side_)
            added = int(((granted.get('granted') or {}).get(side_) or {}).get('added') or 0)
        hits = []
        if added:
            for inst in list(player.units_on_board()):
                if inst is None:
                    continue
                inst.attack_delta += attack * added
                hits.append(getattr(inst, 'inst', None))
            mutations = getattr(actions_, 'mutations', None)
            if mutations is not None:
                mutations.append(Mutation('buff_scaled', None, value=added,
                                          attack=attack * added, hits=hits,
                                          based_on='获得指挥点槽数'))
        gs.log.append(('great_expanse_slots', side_, wanted, added, len(hits)))
        return {'ok': True, 'slots_wanted': wanted, 'slots_added': added,
                'attack': attack * added, 'hits': hits, 'assumption': ASSUMPTION}

    return {'name': 'great_expanse_slot_equalize_buff', 'run': run,
            'requires_target': False, 'attack': attack, 'assumption': ASSUMPTION}


# ── 4. halifax_b_mk_i：友方轰炸机部署 ⇒ 按其攻击力随机打 1 个敌方目标 ────
@pattern('halifax_bomber_deploy_scaled_damage')
def _halifax_bomber_deploy_scaled_damage(actions, side, text, card_id):
    """「友方轰炸机部署时，随机对 1 个敌方目标造成等同于其攻击力的伤害。」"""
    if HALIFAX_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, source=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': ASSUMPTION}
        bomber = source if source is not None else target
        if bomber is None:
            return {'ok': False, 'reason': '该效果需要被部署的轰炸机实例（source/target）',
                    'assumption': ASSUMPTION}
        facts = gs.facts
        if getattr(bomber, 'owner', None) != side_:
            return {'ok': False, 'reason': '被部署的单位不是我方', 'assumption': ASSUMPTION}
        if facts.get(bomber.card_id).get('type') != 'bomber':
            return {'ok': False, 'reason': '被部署的不是轰炸机（牌文限定"友方轰炸机"）',
                    'assumption': ASSUMPTION}
        amount = bomber.current_stats(facts, gs)['attack']
        import random_ops
        opponents = random_ops.enemy_targets(actions_, side_)
        if not opponents:
            gs.log.append(('halifax_no_target', side_, getattr(bomber, 'inst', None)))
            return {'ok': True, 'damage': 0, 'amount': amount, 'target': None,
                    'reason': '敌方没有可伤害的场上单位（零改动）', 'assumption': ASSUMPTION}
        victim = random_ops.effect_rng(actions_).choose(opponents)
        from damage import damage_unit
        actual = damage_unit(actions_, victim, amount, source='效果:哈利法克斯 B Mk I')
        gs.log.append(('halifax_damage', side_, getattr(bomber, 'inst', None),
                       getattr(victim, 'inst', None), amount, actual))
        return {'ok': True, 'damage': actual, 'amount': amount,
                'target': getattr(victim, 'inst', None),
                'bomber': getattr(bomber, 'inst', None), 'assumption': ASSUMPTION}

    return {'name': 'halifax_bomber_deploy_scaled_damage', 'run': run,
            'requires_target': False, 'requires_source': True, 'assumption': ASSUMPTION}


# ── 5. supply_shortage：授予"回合开始自伤"（残留句；委托既有层）──────────
@pattern('supply_shortage_grant_turn_damage')
def _supply_shortage_grant_turn_damage(actions, side, text, card_id):
    """残留句「使所有敌方单位获得：」——委托 `persistent_grants_and_surcharge.run`。"""
    if SUPPLY_RESIDUE_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': ASSUMPTION}
        import persistent_grants_and_surcharge as pgs
        outcome = pgs.run(actions_, side_, pgs.SUPPLY_SHORTAGE_TEXT)
        if outcome is None:
            return {'ok': False, 'reason': '既有授予执行层未识别该牌文', 'assumption': ASSUMPTION}
        return dict(outcome, template='supply_shortage_grant_turn_damage',
                    ledger='unit.granted_ability_text', assumption=ASSUMPTION)

    return {'name': 'supply_shortage_grant_turn_damage', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


# ── 6. corps_command：给最左/最右手牌授予"使用时"内层（残留句；委托既有层）─
@pattern('corps_command_edge_hand_grant')
def _corps_command_edge_hand_grant(actions, side, text, card_id):
    """残留句「使最左侧和最右侧手牌获得：」——委托 `hand_and_topdeck_choice.run`。"""
    if CORPS_RESIDUE_RE.match((text or '').strip()) is None:
        return None

    def _played_card(gs, side):
        """打出**之前**仍在手牌里的那张 `corps_command`：按牌文与既有层的常量精确比对，唯一命中才排除。

        牌文里的"最左侧和最右侧手牌"是**除本牌之外**的手牌（本牌正在被打出）；`_htc.run` 需要
        `card_inst` 才能排除它。实战路径里本卡由 `order_target_dispatch` 先派发、不会走到本 run；
        这里只是让"直接调用本模板"也保持同一行为（多于 1 张同名时返回 None，交给既有层如实报错）。
        """
        import hand_and_topdeck_choice as htc
        player = gs.players[side]
        hits = [card for card in player.hand
                if (gs.facts.get(getattr(card, 'card_id', '') or '').get('effect')
                    or '').strip() == htc.CORPS_TEXT]
        return hits[0] if len(hits) == 1 else None

    def run(actions_, side_, target=None, card_inst=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': ASSUMPTION}
        import hand_and_topdeck_choice as htc
        if card_inst is None:
            card_inst = _played_card(gs, side_)
        outcome = htc.run(actions_, side_, htc.CORPS_TEXT, card_inst=card_inst)
        if outcome is None:
            return {'ok': False, 'reason': '既有授予执行层未识别该牌文', 'assumption': ASSUMPTION}
        return dict(outcome, template='corps_command_edge_hand_grant',
                    ledger='card.granted_ability_text', assumption=ASSUMPTION)

    return {'name': 'corps_command_edge_hand_grant', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


# ── 7. out_with_the_old：触发其亡计 → 转换为「雅克-9」────────────────────
@pattern('out_with_old_deathrattle_then_convert')
def _out_with_old_deathrattle_then_convert(actions, side, text, card_id):
    """「指向 1 个受伤的苏联空军。触发其亡计，将其转换为“雅克-9”。」"""
    if OUT_OLD_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = getattr(actions_, 'gs', None)
        if gs is None:
            return {'ok': False, 'reason': '缺少对局上下文', 'assumption': ASSUMPTION}
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标（1 个受伤的苏联空军）',
                    'assumption': ASSUMPTION}
        facts = gs.facts
        row = facts.get(target.card_id)
        if not _on_board(target):
            return {'ok': False, 'reason': '目标不在场上', 'assumption': ASSUMPTION}
        if row.get('faction') != 'Soviet' or row.get('type') not in ('fighter', 'bomber'):
            return {'ok': False, 'reason': '目标不是苏联空军（牌文限定）', 'assumption': ASSUMPTION}
        if int(getattr(target, 'damage', 0) or 0) <= 0:
            return {'ok': False, 'reason': '目标未受伤（牌文限定"受伤的"）', 'assumption': ASSUMPTION}
        # ① 触发其亡计（与 death_rules 同一执行口径；不可执行 ⇒ 整条拒绝）
        import death_clause as dc
        steps, refusal = dc.executable_plan(target.card_id,
                                            facts.effective_text(target))
        if steps is None:
            reason = refusal if isinstance(refusal, str) else (refusal or {}).get('reason')
            return {'ok': False, 'reason': '目标的亡计不可执行（%s）⇒ 整条拒绝（不做一半）' % reason,
                    'assumption': ASSUMPTION}
        executed = []
        for step in steps:
            condition = step.get('condition')
            if condition is not None:
                import condition_slot as cs
                ok, reading = cs.evaluate(condition, facts, gs, target.owner,
                                          actions_, actor=target)
                if not ok:
                    executed.append({'template': step.get('template'),
                                     'skipped': 'condition_false', 'reading': reading})
                    continue
            if step.get('self_instance'):
                result = step['run'](actions_, target.owner, target)
            else:
                result = step['run'](actions_, target.owner, None)
            executed.append({'template': step.get('template'), 'fragment': step.get('fragment'),
                             'result': result})
        # ② 转换为「雅克-9」（原地替换的唯一写点）
        import effects_transform_batch as tb
        resolved = tb._resolved_unit(facts, '雅克-9')
        if not resolved.ok:
            return {'ok': False, 'reason': resolved.reason, 'executed': executed,
                    'assumption': ASSUMPTION}
        outcome = tb._convert(actions_, target, resolved.card_id, source='out_with_the_old')
        if not outcome.get('ok'):
            return {'ok': False, 'reason': '转换失败：%s' % outcome.get('reason'),
                    'executed': executed, 'assumption': ASSUMPTION}
        gs.log.append(('out_with_the_old', side_, outcome.get('old'), outcome.get('new'),
                       len(executed)))
        return {'ok': True, 'deathrattle_steps': executed,
                'converted': outcome.get('new'), 'old': outcome.get('old'),
                'card_id': resolved.card_id, 'assumption': ASSUMPTION}

    return {'name': 'out_with_old_deathrattle_then_convert', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


declare_priority(PRIORITY)
