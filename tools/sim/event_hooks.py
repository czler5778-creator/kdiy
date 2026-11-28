"""受伤事件的**触发派发**（ITEM-0091 第三十批，Lead 写域）。

背景：`damage.py` 首行一直写着"死亡/受伤全卡触发链仍需后续事件结算层"——
死亡有 `death_rules.resolve_death`，**受伤没有**：`damage_unit` 从不产生事件，
于是"本单位受到伤害时，…"这类牌虽然能编译，却没有任何结算入口。

本模块是**最小可用**的那一步：`damage_unit` 在扣完血后调用 `on_unit_damaged`，
由它按受害者**自身**编译出的模板决定触发什么。目前只接了一条（HQ 防御力联动），
其余受伤触发（溢出的伤害转移、计数型）仍待接入——**不假装覆盖面**。

与规则注册表的关系（未完成）：`actions.rules` / `drain_events` 已有"事件 → 规则"的骨架，
但目前只有 `destroyed` 在用。本模块走的是"按模板名直查"的窄路子，
把它整体迁到规则注册表是后续工作（已登记），迁移时必须保持本文件的测试全绿。
"""
import re

import effect_lang
from facts import FRONTLINE, SUPPORT

# 本模块负责的模板名 → 它认的触发句（可多条：同一个模板可能被两种时机触发）
TRIGGERS_ON_DAMAGE = {
    'hq_defense_from_event': ('本单位受到伤害时', '本单位造成伤害时'),
    # goal 轮 53：`reckless_assault` 授予来的内层「本单位造成伤害时，对友方总部造成等量伤害。」
    'hq_self_damage_from_event': ('本单位造成伤害时',),
}


def _compiled(gs, inst):
    """旧口径：**第一个能编译的**牌文模板（印刷 → 拼接串 → 授予片段）；没有则 `None`。

    保留给**不区分触发面**的调用点（6 处）。需要按触发面挑选的地方用 `_compiled_all`。
    """
    out = _compiled_all(gs, inst)
    return out[0][0] if out else None   # _compiled_all 的元素是 (compiled, source_text)


def _compiled_all(gs, inst):
    """自身牌文（或**被授予的片段**）逐个编译成功的 `(compiled, source_text)` 列表（可能为空）。

    调用点**按触发面挑选**：不能简单取第一个（印刷文本如「闪击」会先命中，
    于是授予来的触发句永远轮不到——本轮实测）。

    goal 轮 51：此前只对"印刷＋授予"的**拼接串**编译一次，于是**授予来的触发句**
    （`vanguard` 的「本单位造成伤害时，使友方总部获得同等防御力。」）永远进不了伤害触发面。
    现在依次试：印刷文本 → 拼接串（保持既有行为）→ **每条授予片段单独编译**，
    并返回真正编译成功的那段文本，供调用点在该段里校验触发句。
    """
    card_type = gs.facts.get(inst.card_id).get('type')
    candidates = [(gs.facts.effective_text(inst) or '').strip(),
                  (gs.facts.grant_aware_text(inst) or '').strip()]
    candidates.extend((frag or '').strip()
                      for frag in (getattr(inst, 'granted_ability_text', None) or []))
    seen = set()
    out = []
    for text in candidates:
        if not text or text in seen:
            continue
        seen.add(text)
        compiled = effect_lang.compile_effect(text, card_type)
        if compiled is not None:
            out.append((compiled, text))
    return out


def _dispatch(actions, inst, amount, trigger_text):
    """按模板名直查派发一次；触发句不在牌文里就返回 None。"""
    if not amount or inst is None:
        return None
    gs = actions.gs
    if getattr(inst, 'zone', None) not in (SUPPORT, FRONTLINE):
        return None
    # goal 轮 51：**按触发面挑选**候选（印刷／拼接串／每条授予片段），
    # 并要求触发句出现在**真正编译成功的那段文本**里。
    picked = None
    for compiled, source_text in _compiled_all(gs, inst):
        if trigger_text in TRIGGERS_ON_DAMAGE.get(compiled['name'], ()) \
                and trigger_text in source_text:
            picked = compiled
            break
    if picked is None:
        return None
    compiled = picked
    result = compiled['run'](actions, inst.owner, amount=amount)
    return {'template': compiled['name'], 'trigger': trigger_text, 'result': result,
            'note': '伤害触发：由 event_hooks 直查模板名派发（尚未并入 actions.rules）'}


def on_unit_damaged(actions, inst, amount):
    """「本单位受到伤害时」——由 `damage.damage_unit` 在扣血后调用。"""
    from event_program import plan_event, execute_program
    from actions import Event
    if inst is not None:
        text = actions.gs.facts.grant_aware_text(inst) or ''
        program = plan_event('damaged', text, actions.gs.facts)
        if program is not None:
            event = Event('damaged', side=inst.owner, inst=inst, amount=amount)
            return [{'template': program.steps[0].template, 'source': inst.inst,
                     'trigger': '本单位受到伤害时',
                     'result': execute_program(actions, event, program),
                     'note': '共享事件计划：完整单句、条件和绑定预检'}]
    result = [entry for entry in (_dispatch(actions, inst, amount, '本单位受到伤害时'),) if entry]
    # goal 第 24 批：族批 `effects_damage_mods_batch` 的**受伤转移** body
    # （「钳击：本单位受到伤害时，改为由钳击同伴承受。」／「“X”受到伤害时，改为由本单位承受。」）
    # ——由族层提供执行体（含定向转移与标记），这里只追加调用。
    # **只做一层**：转移后产生的第二次受伤事件不得再跑一遍转移 body，否则两个同牌互相钳击的单位
    # 会互转成无限链（族批测试 `test_pincer_transfer...` 在真实接线后立刻挂死，实测堆栈停在
    # `effect_lang.compile_effect`）。深度守卫放在唯一调用点，语义＝"一次伤害最多转移一层"。
    _gs = actions.gs
    if getattr(_gs, '_damage_body_depth', 0) < 1:
        _gs._damage_body_depth = getattr(_gs, '_damage_body_depth', 0) + 1
        try:
            import effects_damage_mods_batch as _dmg
            result.extend(_dmg.on_unit_damaged_bodies(actions, inst, amount) or [])
        except Exception as exc:                              # noqa: BLE001
            _gs.log.append(('damaged_bodies_error', inst.inst, type(exc).__name__))
        finally:
            _gs._damage_body_depth -= 1
    return result


