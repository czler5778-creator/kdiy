"""L2 完整回合流程：回合开始（槽位增长／指挥点补充／抽牌）→ 主要阶段 → 回合结束（弃超／清理）。

官方依据（项目规则手册／官方 Wiki）：
- 每回合**指挥点槽 +1**（自然上限 12），**指挥点补满到槽数**，未用掉的指挥点不保留；
- 每回合**抽 1 张牌**（起手另算）；
- 单位**每回合可行动次数**在回合开始时重置（狂热＝2）；
- 回合结束时**手牌超过 9 张**的弃掉；"直到回合结束"的临时修正清除；
- 延迟效果（如第二战线"下个敌方回合结束时"）在**回合结束阶段**结算。
"""
import re

# 独立验证 002：未建模条件词——条件槽实现前，带这些词的牌一律不执行（宁可漏结算，
# 也不要在条件不成立时结算）。群体句判据复用 effect_lang 的单一来源。
_UNMODELED_COND_RE = re.compile(r'若|如果|否则')
# 轮 135（W-02 余量）：回合结束**授予片段**的触发头（④-b 段使用）。
_re_end_head = re.compile(r'^\s*(?:(友方|敌方))?回合结束时\s*[，,]')

from deck import HAND_LIMIT
from immunity import expire as expire_immunity
from facts import FRONTLINE, SUPPORT
from keywords import action_limit
from sources import OFFICIAL, Sourced, Undecidable
from turns import TurnEngine
from actions import TURN_END_COUNTER_TEXT, HQ_DAMAGE_COUNTER_TEXT
# W-05（轮 131）：回合结束反制的**消费者证据串**（`TurnFlow.end` 的 counter 循环分支）。
TURN_END_COUNTER_EVIDENCE = {
    'first_responders': "if counter.card_id == 'first_responders':",
    # `a_bridge_too_far` 走 else 分支（前线可加入时放三号坦克 J 型，否则消灭前线所有单位）
    'a_bridge_too_far': "reason='反制:遥远的桥'",
}

SOURCE_TURN = Sourced(
    '每回合槽 +1（自然上限 12）、指挥点补满、抽 1 张牌、行动次数重置、回合末弃超 9、'
    '延迟效果在回合结束阶段结算',
    OFFICIAL, '项目规则手册·回合流程；官方 Wiki 游戏知识')

NATURAL_SLOT_CAP = 12

def pending_turn_end_counters(gs, ended_side):
    owner = 'opp' if ended_side == 'self' else 'self'
    cards = [card for card in gs.players[owner].hand if card.counter_activated
             and '敌方回合结束时' in (gs.facts.effective_text(card) or '')]
    activation_order = {row[2]: index for index, row in enumerate(gs.log)
                        if row[0] == 'counter_activated'}
    return sorted(cards, key=lambda card: activation_order.get(card.inst, -1))


