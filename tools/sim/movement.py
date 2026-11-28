"""L2 移动合法性（官方规则，来源标注）。

官方依据（项目规则手册／官方 Wiki）：
- 战场分**支援阵线（4 格）**与**前线（5 格）**；
- 单位通常**部署到支援阵线**；移动到前线需要**移前线**（步兵／坦克可前进，炮兵与空军一般不能占据前线）；
- **前线每方最多占 5 格，且同一格不能双方同时占据**（"占据前线"类效果）；
- **一回合一次行动**：单位行动后标记 `action_used`；**闪击(blitz)** 单位部署当回合即可行动，
  否则**部署当回合不能行动**（召唤失调）；
- **烟幕**单位行动后失去烟幕（可被攻击）；
- 移动本身也是一次**行动**（消耗行动费）。
"""
import keywords
from facts import FRONTLINE, SUPPORT, DISCARD
from sources import OFFICIAL, Sourced, Undecidable

FRONT_MOVE_TYPES = ('infantry', 'tank')      # 可移动到前线
FRONTLINE_COUNTER_TEXT = {
    'enemy_spotted': '敌方占领前线时，抽 3 张牌。',
    'envelop': '单位移至前线时，消灭前线所有单位。',
    'hold_the_line': '敌方单位移至前线时，压制前线所有单位并对他们造成 1 点伤害。',
    'missing': '单位移至前线时，将其消灭。',
    'unexpected_resistance': '单位移至前线时，将其压制。若其具有闪击，改为将其消灭。',
}


def known_frontline_counter(facts, card):
    return (card.card_id in FRONTLINE_COUNTER_TEXT and
            facts.effective_text(card) == FRONTLINE_COUNTER_TEXT[card.card_id])
SOURCE_MOVEMENT = Sourced(
    '部署到支援阵线；前线 5 格且不可双方同格；一回合一次行动；闪击可当回合行动；'
    '烟幕单位行动后失去烟幕；移动算一次行动',
    OFFICIAL, '项目规则手册·战线与行动；官方 Wiki 游戏知识')


def has_blitz(facts, inst):
    return 'blitz' in facts.effective_attributes(inst)


def has_smokescreen(facts, inst):
    return 'smokescreen' in facts.effective_attributes(inst)