def on_unit_dealt_damage(actions, inst, amount, to_hq=False):
    """「本单位造成伤害时」——由 `combat.attack` 在伤害落定后调用。"""
    out = [entry for entry in (_dispatch(actions, inst, amount, '本单位造成伤害时'),) if entry]
    hq_entry = _dispatch_hq_damage_clause(actions, inst, amount, to_hq)
    if hq_entry:
        out.append(hq_entry)
    return out


# 形状②专用（第十二批）：只认「本单位对（敌方）总部造成伤害（时|后），」——
# 与形状①「本单位造成伤害时」（任意伤害）**互斥**：形状①走既有按模板名的窄路。
# 上轮失败根因＝过宽正则把形状①也吃了 → 同一次伤害派发两次（28 != 24）。
HQ_DAMAGE_CLAUSE_RE = re.compile(r'^\s*本单位对(?:敌方)?总部造成伤害(?:时|后)\s*[，,]')
_UNMODELED_COND_RE = re.compile(r'若|如果|否则')


def _dispatch_hq_damage_clause(actions, inst, amount, to_hq):
    """「本单位对敌方总部造成伤害时/后」→ 编译该实例效果并执行（仅对总部伤害、仅句首从句）。

    轮 134（W-02 余量）：候选文本＝**印刷文本 ＋ 每条授予片段**（逐片尝试）——`defeat_in_detail`
    这类"授予来的触发句"因此可派发；授予片段不参与钳击门控（它不属于印刷牌文的钳击前缀）。
    """
    if not to_hq or not amount or inst is None:
        return None
    gs = actions.gs
    if getattr(inst, 'zone', None) not in (SUPPORT, FRONTLINE):
        return None
    from effect_lang import strip_granted_abilities
    printed = strip_granted_abilities(gs.facts.grant_aware_text(inst) or '')  # 引号内（授予他方）不算本牌触发
    candidates = [printed]
    candidates.extend((frag or '').strip()
                      for frag in (getattr(inst, 'granted_ability_text', None) or []))
    text = next((item for item in candidates if item and HQ_DAMAGE_CLAUSE_RE.match(item)), None)
    if text is None:
        return None
    if _UNMODELED_COND_RE.search(text):           # 条件未建模 → 拒绝（宁可漏结算）
        gs.log.append(('hq_damage_clause_skipped_unmodeled', inst.inst, text[:24]))
        return None
    # 编译**命中的那条文本**（印刷或授予片段）——不能再用 `_compiled` 的"首个可编译"，
    # 否则有印刷牌文的单位会派发到印刷模板（轮 134 逐片化修正）。
    compiled = effect_lang.compile_effect(text, gs.facts.get(inst.card_id).get('type'))
    if not compiled:
        return None
    # 自指效果（"…时/后，升为老兵/本单位/获得…"）需把**该实例自己**作为目标传入；
    # 与 turn_flow 的回合开始执行器同口径（promote 等声明 requires_target=False 但行为上要自身）。
    self_ref = re.match(r'^\s*本单位对(?:敌方)?总部造成伤害(?:时|后)\s*[，,]\s*'
                        r'(?:升为|本单位|获得|具有|得到)', text)
    try:
        if self_ref:
            result = compiled['run'](actions, inst.owner, amount=amount, target=inst)
        else:
            result = compiled['run'](actions, inst.owner, amount=amount)
    except TypeError:
        # 回退时**保留 target**（有些模板不收 amount，但自指效果仍要自身实例）
        if self_ref:
            result = compiled['run'](actions, inst.owner, target=inst)
        else:
            result = compiled['run'](actions, inst.owner)
    except Exception as exc:
        result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
    return {'template': compiled['name'], 'trigger': '本单位对敌方总部造成伤害(时|后)',
            'result': result, 'note': '形状②：仅对总部伤害触发，与形状①互斥'}


# 第十批：**句法驱动的通用派发已撤下**（见下）。
# 撤下原因：它按"牌文含造成伤害从句"就执行整牌效果，与既有**按模板名**派发叠加后
# 改变了触发计数语义 —— `test_dealt_damage_trigger_is_wired_in_combat` 实测 28 != 24。
# 依据本会话纪律：行为语义变化必须有明确依据与逐卡归因，不能顺手并线；故先撤回原状。
def _dispatch_damage_clause(actions, inst, amount):
    """通用派发：牌文含造成伤害从句 → 编译并执行；条件未建模则拒绝。"""
    if not amount or inst is None:
        return None
    gs = actions.gs
    if getattr(inst, 'zone', None) not in (SUPPORT, FRONTLINE):
        return None
    text = gs.facts.grant_aware_text(inst) or ''
    if not DAMAGE_CLAUSE_RE.search(text):
        return None
    if _UNMODELED_COND_RE.search(text):
        gs.log.append(('dealt_damage_skipped_unmodeled', inst.inst, text[:24]))
        return None
    compiled = _compiled(gs, inst)
    if not compiled:
        return None
    try:
        result = compiled['run'](actions, inst.owner, amount=amount)
    except TypeError:
        try:
            result = compiled['run'](actions, inst.owner)
        except Exception as exc:
            result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
    except Exception as exc:
        result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
    return {'template': compiled['name'], 'trigger': '造成伤害从句(句法驱动)',
            'result': result, 'note': '通用派发：编译整牌效果后执行（条件未建模则拒绝）'}