class TurnFlow:
    def __init__(self, gs, actions, deck=None, turns=None):
        self.gs = gs
        self.actions = actions
        if actions.gs is not gs:
            raise ValueError('回合、动作与牌库必须绑定同一GameState')
        actions.deck = deck if deck is not None else actions.deck
        self.turns = turns or TurnEngine(gs)
        # 轮 322：把 TurnFlow 挂到 Actions 上，让延迟结算层（second_front 等）
        # 复用**同一个** TurnEngine（否则各建一份，advance 永远打不到自己的排程）。
        if getattr(actions, 'flow', None) is None:
            actions.flow = self

    @property
    def deck(self):
        return self.actions.deck

    # ── 回合开始 ────────────────────────────────────────────
    def begin(self, side, draw=True):
        gs = self.gs
        gs.active = side
        player = gs.players[side]
        # 轮 333：`protect_the_pocket`「立即结束下个敌方回合」的消费点。
        try:
            _pocket = getattr(gs, 'end_next_enemy_turn', None)
            if _pocket and _pocket.get('side') == side:
                gs.end_next_enemy_turn = None
                gs.log.append(('end_next_enemy_turn', side, _pocket))
                return {'ok': True, 'ended_immediately': True, 'side': side}
        except Exception:                            # noqa: BLE001
            pass
        # 轮 243（R50，所有者原文）：「使用反制后视为激活，直到下一个友方回合开始时，
        # 若还在手上，取消激活」——该方回合开始即清理自己手牌里仍激活的反制。
        for _counter in list(player.hand):
            if getattr(_counter, 'counter_activated', False):
                _counter.counter_activated = False
                gs.log.append(('counter_deactivated_turn_start', side, _counter.inst))
        # 轮 343（R66）：动员单位在**该方回合开始时**获得 +1+1（受伤后失去动员由伤害层处理）。
        try:
            import mobilize_rules as _mob_begin
            _mob_begin.on_turn_begin(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 总部关键词时限（所有者 A2 读数：总部可有烟幕、且不能被攻击）
        # 「直到下个友方回合开始」→ 在该方回合开始时清除。**读数未覆盖时限**，按最保守解释实现（未核实）。
        # 第三十五批（A 类）：总部阈值能力的每回合重置
        for _ability in (getattr(gs, 'hq_abilities', None) or {}).get(side, []):
            if _ability.get('trigger') == 'damage_threshold':
                _ability['accumulated'] = 0
                _ability['fired_this_turn'] = False
            elif _ability.get('trigger') == 'friendly_develop':
                # 轮 143（W-02 余量）：「每回合首次开发」计数按该方回合重置
                _ability['fired_this_turn'] = False
        # 轮 144（W-02 余量）：**总部回合开始能力**（front_formation）——HQ 受伤＋加入支援阵线。
        for _ability in (getattr(gs, 'hq_abilities', None) or {}).get(side, []):
            if _ability.get('trigger') != 'friendly_turn_start':
                continue
            try:
                import effects_hq_turn_start as _ehts
                _ehts.apply_turn_start(self.actions, side, _ability)
            except Exception as exc:                     # noqa: BLE001
                gs.log.append(('hq_turn_start_error', side, '%s: %s'
                               % (type(exc).__name__, exc)))
        # 轮 267（Lead）：**在场回合数派发**——族 `third_turn_on_board` 等按「在场第 N 回合」触发的单位。
        # 只对 `dispatch_verified` 白名单卡生效（fire_trigger 内部闸门），不会与既有 start_board 扫描重复。
        try:
            import effects_trigger_dispatch as _td_board
            for _board_unit in list(player.units_on_board()):
                _deployed = getattr(_board_unit, 'deployed_turn', None)
                if _deployed is None:
                    continue
                _turns = (gs.turn - _deployed) // 2 + 1
                _ev_board = {'kind': 'turn_begin', 'inst': _board_unit,
                             'data': {'turns_on_board': _turns, 'side': side}}
                _td_board.fire_trigger(self.actions, side, _ev_board,
                                       kind='turn_begin')
        except Exception:                            # noqa: BLE001
            pass
        _clear_on = getattr(gs, 'hq_kw_clear_on', None)
        if _clear_on and side in _clear_on:
            (getattr(gs, 'hq_keywords', None) or {}).pop(side, None)
            _clear_on.discard(side)
        # ① 槽位自然增长（上限 12；额外槽由卡牌效果给，见 start_turn）
        grown = gs.start_turn(side)
        # 国家消防局从敌方回合开始即生效，首笔总部伤害也先受上限保护。
        defender = 'opp' if side == 'self' else 'self'
        # 轮 343（R67-3）：`c6n_saiun` 在场时双方反制无法触发（含国家消防局激活）。
        _c6n_blocked = False
        try:
            import c6n_and_seized_kill as _c6n_blk_turn
            _c6n_blocked = _c6n_blk_turn.counters_blocked(gs)
            if _c6n_blocked:
                gs.log.append(('counters_blocked_by_c6n', 'turn_begin'))
        except Exception:                            # noqa: BLE001
            pass
        for counter in ([] if _c6n_blocked else list(gs.players[defender].hand)):
            if (counter.counter_activated and counter.card_id == 'national_fire_service'
                    and gs.facts.effective_text(counter) ==
                    HQ_DAMAGE_COUNTER_TEXT['national_fire_service']):
                gs.players[defender].hand.remove(counter)
                counter.move_to('discard')
                gs.players[defender].discard.append(counter)
                counter.counter_activated = False
                counter.counter_paid = 0
                active = getattr(gs, 'national_fire_service_active', set())
                active.add(defender)
                gs.national_fire_service_active = active
                gs.log.append(('counter_triggered', defender, counter.inst,
                               'national_fire_service', 'turn_start'))
        # ② 指挥点补满到槽数（未用掉的指挥点不保留）
        player.command_points = player.slots
        # goal 轮 66：**延迟指挥点损失**必须在**补满之后**结算——否则刚扣的会被"补满到槽数"覆盖。
        import delayed_destroy as _delayed_start
        # 轮 324：`92nd_naval_brigade`「下个友方回合开始时，失去 3 个指挥点」。
        try:
            import deploy_punish_family as _dpf_begin
            _dpf_begin.on_friendly_turn_begin(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 326：`synthetic_oil`「下个回合开始时，获得 10 个指挥点并抽 1 张牌。」
        # 必须在 `command_points = slots` 重置之后结算（否则 +10 被冲掉）。
        try:
            import draw_trigger_family as _dtf_begin
            _dtf_begin.on_friendly_turn_begin(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        delayed_cp = _delayed_start.resolve_turn_start(self.actions, side)
        # 轮 350（W-01）：兑现「下个友方回合开始时获得 N 个指挥点」（55th_rifles 亡计），
        # 必须在「指挥点补满到槽数」之后结算，否则会被冲掉（本轮实测）。
        try:
            import effects_deathrattle_batch as _edb_cp
            _edb_cp.apply_scheduled_turn_cp(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # ③ 单位行动次数重置
        for inst in player.units_on_board():
            inst.action_used = 0
            inst.move_used = 0
            inst.attack_used = 0
        # ④ 抽 1 张
        # 轮 125（W-05）：回合开始的常规抽牌也必须受「下个敌方回合开始时，敌方无法抽牌」
        # 时限限制（`timed_restriction`）约束——此前只有模板抽牌路径检查，回合开始抽牌漏检，
        # 于是 `panther_a` 的登记"看起来生效"但实际不挡抽。这里补上执行侧唯一缺口。
        import timed_restriction as _tres_start_draw
        _draw_blocked = bool(draw) and _tres_start_draw.active(gs, side, 'no_draw')
        if _draw_blocked:
            gs.log.append(('timed_restriction_blocked_draw', side, 1))
        drawn = self.deck.draw(side, 1, getattr(self, 'actions', None),
                               normal_turn_draw=True) if (draw and not _draw_blocked) else {
            'drawn': [], 'card_id': None, 'fatigue_damage': 0, 'overflow': 0}
        # 轮 319：`do_or_die` 到期。
        try:
            import named_add_and_veteran as _nav_exp
            _nav_exp.expire_on_turn_begin(gs, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 317：`supply_shortage` 自伤（该方回合开始）+ `grim_day` 到期。
        try:
            import persistent_grants_and_surcharge as _pgs_turn
            _pgs_turn.on_turn_begin(self.actions, side)
            _pgs_turn.expire_on_turn_begin(gs, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 316：回合型行动修正（snowstorm / claim_objective）到期。
        try:
            import turn_action_mods as _tam_exp
            _tam_exp.expire_on_turn_begin(gs, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 324：`front_and_homeland` 第 4 回合开始抽 1。
        try:
            import fourth_turn_and_deck_cost as _ftd_turn
            _ftd_turn.on_turn_begin(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 315：desert_raid 的对战伤害上限在下个该方回合开始时到期。
        try:
            import static_caps_and_damage as _scd_exp
            _scd_exp.expire_on_turn_begin(gs, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 301（R53）：预报选定的天气牌在**抽牌后**加入手牌。
        try:
            import weather_forecast as _wf_begin
            _wf_begin.on_turn_begin(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # ⑤ 回合开始触发的**通用执行器**（第五十五批，与回合结束同构）
        #    「（友方|敌方）回合开始时，…」→ 编译该牌效果并执行；拒绝即零状态改动。
        import re as _re
        from effect_lang import compile_effect, GROUP_SCOPE_TEXT_RE
        start_board = []
        for owner in ('self', 'opp'):
            for inst in gs.players[owner].units_on_board():
                # goal 轮 59：**逐段**读——印刷文本 + 每条**授予片段**（`granted_ability_text`），
                # 这样 `strong_bond` 授予来的「友方回合开始时，…」才进得了本触发面。
                # **每个命中的候选都要执行**（一个单位可能既有印刷的回合起始句、又有授予来的回合起始句；
                # 只取第一个会让后者永远不跑——本轮实测）。
                _texts = [(gs.facts.effective_text(inst) or '').strip()]
                _texts.extend((frag or '').strip()
                              for frag in (getattr(inst, 'granted_ability_text', None) or []))
                for text in _texts:
                    head = _re.match(r'^\s*(?:(友方|敌方))?回合开始时\s*[，,]', text)
                    if not head:
                        continue
                    who = {'友方': 'self', '敌方': 'opp'}.get(head.group(1), 'any')
                    if who == 'self' and inst.owner != side:
                        continue
                    if who == 'opp' and inst.owner == side:
                        continue
                    # 轮 152（W-05）：`tropic_lightning_vet`「回合开始从具名三张中开发 1 张」——
                    # 回合开始没有交互选择槽 ⇒ 由 headless 策略（均匀 RNG 选 1）派发。
                    try:
                        import effects_turn_start_develop_named as _tsdn
                        _tsdn_plan = _tsdn.plan(text)
                    except Exception:                    # noqa: BLE001
                        _tsdn_plan = None
                    if _tsdn_plan is not None:
                        try:
                            _tsdn_result = _tsdn.apply(self.actions, inst.owner)
                        except Exception as exc:         # noqa: BLE001
                            _tsdn_result = {'ok': False, 'error': '%s: %s'
                                            % (type(exc).__name__, exc)}
                        start_board.append({'source': inst.inst,
                                            'card_id': inst.card_id,
                                            'template': 'turn_start_develop_named',
                                            'trigger_side': who,
                                            'result': _tsdn_result,
                                            'assumption': _tsdn_plan['assumption']})
                        gs.log.append(('turn_start_develop_named_dispatch', inst.inst,
                                       _tsdn_result.get('ok')))
                        continue
                    compiled = compile_effect(text, gs.facts.get(inst.card_id).get('type'))
                    if compiled is None:
                        continue
                    if _UNMODELED_COND_RE.search(text):
                        gs.log.append(('trigger_skipped_unmodeled', inst.inst, text[:24]))
                        continue
                    # 轮 135（W-02 余量）：+`移除本单位`——`stealth_mission` 授予来的
                    # 「友方回合开始时，移除本单位，获得 6 个指挥点并抽 3 张牌。」需要本单位实例。
                    self_ref = _re.match(
                        r'^\s*(?:(?:友方|敌方))?回合开始时\s*[，,]\s*(?:升为|本单位|获得|具有|得到|完全修复|修复|使本单位|移除本单位|攻击力翻倍)', text)
                    try:
                        if self_ref:
                            outcome = compiled['run'](self.actions, inst.owner, target=inst)
                        else:
                            outcome = compiled['run'](self.actions, inst.owner)
                    except Exception as exc:
                        outcome = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
                    # goal 轮 74：**阈值计数器**（「第三次后，消灭本单位。」）——该触发面每结算一次计一次
                    try:
                        import threshold_clause as _tc
                        _tick = _tc.tick(self.actions, inst, text, executed_ok=bool(outcome.get('ok')))
                    except Exception:                        # noqa: BLE001
                        _tick = None
                    start_board.append({'source': inst.inst, 'card_id': inst.card_id,
                                        'template': compiled['name'], 'trigger_side': who,
                                        'result': outcome,
                                        **({'threshold': _tick} if _tick else {})})
        # 轮 284：**条件晋升**「若<条件>，升为老兵」——回合开始评估一次（`Promotion.on_turn_start`
        # 两阶段：先全量求值再统一晋升，互相作为条件的卡都能升）。
        try:
            from promotion import Promotion as _Promo
            _promo_results = _Promo(gs).on_turn_start(side, include_turn_start=False)
            if _promo_results:
                gs.log.append(('promotion_turn_start', side, len(_promo_results)))
                for _promo_row in _promo_results:
                    start_board.append({'template': 'conditional_promotion',
                                        'result': _promo_row})
        except Exception:                        # noqa: BLE001
            pass
        # 轮 285：事件型晋升兜底（在场回合 / 天气 / 击杀 / 行动累计；`check` 幂等）。
        try:
            import promotion_producers as _pp_turn
            _pp_turn.check(gs)
        except Exception:                        # noqa: BLE001
            pass
        gs.log.append(('turn_begin', side, player.slots, player.command_points))
        return {'side': side, 'turn': gs.turn, 'slots': player.slots,
                'command_points': player.command_points, 'slot_gain': grown,
                'drawn': drawn['drawn'], 'card_id': drawn.get('card_id'),
                'fatigue_damage': drawn['fatigue_damage'], 'overflow': drawn['overflow'],
                'turn_start_board_triggers': start_board}

    # ── 回合结束 ────────────────────────────────────────────
    def end(self, side):
        # goal 第 37 批：**「直到回合结束」的移除必须在回合结束时归还**。
                # 轮 305：唯一部署 ⇒ 行动花费 0（`18e_rgiment`）与攻击总部抽到的牌回合结束弃掉。
        try:
            import combat_modifiers_family as _cmf_end
            _cmf_end.on_turn_end(self.actions, side)
            _cmf_end.apply_unique_deploy_op_cost(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 289：`campaign_trail`「回合结束时，将其完全修复」的唯一消费点。
        try:
            import temporary_op_cost as _toc_end
            _toc_end.on_turn_end(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
# `removal_rules.on_turn_end` 此前没有任何生产者（只有 `start_turn` 调了 `on_turn_start`）
        # ⇒ `RETURN_TURN_END` 的记录永远不回来（族批实测，故 `volunteer_corps` 曾被拒）。
        import removal_rules as _removal
        _removal.on_turn_end(self.actions, side)
        # goal 轮 87：**"算作海军"的限时授予**到期清理（所有者口径第 2 条）
        try:
            import naval_rules as _naval
            naval_expired = _naval.expire(gs, side)
        except Exception:                                    # noqa: BLE001
            naval_expired = []
        # goal 轮 68：**带时限的限制**到期（目标方回合结束时清除）
        import timed_restriction as _tres4
        timed_expired = _tres4.resolve_turn_end(self.actions, side)
        # goal 轮 65：**延迟消灭**账本结算（「下个友方回合结束时，将其消灭。」）
        import delayed_destroy as _delayed
        delayed_hits = _delayed.resolve(self.actions, side)
        gs = self.gs
        opponent = 'opp' if side == 'self' else 'self'
        counters = pending_turn_end_counters(gs, side)
        if any(gs.facts.effective_text(card) != TURN_END_COUNTER_TEXT.get(card.card_id)
               for card in counters):
            raise Undecidable('敌方回合结束时触发的反制尚未接线',
                              'missing:counter-turn-end')
        player = gs.players[side]
        # PLAYER-056: end-turn counters resolve before board end-turn abilities.
        # Each counter sees the scene left by the previous one and its death queue.
        counter_fired = []
        for counter in counters:
            owner = gs.players[opponent]
            if counter not in owner.hand or not counter.counter_activated:
                continue
            owner.hand.remove(counter)
            counter.move_to('discard')
            owner.discard.append(counter)
            counter.counter_activated = False
            counter.counter_paid = 0
            gs.log.append(('counter_triggered', opponent, counter.inst,
                           counter.card_id, 'turn_end'))
            if counter.card_id == 'first_responders':
                made = None
                if owner.free_slots(SUPPORT):
                    made = gs.new_instance('5th_brigade', opponent, SUPPORT)
                    owner.place(made, SUPPORT)
                    if len(player.units_on_board()) >= 3:
                        made.attack_delta += 3
                        made.defense_delta += 3
                gs.log.append(('counter_add_unit', counter.inst, '5th_brigade',
                               made.inst if made else None))
            else:
                # The frontline is exclusive: an enemy occupier makes joining
                # impossible even if some of the five cells are visually empty.
                can_join = (not any(unit is not None for unit in player.frontline)
                            and owner.free_slots(FRONTLINE) > 0)
                if can_join:
                    made = gs.new_instance('panzer_iiij', opponent, FRONTLINE)
                    owner.place(made, FRONTLINE)
                    owner.occupied_frontline = True
                    gs.log.append(('counter_add_unit', counter.inst, 'panzer_iiij', made.inst))
                else:
                    from damage import destroy_unit
                    targets = [unit for p in gs.players.values() for unit in p.frontline
                               if unit is not None]
                    for unit in targets:
                        destroy_unit(self.actions, unit, reason='反制:遥远的桥')
                    gs.log.append(('counter_destroy_frontline', counter.inst,
                                   [unit.inst for unit in targets]))
            counter_fired.append(counter.inst)
        # goal 轮 173（R43）：**敌方回合结束：从手牌按指挥点条件加入战场**（`ki61ii_tony`）——
        # 与"遥远的桥"同一派发时机，但该卡是单位牌（不进反制循环），故在反制循环之后补一段。
        try:
            import effects_end_turn_hand_join as _etj
            joined_rows = _etj.resolve(self.actions, side)
        except Exception as exc:                             # noqa: BLE001
            joined_rows = []
            gs.log.append(('end_turn_hand_join_error', side, '%s: %s' % (type(exc).__name__, exc)))
        # ① 弃掉超出手牌上限的牌
        discarded = self.deck.end_of_turn_discard(side)
        # ② 清除"直到回合结束"的临时修正
        cleared = []
        pins_cleared = []
        for inst in gs.all_instances():
            if inst.expire_pin(gs.turn):
                pins_cleared.append(inst.inst)
            # goal 第 19 批：临时控制的归还在本循环之后统一处理（按 `gs.controlled_units`）
            if inst.expire_temporary_buffs(gs.turn):
                cleared.append(inst.inst)
            import effects_control
            for _restored in effects_control.expire_controlled(gs):
                gs.action_index += 0
        immunity_cleared = expire_immunity(gs, gs.turn)
        # ③ 延迟效果结算（第二战线等）
        # 轮 124（W-05）：④ 段在 `advance()` **之后**执行，而「本回合末」类条件要读**刚结束**的回合；
        # 推进前把该回合号记到 `gs.turn_ended`（条件模板的唯一读取口径，不各自猜 `turn - 1`）。
        # 轮 127（W-05）：同时记**刚结束回合的阵营**，供「敌方回合结束时，若敌方没有部署单位，…」
        # （`fw_190_f9`）这类"读该回合历史"的条件使用（④ 段只传 owner，不传结束方）。
        # 轮 144（W-02 余量）：**总部回合开始能力**的延迟消灭——本回合由它加入的单位在回合结束消灭。
        for _ability in (getattr(gs, 'hq_abilities', None) or {}).get(side, []):
            if _ability.get('trigger') != 'friendly_turn_start':
                continue
            try:
                import effects_hq_turn_start as _ehtd
                _ehtd.destroy_created(self.actions, side, _ability)
            except Exception as exc:                     # noqa: BLE001
                gs.log.append(('hq_turn_start_end_error', side, '%s: %s'
                               % (type(exc).__name__, exc)))
        gs.turn_ended = gs.turn
        gs.turn_ended_side = side
        # 轮 329：`juggernaut`「回合结束时，若其当回合没有攻击，将其消灭。」
        try:
            import order_damage_round3 as _odr3_end
            _odr3_end.on_turn_end(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 339：`t19_howitzer` 的「失去守护，直到回合结束」在回合末恢复。
        try:
            import t19_guard_strip as _t19_end
            _t19_end.restore_turn_end(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 333：`partisans`「友方回合结束时，将其返回所有者手牌」。
        try:
            import residual_family_d as _rfd_end
            _rfd_end.on_turn_end(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 332：`on_the_horizon` 的「无法攻击敌方总部」标记回收（免疫靠 immunity_until 自动过期）。
        try:
            import residual_family_b as _rfb_end
            _rfb_end.on_turn_end(self.actions)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 331：`betasom` 的「算作海军」到期回收。
        try:
            import betasom_naval as _bnl_end
            _bnl_end.on_turn_end(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 328：`t70_b`「下个友方回合结束时，消灭本单位。」
        try:
            import t70b_delayed_destroy as _t70b_end
            _t70b_end.on_turn_end(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 324：揭示族第二批的回合结束记账（115th 累积／133rd 前线回合账本）。
        try:
            import reveal_effects_round2 as _rer2_end
            _rer2_end.on_turn_end(self.actions, side)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 323：`b4_203mm_howitzer` 的「直到回合结束 -3 攻击力」撤回。
        try:
            import trigger_family_round3 as _tf3_exp
            _tf3_exp.on_turn_end(self.actions)
        except Exception:                            # noqa: BLE001
            pass
        fired = self.turns.advance()
        # ④ 回合结束触发的**通用执行器**（第五十批，主线"先接线"的第一类）
        #    逐实例编译牌文 → 声明 needs_turn_end_hook 的按 trigger_side 判断是否该在本次回合结束结算。
        from effect_lang import compile_effect, GROUP_SCOPE_TEXT_RE
        board_end = []
        for owner in ('self', 'opp'):
            for inst in gs.players[owner].units_on_board():
                text = gs.facts.effective_text(inst) or ''
                if not text.strip():
                    continue
                compiled = compile_effect(text, gs.facts.get(inst.card_id).get('type'))
                if not compiled or not compiled.get('needs_turn_end_hook'):
                    continue
                who = compiled.get('trigger_side', 'any')
                if who == 'self' and inst.owner != side:
                    continue
                if who == 'opp' and inst.owner == side:
                    continue
                if _UNMODELED_COND_RE.search(text) and not compiled.get('condition_modeled'):
                    # 轮 124（W-05）：**条件已建模**的模板放行（`condition_modeled=True`，
                    # 与 `deploy_effects` 轮 120 同一先例）；未声明的一律继续 fail-closed。
                    gs.log.append(('trigger_skipped_unmodeled', inst.inst, text[:24]))
                    continue
                # goal 第 26 批（族批上报）：④段此前**不传实例**，于是「回合结束时，将本单位
                # 转化为“X”。」（`mosquito_b_mk_iv`／`mosquito_f_mk_ii`）这类**自指**模板拿不到
                # 本单位、只能如实拒绝。这里按模板声明补传：`self_instance` 为真 ⇒ 位置参数
                # `target=inst`（与 `event_hooks`／`deploy_effects` 的自指约定一致）。
                self_ref = bool(compiled.get('self_instance')) or bool(compiled.get('target_required'))
                try:
                    if self_ref:
                        outcome = compiled['run'](self.actions, inst.owner, inst)
                    else:
                        outcome = compiled['run'](self.actions, inst.owner)
                except Exception as exc:                       # 执行失败不影响回合收尾
                    outcome = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
                board_end.append({'source': inst.inst, 'template': compiled['name'],
                                  'trigger_side': who, 'result': outcome})
        # ④-b 轮 135（W-02 余量）：**授予片段**的回合结束派发——`frontal_defense` 授予来的
        # 「友方回合结束时，对所有单位造成 1 点伤害。」此前因 ④ 只读印刷文本而永不触发。
        # 每个单位的每条授予片段逐片编译、按片段自身的回合头判定触发侧（授予片段不带钳击前缀）。
        for owner in ('self', 'opp'):
            for inst in gs.players[owner].units_on_board():
                for fragment in (getattr(inst, 'granted_ability_text', None) or []):
                    fragment = (fragment or '').strip()
                    if not fragment:
                        continue
                    head = _re_end_head.match(fragment)
                    if not head:
                        continue
                    who = {'友方': 'self', '敌方': 'opp'}.get(head.group(1), 'any')
                    if who == 'self' and inst.owner != side:
                        continue
                    if who == 'opp' and inst.owner == side:
                        continue
                    compiled = compile_effect(fragment, gs.facts.get(inst.card_id).get('type'))
                    if compiled is None or not compiled.get('run'):
                        continue
                    if _UNMODELED_COND_RE.search(fragment) and not compiled.get('condition_modeled'):
                        gs.log.append(('trigger_skipped_unmodeled', inst.inst, fragment[:24]))
                        continue
                    try:
                        if compiled.get('self_instance') or compiled.get('target_required'):
                            outcome = compiled['run'](self.actions, inst.owner, target=inst)
                        else:
                            outcome = compiled['run'](self.actions, inst.owner)
                    except Exception as exc:                   # 执行失败不影响回合收尾
                        outcome = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
                    board_end.append({'source': inst.inst, 'template': compiled['name'],
                                      'trigger_side': who, 'granted': True, 'result': outcome})
        # ⑤ 文本触发头的**回合结束**派发（第六批）：把「（友方|敌方）回合结束时，…」交给
        #    共享 IR（`event_program.plan_turn_end`，整句/逐子句匹配）。与 ④ 分工：
        #    ④ 管"模板声明了 needs_turn_end_hook"的卡，⑤ 管"牌文以此头开头"的卡；
        #    `TurnEndObserverProgramRule` 会跳过 ④ 已经接手的卡，避免双倍结算。
        from actions import Event
        self.actions.drain_events(Event('turn_end', side=side, turn=gs.turn))
        if gs.shadow_strike_pending[side]:
            from effect_lang import _grant_keyword
            grant_smoke = _grant_keyword(self.actions, side, '使其获得烟幕', 'shadow_strike')['run']
            for target_id in gs.shadow_strike_pending[side]:
                target = gs.find(target_id)
                if target is not None and target in gs.players[side].units_on_board():
                    grant_smoke(self.actions, side, target)
            gs.shadow_strike_pending[side].clear()
        # 轮 145（W-05）：**本回合授予的闪击**在回合结束移除（只移除登记过、且非印刷的单位）。
        _granted_ledger = getattr(gs, 'turn_granted_keywords', None) or {}
        for _inst_id, _keyword in _granted_ledger.get(side, []):
            _inst = gs.find(_inst_id)
            if _inst is not None:
                _inst.granted_keywords.discard(_keyword)
        _granted_ledger[side] = []
        for target_id, delta in gs.temporary_action_costs[side]:
            target = gs.find(target_id)
            if target is not None:
                target.action_cost_delta -= delta
        gs.temporary_action_costs[side].clear()
        # goal 轮 72：**本回合部署费修正**同样在回合末归还（`ijn_akagi`）
        for target_id, delta in getattr(gs, 'temporary_costs', {'self': [], 'opp': []})[side]:
            target = gs.find(target_id)
            if target is not None:
                target.cost_delta -= delta
        getattr(gs, 'temporary_costs', {'self': [], 'opp': []})[side].clear()
        gs.smoke_loss_orders[side].clear()
        counter_expired = self.actions.expire_counters_after_enemy_turn(side)
        getattr(gs, 'national_fire_service_active', set()).discard(opponent)
        gs.log.append(('turn_end', side, len(discarded), len(fired)))
        return {'side': side, 'turn': gs.turn, 'discarded': discarded,
                'temporary_cleared': cleared, 'pins_cleared': pins_cleared,
                'immunity_cleared': immunity_cleared, 'delayed_fired': fired,
                'turn_end_board_triggers': board_end,
                'counter_fired': counter_fired,
                'counter_expired': counter_expired}

    # ── 一整回合（供 AI／回执用）───────────────────────────
    def run_turn(self, side, plan=None, draw=True):
        """执行一个完整回合：开始 → 按 plan 执行动作 → 结束。

        plan 为动作列表，每项形如：
          {'op': 'deploy', 'card_id': ...}｜{'op': 'move', 'inst': ..., 'zone': ...}
          ｜{'op': 'attack', 'inst': ..., 'target': ...}｜{'op': 'attack_face', 'inst': ...}
        未实现的 op 抛 `Undecidable`（不静默跳过）。
        """
        begin = self.begin(side, draw=draw)
        executed = []
        for step in (plan or []):
            executed.append(self._execute(side, step))
        end = self.end(side)
        return {'begin': begin, 'executed': executed, 'end': end,
                'deck_state': self.deck.state(side), 'source': SOURCE_TURN.as_dict()}

    def _execute(self, side, step):
        op = step.get('op')
        player = self.gs.players[side]
        if op == 'deploy':
            card_id = step.get('card_id') or step.get('inst')
            candidates = [i for i in player.hand if i.card_id == card_id]
            if not candidates:
                return {'ok': False, 'op': op, 'reason': '手牌里没有该牌', 'card_id': card_id}
            result = self.actions.deploy(side, candidates[0])
            if result.get('event'):
                self.actions.drain_events(result['event'])
            return {'ok': result['ok'], 'op': op, 'cost': result.get('cost'),
                    'reason': result.get('reason')}
        if op in ('move', 'attack', 'attack_face'):
            inst = self._resolve_inst(side, step)
            if inst is None:
                return {'ok': False, 'op': op, 'reason': '找不到该单位'}
            if op == 'move':
                from movement import Movement
                moved = Movement(self.actions).move(side, inst, step['zone'], step.get('index'))
                return {'ok': moved['ok'], 'op': op, 'reason': moved.get('reason')}
            from combat import Combat
            attacker = step.get('inst') if not isinstance(step.get('inst'), str) else inst
            if op == 'attack_face':
                result = Combat(self.actions).attack(side, inst, face=True)
                return {'ok': result['ok'], 'op': op, 'damage': result.get('damage')}
            target = self._resolve_inst('opp' if side == 'self' else 'self', step)
            if target is None:
                return {'ok': False, 'op': op, 'reason': '找不到目标'}
            result = Combat(self.actions).attack(side, inst, target=target)
            return {'ok': result['ok'], 'op': op, 'damage': result.get('damage'),
                    'counter': result.get('counter')}
        raise Undecidable('回合计划里出现未实现的动作：%r' % op, 'missing:turn-plan-op')

    def _resolve_inst(self, side, step):
        """按实例 id（字符串）或实例对象解析单位。"""
        ref = step.get('inst') or step.get('target')
        if not isinstance(ref, str):
            return ref
        found = self.gs.find(ref)
        if found is None:
            return None
        return found