class Movement:
    def __init__(self, actions):
        self.actions = actions
        self.gs = actions.gs

    def can_act(self, inst, action_kind='generic'):
        # 轮 328：`m2a4`「若攻击力不小于 3，具有闪击。」
        try:
            import static_aura_round3 as _sa3_blitz
            if _sa3_blitz.grants_blitz(self.gs, inst):
                inst.granted_keywords.add('blitz')
        except Exception:                            # noqa: BLE001
            pass
        # 轮 327：`l4_grasshopper`「友方谢尔曼具有 -1 花费和闪击。」（闪击消费点）
        try:
            import cost_aura_round3 as _car3_blitz
            if _car3_blitz.grants_blitz(self.gs, inst):
                inst.granted_keywords.add('blitz')
        except Exception:                            # noqa: BLE001
            pass
        """该单位本回合是否还能行动（行动上限＋召唤失调）。

        行动上限来自 `keywords.action_limit`：默认 1，**狂热(fury)＝2**。
        """
        if inst.suppressed:
            # goal 检验轮（45）：**压制门例外**——常驻权限「友方被压制的单位可以行动。」
            import action_permissions
            if not action_permissions.can(self.gs, inst, 'suppressed'):
                return False, '被压制的单位不能移动或攻击'
        used = keywords.action_index(self.gs.facts, inst)
        if action_kind == 'generic':
            limit = keywords.action_limit(self.gs.facts, inst)
            if used >= limit:
                return False, '本回合行动次数已达上限（%d 次）' % limit
        else:
            unit_type = self.gs.facts.get(inst.card_id)['type']
            move_used = inst.move_used
            attack_used = inst.attack_used
            if used > move_used + attack_used:
                return False, '本回合已有未分类行动，不能判定剩余额度'
            # goal 检验轮（45）：**「能在同一回合移动并攻击」**——把该实例当作"坦克式"额度
            # （移动后仍可攻击；再攻击后仍可移动），权限由 `action_permissions` 判定。
            import action_permissions
            tank_like = (unit_type == 'tank'
                         or action_permissions.can(self.gs, inst, 'move_and_attack'))
            if action_kind == 'move':
                if move_used or (not tank_like and used):
                    return False, '本回合移动或攻击额度已达上限'
            elif action_kind == 'attack':
                attack_limit = 2 if 'fury' in self.gs.facts.effective_attributes(inst) else 1
                if attack_used >= attack_limit or (not tank_like and move_used):
                    return False, '本回合攻击额度已达上限'
            else:
                return False, '未知行动类别'
        if getattr(inst, 'deployed_turn', None) == self.gs.turn and not has_blitz(
                self.gs.facts, inst):
            return False, '部署当回合不能行动（无闪击）'
        return True, ''

    def can_move_to(self, side, inst, zone, index=None):
        """移动合法性（返回 (可否, 原因)）。"""
        # 山地：不受"撤退"类效果影响；隐秘未行动时不能被指定为目标（由选靶层处理）
        player = self.gs.players[side]
        if inst.zone not in (SUPPORT, FRONTLINE) or inst not in player.lane(inst.zone):
            return False, '该单位不在场上'
        origin = inst.zone
        if index is not None:
            if type(index) is not int:
                return False, '目标阵线格位无效'
            lane = player.lane(zone)
            if not (0 <= index < len(lane)):
                return False, '目标阵线格位无效'
            if lane[index] is not None and lane[index] is not inst:
                return False, '目标格已被占据'
        if zone == FRONTLINE:
            utype = self.gs.facts.get(inst.card_id)['type']
            # 轮 301：`duck`（空军）牌文写明「友方回合中，移至前线时，…」⇒ 允许进前线；
            # 只按卡号收窄，避免文本里出现该短语的其它卡被误放行。
            _moves_self = getattr(inst, 'card_id', None) == 'duck'
            if utype not in FRONT_MOVE_TYPES and not _moves_self:
                return False, '只有步兵／坦克可以移动到前线（当前：%s）' % utype
            if index is not None and (type(index) is not int or
                                      not 0 <= index < len(player.frontline)):
                return False, '前线格位无效'
            if index is not None and player.frontline[index] is not None:
                return False, '前线该格已被己方单位占据'
            # 独占预检**与是否给出格位无关**：`index=None`（取第一个空格）同样是一次占线。
            ok, why = self.gs.claim_frontline(side, index)
            if not ok:
                return False, why
        free = player.free_slots(zone) + (1 if zone == origin else 0)
        if free <= 0:
            return False, '%s 已满员' % ('前线' if zone == FRONTLINE else '支援阵线')
        return True, ''

    def move(self, side, inst, zone, index=None, as_action=True):
        # 轮 322：`38th_independent`「无法攻击或移动」——静态限制的消费者。
        try:
            _text = (self.gs.facts.effective_text(inst) or '').strip()
            if _text.startswith('无法攻击或移动'):
                return {'ok': False, 'reason': '无法攻击或移动'}
        except Exception:                            # noqa: BLE001
            pass
        """执行移动：可选地作为一次**行动**（消耗行动费并标记已行动）。"""
        from actions import counter_ignores_unit_action
        opponent = 'opp' if side == 'self' else 'self'
        active_counters = [card for card in self.gs.players[opponent].hand
                           if card.counter_activated]
        # 「发现敌人」的触发条件是**敌方首次占领**前线（牌文：敌方占领前线时）。
        # 判据必须问"本方此前是否已占线"，而不是"本方前线上有没有格子"——
        # 预置初态／测试夹具不经过 claim_frontline，两者会不一致（见 GameState.occupies_frontline）。
        already_occupied_frontline = self.gs.players[side].occupies_frontline()
        if any(not counter_ignores_unit_action(self.gs.facts, card) and
               not known_frontline_counter(self.gs.facts, card)
               for card in active_counters):
            return {'ok': False, 'reason': '已激活反制的移动/占前线触发链尚未接入'}
        ok, reason = self.can_act(inst, 'move') if as_action else (True, '')
        if not ok:
            return {'ok': False, 'reason': reason}
        allowed, why = self.can_move_to(side, inst, zone, index)
        if not allowed:
            return {'ok': False, 'reason': why}
        if as_action:
            action = self.actions.act(side, inst)
            if not action['ok']:
                return action
            self.actions.drain_events(action['event'])
        origin = inst.zone
        origin_lane = self.gs.players[side].lane(origin)
        origin_index = origin_lane.index(inst) if inst in origin_lane else None
        self.gs.players[side].remove_from_board(inst)
        placed = self.gs.players[side].place(inst, zone, index)
        if placed is None:
            # 目标格在预检后被占/满：不抛异常，恢复原格并拒绝（不能留下陈旧 zone）
            self.gs.players[side].place(inst, origin, origin_index)
            return {'ok': False, 'reason': '目标战线已满或格位已被占据'}
        if zone == FRONTLINE:
            # 轮 333：`pz_befehlswagen_35t`「友方占领前线时，若本单位在手中，将其加入前线」。
            try:
                import residual_family_d as _rfd_front
                _rfd_front.on_frontline_captured(self.actions, side, inst)
            except Exception:                    # noqa: BLE001
                pass
            from actions import Mutation
            from damage import destroy_unit, damage_unit
            owner = self.gs.players[opponent]
            order = {row[2]: i for i, row in enumerate(self.gs.log)
                     if row[0] == 'counter_activated'}
            active_counters.sort(key=lambda card: order.get(card.inst, -1))
            # 轮 343（R67-3）：`c6n_saiun` 在场时双方反制无法触发。
            try:
                import c6n_and_seized_kill as _c6n_blk_move
                if _c6n_blk_move.counters_blocked(self.gs):
                    self.gs.log.append(('counters_blocked_by_c6n', 'move'))
                    active_counters = []
            except Exception:                            # noqa: BLE001
                pass
            for counter in active_counters:
                if inst.zone != FRONTLINE:
                    break
                if counter not in owner.hand or not counter.counter_activated:
                    continue
                if not known_frontline_counter(self.gs.facts, counter):
                    continue
                if counter.card_id == 'enemy_spotted' and already_occupied_frontline:
                    continue
                owner.hand.remove(counter)
                counter.move_to(DISCARD)
                owner.discard.append(counter)
                counter.counter_activated = False
                counter.counter_paid = 0
                self.gs.log.append(('counter_triggered', opponent, counter.inst,
                                    counter.card_id, inst.inst))
                if counter.card_id == 'enemy_spotted':
                    drawn = self.actions.deck.draw(opponent, 3, self.actions)
                    self.gs.log.append(('counter_draw', counter.inst,
                                        list(drawn['drawn']), drawn['fatigue_damage']))
                elif counter.card_id == 'missing':
                    destroy_unit(self.actions, inst, reason='反制:失踪')
                elif counter.card_id == 'unexpected_resistance':
                    if has_blitz(self.gs.facts, inst):
                        destroy_unit(self.actions, inst, reason='反制:意外反抗')
                    else:
                        inst.pin(self.gs)
                        self.actions.mutations.append(Mutation('pin', inst,
                                                               source='反制:意外反抗'))
                elif counter.card_id == 'envelop':
                    targets = [u for p in self.gs.players.values()
                               for u in p.units_on_board() if u.zone == FRONTLINE]
                    for victim in targets:
                        destroy_unit(self.actions, victim, reason='反制:合围')
                elif counter.card_id == 'hold_the_line':
                    targets = [u for p in self.gs.players.values()
                               for u in p.units_on_board() if u.zone == FRONTLINE]
                    for victim in targets:
                        if victim.zone != FRONTLINE:
                            continue
                        victim.pin(self.gs)
                        self.actions.mutations.append(Mutation('pin', victim,
                                                               source='反制:坚守阵线'))
                    for victim in targets:
                        damage_unit(self.actions, victim, 1, source='反制:坚守阵线')
                self.actions.drain_events()
            if inst.zone != FRONTLINE:
                if as_action:
                    from actions import Event
                    self.actions.drain_events(Event('action_completed', side=side,
                                                   inst=inst, cost=action['cost'],
                                                   action_kind='move'))
                return {'ok': True, 'origin': origin, 'zone': inst.zone,
                        'index': None, 'destroyed_by_counter': True,
                        'action_cost': locals().get('action', {}).get('cost') if as_action else 0}
        # 第二十六批：「（被）移至前线时，…」自指形状（落点已确定）
        import event_hooks
        event_hooks.on_unit_moved(self.actions, inst, zone, origin)
        event_hooks.on_unit_moved_observers(self.actions, inst, zone, origin)
        # 注意：`actions.act()` 已经 +1；若本次移动**未**走 act（as_action=False），这里补记
        if not as_action:
            inst.action_used = keywords.action_index(self.gs.facts, inst) + 1
        inst.move_used += 1
        # 轮 301（R53）：`duck`「友方回合中，移至前线时，获得 +1+1，预报。」
        try:
            if zone == FRONTLINE:
                import weather_forecast as _wf_move
                _wf_move.on_move_frontline(self.actions, side, inst)
                # 轮 320：`bocage_warfare` 授予的「移至前线时，获得 +2+2。」
                try:
                    import turn_multi_and_granted as _tmg_move
                    _tmg_move.on_move_frontline(self.actions, side, inst)
                except Exception:                    # noqa: BLE001
                    pass
        except Exception:                            # noqa: BLE001
            pass
        # 烟幕单位行动后失去烟幕
        lost_smoke = (keywords.lose_smokescreen(self.gs.facts, inst)
                      if as_action else False)
        self.gs.log.append(('move', side, inst.inst, origin, zone, placed))
        try:
            import promotion_producers as _pp_act
            _pp_act.check(self.gs)
        except Exception:                                # noqa: BLE001
            pass
        if as_action:
            from actions import Event
            if lost_smoke:
                self.actions.drain_events(Event('smokescreen_lost', side=side, inst=inst))
            self.actions.drain_events(Event('action_completed', side=side, inst=inst,
                                           cost=action['cost'], action_kind='move'))
        return {'ok': True, 'origin': origin, 'zone': zone, 'index': placed,
                'lost_smokescreen': lost_smoke,
                'action_cost': locals().get('action', {}).get('cost') if as_action else 0}

    def retreat_immune(self, inst):
        """山地(alpine)：不受撤退类效果影响。"""
        return keywords.has(self.gs.facts, inst, 'alpine')

    def is_protected_by_smokescreen(self, inst):
        """行动前的烟幕仍然有效（用于选靶判定）。"""
        if not has_smokescreen(self.gs.facts, inst):
            return False
        return not getattr(inst, 'lost_smokescreen', False)