# 抽牌惩罚族的模板名与触发句（第三十二批）
TRIGGERS_ON_DRAW = {'damage_enemy_hq_on_draw': '敌方每抽'}


def on_cards_drawn(actions, side, count):
    """「敌方每抽 N 张牌」——由 `Deck.draw` 在抽牌完成后调用（`side` 是**抽牌方**）。

    惩罚来源在**抽牌方的敌方场上**，所以扫对手的棋盘；一次抽牌对每个来源各结算一次。
    """
    if not count:
        return []
    gs = actions.gs
    opponent = 'opp' if side == 'self' else 'self'
    player = getattr(gs, 'players', {}).get(opponent)
    if player is None:
        return []
    out = []
    for inst in player.units_on_board():
        if getattr(inst, 'zone', None) not in (SUPPORT, FRONTLINE):
            continue
        text = gs.facts.grant_aware_text(inst) or ''
        if not text.strip():
            continue
        compiled = effect_lang.compile_effect(text, gs.facts.get(inst.card_id).get('type'))
        if not compiled:
            continue
        trigger_text = TRIGGERS_ON_DRAW.get(compiled['name'])
        if not trigger_text or trigger_text not in text:
            continue
        result = compiled['run'](actions, inst.owner, drawn=count)
        out.append({'template': compiled['name'], 'source': inst.inst,
                    'result': result,
                    'note': '抽牌触发：由 event_hooks 直查模板名派发（尚未并入 actions.rules）'})
    return out


def notify_draw(actions, side, count, extra=True, overflow=0, cards=None):
    """**牌真的离开牌库进入手牌**之后统一通知（抽牌惩罚的唯一入口）。

    第三十八批：独立验证 IND-0091-001 指出，抽牌惩罚原先只挂在 `Deck.draw`，
    而亡计抽牌／具名抽取／筛选抽牌／卡组顶选取四条真实路线会绕过它——
    牌进了手牌却没有触发。现在所有入口都调用本函数。
    没有 `drain_events` 的调用方（裸测试替身）静默跳过，不抛异常。
    """
    if not (count or overflow) or not hasattr(actions, 'drain_events'):
        return None
    if extra and hasattr(actions, 'resolve_extra_draw_counters'):
        actions.resolve_extra_draw_counters(side, count + overflow)
    from actions import Event
    if count:
        actions.drain_events(Event('drawn', side=side, count=count,
                                   cards=list(cards or ())))
    return count


# 「总部获得防御力时」的观察者模板（第四十四批）
HQ_DEFENSE_WATCHERS = {
    'friendly_hq_extra': 'own',        # 自家总部获得时
    'enemy_hq_to_attack': 'opponent',  # 敌方总部获得时
}


def on_hq_defense_gained(actions, side, amount):
    """某方总部获得防御力后派发观察者（`side` 是**获得防御力的那一方**）。"""
    # 独立验证 IND-0091-005：入口统一校验（纵深防御）——非负整数、排除 bool、0 不派发。
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        return []
    gs = actions.gs
    out = []
    for owner in ('self', 'opp'):
        player = getattr(gs, 'players', {}).get(owner)
        if player is None:
            continue
        for inst in player.units_on_board():
            text = gs.facts.grant_aware_text(inst) or ''
            if not text.strip():
                continue
            compiled = effect_lang.compile_effect(text, gs.facts.get(inst.card_id).get('type'))
            if not compiled:
                continue
            # 注意：表以**kind** 为键（friendly_hq_extra／enemy_hq_to_attack），不是模板名
            kind = compiled.get('kind')
            who = HQ_DEFENSE_WATCHERS.get(kind)
            if who is None:
                continue
            wanted_side = owner if who == 'own' else ('opp' if owner == 'self' else 'self')
            if side != wanted_side:
                continue
            target = inst if kind == 'enemy_hq_to_attack' else None
            out.append({'template': compiled['name'], 'trigger': 'hq_defense_gained',
                        'source': inst.inst,
                        'result': compiled['run'](actions, inst.owner, target=target,
                                                  amount=amount)})
    # 轮 249：**「友方总部获得防御力时，…」通用观察者**（正文按「，」拆分逐句执行）。
    out.extend(_hq_event_observers(actions, side, '友方总部获得防御力时'))
    return out

# ── 总部事件观察者（轮 249）────────────────────────────────────
HQ_EVENT_HEADS = ('友方总部获得防御力时', '友方总部受到伤害时')


def _hq_event_observers(actions, side, head):
    """派发「<head>，…」的观察者：只对该方的持有者生效（head 里的"友方"＝持有者自己）。"""
    gs = actions.gs
    out = []
    for owner in ('self', 'opp'):
        if owner != side:
            continue
        player = getattr(gs, 'players', {}).get(owner)
        if player is None:
            continue
        for inst in player.units_on_board():
            text = (gs.facts.grant_aware_text(inst) or '').strip()
            if not text.startswith(head + '，'):
                continue
            body = text[len(head) + 1:].strip()
            # 轮 250：**增益＋条件晋升**复合句（`252nd_rifles`，无「一回合一次」⇒ 可累计）。
            _promote_m = re.fullmatch(
                r'获得 \+(\d+) 攻击力，然后若攻击力不小于 (\d+)，升为老兵。', body)
            if _promote_m is not None:
                _atk = int(_promote_m.group(1))
                _need = int(_promote_m.group(2))
                inst.attack_delta += _atk
                _attack_now = inst.current_stats(gs.facts, gs=gs)['attack']
                _promoted = False
                if _attack_now >= _need:
                    import promotion as _promotion
                    _res = _promotion.Promotion(gs).promote(inst)
                    _promoted = bool(_res.get('ok'))
                out.append({'template': 'hq_event_buff_then_promote', 'trigger': head,
                            'source': inst.inst,
                            'result': {'ok': True, 'attack': _atk, 'attack_now': _attack_now,
                                       'need': _need, 'promoted': _promoted,
                                       'assumption': '判定用加后当前攻击力（R41 被动不选靶）'}})
                continue
            try:
                import promote_deploy_face as _pdf
                receipt = _pdf.run_face_body(actions, inst, body, 'hq_event_face')
            except Exception as exc:                         # noqa: BLE001
                receipt = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
            out.append({'template': 'hq_event_face', 'trigger': head,
                        'source': inst.inst, 'result': receipt})
    if out:
        records = getattr(gs, 'hq_event_triggers', None)
        if records is None:
            records = []
            gs.hq_event_triggers = records
        records.extend(out)
    return out


