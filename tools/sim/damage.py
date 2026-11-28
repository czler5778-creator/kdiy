"""统一真实伤害入口；**受伤触发**已接（第三十批，见 event_hooks），其余全卡触发链仍待补。"""
from actions import Mutation, Event
from immunity import unit_immune, hq_immune
from facts import SUPPORT, FRONTLINE, DISCARD

def _amount(value):
    if type(value) is not int or value < 0:
        raise ValueError('伤害量必须为非负整数')
    return value

def damage_hq(actions, side, amount, source='效果'):
    amount=_amount(amount);gs=actions.gs;player=gs.players[side]
    # goal 第 24 批：「每回合，友方总部累计失去的防御力至多为 N」（`seagull`）——
    # 唯一落点在这里（族层 `cap_hq_damage` 维护按回合累计账本）。
    try:
        import effects_damage_mods_batch as _dmg
        import passives as _passives
        amount, _cap_steps = _dmg.cap_hq_damage(gs, side, amount,
                                                 _passives.board_specs(gs, side))
    except Exception as exc:                                  # noqa: BLE001
        gs.log.append(('hq_cap_error', side, type(exc).__name__))
    if side in getattr(gs, 'national_fire_service_active', set()) and amount > 1:
        gs.log.append(('counter_damage_cap', side, amount, 1, source))
        amount = 1
    # goal 轮 110：**「本单位在前线时，友方总部的防御力无法降为 1 以下。」**（`m26_pershing`）——
    # 唯一落点在总部伤害入口：把伤害压到"总部至少剩 1"；未触发时行为完全不变。
    try:
        import static_rule_faces as _srf_floor
        amount, _floor_hit, _floor_sources = _srf_floor.clamp_hq_damage(gs, side, amount)
        if _floor_hit:
            gs.log.append(('hq_defense_floored', side, amount, _floor_sources, source))
    except Exception:                                        # noqa: BLE001
        pass
    if amount and not hq_immune(gs, side):
        # W-05（轮 128）：「友方总部受到伤害时，改为由本单位承受。」（`royal_ulster_rifles`）——
        # 总部伤害的**唯一入口**就在这里；全额转移给场上承受单位（总部不记伤害/不触发"受伤后"反制），
        # 单位转移**先于**总部受伤反制（更具体的"改为由本单位承受"）。无可承受者时行为完全不变。
        try:
            import hq_damage_redirect as _hq_redirect
            _transfer = _hq_redirect.transfer_to_unit(actions, side, amount, source)
            if _transfer is not None:
                return _transfer['returned']
        except Exception as exc:                              # noqa: BLE001
            gs.log.append(('hq_redirect_error', side, type(exc).__name__))
        from actions import HQ_DAMAGE_COUNTER_TEXT
        # 轮 343（R67-3）：`c6n_saiun` 在场时双方反制无法触发。
        try:
            import c6n_and_seized_kill as _c6n_blk_dmg
            if _c6n_blk_dmg.counters_blocked(gs):
                gs.log.append(('counters_blocked_by_c6n', side))
                return 0
        except Exception:                            # noqa: BLE001
            pass
        activated = [card for card in player.hand if card.counter_activated and
                     card.card_id in ('hms_talbot', 'sisu') and
                     gs.facts.effective_text(card) == HQ_DAMAGE_COUNTER_TEXT[card.card_id]]
        activation_order = {row[2]: index for index, row in enumerate(gs.log)
                            if row[0] == 'counter_activated'}
        for counter in sorted(activated, key=lambda card:
                              activation_order.get(card.inst, -1)):
            if counter.card_id == 'hms_talbot' and amount < player.hq:
                continue
            player.hand.remove(counter)
            counter.move_to(DISCARD)
            player.discard.append(counter)
            counter.counter_activated = False
            counter.counter_paid = 0
            if counter.card_id == 'sisu':
                gs.log.append(('counter_triggered', side, counter.inst,
                               'sisu', source))
                # 轮 281：手牌被动（反制触发类）记账（damage.py 的反制触发点无 dispatch 调用）。
                try:
                    import effects_hand_passive as _hp_counter
                    _hp_counter.note(gs, 'counter_triggered', side)
                except Exception:                    # noqa: BLE001
                    pass

                enemy = 'opp' if side == 'self' else 'self'
                hq_before_redirect = player.hq
                damage_hq(actions, enemy, amount, source='反制:坚韧')
                # Another Sisu can redirect back. Report the net damage to
                # the original requested HQ, not the first replacement target.
                return max(0, hq_before_redirect - player.hq)
            player.hq += 6
            actions.mutations.append(Mutation('hq_defense', None, side=side, value=6,
                                              source='反制:HMS 塔尔博特号'))
            gs.log.append(('counter_triggered', side, counter.inst,
                           'hms_talbot', source))
            # 轮 281：手牌被动（反制触发类）记账（damage.py 的反制触发点无 dispatch 调用）。
            try:
                import effects_hand_passive as _hp_counter
                _hp_counter.note(gs, 'counter_triggered', side)
            except Exception:                    # noqa: BLE001
                pass

            gs.log.append(('counter_hq_defense', counter.inst, side, 6, player.hq))
            actions.drain_events(Event('hq_defense_gained', side=side, amount=6))
    actual=0 if hq_immune(gs,side) else amount
    player.hq-=actual
    gs.hq_damage=getattr(gs,'hq_damage',{})
    gs.hq_damage[side]=gs.hq_damage.get(side,0)+actual
    gs.log.append(('hq_damage',side,actual,source,player.hq))
    # 轮 286：**敌方总部累计伤害**型晋升。
    try:
        import promotion_producers as _pp_hq
        _pp_hq.check(gs)
    except Exception:                            # noqa: BLE001
        pass
    actions.mutations.append(Mutation('hq_damage',None,side=side,amount=actual,requested=amount,source=source))
    # 轮 197：按回合记"友方对本方总部"的伤害账（供 `qf_40mm_mk_iii` 型条件读取）。
    try:
        import turn_ledger as _tl_hq
        _tl_hq.record_hq_damage(gs, side, actual)
    except Exception:                                    # noqa: BLE001
        pass
    if actual:
        from actions import HQ_DAMAGE_COUNTER_TEXT
        responders = [card for card in player.hand if card.counter_activated and
                      card.card_id in ('retaliation', 'heartland_defense') and
                      gs.facts.effective_text(card) == HQ_DAMAGE_COUNTER_TEXT[card.card_id]]
        activation_order = {row[2]: index for index, row in enumerate(gs.log)
                            if row[0] == 'counter_activated'}
        for counter in sorted(responders, key=lambda card:
                              activation_order.get(card.inst, -1)):
            player.hand.remove(counter)
            counter.move_to(DISCARD)
            player.discard.append(counter)
            counter.counter_activated = False
            counter.counter_paid = 0
            gs.log.append(('counter_triggered', side, counter.inst,
                           counter.card_id, source))
            # 轮 281：手牌被动（反制触发类）记账（damage.py 的反制触发点无 dispatch 调用）。
            try:
                import effects_hand_passive as _hp_counter
                _hp_counter.note(gs, 'counter_triggered', side)
            except Exception:                    # noqa: BLE001
                pass

            if counter.card_id == 'heartland_defense':
                made = None
                if player.free_slots(SUPPORT):
                    made = gs.new_instance('sissi', side, SUPPORT)
                    player.place(made, SUPPORT)
                    base = gs.facts.get('sissi')
                    made.attack_delta = actual - base['attack']
                    made.defense_delta = actual - base['defense']
                    actions.mutations.append(Mutation('set_stats', made,
                                                      attack=actual, defense=actual,
                                                      source='反制:腹地防御'))
                gs.log.append(('counter_add_scaled_sissi', counter.inst,
                               made.inst if made else None, actual))
            else:
                enemy = 'opp' if side == 'self' else 'self'
                damage_hq(actions, enemy, actual, source='反制:报复')
    # 第三十五批（A 类）：总部「每回合，累计受到的伤害不小于 N 时，…」——累加并触发一次
    _fired = []
    for ability in (getattr(gs, 'hq_abilities', None) or {}).get(side, []):
        if ability.get('trigger') != 'damage_threshold' or ability.get('fired_this_turn'):
            continue
        ability['accumulated'] = ability.get('accumulated', 0) + actual
        if ability['accumulated'] >= ability.get('threshold', 0):
            ability['fired_this_turn'] = True
            import effect_lang as _el
            if ability.get('body_plan') is not None:
                try:
                    import effects_random_friendly_buff as _rf_dmg
                    _rf_result = _rf_dmg.apply(actions, side, ability['body_plan'])
                except Exception as exc:                     # noqa: BLE001
                    _rf_result = {'ok': False, 'error': '%s: %s'
                                  % (type(exc).__name__, exc)}
                gs.log.append(('hq_threshold_body_plan', side, ability['inner'], _rf_result))
                _fired.append(ability['inner'])
                continue
            compiled = _el.compile_effect(ability['inner'])
            if compiled is not None:
                try:
                    compiled['run'](actions, side)
                except Exception as exc:
                    gs.log.append(('hq_threshold_error', side, '%s: %s' % (type(exc).__name__, exc)))
            gs.log.append(('hq_threshold_fired', side, ability['accumulated'], ability['inner']))
            _fired.append(ability['inner'])
    if _fired:
        gs.hq_threshold_fired = _fired
    # 轮 249：「友方总部受到伤害时，…」观察者派发点（唯一总部伤害落点）。
    try:
        import event_hooks as _event_hooks_hq
        _event_hooks_hq.on_hq_damaged(actions, side, actual)
    except Exception:                                    # noqa: BLE001
        pass
    return actual

