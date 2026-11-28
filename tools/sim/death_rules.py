"""死亡触发结算：冻结逐牌规则 → 亡计子句分发层 → 明确拒绝；并结算"亡计额外触发"。

分层（全部只用牌文原文与已归档口径，来源见 `sources.py`）：

1. **冻结逐牌规则**（前十七批）：5 张牌的亡计按**整句精确匹配**，牌文一变即不再命中，
   避免模板层悄悄换掉已核对的语义。行为与第十七批完全一致（`death_payoff`／
   `death_draw` 日志不变）。
2. **亡计子句分发层**（第十八批，`death_clause`）：其余牌逐句编译本单位自身亡计正文，
   执行前先过白名单与拒绝规则；任一子句说不清就整张退回拒绝。
3. **未接入**：仍拒绝，并把牌文原文与拒绝原因写进日志 `unwired_death_ability`——
   不静默当"无效果"。

额外触发来源按「在场 ∪ 本次效果批内已离场」取数，依据 PLAYER-015 和既有 A1
所有者读数（不是官方可重跑轨迹）；多个来源叠加。duty_is_a_mountain 的授予标记已接入。
旧「同批来源不计入」偏差已修正，不能用旧模块说明重新生成未修结论。
PLAYER-062 已确认单次友方死亡的顺序：相关反制按激活顺序、该单位亡计、其他死亡观察者。
**仍未核实**：多亡计之间的排序、反制自身造成新死亡时的嵌套批次边界，以及多个
翻倍来源叠加的行为；须按具名场景继续核对（ITEM-0020/0030）。
"""
import re

HQ_DEATH_IDS = {'1st_taipei_regiment', 'ki43_hayabusa', 'mito_regiment'}
DRAW_DEATH_IDS = {'61st_infantry_regiment', 'shoge_detachment'}

# 在场友方单位写有这句时，友方亡计结算两次（牌文原文）
MULTIPLIER_TEXT = '友方亡计触发两次'
# 被**授予**的翻倍标记（duty_is_a_mountain「使所有友方单位获得：本单位的亡计额外触发一次。」）
GRANTED_MULTIPLIER_FLAG = '本单位的亡计额外触发一次'


def supported_death_kind(card_id, text):
    """冻结五卡的亡计类型（整句精确匹配，供回执与旧行为使用）。"""
    if card_id in HQ_DEATH_IDS and re.fullmatch(r'亡计：对敌方总部造成 2 点伤害。', text):
        return 'hq_damage'
    if card_id in DRAW_DEATH_IDS and text == '亡计：抽 1 张牌。':
        return 'draw'
    return None


def _frozen_hq_damage(actions, event):
    from damage import damage_hq
    enemy = 'opp' if event.side == 'self' else 'self'
    actual = damage_hq(actions, enemy, 2, source='亡计')
    actions.gs.log.append(('death_payoff', event.inst.inst, actual))


def _frozen_draw(actions, event):
    deck = getattr(actions, 'deck', None)
    if deck is None or deck.gs is not actions.gs:
        actions.gs.log.append(('unwired_death_draw_context', event.inst.inst, event.side))
        return
    result = deck.draw(event.side, 1, actions)   # 第三十八批：带上 actions 才会派发抽牌触发
    actions.gs.log.append(('death_draw', event.inst.inst, result))


def begin_death_batch(gs):
    """开启一个「同批同时离场」批次（由会同时消灭多个单位的结算调用）。

    **引用计数**：嵌套的效果结算共用同一个批次（同一结算内的离场都属同批），
    只有最外层结束时才清空——避免内层效果把外层的批次清掉。
    """
    depth = getattr(gs, 'death_batch_depth', 0) + 1
    gs.death_batch_depth = depth
    if depth == 1:
        gs.death_batch = []
    gs.death_batch_open = True


def end_death_batch(gs):
    """结束一层批次；最外层结束时清空。"""
    depth = max(0, getattr(gs, 'death_batch_depth', 1) - 1)
    gs.death_batch_depth = depth
    if depth == 0:
        gs.death_batch_open = False
        gs.death_batch = []


def _batch_left(gs, side):
    """本批内已离场、且属于该方的实例（仅本批，不含本批之前离场者）。"""
    return [i for i in (getattr(gs, 'death_batch', None) or [])
            if getattr(i, 'owner', None) == side]