def on_hq_damaged(actions, side, amount):
    """某方总部**受到伤害**后派发「友方总部受到伤害时，…」观察者（`side`＝受伤方）。"""
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        return []
    return _hq_event_observers(actions, side, '友方总部受到伤害时')


# ── 攻击时（第十五批，主线"先接线"）────────────────────────────
# 「本单位攻击时，…」：在**伤害结算之前**由 combat.attack 调用（顺序为假设，见 assumption）。
# 与「本单位对敌方总部造成伤害时/后」（形状②）互斥：那条在对总部的**伤害落定后**触发。
ATTACK_CLAUSE_RE = re.compile(r'^\s*本单位攻击时\s*[，,]')


def on_unit_attacks(actions, attacker):
    """攻击时触发的通用执行器：编译该实例效果并执行；未建模条件拒绝。"""
    if attacker is None:
        return []
    gs = actions.gs
    if getattr(attacker, 'zone', None) not in (SUPPORT, FRONTLINE):
        return []
    raw = gs.facts.grant_aware_text(attacker) or ''
    from effect_lang import strip_granted_abilities
    text = strip_granted_abilities(raw)
    # 轮 151：`本单位攻击时，对相邻敌方目标造成…` 由 combat.attack 的专用派发结算（目标是攻击目标），
    # 不再走通用攻击时执行器（通用执行器没有 target 槽）。
    try:
        import effects_attack_adjacent_to_target as _aat_probe
        if _aat_probe.plan(text) is not None:
            return []
        import effects_attack_reset_target_power as _arps_probe
        if _arps_probe.plan(text) is not None:
            return []
    except Exception:                                    # noqa: BLE001
        pass
    # goal 第 21 批：**钳击门控**——剥掉「钳击：」前缀再匹配触发头，且要求配对生效
    import pincer_rules
    text, _pincer_ok = pincer_rules.gated_text(gs, attacker)
    text = strip_granted_abilities(text)
    if not ATTACK_CLAUSE_RE.match(text):
        return []
    if not _pincer_ok:
        gs.log.append(('pincer_inactive_clause', attacker.inst, 'attack_on'))
        return []
    if _UNMODELED_COND_RE.search(text):
        gs.log.append(('attack_clause_skipped_unmodeled', attacker.inst, text[:24]))
        return []
    compiled = _compiled(gs, attacker)
    if not compiled:
        return []
    self_ref = re.match(r'^\s*本单位攻击时\s*[，,]\s*(?:升为|本单位|获得|具有|得到)',
                        text)
    # goal 第 38 批：判据从"句首动词正则"换成**模板自描述**——`463rd_battalion` 的
    # 「本单位攻击时，**随机**对同一阵线 1 个敌方目标造成 1 点伤害。」旧正则接不到（动词表里没有「随机」），
    # 于是声明了 `self_instance` 的模板拿不到攻击者实例。两者取或，行为向后兼容。
    needs_self = bool(self_ref) or bool(compiled.get('self_instance')) \
        or bool(compiled.get('requires_source'))
    try:
        if needs_self:
            result = compiled['run'](actions, attacker.owner, target=attacker)
        else:
            result = compiled['run'](actions, attacker.owner)
    except TypeError:
        result = compiled['run'](actions, attacker.owner)
    except Exception as exc:
        result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
    entry = {'template': compiled['name'], 'trigger': '本单位攻击时',
             'source': attacker.inst, 'result': result,
             'assumption': '攻击时在伤害结算之前执行（未核实）'}
    records = getattr(gs, 'attack_clause_triggers', None)
    if records is None:
        records = []
        gs.attack_clause_triggers = records
    records.append(entry)
    return [entry]

# ── 攻击后（第十七批）────────────────────────────────────────
# 「本单位攻击后，…」：与「本单位攻击时」分开——本层在**伤害与反击结算之后**由 combat.attack 调用。
# goal 第 34 批：允许「本单位**攻击敌方总部**后，…」（`seek_and_destroy` 等把触发收窄到打总部）。
# 轮 235：补「对战并存活后／交战并存活后」（此前只认「攻击(并存活)后」⇒ 7 张静默不执行）。
ATTACK_AFTER_RE = re.compile(
    r'^\s*本单位(?:(?:攻击(?P<hq>敌方总部)?)|(?:对战|交战))并?存活后\s*[，,]')
ATTACK_AFTER_PLAIN_RE = re.compile(r'^\s*本单位攻击(?P<hq>敌方总部)?后\s*[，,]')


