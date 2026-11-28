# -*- coding: utf-8 -*-
"""**天气牌效果本体**（轮 302，R53；预报生成的 `wx_*` 虚拟卡 + 依赖天气的两张真卡）。

27 张变体按「方向×费档×变体」建模（`weather_cards`）；本层是它们的**唯一执行入口**
`play_weather_card()`（由 `play_order` 在天气牌未编译时接管），以及两张真卡的专用计划：
  · `task_force_44`「预报。对 1 个单位造成 2 点伤害。若从手中最左侧使用，改为造成 3 点伤害。」
  · `us_weather_bureau`「抉择：预报 或 抽 1 张牌。」（`choice=0` 预报，`choice=1` 抽 1）

口径：随机分配按 `random_ops.effect_rng`（可复现）；"所有友方/敌方目标"含总部（R54 只伤害不压制）；
临时增益登记 `temporary_buffs`（回合结束回收）。
"""
import random_ops

import weather_forecast

ASSUMPTION = ('R53：天气牌效果按其牌文执行；随机分配用可复现 RNG；临时修正登记 temporary_buffs；'
              '"所有敌/友方目标"含总部（总部只受伤/加防，不压制）。')

# wx_* 变体执行器（逐卡精确映射；未列出的变体保持 fail-closed）
VARIANTS = {
    # ── 4k ──────────────────────────────────────────────
    # `jungle_fever_a` 首句按所有者标注「原文如此」**字面**实现（压制本回合未攻击的友方单位）。
    'wx_blue_sky_4a': {'kind': 'all_units_attack_temp_pin_unattacked'},
    # ── 6k ──────────────────────────────────────────────
    'wx_blue_sky_6a': {'kind': 'hand_units_to_battlefield_pinned'},
    'wx_blue_sky_6b': {'kind': 'friendly_stats_perm', 'attack': 3, 'defense': 2},
    'wx_blue_sky_6c': {'kind': 'air_free_and_hq_hit'},
    'wx_mist_6a': {'kind': 'remove_two_expensive_both'},
    'wx_mist_6b': {'kind': 'all_units_stats_and_op_2'},
    'wx_mist_6c': {'kind': 'friendly_infantry_extra_action'},
    'wx_gale_6a': {'kind': 'draw_then_hq_damage_by_hand'},
    'wx_gale_6b': {'kind': 'all_units_retreat'},
    'wx_gale_6c': {'kind': 'damage_target_and_adjacent', 'amount': 6, 'adjacent': 2},
    'wx_blue_sky_4b': {'kind': 'deploy_rule_blitz_stats', 'attack': 2},
    'wx_blue_sky_4c': {'kind': 'copy_friendly_to_support_pin'},
    'wx_mist_4a': {'kind': 'friendly_defense_by_type', 'infantry': 3, 'other': 2, 'hq': 3},
    'wx_mist_4b': {'kind': 'pin_all_enemies'},
    'wx_mist_4c': {'kind': 'draw_then_discard', 'draw': 3},
    'wx_gale_4a': {'kind': 'both_shuffle_hands_draw'},
    'wx_gale_4b': {'kind': 'damage_then_repeat_random_enemies', 'target': 3, 'repeat': (2, 1)},
    'wx_gale_4c': {'kind': 'retreat_then_destroy_random_enemy'},
    # ── 2k ──────────────────────────────────────────────
    'wx_blue_sky_2a': {'kind': 'stats_by_type_temp',
                       'buff': {'ground': (2, 0), 'air': (3, 0)}},
    'wx_blue_sky_2b': {'kind': 'friendly_stats_and_op_temp', 'attack': 1, 'op_cost': -1},
    'wx_blue_sky_2c': {'kind': 'deploy_random_damage'},
    'wx_mist_2a': {'kind': 'friendly_defense_distribute', 'amount': 6},
    'wx_mist_2b': {'kind': 'inhibit_target_draw_one'},
    'wx_mist_2c': {'kind': 'enemy_attack_temp', 'attack': -1},
    'wx_gale_2a': {'kind': 'damage_distribute_enemies', 'amount': 3},
    'wx_gale_2b': {'kind': 'hand_cost_swap'},
    'wx_gale_2c': {'kind': 'random_enemy_unit_damage', 'amount': 5},
}

GROUND_TYPES = ('infantry', 'tank', 'artillery')
AIR_TYPES = ('fighter', 'bomber')


def plan(card_id):
    return VARIANTS.get(card_id)


