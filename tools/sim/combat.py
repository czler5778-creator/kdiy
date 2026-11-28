"""L1 战斗层：攻击、对战伤害、反击（官方规则，来源标注）。

官方依据（项目规则手册／Wiki）：
- 攻击敌方单位造成**对战伤害**（等于攻击力）；攻击总部造成等同攻击力的伤害
- **重甲(X)**：受到的对战伤害减少 X（上限 3）；对指令/效果伤害无效
- **伏击**：每回合首次受到攻击时先造成伤害；若敌方因此被消灭则其免于受伤
- **冲击**：首次攻击时目标不反击；攻击后移除
- **守护**：相邻非守护单位无法被轰炸机/炮兵以外的敌军攻击（本层只做"目标含守护时的限制"标记）
- **烟幕**：行动前不能被敌方单位攻击（本层按"可被指定但结算时判定"处理）

本层只做**单位对单位/对总部**的伤害结算，不做火力分配与移动合法性（M3 后续）。
"""
from actions import Event, Mutation, counter_ignores_unit_action, hq_damage_only_counter
from damage import damage_unit, damage_hq
from facts import FRONTLINE, HAND, SUPPORT, DISCARD
from sources import CARD_TEXT, OFFICIAL, Sourced, Undecidable
import passives
import event_hooks
import targeting

SOURCE_COMBAT = Sourced(
    '攻击造成对战伤害；重甲减伤（上限 3，仅对战）；冲击首次攻击目标不反击；伏击首次受击先造成伤害',
    OFFICIAL, '项目规则手册·战斗词条；官方 Wiki 游戏知识')
HEAVY_ARMOR_CAP = Sourced(3, OFFICIAL, '规则手册：重甲上限 3')
COMBAT_ATTACK_COST_FALLBACK = None   # 行动费必须有官方记录，否则抛错
ATTACK_COUNTER_TEXT = {
    'air_defense': '单位攻击时，对其造成 3 点伤害。若是空军，改为将其消灭。',
    'counter_strike': '敌方单位攻击友方总部时，将其消灭。',
    'entrapment': '单位攻击时，将其消灭。使所有友方单位获得 +1+1。',
    'in_the_navy': '友方单位被攻击时，使其在伤害造成前获得 +1+2。',
    'entanglement': '友方单位被攻击时，使其在伤害造成前获得 +2 防御力。将 1 个“卫戍”加入支援阵线。',
    'stubborn_defense': '友方单位被攻击时，使其在伤害造成前获得 +1 防御力。若其存活，抽 1 张牌。',
    'scatter_tactics': '单位攻击时，使所有敌方单位获得 -2 攻击力，直到回合结束。',
    'cold_trap': '敌方单位攻击时，加入 1 张“游击队员”，使其成为攻击目标。',
    'the_merchant_navy': '敌方单位攻击时，使其撤退。',
    'against_the_odds': '单位攻击后，将其压制。抽 1 张牌。',
    'sniped': '敌方单位攻击时，将其变为 2/2。',
    'decisive_defense': '单位攻击友方总部时，将 1 个“第 6 山地团”加入总部相邻处，使其成为攻击目标。',
    'friendly_fire': '敌方单位攻击时，随机将攻击伤害转移至 1 个其他敌方目标。',
}
# W-05（轮 129）：**攻击时反制的消费者证据串**——每张反制在 `Combat.attack` 激活反制循环里的
# 硬编码分支/元组字面量/日志来源串。编译尺的 `card_rule_channels.attack_counter` 通道只有在
# 该证据串**仍存在于本文件**时才认账（防止消费者被删而计数仍在）。
ATTACK_COUNTER_EVIDENCE = {
    'air_defense': "'反制:防空'",
    'counter_strike': "('counter_strike', 'entrapment')",
    'entrapment': "('counter_strike', 'entrapment')",
    'in_the_navy': "('in_the_navy', 'entanglement')",
    'entanglement': "('in_the_navy', 'entanglement')",
    'stubborn_defense': "counter.card_id == 'stubborn_defense'",
    'scatter_tactics': "counter.card_id == 'scatter_tactics'",
    'cold_trap': "counter.card_id == 'cold_trap'",
    'the_merchant_navy': "counter.card_id == 'the_merchant_navy'",
    'against_the_odds': "counter.card_id == 'against_the_odds'",
    'sniped': "counter.card_id == 'sniped'",
    'decisive_defense': "counter.card_id == 'decisive_defense'",
    'friendly_fire': "counter.card_id == 'friendly_fire'",
}