def on_unit_attacked(actions, attacker, target_hq=False):
    # 轮 332：`kawasaki_ki10`（友方日本单位攻击后 +1 攻）/`infantry_regiment_25`（词条≥2 攻击 ⇒ 总部 +2 防）。
    import residual_family_a as _rfa_attacked
    _rfa_side = getattr(attacker, 'owner', None)
    try:
        _rfa_attacked.on_friendly_attack(actions, _rfa_side, attacker)
    except Exception:                                # noqa: BLE001
        pass
    try:
        _rfa_attacked.on_friendly_attack_hq_defense(actions, _rfa_side, attacker)
    except Exception:                                # noqa: BLE001
        pass
    """攻击后触发的通用执行器：编译该实例效果并执行；未建模条件拒绝。"""
    if attacker is None:
        return []
    gs = actions.gs
    if getattr(attacker, 'zone', None) not in (SUPPORT, FRONTLINE):
        return []
    from effect_lang import strip_granted_abilities
    import pincer_rules
    text, _pincer_ok = pincer_rules.gated_text(gs, attacker)
    text = strip_granted_abilities(text)
    # 轮 134（W-02 余量）：候选文本＝印刷（钳击门控）＋**每条授予片段**（逐片，不受钳击门控）。
    candidates = [(text, _pincer_ok)]
    candidates.extend(((frag or '').strip(), True)
                      for frag in (getattr(attacker, 'granted_ability_text', None) or []))
    matched = None
    for candidate, pincer_ok in candidates:
        if not candidate:
            continue
        after = ATTACK_AFTER_RE.match(candidate) or ATTACK_AFTER_PLAIN_RE.match(candidate)
        if not after:
            continue
        if after.group('hq') and not target_hq:
            continue
        matched = (candidate, pincer_ok, after)
        break
    if matched is None:
        return []
    text, _pincer_ok, _after = matched
    if not _pincer_ok:
        gs.log.append(('pincer_inactive_clause', attacker.inst, 'attack_after'))
        return []
    if _UNMODELED_COND_RE.search(text):
        gs.log.append(('attack_after_skipped_unmodeled', attacker.inst, text[:24]))
        return []
    # 逐片化：编译**命中的那条文本**（印刷或授予片段），避免派发到印刷模板。
    compiled = effect_lang.compile_effect(text, gs.facts.get(attacker.card_id).get('type'))
    if not compiled:
        return []
    # 轮 235：self_ref 判据补「对战/交战并存活后」（否则 self_buff/升老兵拿不到自身实例，
    # 实测报「该效果需要自身实例」）。
    self_ref = re.match(
        r'^\s*本单位(?:(?:攻击(?:敌方总部)?)|(?:对战|交战))(?:并?存活)?后\s*[，,]\s*'
        r'(?:升为|本单位|获得|具有|得到)', text)
    # goal 通道级（2026-10-17）：与 `on_unit_attacks`（goal 第 38 批）同形——判据从"句首动词正则"
    # 换成**模板自描述**（`self_instance`／`requires_source`），否则声明 `self_instance` 的
    # 「攻击后移除自身」类模板拿不到攻击者实例（`salamander`）。
    needs_self = bool(self_ref) or bool(compiled.get('self_instance')) \
        or bool(compiled.get('requires_source'))
    try:
        if needs_self:
            result = compiled['run'](actions, attacker.owner, target=attacker)
        else:
            result = compiled['run'](actions, attacker.owner)
    except TypeError:
        result = compiled['run'](actions, attacker.owner)
    except Exception as exc:
        result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
    entry = {'template': compiled['name'], 'trigger': '本单位攻击后',
             'source': attacker.inst, 'result': result,
             'assumption': '攻击后在伤害与反击结算之后执行（未核实）'}
    records = getattr(gs, 'attack_after_triggers', None)
    if records is None:
        records = []
        gs.attack_after_triggers = records
    records.append(entry)
    return [entry]

# ── 攻击并消灭（第十八批）────────────────────────────────────
# 「本单位攻击并消灭（N 个单位）后/时，…」：由 combat.attack 在**确认目标已被本次攻击消灭**后调用。
# goal 第 6 批（2026-10-16）：把杀伤触发从「本单位攻击并消灭」扩到**同一时机的全部写法**——
# 「本单位消灭 (N 个)单位时/后，…」（实测 7 张：142nd／77th／dornier_do_217／hudson_mk_iii／
# ju_88_g6／p47d_thunderbolt／641st_rifles_vet）。**排除**以「亡计：」开头的条件式（641st_rifles_vet
# 的「若本回合本单位消灭过敌方单位」是死亡条件，不属于杀伤触发）。
# 边界（未核实，写进记录）：派发点仍是**攻击消灭**（`combat.attack` 确认目标离场后）；
# 效果型消灭（destroy_unit 由其它效果触发）没有"消灭者"归属，本批不覆盖。
# 轮 233：补「对战并消灭」（`204th_guards` 等 12 张）——此前只认「攻击并消灭」，
# 导致 `on_unit_killed` 直接 return []，击杀后的授予关键词/临时关键词全部静默不执行。
KILL_CLAUSE_RE = re.compile(
    r'^\s*本单位(?:(?:攻击|对战|战斗)并)?消灭(?: *\d+ *个)?(?:敌方)?单位(?:时|后)?\s*[，,]')
KILL_CLAUSE_HEAD_RE = re.compile(r'^\s*本单位(?:攻击并)?消灭')


def on_unit_killed(actions, attacker, target=None):
    """攻击消灭目标后的通用执行器。

    goal 第 6 批：杀伤触发覆盖全部「本单位（攻击并）消灭…时/后，…」写法。
    `requires_victim` 的效果（如「将被消灭单位的复制加入手牌」）把**被消灭者**当 `target` 传入；
    其余自指形状仍传施放者自身（与既有口径一致）。
    """
    if attacker is None:
        return []
    gs = actions.gs
    from effect_lang import strip_granted_abilities
    import pincer_rules
    text, _pincer_ok = pincer_rules.gated_text(gs, attacker)
    text = strip_granted_abilities(text)
    if not KILL_CLAUSE_RE.match(text):
        return []
    if not _pincer_ok:
        gs.log.append(('pincer_inactive_clause', attacker.inst, 'kill'))
        return []
    if _UNMODELED_COND_RE.search(text):
        gs.log.append(('kill_clause_skipped_unmodeled', attacker.inst, text[:24]))
        return []
    compiled = _compiled(gs, attacker)
    if not compiled:
        return []
    needs_victim = bool(compiled.get('requires_victim'))
    passed = target if needs_victim else attacker
    try:
        result = compiled['run'](actions, attacker.owner, target=passed)
    except TypeError:
        result = compiled['run'](actions, attacker.owner)
    except Exception as exc:
        result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
    entry = {'template': compiled['name'], 'trigger': '本单位消灭（攻击确认离场）',
             'source': attacker.inst, 'killed': getattr(target, 'inst', None),
             'target_passed': 'victim' if needs_victim else 'self',
             'result': result,
             'assumption': '以"目标被本次攻击消灭（离场到弃牌）"为判据；效果型消灭的消灭者归属未建模；溢出伤害转移未建模'}
    records = getattr(gs, 'kill_clause_triggers', None)
    if records is None:
        records = []
        gs.kill_clause_triggers = records
    records.append(entry)
    return [entry]