def _place_rightmost(player, inst, zone):
    """R64：「加入战场/总部相邻处」＝支援阵线**最右侧**（靠后的空位）。"""
    lane = player.lane(zone)
    for index in range(len(lane) - 1, -1, -1):
        if lane[index] is None:
            return player.place(inst, zone, index)
    return None


def _friendly_units(gs, side):
    return [u for u in gs.players[side].units_on_board() if u is not None]


def _enemy_targets(gs, side):
    """敌方目标池：单位 ∪ 总部（R54：随机目标含总部）。"""
    enemy = 'opp' if side == 'self' else 'self'
    return _friendly_units(gs, enemy) + ['HQ']


def _active(side):
    return side


def run(actions, side, inst, target=None, choice=None):
    # 轮 323：`16th_infantry_brigade_vet`「友方使用降雨牌或风暴牌后，使所有友方单位获得 +2+2。」
    try:
        import trigger_family_round3 as _tf3_weather
        _tf3_weather.on_weather_used(actions, side, inst)
    except Exception:                                # noqa: BLE001
        pass
    spec = plan(getattr(inst, 'card_id', None))
    if spec is None:
        return None
    gs = actions.gs
    kind = spec['kind']
    result = {'ok': True, 'kind': kind, 'assumption': ASSUMPTION}
    if kind == 'stats_by_type_temp':
        touched = []
        for unit in _friendly_units(gs, side):
            utype = gs.facts.get(unit.card_id).get('type')
            if utype in GROUND_TYPES:
                attack, defense = spec['buff']['ground']
            elif utype in AIR_TYPES:
                attack, defense = spec['buff']['air']
            else:
                continue
            unit.attack_delta += attack
            unit.defense_delta += defense
            unit.temporary_buffs.append((gs.turn, attack, defense))
            touched.append(getattr(unit, 'inst', None))
        result['touched'] = touched
    elif kind == 'friendly_stats_and_op_temp':
        touched = []
        for unit in _friendly_units(gs, side):
            unit.attack_delta += spec['attack']
            unit.temporary_buffs.append((gs.turn, spec['attack'], 0))
            if spec.get('op_cost'):
                import temporary_op_cost as _toc
                _toc._add_op_cost(gs, unit, spec['op_cost'])
            touched.append(getattr(unit, 'inst', None))
        result['touched'] = touched
    elif kind == 'deploy_random_damage':
        import turn_deploy_rules as _tdr
        _tdr.register(gs, side, {'kind': 'deploy_random_damage'})
        result['registered'] = 'deploy_random_damage'
    elif kind == 'friendly_defense_distribute':
        rng = random_ops.effect_rng(actions)
        pool = _friendly_units(gs, side)
        if not pool:
            return {'ok': False, 'reason': '没有友方单位可分配防御力'}
        # 6 点随机分配：每点随机给一个友方单位（总部也参与）
        player = gs.players[side]
        granted = {}
        for _ in range(spec['amount']):
            choice_unit = rng.choose(pool)
            choice_unit.defense_delta += 1
            granted[getattr(choice_unit, 'inst', None)] = granted.get(
                getattr(choice_unit, 'inst', None), 0) + 1
        result['granted'] = granted
    elif kind == 'inhibit_target_draw_one':
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        target.inhibited = True
        actions.mutations.append(__import__('actions').Mutation('inhibit', target))
        actions.deck.draw(side, 1, actions, normal_turn_draw=False)
        result['target'] = getattr(target, 'inst', None)
    elif kind == 'enemy_attack_temp':
        touched = []
        enemy = 'opp' if side == 'self' else 'self'
        for unit in _friendly_units(gs, enemy):
            unit.attack_delta += spec['attack']
            unit.temporary_buffs.append((gs.turn, spec['attack'], 0))
            touched.append(getattr(unit, 'inst', None))
        result['touched'] = touched
    elif kind == 'damage_distribute_enemies':
        from damage import damage_unit, damage_hq
        rng = random_ops.effect_rng(actions)
        pool = _enemy_targets(gs, side)
        if not pool:
            return {'ok': False, 'reason': '没有敌方目标'}
        enemy = 'opp' if side == 'self' else 'self'
        dealt = []
        for _ in range(spec['amount']):
            chosen = rng.choose(pool)
            if chosen == 'HQ':
                damage_hq(actions, enemy, 1, source='weather')
                dealt.append('HQ')
            else:
                damage_unit(actions, chosen, 1, source='weather')
                dealt.append(getattr(chosen, 'inst', None))
            pool = _enemy_targets(gs, side)
            if not pool:
                break
        result['dealt'] = dealt
    elif kind == 'hand_cost_swap':
        rng = random_ops.effect_rng(actions)
        enemy = 'opp' if side == 'self' else 'self'
        enemy_hand = gs.players[enemy].hand
        own_cards = list(gs.players[side].hand) + list(gs.players[side].deck)
        if enemy_hand:
            card = rng.choose(enemy_hand)
            card.cost_delta += 1
            result['enemy_card'] = getattr(card, 'inst', None)
        if own_cards:
            card = rng.choose(own_cards)
            card.cost_delta -= 1
            result['own_card'] = getattr(card, 'inst', None)
    elif kind == 'random_enemy_unit_damage':
        from damage import damage_unit
        rng = random_ops.effect_rng(actions)
        pool = _friendly_units(gs, 'opp' if side == 'self' else 'self')
        if not pool:
            return {'ok': False, 'reason': '没有敌方单位'}
        victim = rng.choose(pool)
        damage_unit(actions, victim, spec['amount'], source='weather')
        result['victim'] = getattr(victim, 'inst', None)
    elif kind == 'deploy_rule_blitz_stats':
        import turn_deploy_rules as _tdr4
        _tdr4.register(gs, side, {'kind': 'deploy_blitz_stats', 'attack': spec['attack']})
        result['registered'] = 'deploy_blitz_stats'
    elif kind == 'copy_friendly_to_support_pin':
        if target is None:
            return {'ok': False, 'reason': '需要指定被复制的友方单位'}
        copy = gs.new_instance(target.card_id, side, 'support')
        placed = _place_rightmost(gs.players[side], copy, 'support')
        if placed is None:
            return {'ok': False, 'reason': '支援阵线已满'}
        copy.pin(gs)
        copy.pin_expires_turn = gs.turn
        result.update({'copy': getattr(copy, 'inst', None), 'pinned_until': gs.turn})
    elif kind == 'friendly_defense_by_type':
        touched = []
        for unit in _friendly_units(gs, side):
            utype = gs.facts.get(unit.card_id).get('type')
            bonus = spec['infantry'] if utype == 'infantry' else spec['other']
            unit.defense_delta += bonus
            touched.append((getattr(unit, 'inst', None), bonus))
        gs.players[side].hq += spec['hq']
        result.update({'touched': touched, 'hq_bonus': spec['hq']})
    elif kind == 'pin_all_enemies':
        enemy = 'opp' if side == 'self' else 'self'
        pinned = []
        for unit in _friendly_units(gs, enemy):
            unit.pin(gs)
            pinned.append(getattr(unit, 'inst', None))
        result['pinned'] = pinned
    elif kind == 'draw_then_discard':
        actions.deck.draw(side, spec['draw'], actions, normal_turn_draw=False)
        player = gs.players[side]
        if not player.hand:
            result['discarded'] = None
        else:
            idx = 0 if choice is None else int(choice)
            idx = max(0, min(idx, len(player.hand) - 1))
            card = player.hand[idx]
            player.hand.remove(card)
            card.move_to('discard')
            player.discard.append(card)
            result['discarded'] = getattr(card, 'inst', None)
    elif kind == 'both_shuffle_hands_draw':
        counts = {}
        for side_ in ('self', 'opp'):
            player = gs.players[side_]
            count = len(player.hand)
            for card in list(player.hand):
                # 正在打出的这张天气牌不洗回卡组（它随后进弃牌堆）
                if side_ == side and card is inst:
                    continue
                player.hand.remove(card)
                card.move_to('deck')
                player.deck.append(card)
            counts[side_] = count
        draw_count = max(counts.values()) if counts else 0
        drawn = {}
        for side_ in ('self', 'opp'):
            out = actions.deck.draw(side_, draw_count, actions, normal_turn_draw=False)
            drawn[side_] = len(out.get('drawn') or [])
        result.update({'counts': counts, 'drawn': drawn})
    elif kind == 'damage_then_repeat_random_enemies':
        from damage import damage_unit
        rng = random_ops.effect_rng(actions)
        enemy = 'opp' if side == 'self' else 'self'
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        damage_unit(actions, target, spec['target'], source='weather')
        dealt = [spec['target']]
        for amount in spec['repeat']:
            pool = _friendly_units(gs, enemy)
            if not pool:
                break
            victim = rng.choose(pool)
            damage_unit(actions, victim, amount, source='weather')
            dealt.append(amount)
        result['dealt'] = dealt
    elif kind == 'retreat_then_destroy_random_enemy':
        from damage import destroy_unit
        rng = random_ops.effect_rng(actions)
        enemy = 'opp' if side == 'self' else 'self'
        player = gs.players[enemy]
        pool = _friendly_units(gs, enemy)
        retreated = None
        if pool:
            unit = rng.choose(pool)
            player.remove_from_board(unit)
            unit.move_to('hand')
            player.hand.append(unit)
            retreated = getattr(unit, 'inst', None)
        pool = [u for u in _friendly_units(gs, enemy)
                if getattr(u, 'inst', None) != retreated]
        destroyed = None
        if pool:
            unit = rng.choose(pool)
            destroy_unit(actions, unit, reason='weather:热带风暴')
            destroyed = getattr(unit, 'inst', None)
        result.update({'retreated': retreated, 'destroyed': destroyed})
    elif kind == 'all_units_attack_temp_pin_unattacked':
        touched = []
        for player in gs.players.values():
            for unit in _friendly_units(gs, player.side):
                unit.attack_delta += 3
                unit.temporary_buffs.append((gs.turn, 3, 0))
                if not getattr(unit, 'attack_used', 0):
                    unit.pin(gs)
                touched.append(getattr(unit, 'inst', None))
        result['touched'] = touched
    elif kind == 'hand_units_to_battlefield_pinned':
        player = gs.players[side]
        moved = []
        for card in list(player.hand):
            if gs.facts.get(card.card_id).get('type') not in ('infantry', 'tank', 'artillery',
                                                                'fighter', 'bomber'):
                continue
            player.hand.remove(card)
            placed = _place_rightmost(player, card, 'support')
            if placed is None:
                player.hand.append(card)
                continue
            card.pin(gs)
            card.pin_expires_turn = gs.turn
            moved.append(getattr(card, 'inst', None))
        result['moved'] = moved
    elif kind == 'friendly_stats_perm':
        touched = []
        for unit in _friendly_units(gs, side):
            unit.attack_delta += spec['attack']
            unit.defense_delta += spec['defense']
            touched.append(getattr(unit, 'inst', None))
        result['touched'] = touched
    elif kind == 'air_free_and_hq_hit':
        air = [u for u in _friendly_units(gs, side)
               if gs.facts.get(u.card_id).get('type') in AIR_TYPES]
        for unit in air:
            base = gs.facts.get(unit.card_id).get('operation_cost')
            if base is None:
                import operation_costs as _opc
                base = _opc.cost_for(unit.card_id) or 0
            import temporary_op_cost as _toc6
            _toc6._add_op_cost(gs, unit, -int(base))
        ledger = getattr(gs, 'air_hq_hit_rules', None)
        if ledger is None:
            ledger = []
            gs.air_hq_hit_rules = ledger
        ledger.append({'side': side, 'turn': gs.turn})
        result.update({'air_units': [getattr(u, 'inst', None) for u in air],
                       'rule': 'air_hits_hq'})
    elif kind == 'remove_two_expensive_both':
        from damage import destroy_unit
        entries = []
        for side_ in ('self', 'opp'):
            player = gs.players[side_]
            for card in list(player.hand):
                # 正在打出的这张天气牌不参与移除（它随后进弃牌堆）
                if side_ == side and card is inst:
                    continue
                entries.append(('hand', side_, card, int(gs.facts.get(card.card_id).get('cost') or 0)))
            for unit in _friendly_units(gs, side_):
                entries.append(('board', side_, unit, int(gs.facts.get(unit.card_id).get('cost') or 0)))
        entries.sort(key=lambda row: row[3], reverse=True)
        removed = []
        for where, side_, card, cost in entries[:2]:
            player = gs.players[side_]
            if where == 'hand':
                if card not in player.hand:
                    continue
                player.hand.remove(card)
                card.move_to('discard')
                player.discard.append(card)
            else:
                if card.zone not in ('support', 'frontline'):
                    continue
                destroy_unit(actions, card, reason='weather:季风雨')
            removed.append(getattr(card, 'inst', None))
        result['removed'] = removed
    elif kind == 'all_units_stats_and_op_2':
        touched = []
        for player in gs.players.values():
            for unit in _friendly_units(gs, player.side):
                printed = gs.facts.get(unit.card_id)
                unit.attack_delta = 2 - int(printed.get('attack') or 0)
                unit.defense_delta = 2 - int(printed.get('defense') or 0)
                op = printed.get('operation_cost')
                if op is None:
                    import operation_costs as _opc2
                    op = _opc2.cost_for(unit.card_id) or 0
                unit.action_cost_delta = 2 - int(op)
                touched.append(getattr(unit, 'inst', None))
        result['touched'] = touched
    elif kind == 'friendly_infantry_extra_action':
        touched = []
        for unit in _friendly_units(gs, side):
            if gs.facts.get(unit.card_id).get('type') != 'infantry':
                continue
            unit.attack_delta += 2
            unit.defense_delta += 2
            unit.action_used = False
            unit.attack_used = False
            unit.move_used = False
            touched.append(getattr(unit, 'inst', None))
        result['touched'] = touched
    elif kind == 'draw_then_hq_damage_by_hand':
        from damage import damage_hq
        actions.deck.draw(side, 3, actions, normal_turn_draw=False)
        amount = len(gs.players[side].hand)
        damage_hq(actions, side, amount, source='weather:旋风')
        result['hq_damage'] = amount
    elif kind == 'all_units_retreat':
        moved = []
        for side_ in ('self', 'opp'):
            player = gs.players[side_]
            for unit in list(_friendly_units(gs, side_)):
                if unit.zone not in ('support', 'frontline'):
                    continue
                player.remove_from_board(unit)
                unit.move_to('hand')
                player.hand.append(unit)
                moved.append(getattr(unit, 'inst', None))
        result['retreated'] = moved
    elif kind == 'damage_target_and_adjacent':
        from damage import damage_unit
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        # 先记相邻目标（目标可能被 6 伤打死，位置信息要在结算前取）
        enemy = 'opp' if side == 'self' else 'self'
        player = gs.players[enemy]
        neighbours = []
        if target.zone in ('support', 'frontline'):
            lane = player.lane(target.zone)
            try:
                index = lane.index(target)
            except ValueError:
                index = None
            if index is not None:
                for offset in (index - 1, index + 1):
                    if 0 <= offset < len(lane) and lane[offset] is not None:
                        neighbours.append(lane[offset])
        damage_unit(actions, target, spec['amount'], source='weather:旋风')
        adjacent = []
        for neighbour in neighbours:
            if neighbour.zone not in ('support', 'frontline'):
                continue
            damage_unit(actions, neighbour, spec['adjacent'], source='weather:旋风')
            adjacent.append(getattr(neighbour, 'inst', None))
        result.update({'adjacent': adjacent, 'damage': spec['amount']})
    else:
        return None
    gs.log.append(('weather_effect', side, getattr(inst, 'card_id', None), kind))
    return result