def death_multiplier_sources(actions, side):
    """写有「友方亡计触发两次」的来源实例 id：**在场 ∪ 本批内已离场**。

    所有者 A1 读数（2026-10-10）：同批死亡 4 张（含 1 张无亡计的来源）→ 亡计结算 **6** 次，
    即 3 张有亡计者各触发 2 次 —— 说明**同批同时离场的来源仍计入**（PLAYER-015：亡计生效时
    被消灭的单位不算已离场）。实现按「同一次效果结算」为一个批次（当前接线点＝群体伤害执行器）。
    """
    gs = actions.gs
    out = []
    seen = set()
    for inst in list(gs.players[side].units_on_board()) + _batch_left(gs, side):
        key = getattr(inst, 'inst', None)
        if key in seen:
            continue
        seen.add(key)
        if MULTIPLIER_TEXT in gs.facts.effective_text(inst):
            out.append(key)
        elif GRANTED_MULTIPLIER_FLAG in ((getattr(gs, 'granted_flags', None) or {}).get(key) or set()):
            # 第三十四批：**被授予**「本单位的亡计额外触发一次」（duty_is_a_mountain）也算来源
            out.append(key)
    return out


def resolve_death(actions, event):
    """结算一次死亡触发（`destroyed` 事件）；已按 1／2／N 次重复外层调用。

    PLAYER-062：反制先于本单位亡计，亡计先于其他死亡观察者。
    """
    if getattr(actions.gs, 'death_batch_open', False):
        actions.gs.death_batch.append(event.inst)

    # 第三十六批（独立验证 IND-B53-001 红例）：**被授予的亡计必须在这里执行，且恰好一次**。
    # 全仓核对：gs.granted_deathrattles 此前只有写入点（actions._grant_to_board）、**没有任何读取方**；
    # 我一度误判"既有死亡层会执行"，删重复代码时把唯一执行路径一起删掉 → greater_purpose 抽 0 张。
    # 用 pop 保证只触发一次（同一次死亡里 resolve_death 会被调用两次）。
    _granted_store = getattr(actions.gs, 'granted_deathrattles', None) or {}
    if getattr(event.inst, 'lost_deathrattle', False):
        _granted_store.pop(event.inst.inst, None)
        dispatch_death_observers(actions, event)
        return
    for _item in _granted_store.pop(event.inst.inst, []):
        import effect_lang as _el
        # goal 轮 49：**多句内层**——此前整段只 `compile_effect` 一次，两个句子的内层
        # （`special_attack` 的「对敌方总部造成 1 点伤害。获得 1 个指挥点槽。」）只跑第一句。
        # 复用印刷亡计的 `death_fragments` 逐片段执行；片段编译不出 ⇒ 记日志跳过（不静默整条丢弃）。
        from death_clause import death_fragments
        for _fragment in death_fragments(_item['inner']):
            _compiled = _el.compile_effect(_fragment)
            if _compiled is None:
                actions.gs.log.append(('granted_deathrattle_fragment_uncompiled',
                                       event.inst.inst, _fragment))
                continue
            try:
                # goal 第 33 批：**自指**的被授予亡计（`retribution_j`「…加入所有者手牌。」）需要死亡实例，
                # 与死亡路径其它调用点同口径（声明 `self_instance` ⇒ 传 `target=event.inst`）。
                if _compiled.get('self_instance'):
                    _compiled['run'](actions, event.side, target=event.inst)
                else:
                    _compiled['run'](actions, event.side)
            except Exception as exc:
                actions.gs.log.append(('granted_deathrattle_error', event.inst.inst,
                                       '%s: %s' % (type(exc).__name__, exc)))
            actions.gs.log.append(('granted_deathrattle', event.inst.inst, _fragment))
    text = event.data.get('effective_text', '')
    card_id = event.data.get('card_id')
    kind = supported_death_kind(card_id, text)
    steps = None
    refusal = None
    if kind is None:
        from death_clause import executable_plan
        steps, refusal = executable_plan(card_id, text)
    if kind is None and steps is None:
        if '亡计' in text:
            reason = refusal if isinstance(refusal, str) else (refusal or {}).get('reason')
            actions.gs.log.append(('unwired_death_ability', event.inst.inst, text, reason))
        # 死亡观察者的全卡时序仍需客户端轨迹验证，不能把可执行的亡计子句
        # 推广成完整的死亡触发队列语义。
        dispatch_death_observers(actions, event)
        return

    from actions import Event
    sources = death_multiplier_sources(actions, event.side)
    total = 1 + len(sources)
    for index in range(1, total + 1):
        actions.queue_event(Event('death_trigger', side=event.side, inst=event.inst,
                                  card_id=card_id, trigger_index=index,
                                  trigger_total=total, multiplier_sources=list(sources)))
        if kind == 'hq_damage':
            _frozen_hq_damage(actions, event)
        elif kind == 'draw':
            _frozen_draw(actions, event)
        else:
            for step in steps:
                # goal 第 5 批（2026-10-16）：允许**已建模的条件槽**（当前仅「若是敌方/友方回合」）——
                # 条件为假时整条零改动并留记录（原来这类亡计被 death_clause 的句首守卫整体拒绝）。
                condition = step.get('condition')
                if condition is not None:
                    import condition_slot
                    ok, reading = condition_slot.evaluate(condition, actions.gs.facts, actions.gs,
                                                          event.side, actions,
                                                          actor=event.inst)
                    if not ok:
                        actions.gs.log.append(('death_clause_condition_false', event.inst.inst,
                                               condition.text, reading))
                        continue
                # 自指步骤（如「将 1 张**本单位的**复制加入手牌」）需要死亡实例本身当 target。
                if step.get('self_instance'):
                    result = step['run'](actions, event.side, event.inst)
                else:
                    result = step['run'](actions, event.side, None)
                actions.gs.log.append(('death_effect', event.inst.inst, step['fragment'],
                                       step['template'], result))
        # 轮 350（W-01）：亡计实际触发后的观察者（ita_regiment +1+1／matsumoto 敌方总部 1 伤）。
        try:
            import effects_deathrattle_batch as _edb_obs
            _edb_obs.on_deathrattle_triggered(actions, event.side, event.inst)
        except Exception:                            # noqa: BLE001
            pass
    dispatch_death_observers(actions, event)