def destroy_unit(actions, inst, reason='destroy', dispatch=True, killer=None):
    # 轮 212：**死亡账本**（供「上 1 个被消灭的友方陆军」型亡计读取；只记不读其它路径）
    try:
        _log = getattr(actions.gs, 'destroyed_log', None)
        if _log is None:
            _log = []
            actions.gs.destroyed_log = _log
        # 轮 329：`glide_bombing`「若其本回合被消灭，抽 1 张牌。」
        try:
            import order_damage_round3 as _odr3_died
            _odr3_died.on_unit_destroyed(actions, inst)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 330：`pzl_37_o`「友方波兰空军被消灭时，随机将 1 张波兰流亡牌加入手牌。」
        try:
            import named_add_round3 as _nar3_died
            _nar3_died.on_friendly_polish_air_destroyed(
                actions, getattr(inst, 'owner', None), inst)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 330：`sissiosasto_5_d`「敌方单位加入、部署或被消灭时，获得 +1+1。」
        try:
            import deploy_observer_round3 as _dor3_died
            _dor3_died.on_destroyed(actions, inst)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 326：`marder_iii_h`「友方单位消灭 1 个敌方单位时，抽 1 张单位。」
        try:
            import promotion_and_kill_draw as _pkd_kill
            _pkd_kill.on_friendly_kill(actions, killer, inst)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 212 性能修复：**不在热路径查 facts**（`facts.get` 会打开官方卡资料库）；
        # 兵种由读取方（亡计模板）按需查询。
        _log.append({'turn': actions.gs.turn, 'inst': getattr(inst, 'inst', None),
                     'card_id': getattr(inst, 'card_id', None),
                     'owner': getattr(inst, 'owner', None)})
    except Exception:                            # noqa: BLE001
        pass
    """直接消灭不修改damage、不查免疫；所有死亡共用迁移与事件快照。"""
    gs=actions.gs
    if inst.zone not in (SUPPORT,FRONTLINE):return False
    player=gs.players[inst.owner]
    if inst not in player.lane(inst.zone):return False
    from actions import FRIENDLY_DEATH_COUNTER_TEXT
    from sources import Undecidable
    if any(card.counter_activated and '友方单位被消灭时' in
           (gs.facts.effective_text(card) or '') and
           gs.facts.effective_text(card) != FRIENDLY_DEATH_COUNTER_TEXT.get(card.card_id)
           for card in player.hand):
        raise Undecidable('友方单位被消灭时触发的反制尚未接线',
                          'missing:counter-friendly-death')
    snapshot={'card_id':inst.card_id,'effective_text':gs.facts.effective_text(inst),
              'origin':inst.zone,'index':player.lane(inst.zone).index(inst),
              'damage':inst.damage,'reason':reason,'turn':gs.turn}
    player.remove_from_board(inst)
    player.discard.append(inst);inst.move_to(DISCARD)
    actions.mutations.append(Mutation('destroyed',inst,damage=inst.damage,reason=reason))
    gs.log.append(('destroyed',inst.owner,inst.inst))
    # 轮 319：`do_or_die`「本回合，友方单位被消灭时，将 1 张爆破和 1 张生产加入手中。」
    try:
        import named_add_and_veteran as _nav_kill
        _nav_kill.note_friendly_death(actions, inst)
    except Exception:                                # noqa: BLE001
        pass
    # 轮 280：**手牌被动**（「若在手牌中，友方单位被消灭时，获得 ±N 花费」）。
    try:
        import effects_hand_passive as _hp_kill
        _hp_kill.note(gs, 'friendly_unit_killed', inst.owner)
    except Exception:                                # noqa: BLE001
        pass
    # 轮 263（Lead）：**被消灭时**派发（族 F 的 unit_killed）。
    try:
        import effects_trigger_dispatch as _td_killed
        _ev_killed = {'kind': 'unit_killed', 'inst': inst}
        for _kill_side in ('self', 'opp'):
            _td_killed.fire_trigger(actions, _kill_side, _ev_killed, kind='unit_killed')
    except Exception:                                # noqa: BLE001
        pass
    # goal 第 7 批：**消灭者归属**的唯一写入点（killer 由调用方带出）。
    # 只有确实知道消灭者时才记（效果型消灭若无人带 killer，则**不猜**——账本里没有这一笔）。
    if killer is not None:
        kills = getattr(gs, 'kills_by_turn', None)
        if kills is None:
            kills = {}
            gs.kills_by_turn = kills
        kills.setdefault(gs.turn, []).append({
            'killer': getattr(killer, 'inst', None), 'killer_card': getattr(killer, 'card_id', None),
            'killer_owner': getattr(killer, 'owner', None),
            'victim': inst.inst, 'victim_card': inst.card_id, 'victim_owner': inst.owner,
            'reason': reason})
        gs.log.append(('kill', getattr(killer, 'inst', None), inst.inst, reason))
    # 轮 285：**击杀累计型晋升**（在 `kills_by_turn` 写入之后求值，确保计数已含本次）。
    try:
        import promotion_producers as _pp_kill
        _pp_kill.check(gs)
    except Exception:                                # noqa: BLE001
        pass
    # goal 第 3 批：**本回合被消灭**的账本（唯一写入点）。按回合号自键，不需要"回合开始清零"；
    # 读取处＝copy_ops.dead_this_turn（mother_russia「将每张本回合被消灭的友方苏联单位的复制加入手牌。」）。
    try:
        ledger = getattr(gs, 'dead_by_turn', None)
        if ledger is None:
            ledger = {}
            gs.dead_by_turn = ledger
        ledger.setdefault(gs.turn, []).append(
            {'owner': inst.owner, 'card_id': inst.card_id, 'inst': inst.inst,
             'zone': snapshot['origin'], 'index': snapshot['index']})
    except Exception:                                     # 账本失败不影响销毁主流程
        pass
    actions.queue_event(Event('destroyed',side=inst.owner,inst=inst,**snapshot))
    # goal 轮 81：**「友方回合中消灭敌方单位时」触发面**（`158_nachschub`）——消灭的唯一漏斗之后
    try:
        import enemy_kill_face as _ekf
        _ek_fired = _ekf.fire(actions, inst)
        if _ek_fired:
            kill_face_fired = _ek_fired
    except Exception:                                     # noqa: BLE001
        pass
    if dispatch:actions.drain_events()
    # 第 27 轮（所有者裁定 R27 第 2 条）：来源失去 ⇒ **立即返回**所有"直到该来源失去"的移除记录。
    # 放在派发之后：先让死亡触发链跑完，再统一处理返回（返回是新建实例，不影响本次死亡的快照）。
    # 轮 331：`t28`「钳击：本单位被消灭时，返回所有者卡组顶。」（死亡迁移完成后再判）
    try:
        import counter_observer_round4 as _cor4_died
        _cor4_died.on_destroyed(actions, inst)
    except Exception:                                          # noqa: BLE001
        pass
    try:
        import removal_rules as _rr
        _rr.on_source_lost(actions, inst)
    except Exception:                                          # noqa: BLE001
        pass
    return True