# ── 两张真卡的专用计划（依赖预报）────────────────────────────────────
SPECIAL_TEXTS = {
    '预报。对 1 个单位造成 2 点伤害。若从手中最左侧使用，改为造成 3 点伤害。': 'forecast_then_damage',
    '抉择：预报 或 抽 1 张牌。': 'forecast_or_draw',
}


def special_plan(text):
    return SPECIAL_TEXTS.get((text or '').strip())


def play_special(actions, side, inst, text, target=None, choice=None):
    spec = special_plan(text)
    if spec is None:
        return None
    gs = actions.gs
    result = {'ok': True, 'kind': spec, 'assumption': ASSUMPTION}
    if spec == 'forecast_then_damage':
        # 最左：打出前在该方手牌中的位置（inst 仍在手牌里）
        player = gs.players[side]
        leftmost = bool(player.hand) and player.hand[0] is inst
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        from damage import damage_unit
        amount = 3 if leftmost else 2
        damage_unit(actions, target, amount, source='task_force_44')
        result.update({'leftmost': leftmost, 'damage': amount,
                       'target': getattr(target, 'inst', None)})
        result['forecast'] = weather_forecast.forecast(actions, side)
    elif spec == 'forecast_or_draw':
        if choice == 1:
            actions.deck.draw(side, 1, actions, normal_turn_draw=False)
            result['choice'] = 'draw'
        else:
            result['choice'] = 'forecast'
            result['forecast'] = weather_forecast.forecast(actions, side)
    gs.log.append(('weather_special', side, getattr(inst, 'card_id', None), spec))
    return result


def on_air_attack_hq(actions, side, attacker, damage):
    """`wx_blue_sky_6c`：本回合友方空军攻击时**也对敌方总部造成伤害**（同量）。"""
    if attacker is None or not damage:
        return None
    gs = actions.gs
    if gs.facts.get(attacker.card_id).get('type') not in AIR_TYPES:
        return None
    rules = getattr(gs, 'air_hq_hit_rules', None) or []
    if not any(row.get('side') == side and row.get('turn') == gs.turn for row in rules):
        return None
    from damage import damage_hq
    enemy = 'opp' if side == 'self' else 'self'
    dealt = damage_hq(actions, enemy, damage, source='weather:骄阳')
    gs.log.append(('air_hq_splash', side, getattr(attacker, 'inst', None), damage))
    return {'dealt': dealt}