class Combat:
    def __init__(self, actions):
        self.actions = actions
        self.gs = actions.gs
        self.ambush_used_turn = self.gs.ambush_used_turn

    # ── 关键词读取（只读官方 attributes 的英文字段）────────────────
    def keywords(self, inst):
        # goal 第 20 批：钳击配对生效时授予的词条（含重甲）与原生词条取并集
        import pincer_rules
        base = (self.gs.facts.effective_attributes(inst)
                | pincer_rules.keywords(self.gs, inst))
        # goal 第 40 批：**光环授予的存在性词条**（`auras` 的 `keywords` 槽）并入。
        # 注意：数值型词条（如「+1 重甲」的数量）**不**在此通道（集合无数量位）——
        # 那部分如实留在 `pending_aura`（承接里写明）。
        try:
            import auras as _auras
            for aura in _auras.board_auras(self.gs, getattr(inst, 'owner', None)):
                if not _auras._matches(self.gs, inst, aura):
                    continue
                base = base | set(aura.get('keywords') or ())
            # 轮 270：静态批**动态词条**（royal_west_kents 的守护→闪击、panzer_ivh_vet 的 ≥4 攻→闪击）；
            # 口径与 aura delta 相同：已由编译光环覆盖的来源跳过，避免重复/误施。
            base = base | set(_auras._static_batch_keywords(
                self.gs, inst) or ())
        except Exception:                                  # noqa: BLE001  读取失败不影响原生词条
            pass
        return base

    def heavy_armor(self, inst):
        value = 0
        for attr in self.keywords(inst):
            if isinstance(attr, str) and attr.startswith(('heavyArmor', 'heavy_armor')):
                digits = ''.join(ch for ch in attr if ch.isdigit())
                value = max(value, int(digits) if digits else 1)
        return min(value, HEAVY_ARMOR_CAP.value)

    # ── 攻击 ────────────────────────────────────────────────
    def attack(self, side, attacker, target=None, face=False, target_side=None):
        """一次攻击：对单位（target）或对敌方总部（face=True）。

        顺序：① 行动（扣行动费，发 act 事件）② 结算伤害 ③ 反击（若适用）。
        """
        gs = self.gs
        opponent = target_side or ('opp' if side == 'self' else 'self')
        # ITEM-0020: a live attack/HQ-damage counter cannot be silently skipped.
        # Exact-text deployment/order counters cannot match an attack event.
        active_attack_counters = []
        for counter in gs.players[opponent].hand:
            if not counter.counter_activated:
                continue
            if (counter.card_id in ATTACK_COUNTER_TEXT and
                    gs.facts.effective_text(counter) == ATTACK_COUNTER_TEXT[counter.card_id]):
                active_attack_counters.append(counter)
                continue
            if hq_damage_only_counter(gs.facts, counter):
                continue  # Damage pipeline decides whether this HQ hit is lethal.
            if not counter_ignores_unit_action(gs.facts, counter):
                return {'ok': False, 'reason': '已激活反制的攻击/总部伤害触发链尚未接入'}
        # 轮 300（R62）：揭示——己方攻击揭示自己；被敌方单位攻击揭示目标。
        try:
            import reveal_covert as _reveal
            _reveal.on_attack(self, side, attacker, target, face=face)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 178（`mud`）：「下个敌方回合，所有陆军无法攻击。」——限时限制消费点。
        try:
            import timed_restriction as _tres_attack
            if (_tres_attack.active(gs, side, 'no_ground_attack')
                    and gs.facts.get(attacker.card_id).get('type') in
                    ('infantry', 'tank', 'artillery')):
                return {'ok': False, 'reason': '本回合陆军被限制攻击（timed_restriction.no_ground_attack）'}
        except Exception:                            # noqa: BLE001
            pass
        # 第三十三批：被授予「无法攻击敌方总部」的单位不能打总部（消费者在此；授予方见 grant_ability.py）
        # goal 第 26 批（族批探针）：此前只查 `protect_flags`（被授予通道），而**牌文常驻**的
        # 「无法攻击敌方总部。」（`28cm_coastal_howitzer` 等）从未写入标志 ⇒ 打总部照样放行。
        # 现按「标志 ∪ 牌文」判定（`has_restriction` 唯一入口，与撤退/抑制/压制同口径）。
        import effects_restriction_conjunction as _restrictions
        if face and _restrictions.has_restriction(gs, attacker, '无法攻击敌方总部'):
            return {'ok': False, 'reason': '该单位具有「无法攻击敌方总部」'}
        # 轮 188（`f1m2_pete`）：「在支援阵线时，无法被陆军攻击。」——静态规则入口守卫（零状态改动即拒绝）。
        try:
            import static_protection as _sprot
            if target is not None and not face and _sprot.blocks_ground_attack(gs, target):
                attacker_type = gs.facts.get(attacker.card_id).get('type')
                if attacker_type in ('infantry', 'tank', 'artillery'):
                    return {'ok': False, 'reason': '目标在支援阵线且无法被陆军攻击（f1m2_pete 型）'}
        except Exception:                                    # noqa: BLE001
            pass
        # goal 轮 110：**「攻击力不小于 4 的单位无法攻击。」**（`no_3_commando`）——
        # 在进入伤害结算之前拒绝，且**零状态改动**（不扣行动费、不触发攻击后效果）
        # 轮 207（`bp43_armored_train`）：「无法攻击。」——本单位完全不能攻击（零状态改动）。
        try:
            import static_rule_faces as _srf_plain_attack
            if _srf_plain_attack.plain_cannot_attack(gs, attacker):
                gs.log.append(('attack_blocked_by_rule', getattr(attacker, 'inst', None),
                               'bp43_armed_train'))
                return {'ok': False, 'reason': '本单位牌文写着「无法攻击。」'}
        except Exception:                            # noqa: BLE001
            pass
        try:
            import static_rule_faces as _srf_no_attack
            if _srf_no_attack.unit_cannot_attack(gs, attacker):
                gs.log.append(('attack_blocked_by_rule', getattr(attacker, 'inst', None),
                               'no_3_commando'))
                return {'ok': False, 'reason': '攻击力不小于 4 的单位无法攻击（静态规则在场）',
                        'blocked_by': 'no_3_commando'}
        except Exception:                                    # noqa: BLE001
            pass
        # 所有者 A2 读数：总部具有烟幕时**不能被攻击**（实测掉血 0）
        hq_kw_store = getattr(gs, 'hq_keywords', None) or {}
        hq_kw_here = hq_kw_store.get(opponent) or set()
        if face and 'smokescreen' in hq_kw_here:
            return {'ok': False, 'reason': '总部具有烟幕（不能被攻击）'}
        if (face and gs.facts.get(attacker.card_id)['type'] in targeting.WALKING_TYPES
                and attacker.zone != FRONTLINE):
            return {'ok': False, 'reason': '步兵／坦克须在前线才能攻击敌方总部'}
        if (face and gs.facts.get(attacker.card_id)['type'] not in targeting.RANGED_TYPES
                and targeting.guard_protects_hq(gs.facts, gs.players[opponent].support)):
            return {'ok': False, 'reason': '总部被相邻的守护单位保护（仅轰炸机／炮兵可越过）'}
        if not face:
            if target is None:
                raise Undecidable('攻击单位时必须给出目标', 'missing:attack-target')
            if target.zone not in (SUPPORT, FRONTLINE):
                raise Undecidable('目标不在场上', 'missing:attack-target-zone')
            target_lane = gs.players[opponent].lane(target.zone)
            target_index = target_lane.index(target)
            allowed, reason = targeting.can_target(gs.facts, attacker, target,
                                                   target_index=target_index,
                                                   target_lane=target_lane)
            if not allowed:
                raise Undecidable('该目标不可指定：%s' % reason, 'missing:targeting-rule')
            if (len(gs.players[opponent].hand) >= 9 and
                    any(c.counter_activated and c.card_id == 'tactical_retreat' and
                        gs.facts.effective_text(c) == ATTACK_COUNTER_TEXT['tactical_retreat']
                        for c in gs.players[opponent].hand)):
                return {'ok': False, 'reason': '暂避锋芒：目标所有者手牌已满，回手效果无法结算'}
        from movement import Movement
        can_act, action_reason = Movement(self.actions).can_act(attacker, 'attack')
        if not can_act:
            return {'ok': False, 'reason': action_reason}
        # goal 第 14 批：攻击目标的牌面写着「敌方指向或攻击本单位时，+N 花费」⇒ 攻击行动加费
        import targeting_surcharge
        _target_surcharge = 0 if face else targeting_surcharge.surcharge_for(gs, target)
        # goal 轮 52：**被敌方攻击**触发的常驻能力（`decoy_tactics` 授予来的「敌方随机弃 1 张牌。」）
        if target is not None and not face:
            import targeted_passives
            targeted_passives.on_targeted(self.actions, target, 'attack', side)
        # 轮 330：`whirlwind` 的 attack 面（敌方攻击本单位时）。
        try:
            import defensive_observer_round3 as _def3_atk
            if target is not None and not face:
                _def3_atk.on_targeted(self.actions, side, target, 'attack')
        except Exception:                            # noqa: BLE001
            pass
        action = self.actions.act(side, attacker, extra_cost=_target_surcharge)
        if not action['ok']:
            return {'ok': False, 'reason': action['reason']}
        attacker.attack_used += 1
        # goal 轮 112：**「本单位被攻击时，在伤害造成前撤退。」**（`bm13n_us6`）——
        # 攻击已成立（行动费已付），但**伤害结算之前**目标撤退并终止本次攻击（双方都不吃这次伤害）
        if not face and target is not None:
            try:
                import static_rule_faces as _srf_retreat
                if _srf_retreat.retreats_before_damage(gs, target):
                    _retreat = self.actions.retreat(target.owner, target)
                    gs.log.append(('retreat_before_damage', getattr(target, 'inst', None),
                                   getattr(attacker, 'inst', None)))
                    return {'ok': True, 'retreated_before_damage': True,
                            'target': getattr(target, 'inst', None), 'retreat': _retreat,
                            'event': None}
            except Exception:                                # noqa: BLE001
                pass
        import keywords
        if keywords.lose_smokescreen(gs.facts, attacker):
            self.actions.drain_events(Event('smokescreen_lost', side=side, inst=attacker))
        self.actions.drain_events(action['event'])
        activation_order = {row[2]: i for i, row in enumerate(gs.log)
                            if row[0] == 'counter_activated'}
        active_attack_counters.sort(key=lambda card: activation_order.get(card.inst, -1))
        pending_survival_draws = []
        cancelled_by_retreat = False
        misfire_target = None

        def finish_survival_draws():
            for triggered, protected in pending_survival_draws:
                if protected.zone == DISCARD:
                    continue
                drawn = self.actions.deck.draw(opponent, 1, self.actions)
                gs.log.append(('counter_survival_draw', triggered.inst,
                               protected.inst, list(drawn['drawn']),
                               drawn['fatigue_damage']))

        # 轮 343（R67-3）：`c6n_saiun` 在场时双方反制无法触发。
        try:
            import c6n_and_seized_kill as _c6n_blk_combat
            if _c6n_blk_combat.counters_blocked(gs):
                gs.log.append(('counters_blocked_by_c6n', 'combat'))
                active_attack_counters = []
        except Exception:                            # noqa: BLE001
            pass
        for counter in active_attack_counters:
            if counter not in gs.players[opponent].hand or not counter.counter_activated:
                continue
            if counter.card_id == 'against_the_odds':
                continue  # Post-combat; draw even if combat killed the attacker.
            if counter.card_id == 'counter_strike' and not face:
                continue
            if counter.card_id == 'decisive_defense' and not face:
                continue
            if counter.card_id in ('in_the_navy', 'entanglement',
                                   'stubborn_defense', 'tactical_retreat') and \
                    (target is None or target.zone not in (SUPPORT, FRONTLINE)):
                continue
            owner = gs.players[opponent]
            owner.hand.remove(counter)
            counter.move_to(DISCARD)
            owner.discard.append(counter)
            counter.counter_activated = False
            counter.counter_paid = 0
            gs.log.append(('counter_triggered', opponent, counter.inst,
                           counter.card_id, attacker.inst))
            if counter.card_id == 'cold_trap':
                made = None
                if owner.free_slots(SUPPORT):
                    made = gs.new_instance('sissi', opponent, SUPPORT)
                    owner.place(made, SUPPORT)
                    target = made
                    face = False
                gs.log.append(('counter_redirect_attack', counter.inst,
                               made.inst if made else None))
                continue
            if counter.card_id == 'decisive_defense':
                made = None
                lane = owner.support
                if None in lane:
                    first_free = lane.index(None)
                    for index in range(first_free, 0, -1):
                        lane[index] = lane[index - 1]
                    lane[0] = None
                    made = gs.new_instance('6th_alpini_regiment', opponent, SUPPORT)
                    owner.place(made, SUPPORT, 0)
                    target = made
                    face = False
                gs.log.append(('counter_redirect_hq_attack', counter.inst,
                               made.inst if made else None))
                continue
            if counter.card_id == 'friendly_fire':
                from random_ops import effect_rng
                candidates = ['HQ'] + [unit for unit in gs.players[side].units_on_board()
                                       if unit is not attacker]
                misfire_target = effect_rng(self.actions).choose(candidates)
                gs.log.append(('counter_redirect_damage', counter.inst,
                               misfire_target if misfire_target == 'HQ'
                               else misfire_target.inst))
                continue
            if counter.card_id == 'the_merchant_navy':
                retreat = self.actions.retreat(side, attacker)
                gs.log.append(('counter_retreat_attacker', counter.inst, attacker.inst,
                               retreat.get('ok'), attacker.zone))
                if retreat.get('ok'):
                    cancelled_by_retreat = True
                continue
            if counter.card_id == 'sniped':
                before = attacker.current_stats(gs.facts, gs)
                attacker.attack_delta += 2 - before['attack']
                attacker.defense_delta += 2 - before['defense']
                attacker.temporary_buffs.clear()
                attacker.damage = 0
                gs.log.append(('counter_set_stats', counter.inst,
                               attacker.inst, 2, 2, 'damage_reset'))
                self.actions.mutations.append(Mutation('set_stats', attacker,
                                                       attack=2, defense=2,
                                                       damage=0, source='反制:阻击'))
                continue
            if counter.card_id == 'scatter_tactics':
                for enemy_unit in list(gs.players[side].units_on_board()):
                    enemy_unit.attack_delta -= 2
                    enemy_unit.temporary_buffs.append((gs.turn, -2, 0))
                    self.actions.mutations.append(Mutation(
                        'attack_delta', enemy_unit, value=-2,
                        source='反制:散兵战术', until_turn_end=gs.turn))
                gs.log.append(('counter_debuff_enemy_units', counter.inst, side, -2))
                continue
                from effect_lang import _bounce
                bounced = _bounce(self.actions, target, 'hand')
                if not bounced.get('ok'):
                    raise Undecidable('暂避锋芒回手未能结算：' + bounced.get('reason', '未知原因'))
                continue
            if counter.card_id == 'stubborn_defense':
                target.defense_delta += 1
                self.actions.mutations.append(Mutation('defense_delta', target,
                                                       value=1, source='反制:殊死防守'))
                pending_survival_draws.append((counter, target))
                gs.log.append(('counter_pre_damage_buff', counter.inst,
                               target.inst, 0, 1))
                continue
            if counter.card_id in ('in_the_navy', 'entanglement'):
                attack_gain = 1 if counter.card_id == 'in_the_navy' else 0
                target.attack_delta += attack_gain
                target.defense_delta += 2
                self.actions.mutations.append(Mutation('stat_delta', target,
                                                       attack=attack_gain, defense=2,
                                                       source='反制:' + counter.card_id))
                gs.log.append(('counter_pre_damage_buff', counter.inst, target.inst,
                               attack_gain, 2))
                if counter.card_id == 'entanglement':
                    made = None
                    if owner.free_slots(SUPPORT) > 0:
                        made = gs.new_instance('garrison', opponent, SUPPORT)
                        made.deployed_turn = gs.turn
                        owner.place(made, SUPPORT)
                    gs.log.append(('counter_add_support', counter.inst,
                                   made.inst if made else None))
                continue
            if counter.card_id in ('counter_strike', 'entrapment') or \
                    gs.facts.get(attacker.card_id)['type'] in ('fighter', 'bomber'):
                from damage import destroy_unit
                destroy_unit(self.actions, attacker, reason='反制:' + counter.card_id)
            else:
                damage_unit(self.actions, attacker, 3, source='反制:防空')
            if counter.card_id == 'entrapment':
                for friendly in list(owner.units_on_board()):
                    friendly.attack_delta += 1
                    friendly.defense_delta += 1
                    self.actions.mutations.append(Mutation('stat_delta', friendly,
                                                           attack=1, defense=1,
                                                           source='反制:圈套'))
                    gs.log.append(('counter_buff', counter.inst, friendly.inst, 1, 1))
            self.actions.drain_events()
            if cancelled_by_retreat or attacker.zone not in (SUPPORT, FRONTLINE):
                finish_survival_draws()
                self.actions.drain_events(Event('action_completed', side=side, inst=attacker,
                                                cost=action['cost'], action_kind='attack'))
                return {'ok': True, 'action_cost': action['cost'], 'damage': 0,
                        'attacker': attacker.inst, 'target': 'HQ' if face else
                        (target.inst if target is not None else None),
                        'attack_damage_cancelled_by_counter': True}
        if cancelled_by_retreat:
            finish_survival_draws()
            self.actions.drain_events(Event('action_completed', side=side, inst=attacker,
                                            cost=action['cost'], action_kind='attack'))
            return {'ok': True, 'action_cost': action['cost'], 'damage': 0,
                    'attacker': attacker.inst, 'target': 'HQ' if face else
                    (target.inst if target is not None else None),
                    'attack_damage_cancelled_by_counter': True}
        # 轮 340：`c6n_saiun`「在支援阵线时，无法被陆军攻击」+「双方反制无法触发」。
        try:
            import c6n_and_seized_kill as _c6n_combat
            if not face and target is not None and _c6n_combat.cannot_be_attacked(
                    gs, target, attacker):
                return {'ok': False, 'reason': '目标在支援阵线且具 c6n_saiun：陆军不可攻击'}
        except Exception:                            # noqa: BLE001
            pass
        stats = attacker.current_stats(gs.facts, gs)
        damage = stats['attack']
        result = {'ok': True, 'action_cost': action['cost'], 'damage': damage,
                  'attacker': attacker.inst, 'events': []}
        # 轮 237（R51）：「对抗 X 时，具有 +N 攻击力」——攻方对**单位目标**生效，不打总部。
        # 轮 339：`t19_howitzer`「被本单位攻击的单位失去守护，直到回合结束」。
        try:
            if not face and target is not None:
                import t19_guard_strip as _t19
                _t19.on_attack(self.actions, attacker, target)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 333：`henschel_hs_129`「对抗陆军和总部时，具有 +2 攻击力」（对单位与总部都生效）。
        try:
            if getattr(attacker, 'card_id', None) == 'henschel_hs_129':
                import residual_family_c as _rfc_atk
                damage += _rfc_atk.attack_bonus(
                    self.actions.gs, attacker,
                    opponent=None if face else target,
                    opponent_is_hq=bool(face))
        except Exception:                            # noqa: BLE001
            pass
        if not face and target is not None:
            try:
                import conditional_attack_bonus as _cab_attack
                _cab_value = _cab_attack.bonus(gs, attacker, target)
                if _cab_value:
                    damage += _cab_value
                    result['damage'] = damage
                    result['conditional_attack_bonus'] = _cab_value
            except Exception as exc:                    # noqa: BLE001
                result['conditional_attack_bonus_error'] = '%s: %s' % (type(exc).__name__, exc)
        if target is not None and target.zone not in (SUPPORT, FRONTLINE):
            result['target_left_before_damage'] = True
            result['damage_dealt'] = 0
            finish_survival_draws()
            self.actions.drain_events(Event('action_completed', side=side, inst=attacker,
                                            cost=action['cost'], action_kind='attack'))
            return result
        # 第十五批：攻击时触发的通用执行器（「本单位攻击时，…」）——在伤害结算**之前**
        event_hooks.on_unit_attacks(self.actions, attacker)
        # W-05（轮 126）：`katyusha`「本单位攻击时，额外造成 0-1 点伤害」——计入本次攻击的基础伤害
        # （结算点＝`attack_time_faces.extra_attack_damage`，种子化 RNG；不适用返回 None）。
        import attack_time_faces as _attack_faces
        _extra = _attack_faces.extra_attack_damage(self.actions, attacker)
        if _extra is not None:
            damage += _extra['rolled']
            result['extra_attack_damage'] = _extra
        # 轮 151（W-01）：`75mm_field_artillery`「本单位攻击时，对**被攻击目标相邻的敌人**造成 1 点伤害」
        # ——专用派发（此前被 adjacent_damage 以无目标调用 ⇒ 运行时零效果，认账偏乐观）。
        try:
            import effects_attack_adjacent_to_target as _aat
            _aat_result = _aat.apply(self.actions, attacker, target)
        except Exception as exc:                         # noqa: BLE001
            _aat_result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        if _aat_result is not None:
            result['attack_adjacent_to_target'] = _aat_result
        # 轮 152（W-01）：`37mm_m1_aa_gun`「攻击时重置**被攻击单位**的攻击力」——专用派发。
        try:
            import effects_attack_reset_target_power as _arps
            _arps_result = _arps.apply(self.actions, attacker, target)
        except Exception as exc:                         # noqa: BLE001
            _arps_result = {'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}
        if _arps_result is not None:
            result['attack_reset_target_power'] = _arps_result
        # 第二十三批：被攻击方的受击前反应（「友方单位被攻击时，…」，传受击单位为 target）
        if target is not None:
            event_hooks.on_friendly_unit_attacked(
                self.actions, getattr(target, 'owner', opponent), target)
            # 第二十三批：受击前反应可能把目标移出战场（如「返回手中」）→ 攻击落空，不抛异常
            from facts import FRONTLINE as _FL, SUPPORT as _SP
            if getattr(target, 'zone', None) not in (_SP, _FL):
                result['target_left_before_damage'] = True
                result['note'] = '受击前反应使目标离场，攻击未结算'
                self.actions.drain_events(Event('action_completed', side=side, inst=attacker,
                                               cost=action['cost'], action_kind='attack'))
                return result

        if face:
            # 轮 263（Lead）：**攻击时**派发（族 F 的 unit_attacks；data.target 供压制目标判定）。
            try:
                import effects_trigger_dispatch as _td_atk_when
                _ev_atk_when = {'kind': 'unit_attacks', 'inst': attacker,
                                'data': {'phase': 'when', 'target': target if not face else None}}
                for _atk_side in ('self', 'opp'):
                    _td_atk_when.fire_trigger(self.actions, _atk_side, _ev_atk_when,
                                              kind='unit_attacks')
            except Exception:                                # noqa: BLE001
                pass
            victim = gs.players[opponent]
            # 轮 256（Lead）：攻击敌方总部**时**的触发头（如 dingo）。
            try:
                import effects_trigger_dispatch as _td_hq_when
                _td_hq_when.fire_trigger(self.actions, side,
                                         {'kind': 'attacked_enemy_hq', 'inst': attacker,
                                          'data': {'phase': 'when'}},
                                         kind='attacked_enemy_hq')
            except Exception:                            # noqa: BLE001
                pass
            # 轮 327：`grumman_goose`「本回合，敌方总部被攻击时，抽 1 张牌。」（受益方＝攻击方）
            try:
                import reveal_effects_round3 as _rer3_hq_face
                _rer3_hq_face.on_enemy_hq_attacked(self.actions, side)
            except Exception:                            # noqa: BLE001
                pass
            # 第四十批：**攻击方**「对总部造成的伤害 +N」（如 185th_brigade +3）
            # 第十九批（所有者客户端观测 ①）：**先加固定加成、再乘倍率** → 2(A+N)，不是 2A+N
            atk_bonus, atk_steps = passives.attacker_bonus(gs, attacker, ('hq',))
            damage += atk_bonus
            mult, mult_steps = passives.attacker_multiplier(gs, attacker, ('hq',))
            damage *= mult
            result['attacker_passive_steps'] = atk_steps + mult_steps
            result['attacker_passive_order'] = '加成→倍率（依据所有者观测 ①）'
            # 被动：该方场上来源的总部减伤（例如"友方总部受到的伤害 -1"）
            damage, hq_steps = passives.hq_damage(
                gs, side if misfire_target == 'HQ' else opponent, damage)
            result['passive_steps'] = hq_steps
            if misfire_target is not None and misfire_target != 'HQ':
                damage = damage_unit(self.actions, misfire_target, damage,
                                     source='反制:友军误伤')
                result['redirected_to'] = misfire_target.inst
            else:
                recipient_side = side if misfire_target == 'HQ' else opponent
                damage = damage_hq(self.actions, recipient_side, damage,
                                   source='反制:友军误伤' if misfire_target else '总部攻击')
                if misfire_target == 'HQ':
                    result['redirected_to'] = side + ':HQ'
            result['damage'] = damage
            # 第三十七批：「本单位造成伤害时」走统一派发（对总部也算造成伤害）
            self.actions.drain_events(Event('dealt_damage', side=side, inst=attacker,
                                            amount=damage,
                                            to_hq=(misfire_target is None or
                                                   misfire_target == 'HQ')))
            # 轮 315：`desert_raid`「所有单位造成的对战伤害为 1」⇒ 上限钳制（对战伤害）。
            try:
                import static_caps_and_damage as _scd_cap
                damage = _scd_cap.capped_combat_damage(gs, damage)
                if isinstance(gs, object) and locals().get('result') is not None:
                    pass
            except Exception:                            # noqa: BLE001
                pass
            if misfire_target is None:
                self.actions.mutations.append(Mutation('hq_attack', attacker, damage=damage))
                gs.log.append(('hq_attack', side, attacker.inst, damage, victim.hq))
            else:
                gs.log.append(('attack_damage_redirected', side, attacker.inst,
                               result['redirected_to'], damage))
            result['target'] = 'HQ'
            result['hq_after'] = victim.hq
            # 轮 305：`me_bf_109_g_fi`「本单位攻击敌方总部时，从敌方卡组抽 1 张牌」。
            try:
                import combat_modifiers_family as _cmf_hq_face
                _cmf_hq_face.on_attack_hq(self.actions, side, attacker)
            except Exception:                            # noqa: BLE001
                pass
            # 轮 321：meteor 攻击后移除自身并复制入卡组（face 分支）。
            try:
                import copy_and_grant_consumers as _cgc_meteor_face
                _cgc_meteor_face.on_attack_after(self.actions, side, attacker)
            except Exception:                            # noqa: BLE001
                pass
            # 轮 301（R53）：`kingfisher`「本单位攻击敌方总部后，预报。」
            try:
                import weather_forecast as _wf_hq
                _wf_hq.on_attack_hq(self.actions, side, attacker)
            except Exception:                            # noqa: BLE001
                pass
            # 轮 256（Lead）：攻击敌方总部**后**的触发头（如 174th_independent）。
            try:
                import effects_trigger_dispatch as _td_hq_after
                _td_hq_after.fire_trigger(self.actions, side,
                                          {'kind': 'attacked_enemy_hq', 'inst': attacker,
                                           'data': {'phase': 'after'}},
                                          kind='attacked_enemy_hq')
            except Exception:                            # noqa: BLE001
                pass
            # 独立验证 B48-002（P1）：face 分支**提前 return**，原先导致"攻击后"执行器在打总部时不派发
            # （heinkel_he_111／heinkel_he_115 实测 fired=0）。此处补上；打单位路径在函数末尾已有同名调用。
            self.actions.resolve_post_attack_counters(side, attacker)
            # goal 第 38 批**回退**：这里不能再加 `on_unit_attacks`——face 路径已有一处机制派发
            # 「攻击时」，新增会让 `f6f3_hellcat`／`a36_apache`／`ki30_ann`／`155mm_1918_model`
            # **双触发**（`test_sim_dispatch_mutex` 的安全网当场抓到，`exec=2`）。
            # ⇒ 「打总部时 `463rd_battalion` 不触发」作为**已知缺口**记入承接，不以双触发换一张卡。
            event_hooks.on_unit_attacked(self.actions, attacker, target_hq=face)
            self.actions.drain_events(Event('action_completed', side=side, inst=attacker,
                                           cost=action['cost'], action_kind='attack'))
            return result

        if target.zone not in (SUPPORT, FRONTLINE):
            result['target_left_before_damage'] = True
            result['damage_dealt'] = 0
            finish_survival_draws()
            self.actions.drain_events(Event('action_completed', side=side, inst=attacker,
                                            cost=action['cost'], action_kind='attack'))
            return result

        # 第四十批：**攻击方**「对<兵种>造成的伤害 +N」（按目标卡池兵种匹配）
        target_type = gs.facts.get(target.card_id).get('type')
        # 第十九批（所有者客户端观测 ①）：**先加固定加成、再乘倍率** → 2(A+N)，不是 2A+N
        atk_bonus, atk_steps = passives.attacker_bonus(gs, attacker, (target_type,))
        damage += atk_bonus
        mult, mult_steps = passives.attacker_multiplier(gs, attacker, (target_type,))
        damage *= mult
        result['attacker_passive_steps'] = atk_steps + mult_steps
        result['attacker_passive_order'] = '加成→倍率（依据所有者观测 ①）'
        target_stats = target.current_stats(gs.facts, gs)
        damage_recipient = misfire_target if misfire_target is not None else target
        armor = self.heavy_armor(damage_recipient) if damage_recipient != 'HQ' else 0
        # goal 轮 93：**「伤害无视重甲」**（`stug_iiig`）——按**伤害来源**判定；只跳过重甲，不改其它减伤
        if armor:
            import static_rule_faces as _srf_armor
            if _srf_armor.ignores_heavy_armor(gs, attacker):
                result['armor_ignored_by'] = getattr(attacker, 'inst', None)
                gs.log.append(('heavy_armor_ignored', getattr(attacker, 'inst', None),
                               getattr(damage_recipient, 'inst', None), armor))
                armor = 0
        dealt = max(0, damage - armor)
        # 被动：受害方自身的对战减伤／上限／翻倍（来源须在场；口径见 passives 模块文档）
        if damage_recipient == 'HQ':
            dealt, passive_steps = passives.hq_damage(gs, side, dealt)
        else:
            dealt, passive_steps = passives.combat_damage(
                gs, damage_recipient, dealt, attacker=attacker)
            # 轮 208（`162nd_regiment`）：**友方步兵受到的对战伤害至多为 N**——常驻上限
            try:
                import static_rule_faces as _srf_inf_cap
                _inf_cap = _srf_inf_cap.friendly_infantry_combat_damage_cap(gs, damage_recipient)
                if _inf_cap is not None and dealt > _inf_cap:
                    gs.log.append(('infantry_combat_cap', getattr(damage_recipient, 'inst', None),
                                   dealt, _inf_cap))
                    dealt = _inf_cap
                    result['infantry_combat_cap'] = _inf_cap
            except Exception:                        # noqa: BLE001
                pass
        result['target'] = target.inst
        result['armor'] = armor
        result['passive_steps'] = passive_steps
        # 轮 263（Lead）：**攻击时**派发（族 F 的 unit_attacks；data.target 供压制目标判定）。
        try:
            import effects_trigger_dispatch as _td_atk_when
            _ev_atk_when = {'kind': 'unit_attacks', 'inst': attacker,
                            'data': {'phase': 'when', 'target': target if not face else None}}
            for _atk_side in ('self', 'opp'):
                _td_atk_when.fire_trigger(self.actions, _atk_side, _ev_atk_when,
                                          kind='unit_attacks')
        except Exception:                                # noqa: BLE001
            pass
        # 轮 322：`38th_independent`「无法攻击或移动」——静态限制的消费者（攻击侧）。
        try:
            if (gs.facts.effective_text(attacker) or '').strip().startswith('无法攻击或移动'):
                return {'ok': False, 'reason': '无法攻击或移动'}
        except Exception:                            # noqa: BLE001
            pass
        # 轮 327：`grumman_goose`「本回合，敌方总部被攻击时，抽 1 张牌。」（受益方＝攻击方）
        if face:
            try:
                import reveal_effects_round3 as _rer3_hq
                _rer3_hq.on_enemy_hq_attacked(self.actions, side)
            except Exception:                            # noqa: BLE001
                pass
        attacker_shock = 'shock' in self.keywords(attacker)
        target_ambush = ('ambush' in self.keywords(target) and
                         self.ambush_used_turn.get(target.inst) != gs.turn)
        if attacker_shock:
            attacker.shock_spent = True
            # 轮 322：`511th_airborne`「本单位冲击后，获得 -3 行动花费。」（只对该牌自身）
            try:
                if getattr(attacker, 'card_id', None) == '511th_airborne':
                    import observer_family_round2 as _ofr_shock
                    _ofr_shock.on_shock_gained(self.actions, side, attacker)
            except Exception:                            # noqa: BLE001
                pass
            result['shock'] = True
            # 轮 287：**冲击后晋升**（「本单位冲击后，升为老兵」）——冲击结算的唯一入口。
            try:
                import promotion_producers as _pp_shock
                _pp_shock.check(gs)
            except Exception:                        # noqa: BLE001
                pass
            result['counter'] = 0
        elif target_ambush:
            # 伏击的对战伤害必须在攻击者伤害落地前结算（PLAYER-046）。
            self.ambush_used_turn[target.inst] = gs.turn
            counter = max(0, target_stats['attack'])
            # 轮 237（R51）：守方反击同样吃「对抗 X 时」加成（双向）。
            try:
                import conditional_attack_bonus as _cab_defend
                _cab_counter = _cab_defend.bonus(gs, target, attacker)
                if _cab_counter:
                    counter += _cab_counter
            except Exception:                            # noqa: BLE001
                pass
            result['counter_requested'] = counter
            counter = self._apply_counter_damage(attacker, target, counter, source='伏击')
            result['ambush'] = True
            result['counter'] = counter
        if not (target_ambush and not attacker_shock and attacker.zone == 'discard'):
            if damage_recipient == 'HQ':
                dealt = damage_hq(self.actions, side, dealt, source='反制:友军误伤')
                result['redirected_to'] = side + ':HQ'
            else:
                # 轮 256（Lead）：**被攻击时**触发头（在伤害造成前，如 in_the_navy）。
                try:
                    import effects_trigger_dispatch as _td_atk
                    _ev_atk = {'kind': 'unit_attacked', 'inst': damage_recipient,
                               'data': {'attacker': attacker}}
                    for _side_atk in ('self', 'opp'):
                        _td_atk.fire_trigger(self.actions, _side_atk, _ev_atk,
                                             kind='unit_attacked')
                except Exception:                        # noqa: BLE001
                    pass
                # goal 第 7 批：主动攻击的伤害带出**消灭者**；
                # 轮 305：`252nd_rifles_vet`「对抗陆军时，受到的对战伤害 -1。」
                if not misfire_target and damage_recipient not in (None, 'HQ'):
                    try:
                        import combat_modifiers_family as _cmf
                        dealt = _cmf.reduce_combat_damage(self.gs, attacker,
                                                         damage_recipient, dealt)
                    except Exception:                    # noqa: BLE001
                        pass
                # 轮 304（`6th_airlanding_brigade`）：友方单位造成 1 点对战伤害 ⇒ 改为 3 点。
                if not misfire_target:
                    try:
                        import combat_damage_boost as _cdb
                        dealt = _cdb.apply(self.actions, side, attacker, dealt)
                    except Exception:                    # noqa: BLE001
                        pass
                # 轮 316：`overrun`「本回合，陆军攻击时，造成等同于其防御力的伤害」。
                try:
                    import turn_action_mods as _tam_over
                    dealt = _tam_over.overrun_damage(gs, attacker, side, dealt)
                except Exception:                        # noqa: BLE001
                    pass
                # 轮 315：`desert_raid`「所有单位造成的对战伤害为 1」⇒ 上限钳制。
                try:
                    import static_caps_and_damage as _scd_cap_unit
                    dealt = _scd_cap_unit.capped_combat_damage(gs, dealt)
                except Exception:                        # noqa: BLE001
                    pass
                dealt = self._apply_damage(damage_recipient, dealt,
                                           source='反制:友军误伤' if misfire_target else '对战',
                                           killer=None if misfire_target else attacker,
                                           source_inst=None if misfire_target else attacker)
                # 轮 259（Lead）：**友方单位造成对战伤害时** 派发（观察者两侧，amount=实际伤害）。
                if not misfire_target and dealt:
                    try:
                        import effects_trigger_dispatch as _td_cdmg
                        for _cd_side in ('self', 'opp'):
                            _td_cdmg.fire_trigger(self.actions, _cd_side,
                                                  {'kind': 'combat_damage', 'inst': attacker,
                                                   'data': {'amount': dealt}},
                                                  kind='combat_damage')
                    except Exception:                    # noqa: BLE001
                        pass
                if not misfire_target:
                    self._record_attacked(attacker, damage_recipient)
                if misfire_target is not None:
                    result['redirected_to'] = damage_recipient.inst
            if (dealt and attacker.card_id == 'sissi' and
                    gs.facts.effective_text(attacker) == '消灭受到本单位对战伤害的单位。' and
                    damage_recipient != 'HQ' and
                    damage_recipient.zone in (SUPPORT, FRONTLINE)):
                from damage import destroy_unit
                destroy_unit(self.actions, damage_recipient, reason='游击队员:对战伤害')
            # W-05（轮 126）：攻击时伤害追加面（`panther_d` 同量追加敌方总部、
            # `3_7_inch_mountain_howitzer` 同阵线左侧敌方单位各吃等量）。
            # 只在**正常攻击**路径（非友军误伤）触发；量＝对主目标的实际伤害 `dealt`。
            # 轮 320：`echelon`「其他友方单位被攻击时，本单位获得 +1+1。」
            try:
                import turn_multi_and_granted as _tmg_hit
                if damage_recipient not in (None, 'HQ'):
                    _tmg_hit.on_friendly_attacked(self.actions, damage_recipient)
            except Exception:                            # noqa: BLE001
                pass
            if not misfire_target:
                # 轮 321：meteor 攻击后移除自身并复制入卡组（face 分支同样算攻击后）。
                try:
                    import copy_and_grant_consumers as _cgc_face
                    _cgc_face.on_attack_after(self.actions, side, attacker)
                except Exception:                        # noqa: BLE001
                    pass
            # 轮 305：`me_bf_109_g_fi`「攻击敌方总部时，从敌方卡组抽 1 张牌」。
                try:
                    import combat_modifiers_family as _cmf_hq
                    _cmf_hq.on_attack_hq(self.actions, side, attacker)
                except Exception:                        # noqa: BLE001
                    pass
                # 轮 304（R53 `wx_blue_sky_6c`）：本回合友方空军攻击 ⇒ 也对敌方总部造成伤害。
                try:
                    import weather_effects as _wx_air_hit
                    _wx_air_hit.on_air_attack_hq(self.actions, side, attacker, dealt)
                except Exception:                        # noqa: BLE001
                    pass
                _hq_splash = _attack_faces.hq_splash(self.actions, side, attacker, dealt)
                if _hq_splash is not None:
                    result['hq_splash'] = _hq_splash
                _left_splash = _attack_faces.left_splash(self.actions, side, attacker,
                                                         target, dealt)
                if _left_splash is not None:
                    result['left_splash'] = _left_splash
            # 第三十七批：实际造成的量落定后广播。
            self.actions.drain_events(Event('dealt_damage', side=side, inst=attacker,
                                           amount=dealt))
        else:
            dealt = 0
            result['attack_damage_cancelled_by_ambush'] = True
        result['damage_dealt'] = dealt
        finish_survival_draws()
        if (not attacker_shock and not target_ambush and
                target.zone in (SUPPORT, FRONTLINE)):
            counter, why = targeting.counter_damage(gs.facts, attacker, target, gs)
            # 轮 237（R51）：普通反击同样吃「对抗 X 时」加成（双向）。
            try:
                import conditional_attack_bonus as _cab_defend2
                _cab_counter2 = _cab_defend2.bonus(gs, target, attacker)
                if _cab_counter2:
                    counter += _cab_counter2
            except Exception:                            # noqa: BLE001
                pass
            result['counter_requested'] = counter
            if counter:
                counter = self._apply_counter_damage(attacker, target, counter, source='反击')
                if (counter and target.card_id == 'sissi' and
                        gs.facts.effective_text(target) == '消灭受到本单位对战伤害的单位。' and
                        attacker.zone in (SUPPORT, FRONTLINE)):
                    from damage import destroy_unit
                    destroy_unit(self.actions, attacker, reason='游击队员:对战伤害')
            result['counter'] = counter
            result['counter_note'] = why
        # 第十八批：本次攻击**消灭了目标**（离场到弃牌）→ 派发「本单位攻击并消灭」
        if target is not None and getattr(target, 'zone', None) == 'discard':
            event_hooks.on_unit_killed(self.actions, attacker, target)
            # 轮 329：攻击/死亡观察者第三批（stuka_87g_vet / jagdpanzer_iv）。
            try:
                import attack_observer_round3 as _aor3_kill
                _aor3_kill.on_attack_kill(self.actions, side, attacker, target)
                _aor3_kill.on_attack_kill_convert(self.actions, side, attacker, target)
            except Exception:                            # noqa: BLE001
                pass
            # 轮 239（R44）：收缴与击杀从句文本无关，单独派发。
            try:
                # 轮 326：`winter_regiment`「本单位收缴单位时，完全修复本单位。」
                import damage_state_family_round3 as _dsf_seize
                _dsf_seize.on_seize(self.actions, getattr(attacker, "owner", None), attacker)
                event_hooks.on_seize(self.actions, attacker, target)
            except Exception:                            # noqa: BLE001
                pass
            # W-03（轮 122）：**攻击消灭后的溢出伤害**（`756th_regiment`／`shturmovik_il2m`）。
            # 溢出量＝实际伤害−受击前防御力（`target_stats['defense']` 是伤害前同源快照）；
            # 友军误伤（misfire）不触发（语义不清，见 `overkill_rule` 的 assumption）。
            if misfire_target is None:
                import overkill_rule as _overkill
                _over = _overkill.on_attack_kill(
                    self.actions, attacker, target, dealt,
                    target_stats['defense'], side)
                if _over is not None:
                    result['overkill'] = _over
        # 第十七批：攻击后触发的通用执行器（「本单位攻击后，…」）——伤害与反击结算之后
        self.actions.resolve_post_attack_counters(side, attacker)
        # 轮 321：`meteor` 攻击后移除自身并复制入卡组；`first_to_fight` 授予的交战存活加军团。
        try:
            import copy_and_grant_consumers as _cgc_after
            _cgc_after.on_attack_after(self.actions, side, attacker)
            _cgc_after.on_combat_survived(self.actions, side, attacker)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 310（`7tp`）：友方单位本回合首次对战并存活 ⇒ 抽 1。
        try:
            import turn_order_counters as _toc_survive
            _toc_survive.note_combat_survived(self.actions, side, attacker)
        except Exception:                            # noqa: BLE001
            pass
        event_hooks.on_unit_attacked(self.actions, attacker, target_hq=False)
        self.actions.drain_events(Event('action_completed', side=side, inst=attacker,
                                       cost=action['cost'], action_kind='attack'))
        return result

    # ── 伤害 ────────────────────────────────────────────────
    def _apply_damage(self, inst, amount, source='对战', killer=None, source_inst=None):
        # goal 第 13 批：把**伤害来源实例**透传给 `damage_unit`（账本 `gs.damaged_by_turn`）。
        return damage_unit(self.actions, inst, amount, source, killer=killer,
                           source_inst=source_inst)

    def _record_attacked(self, attacker, defender):
        """goal 第 13 批：记录"本单位攻击过的单位"（`gs.attacked_by_turn`）。

        与 `kills_by_turn` 同一纪律：只在确实发生攻击且防御方是场上单位时记。
        消费方＝「抑制被本单位攻击的单位。」（`h39_swg`）。
        """
        if attacker is None or defender is None:
            return
        if getattr(defender, 'inst', None) is None:
            return
        gs = self.actions.gs
        ledger = getattr(gs, 'attacked_by_turn', None)
        if ledger is None:
            ledger = {}
            gs.attacked_by_turn = ledger
        ledger.setdefault(gs.turn, {}).setdefault(attacker.inst, []).append(
            {'victim': defender.inst, 'victim_card': defender.card_id})
        # goal 第 13 批：攻击方的**被动抑制**（`h39_swg`「抑制被本单位攻击的单位。」）
        import suppress_passives
        suppress_passives.on_attack(self.actions, attacker, defender)

    def _apply_counter_damage(self, victim, source_unit, amount, source):
        """反击和伏击均属对战伤害，沿用主动攻击的受害方减伤顺序。"""
        # goal 轮 93：反击/伏击同样按**伤害来源**判定「伤害无视重甲」
        _armor = self.heavy_armor(victim)
        if _armor:
            import static_rule_faces as _srf_armor2
            if _srf_armor2.ignores_heavy_armor(self.actions.gs, source_unit):
                self.actions.gs.log.append(('heavy_armor_ignored', getattr(source_unit, 'inst', None),
                                            getattr(victim, 'inst', None), _armor))
                _armor = 0
        amount = max(0, amount - _armor)
        amount, _ = passives.combat_damage(
            self.actions.gs, victim, amount, attacker=source_unit)
        # 反击／伏击的伤害归**反击方**（source_unit）。
        return self._apply_damage(victim, amount, source=source, killer=source_unit)