# ── 收缴（R44，轮 239）──────────────────────────────────────────────
def on_seize(actions, attacker, target):
    """R44（所有者截图原文）：友方回合，收缴卡牌消灭敌方单位时，
    将被消灭单位的 1/1 复制加入手牌，其至多花费 3 点指挥点。

    与击杀/攻击从句文本**无关**（只看关键词/属性），单独成函数，由 `combat.attack` 在确认目标离场后调用。
    """
    if attacker is None or target is None:
        return None
    gs = actions.gs
    if getattr(gs, 'active', None) != getattr(attacker, 'owner', None):
        return None
    flags = getattr(attacker, 'granted_keywords', None) or set()
    attrs = gs.facts.effective_attributes(attacker) or ()
    # 轮 334：`raf_mitchell`「若被守护，具有收缴」（条件授予，只读求值，不写回词条）。
    _rfe_seize = False
    try:
        if getattr(attacker, 'card_id', None) == 'raf_mitchell':
            import residual_family_e as _rfe_seize_mod
            _rfe_seize = 'seize' in _rfe_seize_mod.granted_keywords(gs, attacker)
    except Exception:                                # noqa: BLE001
        _rfe_seize = False
    if 'seize' not in flags and 'seize' not in attrs and not _rfe_seize:
        return None
    printed = gs.facts.get(target.card_id)
    copy = gs.new_instance(target.card_id, attacker.owner, 'hand')
    copy.attack_delta = 1 - int(printed.get('attack') or 0)
    copy.defense_delta = 1 - int(printed.get('defense') or 0)
    copy.cost_delta = min(3, int(printed.get('cost') or 0)) - int(printed.get('cost') or 0)
    gs.players[attacker.owner].hand.append(copy)
    seized = getattr(gs, 'seized_copies', None)
    if seized is None:
        seized = []
        gs.seized_copies = seized
    seized.append(copy.inst)
    entry = {'copy': copy.inst, 'card_id': target.card_id,
             'cost_delta': copy.cost_delta, 'attack': 1, 'defense': 1,
             'assumption': 'R44 截图：1/1 复制加入手牌、至多花费 3 点；只在本方回合生效'}
    records = getattr(gs, 'seize_triggers', None)
    if records is None:
        records = []
        gs.seize_triggers = records
    records.append(entry)
    gs.log.append(('seize_copy_added', attacker.inst, target.card_id, copy.inst))
    return entry


# ── 被攻击方观察者（第二十三批）────────────────────────────────
# 「友方单位被攻击时，使其在伤害造成前…」：由 combat.attack 在**伤害结算之前**调用，
# 扫描**被攻击方**棋盘，并把**受击单位**作为 target 传入（牌文都写「使「其」…」）。
FRIENDLY_ATTACKED_RE = re.compile(r'^\s*友方单位被攻击时\s*[，,]')


def on_friendly_unit_attacked(actions, defender_side, target):
    """被攻击方的「友方单位被攻击时，…」观察者（受击前反应）。"""
    if target is None:
        return []
    gs = actions.gs
    player = getattr(gs, 'players', {}).get(defender_side)
    if player is None:
        return []
    out = []
    for inst in list(player.units_on_board()):
        from effect_lang import strip_granted_abilities
        text = strip_granted_abilities(gs.facts.effective_text(inst) or '')
        if not FRIENDLY_ATTACKED_RE.match(text):
            continue
        if _UNMODELED_COND_RE.search(text):
            gs.log.append(('friendly_attacked_skipped_unmodeled', inst.inst, text[:24]))
            continue
        compiled = _compiled(gs, inst)
        if not compiled:
            continue
        try:
            result = compiled['run'](actions, inst.owner, target=target)
        except TypeError:
            result = compiled['run'](actions, inst.owner)
        except Exception as exc:
            result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        out.append({'template': compiled['name'], 'trigger': '友方单位被攻击时',
                    'source': inst.inst, 'target': target.inst, 'result': result,
                    'assumption': '受击前反应：在伤害结算之前施加（未核实）'})
    if out:
        records = getattr(gs, 'friendly_attacked_triggers', None)
        if records is None:
            records = []
            gs.friendly_attacked_triggers = records
        records.extend(out)
    return out

# ── 移至前线（第二十六批）────────────────────────────────────
# 「（被）移至前线时，…」：由 movement.move 在**落点确定之后**调用；自指形状（效果作用于本单位）。
MOVE_FRONTLINE_RE = re.compile(r'^\s*(?:被)?移至前线时\s*[，,]')


def grant_hq_keyword(gs, side, keyword):
    """总部关键词的共同授予入口；到该方下个回合开始清除。"""
    store = getattr(gs, 'hq_keywords', None)
    if store is None:
        store = {}
        gs.hq_keywords = store
    store.setdefault(side, set()).add(keyword)
    clear_on = getattr(gs, 'hq_kw_clear_on', None)
    if clear_on is None:
        clear_on = set()
        gs.hq_kw_clear_on = clear_on
    clear_on.add(side)