def settle_death(actions, inst, reason='damage', killer=None):
    if inst.damage < inst.current_stats(actions.gs.facts, actions.gs)['defense']:return False
    return destroy_unit(actions,inst,reason,killer=killer)

def damage_unit(actions, inst, amount, source='效果', killer=None, source_inst=None):
    # goal 第 13 批（2026-10-16）：**伤害来源实例**账本（`gs.damaged_by_turn`）。
    # 与 `kills_by_turn` 同一纪律：**只有确实知道来源实例时才记**（不知道就不记，不猜）。
    # 消费方＝「压制受到本单位伤害的单位。」（`matilda_mk_ii`／`85mm_d44_field_gun`）。
    amount=_amount(amount)
    # 轮 238（R51 后半句，所有者原文「其他额外的特效伤害也会加成」）：特效伤害同样吃
    # 「对抗 X 时，具有 +N 攻击力」加成；**对战伤害不加**（combat 侧已加，避免双计），
    # 总部伤害走 `damage_hq`、本函数不接（不打总部）。
    if source_inst is not None and source != '对战':
        try:
            import conditional_attack_bonus as _cab_effect
            _cab_value = _cab_effect.bonus(actions.gs, source_inst, inst)
            if _cab_value:
                amount += _cab_value
                actions.gs.log.append(('conditional_attack_bonus_effect',
                                       getattr(source_inst, 'inst', None),
                                       getattr(inst, 'inst', None), _cab_value))
        except Exception:                                # noqa: BLE001
            pass
    # 轮 185（`110_panzergrenadier`／`the_rangers`／`kv2`）：**伤害结算修正**单钩子。
    # 三张均为静态规则（channel＝damage_modifier），此处是唯一消费点。
    try:
        import damage_modifiers as _dmod
        amount = _dmod.apply(actions, inst, amount, source, source_inst)
    except Exception:                                    # noqa: BLE001
        pass
    if inst.zone not in (SUPPORT,FRONTLINE):return 0
    immune=unit_immune(actions.gs,inst)
    actual=0 if immune else amount
    if actual:
        if source_inst is not None and getattr(source_inst, 'inst', None) is not None:
            ledger = getattr(actions.gs, 'damaged_by_turn', None)
            if ledger is None:
                ledger = {}
                actions.gs.damaged_by_turn = ledger
            ledger.setdefault(actions.gs.turn, {}).setdefault(source_inst.inst, []).append(
                {'victim': inst.inst, 'victim_card': inst.card_id, 'amount': actual,
                 'source': source})
            # goal 第 13 批：伤害来源的**被动压制/抑制**（`matilda_mk_ii`／`85mm_d44_field_gun`）
            import suppress_passives
            suppress_passives.on_damage(actions, source_inst, inst)
        # 轮 323：`b4_203mm_howitzer`「使受到本单位伤害的单位具有 -3 攻击力，直到回合结束。」
        try:
            import trigger_family_round3 as _tf3_dmg
            _tf3_dmg.on_damage_dealt(actions, source_inst, inst, actual)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 333：`stz5_katyusha`「本单位造成对战伤害时，将等量的爆破加入手中」。
        try:
            if source_inst is not None and getattr(source_inst, 'card_id', None) == 'stz5_katyusha':
                import residual_family_c as _rfc_dmg
                _rfc_dmg.on_damage_dealt(actions, getattr(source_inst, 'owner', None), actual)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 323：`676th_regiment`「受到伤害时，获得 +2 攻击力和冲击。」
        try:
            import state_trigger_family_round3 as _st3_dmg
            _st3_dmg.on_unit_damaged(actions, inst, actual)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 337（owner 裁定）：动员在受到伤害后失去 ⇒ 派发「失去动员」观察者。
        try:
            import owner_rulings_round337 as _orr37_dmg
            _orr37_dmg.lose_mobilize_on_damage(actions, inst, actual)
        except Exception:                            # noqa: BLE001
            pass
        # 轮 340：`infantry_regiment_2`（owner 口径：被收缴 1/1 复制单位造成伤害后可消灭受害者）。
        try:
            import c6n_and_seized_kill as _c6n_dmg
            _c6n_dmg.on_seized_copy_damage(actions, source_inst, inst, actual)
        except Exception:                            # noqa: BLE001
            pass
        inst.damage+=actual
        actions.mutations.append(Mutation('damage',inst,amount=actual,source=source))
        actions.gs.log.append(('damage',inst.owner,inst.inst,actual,source,inst.damage))
        # 轮 286：**受伤后晋升**（「受到伤害后，升为老兵」）。
        try:
            import promotion_producers as _pp_dmg
            _pp_dmg.check(actions.gs)
        except Exception:                            # noqa: BLE001
            pass
        # 第三十批：受伤触发（此前完全没有入口——首行 docstring 记的就是这条欠账）。
        # **顺序假设（未核实）**：受伤触发先于死亡结算，即"受到伤害时"的能力即使本牌被消灭也会结算。
        # 第三十七批：**只走统一派发**（回退已删除）——注册表里没有 damaged 规则就没有触发。
        actions.drain_events(Event('damaged', side=inst.owner, inst=inst, amount=actual))
        settle_death(actions,inst,killer=killer)
    elif amount:
        actions.gs.log.append(('damage_blocked',inst.owner,inst.inst,amount,source))
    # 轮 188（`1st_grenadier_regiment`）：「消灭对本单位以外的目标造成伤害的敌方单位。」
    # ——静态规则，结算后钩子（只在真的造成伤害时触发）。
    if actual:
        try:
            import static_protection as _sprot2
            _sprot2.punish_damager(actions, source_inst, inst)
        except Exception:                                    # noqa: BLE001
            pass
    return actual