# ── 死亡观察者（第十四批，主线"先接线"）────────────────────────
# 「（其他）友方单位被消灭时，…」＝**存活单位**的观察者，与死亡单位**自身亡计**是两回事：
# 亡计走冻结表/子句层（含 24 张有意拒绝），本层只服务**仍在场**的单位。
# 未建模条件（若/如果/否则）一律拒绝——"若在手牌中，友方单位被消灭时…"这类**手牌形状**因此被挡回。
DEATH_OBSERVER_RE = re.compile(r'^\s*(?:其他)?友方单位被消灭时\s*[，,]')
_UNMODELED_COND_RE = re.compile(r'若|如果|否则')


def dispatch_death_observers(actions, event):
    """在 `destroyed` 事件上派发**存活单位**的「（其他）友方单位被消灭时」效果。"""
    import effect_lang
    gs = actions.gs
    side = getattr(event, 'side', None)
    player = getattr(gs, 'players', {}).get(side)
    out = []
    if player is None:
        return out
    for inst in list(player.units_on_board()):
        text = gs.facts.effective_text(inst) or ''
        if not text.strip() or not DEATH_OBSERVER_RE.match(text):
            continue
        if _UNMODELED_COND_RE.search(text):
            gs.log.append(('death_observer_skipped_unmodeled', inst.inst, text[:24]))
            continue
        compiled = effect_lang.compile_effect(text, gs.facts.get(inst.card_id).get('type'))
        if compiled is None:
            continue
        try:
            result = compiled['run'](actions, inst.owner)
        except TypeError:
            try:
                result = compiled['run'](actions, inst.owner, target=inst)
            except Exception as exc:
                result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        except Exception as exc:
            result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        out.append({'template': compiled['name'], 'trigger': '友方单位被消灭时',
                    'source': inst.inst, 'result': result})
    if out:
        records = getattr(gs, 'death_observers', None)
        if records is None:
            records = []
            gs.death_observers = records
        records.extend(out)
    return out