def on_unit_moved(actions, inst, zone, origin=None):
    """移至前线时的通用执行器（自指形状）。"""
    if inst is None:
        return []
    from facts import FRONTLINE
    if zone != FRONTLINE:
        return []
    gs = actions.gs
    from effect_lang import strip_granted_abilities
    text = strip_granted_abilities(gs.facts.effective_text(inst) or '')
    if not MOVE_FRONTLINE_RE.match(text):
        return []
    if _UNMODELED_COND_RE.search(text):
        gs.log.append(('move_frontline_skipped_unmodeled', inst.inst, text[:24]))
        return []
    compiled = _compiled(gs, inst)
    if not compiled:
        # W-05（轮 125）：整卡编译不出、但**从句**可执行的「（被）移至前线时，…」自指形状
        # （`m3_lee` 的卡组全体 +1 攻击、`panther_a` 的"下个敌方回合无法抽牌"时限限制）。
        # 把从句派发交给 `move_observer._self_trigger`（该层本来就是这条执行路径：
        # ① 时限限制层优先 ② 从句单独编译执行），本函数只补**生产入口的 fallback**；
        # 已有整卡模板的卡继续走上面的通用路径（不重复派发）。
        try:
            import move_observer as _mo
            receipt = _mo._self_trigger(actions, inst.owner, inst, zone)
        except Exception as exc:                            # noqa: BLE001
            gs.log.append(('move_frontline_fallback_error', inst.inst,
                           '%s: %s' % (type(exc).__name__, exc)))
            return []
        if receipt is None:
            return []
        entry = {'template': receipt.get('handler') or 'move_observer_clause',
                 'trigger': '(被)移至前线时（从句 fallback）', 'handler': 'move_observer',
                 'source': inst.inst, 'from': origin, 'to': zone, 'result': receipt}
        records = getattr(gs, 'move_clause_triggers', None)
        if records is None:
            records = []
            gs.move_clause_triggers = records
        records.append(entry)
        return [entry]
    # 独立验证 S4.2（P1）：**只在自指时才把被移动者当 target**。
    # 「移至前线时，使**友方总部**具有烟幕」（1st_marines）不是自指——无条件传 target=inst
    # 会把效果加到单位上，与牌文不符。
    # 所有者 A2 读数（2026-10-10）：总部**能**有烟幕，且**完全不能被攻击**（掉血 0）。
    # → 这里做生产者：把「移至前线时，使友方总部具有X」落到该方总部关键词（gs.hq_keywords）。
    hq_kw = re.search(r'移至前线时\s*[，,]\s*使友方总部具有\s*'
                      r'(闪击|守护|烟幕|伏击|狂热|重甲)', text)
    if hq_kw:
        mapping = {'闪击': 'blitz', '守护': 'guard', '烟幕': 'smokescreen',
                   '伏击': 'ambush', '狂热': 'fury', '重甲': 'heavyArmor1'}
        kw = mapping.get(hq_kw.group(1), hq_kw.group(1))
        grant_hq_keyword(gs, inst.owner, kw)
        entry = {'template': 'hq_keyword', 'trigger': '移至前线时(总部关键词)',
                 'source': inst.inst, 'side': inst.owner, 'keyword': kw,
                 'result': {'ok': True, 'note': '总部关键词已授予（时限清理尚未实现，见台账）'}}
        records = getattr(gs, 'move_clause_triggers', None)
        if records is None:
            records = []
            gs.move_clause_triggers = records
        records.append(entry)
        return [entry]
    # goal 第 3 批（2026-10-16）新增第三种自指形状：「移至前线时，将 1 个本单位的复制加入相邻处。」
    # （47th_infantry_regiment_vet）。它同样是**自指**（复制的是被移动者），此前不在白名单里
    # 会走"不传 target"分支 ⇒ 模板如实拒绝。这里只加**精确的复制句式**，不放宽其它写法。
    self_ref = re.match(r'^\s*(?:被)?移至前线时\s*[，,]\s*'
                        r'(?:升为|本单位|获得|具有|得到|将 *(?:1|一) *(?:个|张) *本单位的复制)', text)
    try:
        if self_ref:
            result = compiled['run'](actions, inst.owner, target=inst)
        else:
            result = compiled['run'](actions, inst.owner)
    except TypeError:
        result = compiled['run'](actions, inst.owner)
    except Exception as exc:
        result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
    entry = {'template': compiled['name'], 'trigger': '(被)移至前线时',
             'self_ref': bool(self_ref),
             'source': inst.inst, 'from': origin, 'to': zone, 'result': result}
    records = getattr(gs, 'move_clause_triggers', None)
    if records is None:
        records = []
        gs.move_clause_triggers = records
    records.append(entry)
    return [entry]

# ── 移至前线的**观察者**形状（第二十七批）──────────────────────
# 「其他友方单位移至前线时，使其获得…」→ 对**被移动的单位**施加；
# 「敌方单位移至前线时，使所有友方单位获得…」→ 观察者**自己一方**的群体效果。
FRIENDLY_MOVE_RE = re.compile(r'^\s*其他友方单位移至前线时\s*[，,]')
ENEMY_MOVE_RE = re.compile(r'^\s*敌方单位移至前线时\s*[，,]')


def on_unit_moved_observers(actions, moved, zone, origin=None):
    """扫双方棋盘，派发「移至前线」的观察者形状。

    独立验证 IND-B50-001（P1）：必须先门控「目标必须是前线」——
    否则支援到支援、或前线退到支援的移动也会触发（35th 会在敌方撤退时给我方全体加成）。
    """
    from facts import FRONTLINE
    if zone != FRONTLINE:
        return []
    gs = actions.gs
    moved_side = getattr(moved, 'owner', None)
    out = []
    for side_key, player in getattr(gs, 'players', {}).items():
        for obs in list(player.units_on_board()):
            from effect_lang import strip_granted_abilities
            text = strip_granted_abilities(gs.facts.effective_text(obs) or '')
            same_side = side_key == moved_side
            if same_side:
                if not FRIENDLY_MOVE_RE.match(text):
                    continue
                target = moved
            else:
                if not ENEMY_MOVE_RE.match(text):
                    continue
                # 独立验证 IND-B50-002（P2）：按牌文区分——指向「其」的把被移动的敌方单位作为 target；
                # 「使所有友方单位…」这类不给 target（避免把效果错加到被移动者身上）。
                target = moved if re.match(
                    r'^\s*敌方单位移至前线时\s*[，,]\s*(?:将其|使其)', text) else None
            if _UNMODELED_COND_RE.search(text):
                gs.log.append(('move_observer_skipped_unmodeled', obs.inst, text[:24]))
                continue
            compiled = _compiled(gs, obs)
            body_only = False
            if not compiled:
                # 轮 246：**本体从句 fallback**——整卡编译不出时，去掉观察者头再编译，
                # 仅当模板声明 `self_instance` 时把观察者自身当 target（「本单位撤退」等自指）。
                import effect_lang as _el
                _body = re.sub(r'^\s*(?:其他友方|敌方|友方)单位移至前线时\s*[，,]\s*',
                               '', text)
                if _body and _body != text:
                    _comp = _el.compile_effect(_body, gs.facts.get(obs.card_id).get('type'))
                    if _comp is not None and _comp.get('self_instance'):
                        compiled = _comp
                        body_only = True
                        # 「本单位…」回指**观察者自己**（R41：被动不选靶）
                        target = obs
                if not compiled:
                    continue
            try:
                result = (compiled['run'](actions, obs.owner, target=target) if target is not None
                          else compiled['run'](actions, obs.owner))
            except TypeError:
                result = compiled['run'](actions, obs.owner)
            except Exception as exc:
                result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
            out.append({'template': compiled['name'], 'trigger': '移至前线观察者',
                        'source': obs.inst, 'target': getattr(target, 'inst', None),
                        'self_body': body_only, 'result': result})
    # 轮 254（Lead 接入 workerB）：**移前线触发头**——只对 dispatch_verified 白名单派发。
    try:
        import effects_trigger_dispatch as _td_mv
        _ev = {'kind': 'unit_moved_to_frontline', 'side': moved_side, 'inst': moved}
        for _side in ('self', 'opp'):
            _td_mv.fire_trigger(actions, _side, _ev, kind='unit_moved_to_frontline')
    except Exception:                                    # noqa: BLE001
        pass
    if out:
        records = getattr(gs, 'move_observer_triggers', None)
        if records is None:
            records = []
            gs.move_observer_triggers = records
        records.extend(out)
    return out

# ── 使用指令（第三十批）──────────────────────────────────────
# 「（友方|敌方）使用指令时/后，…」：需要"谁打出了指令"的广播点。
# 查实：card_rules.py:62 的 order_resolve 只是**单卡规则**（第二战线），不是通用出牌事件；
# 会话层 match_session._attempt 第 147-148 行在**场上有单位时直接拒绝**打出指令
# （'场上单位的指令连锁触发尚未接入'）——本函数先提供机制，会话层守卫的放宽另立决策。
FRIENDLY_ORDER_RE = re.compile(r'^\s*友方(?:单位)?使用(?:一张)?(?:指令|命令)(?:时|后)\s*[，,]')
ENEMY_ORDER_RE = re.compile(r'^\s*敌方使用(?:一张)?(?:指令|命令)(?:时|后)\s*[，,]')


def on_order_played(actions, played_side):
    """某方打出指令后：同方命中「友方使用指令时/后」、对方命中「敌方使用指令时/后」。"""
    gs = actions.gs
    out = []
    for side_key, player in getattr(gs, 'players', {}).items():
        for obs in list(player.units_on_board()):
            from effect_lang import strip_granted_abilities
            text = strip_granted_abilities(gs.facts.effective_text(obs) or '')
            same = side_key == played_side
            if same:
                if not FRIENDLY_ORDER_RE.match(text):
                    continue
            else:
                if not ENEMY_ORDER_RE.match(text):
                    continue
            if _UNMODELED_COND_RE.search(text):
                gs.log.append(('order_played_skipped_unmodeled', obs.inst, text[:24]))
                continue
            compiled = _compiled(gs, obs)
            if not compiled:
                # 独立验证 batch-52 边界②：**放行但无模板**不得静默——记日志并留记录，
                # 否则"使用指令观察者已接线 5"会被读成 5 张可执行（实测可执行 3 张）。
                gs.log.append(('order_observer_no_template', obs.inst, text[:24]))
                out.append({'template': None, 'trigger': '使用指令时/后', 'source': obs.inst,
                            'played_side': played_side, 'skipped': 'no-template',
                            'result': {'ok': False,
                                       'reason': '该观察者牌文编译不出模板：放行但不结算（不得计为可执行）'}})
                continue
            self_ref = re.match(r'^\s*(?:友方|敌方)(?:单位)?使用(?:一张)?(?:指令|命令)(?:时|后)\s*[，,]\s*'
                                r'(?:升为|本单位|获得|具有|得到)', text)
            try:
                if self_ref:
                    result = compiled['run'](actions, obs.owner, target=obs)
                else:
                    result = compiled['run'](actions, obs.owner)
            except TypeError:
                result = compiled['run'](actions, obs.owner)
            except Exception as exc:
                result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
            out.append({'template': compiled['name'], 'trigger': '使用指令时/后',
                        'source': obs.inst, 'played_side': played_side,
                        'self_ref': bool(self_ref), 'result': result})
    if out:
        records = getattr(gs, 'order_played_triggers', None)
        if records is None:
            records = []
            gs.order_played_triggers = records
        records.extend(out)
    return out
