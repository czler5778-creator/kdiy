# -*- coding: utf-8 -*-
"""**目标类型分派 / 位置条件 / 收缴**（轮 309）：四张订单的专用执行层。

· `sally`「指向 1 个单位。若是坦克，将其压制；若是步兵，将其抑制；若是炮兵，将其消灭；若是空军，使其撤退。」
  按**目标兵种**分派：坦克⇒压制、步兵⇒抑制、炮兵⇒消灭、空军⇒撤退（回手牌）。
· `z_special_unit`「对 1 个单位造成 4 点伤害。若从手中最左侧使用，使友方总部获得 +5 防御力。」
  伤害恒结算；**最左使用**（打出时手牌第 0 张就是它）⇒ 友方总部 +5 防御力。
· `out_of_the_mist`「对 1 个单位造成 1 点伤害。若其在本回合被消灭，将其收缴。」
  伤害后若目标**离场**⇒ 收缴（R44：1/1、花费至多 3 的复制进手牌）。
· `naval_bombardment`「将 1 个单位返回手牌。若前线有敌方单位，具有 -2 花费。」
  费用部分走 `conditional_hand_cost`（同文件导出），返回手牌走既有 bounce。
"""
import random_ops
import turn_action_mods as _tam
import persistent_grants_and_surcharge as _pgs
import develop_capture as _dev
import named_add_and_veteran as _nav
import turn_multi_and_granted as _tmg
import copy_and_grant_consumers as _cgc
import lead_orders_round322 as _lo2
import copy_family_round2 as _cfr
import fourth_turn_and_deck_cost as _ftd
import carrier_battle_family as _cbf
import choice_family_round2 as _ch2
import draw_trigger_family as _dtf
import lance_and_embargo as _lae
import reveal_effects_round3 as _rer3
import cost_aura_round3 as _car3
import wave_and_shirakumo as _was
import choice_family_round3 as _ch3
import commonwealth_and_order_observers as _cao
import named_add_round3 as _nar3
import asw_and_fusiliers as _aaf
import betasom_naval as _bnl
import token_upgrade_round3 as _tur3
import residual_family_b as _rfb
import residual_family_c as _rfc
import residual_family_d as _rfd
import owner_rulings_round337 as _orr37
import order_damage_round3 as _odr3
import hand_and_topdeck_choice as _htc

SALLY_TEXT = '指向 1 个单位。若是坦克，将其压制；若是步兵，将其抑制；若是炮兵，将其消灭；若是空军，使其撤退。'
Z_SPECIAL_TEXT = '对 1 个单位造成 4 点伤害。若从手中最左侧使用，使友方总部获得 +5 防御力。'
OUT_OF_MIST_TEXT = '对 1 个单位造成 1 点伤害。若其在本回合被消灭，将其收缴。'
NAVAL_BOMBARD_TEXT = '将 1 个单位返回手牌。若前线有敌方单位，具有 -2 花费。'
HAND_TOPDECK = _htc
HMS_BELFAST_TEXT = '将 1 个单位返回其所有者卡组顶。若友方卡组顶是海军牌，洗切其所有者卡组。'
GUERRILLA_TEXT = '若是最右侧手牌，具有 -1 花费。随机使 1 个敌方单位撤退。'

DESERT_RAID_TEXT = '所有单位造成的对战伤害为 1，直到下个友方回合开始。'

ASSUMPTION = ('类型分派按目标当前兵种（并集判定）；"撤退"＝返回其所有者手牌；收缴按 R44（1/1、费用≤3 的复制进手牌）；'
              '"最左使用"按打出瞬间手牌位置判定。')


_DISPATCH_FACTS = None


def _dispatch_card_text(card_id):
    """模块级缓存的 CardFacts（避免每次 plan 都新建，进而打开官方卡资料库）。"""
    global _DISPATCH_FACTS
    if _DISPATCH_FACTS is None:
        from facts import CardFacts
        _DISPATCH_FACTS = CardFacts()
    return (_DISPATCH_FACTS.get(card_id)['effect'] or '').strip()


def plan(text):
    body = (text or "").strip()
    if body == DESERT_RAID_TEXT:
        return {"kind": "desert_raid"}
    if _tam.plan(body) is not None:
        return {"kind": "turn_action_mods"}
    if _pgs.plan(body) is not None:
        return {"kind": "persistent_grant"}
    if _dev.plan(body) is not None:
        return {"kind": "develop_capture"}
    if _nav.plan(body) is not None:
        return {"kind": "named_add"}
    if _tmg.plan(body) is not None:
        return {"kind": "turn_multi"}
    if _cgc.plan(body) is not None:
        return {"kind": "grant_consumer"}
    if _lo2.plan(body) is not None:
        return {"kind": "lead_orders"}
    if _cfr.plan(body) is not None:
        return {"kind": "copy_family"}
    if _ftd.plan(body) is not None:
        return {"kind": "fourth_turn"}
    if _cbf.plan(body) is not None:
        return {"kind": "carrier_battle"}
    _ch2_kind = _ch2.plan_kind(body)
    if _ch2_kind is not None:
        return {"kind": _ch2_kind}
    # 轮 332：`on_the_horizon` 的尾句已由既有 `grant_ability.plan_grant_tail` 实现 ⇒ 不从本层派发。
    for _rfd_cid in ('partisans', 'protect_the_pocket'):
        if body == _dispatch_card_text(_rfd_cid):
            return {"kind": _rfd_cid}
    if body == _dispatch_card_text('compromise'):
        return {"kind": 'compromise'}
    if body == _dispatch_card_text('run_the_battlefield'):
        return {"kind": 'run_the_battlefield'}
    for _rfb_cid in ('cruiser_scouts', 'frappe', 'harass', 'hasty_reinforcements'):
        if body == _dispatch_card_text(_rfb_cid):
            return {"kind": _rfb_cid}
    for _tur3_cid in ('pact_of_steel', 'scrap_metal'):
        if body == _dispatch_card_text(_tur3_cid):
            return {"kind": _tur3_cid}
    _bnl_kind = _bnl.plan_kind(body)
    if _bnl_kind is not None:
        return {"kind": _bnl_kind}
    _aaf_kind = _aaf.plan_kind(body)
    if _aaf_kind is not None:
        return {"kind": _aaf_kind}
    _cao_kind = _cao.plan_kind(body)
    if _cao_kind is not None:
        return {"kind": _cao_kind}
    for _nar3_cid in ('uss_yorktown', 'semper_fi'):
        if body == _dispatch_card_text(_nar3_cid):
            return {"kind": _nar3_cid}
    for _odr3_cid in ('engage_at_range', 'glide_bombing', 'juggernaut',
                   'pontoon_bridge', 'orders_from_above'):
        if body == _dispatch_card_text(_odr3_cid):
            return {"kind": _odr3_cid}
    _was_kind = _was.plan_kind(body)
    if _was_kind is not None:
        return {"kind": _was_kind}
    _car3_kind = _car3.plan_kind(body)
    if _car3_kind is not None:
        return {"kind": _car3_kind}
    for _rr3_cid, _rr3_kind in (('hidden_plans', 'hidden_plans'),
                               ('spars', 'spars')):
        if body == _dispatch_card_text(_rr3_cid):
            return {"kind": _rr3_kind}
    for _rr4_cid in ('planned_attack', 'rationing', 'red_dawn',
                   'refit', 'naval_battle'):
        if body == _dispatch_card_text(_rr4_cid):
            return {"kind": _rr4_cid}
    _lae_kind = _lae.plan_kind(body)
    if _lae_kind is not None:
        return {"kind": _lae_kind}
    _dtf_kind = _dtf.plan_kind(body)
    if _dtf_kind is not None:
        return {"kind": _dtf_kind}
    kind = {
        SALLY_TEXT: "sally",
        Z_SPECIAL_TEXT: "z_special",
        OUT_OF_MIST_TEXT: "out_of_mist",
        NAVAL_BOMBARD_TEXT: "naval_bombard",
        GUERRILLA_TEXT: "guerilla_school",
    }.get(body)
    if kind:
        return {"kind": kind}
    if _htc.plan(body) is not None:
        return {"kind": "hand_topdeck"}
    return None


def _plane_type(gs, inst):
    return gs.facts.get(inst.card_id).get('type')


def _bounce_to_hand(actions, inst):
    gs = actions.gs
    player = gs.players[inst.owner]
    if getattr(inst, 'zone', None) not in ('support', 'frontline'):
        return False
    player.remove_from_board(inst)
    inst.move_to('hand')
    player.hand.append(inst)
    gs.log.append(('bounce_to_hand', getattr(inst, 'inst', None)))
    return True


def _seize_copy(actions, side, victim):
    """R44 收缴：1/1、花费至多 3 的复制进手牌。"""
    gs = actions.gs
    copy = gs.new_instance(victim.card_id, side, 'hand')
    printed = gs.facts.get(victim.card_id)
    copy.attack_delta = 1 - int(printed.get('attack') or 0)
    copy.defense_delta = 1 - int(printed.get('defense') or 0)
    copy.cost_delta = min(0, 3 - int(printed.get('cost') or 0))
    gs.players[side].hand.append(copy)
    seized = getattr(gs, 'seized_copies', None)
    if seized is None:
        seized = []
        gs.seized_copies = seized
    seized.append(copy.inst)
    gs.log.append(('seize_copy', side, victim.card_id, copy.inst))
    return copy.inst


def run(actions, side, text, target=None, choice=None, card_inst=None):
    spec = plan(text)
    if spec is None:
        return None
    if spec['kind'] in ('planned_attack', 'rationing', 'red_dawn',
                        'refit', 'naval_battle'):
        _runner = {
            'planned_attack': lambda: _ch3.run_planned_attack(actions, side, choice, target),
            'rationing': lambda: _ch3.run_rationing(actions, side, choice),
            'red_dawn': lambda: _ch3.run_red_dawn(actions, side, choice, target),
            'refit': lambda: _ch3.run_refit(actions, side, choice, target),
            'naval_battle': lambda: _ch3.run_naval_battle(actions, side, choice),
        }[spec['kind']]
        return _runner()
    if spec['kind'] == 'uss_yorktown':
        return _nar3.run_uss_yorktown(actions, side, choice=choice)
    if spec['kind'] == 'semper_fi':
        return _nar3.run_semper_fi(actions, side, choice=choice)
    if spec['kind'] in ('engage_at_range', 'glide_bombing', 'juggernaut',
                        'pontoon_bridge', 'orders_from_above'):
        _runner3 = {
            'engage_at_range': lambda: _odr3.run_engage_at_range(actions, side, target),
            'glide_bombing': lambda: _odr3.run_glide_bombing(actions, side, target),
            'juggernaut': lambda: _odr3.run_juggernaut(actions, side, target),
            'pontoon_bridge': lambda: _odr3.run_pontoon_bridge(actions, side, target),
            'orders_from_above': lambda: _odr3.run_orders_from_above(actions, side, target),
        }[spec['kind']]
        return _runner3()
    if spec['kind'] == 'partisans':
        return _rfd.run_partisans(actions, side, target=target)
    if spec['kind'] == 'protect_the_pocket':
        return _rfd.run_protect_the_pocket(actions, side)
    if spec['kind'] == 'compromise':
        return _orr37.run_compromise(actions, side, target=target, choice=choice)
    if spec['kind'] == 'run_the_battlefield':
        return _rfc.run_the_battlefield(actions, side)
    if spec['kind'] == 'cruiser_scouts':
        return _rfb.run_cruiser_scouts(actions, side, target=target, choice=choice)
    if spec['kind'] == 'frappe':
        return _rfb.run_frappe(actions, side, target=target)
    if spec['kind'] == 'harass':
        return _rfb.run_harass(actions, side, target=target)
    if spec['kind'] == 'hasty_reinforcements':
        return _rfb.run_hasty_reinforcements(actions, side)
    if spec['kind'] == 'on_the_horizon':
        return _rfb.run_on_the_horizon(actions, side)
    if spec['kind'] == 'pact_of_steel':
        return _tur3.run_pact_of_steel(actions, side)
    if spec['kind'] == 'scrap_metal':
        return _tur3.run_scrap_metal(actions, side, target=target)
    if spec['kind'] == 'betasom':
        return _bnl.run_betasom(actions, side, target=target, choice=choice,
                                card_inst=card_inst)
    if spec['kind'] == 'asw_patrol':
        return _aaf.run_asw_patrol(actions, side, target=target, choice=choice,
                                   card_inst=card_inst)
    if spec['kind'] == 'the_commonwealth':
        return _cao.run_the_commonwealth(actions, side, target=target, choice=choice,
                                          card_inst=card_inst)
    if spec['kind'] == 'wave_after_wave':
        return _was.run_wave(actions, side, target=target, choice=choice,
                             card_inst=card_inst)
    if spec['kind'] == 'ijn_shirakumo':
        return _was.run_shirakumo(actions, side, target=target, choice=choice,
                                  card_inst=card_inst)
    if spec['kind'] == 'committed_crew':
        return _car3.run_committed_crew(actions, side)
    if spec['kind'] == 'hidden_plans':
        return _rer3.run_hidden_plans(actions, side, choice)
    if spec['kind'] == 'spars':
        return _rer3.run_spars(actions, side, choice, target=target)
    if spec['kind'] == 'long_lance':
        return _lae.run_long_lance(actions, side, target=target, choice=choice,
                                   card_inst=card_inst)
    if spec['kind'] == 'sea_embargo':
        return _lae.run_sea_embargo(actions, side, target=target, choice=choice,
                                    card_inst=card_inst)
    if spec['kind'] in ('one_roof', 'stiff_upper_lip', 'synthetic_oil'):
        return {
            'one_roof': lambda: _dtf.run_one_roof(actions, side),
            'stiff_upper_lip': lambda: _dtf.run_stiff_upper_lip(actions, side),
            'synthetic_oil': lambda: _dtf.run_synthetic_oil(actions, side),
        }[spec['kind']]()
    if spec['kind'] in ('forged', 'form_battle_line'):
        if spec['kind'] == 'forged':
            return _ch2.run_forged(actions, side, target=target, choice=choice,
                                   order_inst=card_inst)
        return _ch2.run_form_battle_line(actions, side, choice=choice,
                                         order_inst=card_inst)
    if spec['kind'] == 'carrier_battle':
        return _cbf.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'fourth_turn':
        return _ftd.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'copy_family':
        return _cfr.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'lead_orders':
        return _lo2.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'grant_consumer':
        return _cgc.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'turn_multi':
        return _tmg.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'named_add':
        return _nav.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'develop_capture':
        return _dev.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'persistent_grant':
        return _pgs.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'turn_action_mods':
        return _tam.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    if spec['kind'] == 'desert_raid':
        import static_caps_and_damage as _scd_raid
        return _scd_raid.apply_desert_raid(actions, side)
    if spec['kind'] == 'hand_topdeck':
        return _htc.run(actions, side, text, target=target, choice=choice,
                        card_inst=card_inst)
    gs = actions.gs
    kind = spec['kind']
    if kind == 'sally':
        if target is None or getattr(target, 'zone', None) not in ('support', 'frontline'):
            return {'ok': False, 'reason': '需要指定场上单位'}
        utype = _plane_type(gs, target)
        result = {'ok': True, 'type': utype}
        if utype == 'tank':
            target.pin(gs)
            actions.mutations.append(__import__('actions').Mutation('pin', target, source='sally'))
            result['action'] = 'suppress'
        elif utype == 'infantry':
            target.inhibited = True
            actions.mutations.append(__import__('actions').Mutation('inhibit', target))
            result['action'] = 'inhibit'
        elif utype == 'artillery':
            from damage import destroy_unit
            destroy_unit(actions, target, reason='sally')
            result['action'] = 'destroy'
        elif utype in ('fighter', 'bomber'):
            result['action'] = 'retreat'
            result['bounced'] = _bounce_to_hand(actions, target)
        else:
            return {'ok': False, 'reason': '未知兵种：%s' % utype}
        result['assumption'] = ASSUMPTION
        gs.log.append(('sally_dispatch', side, getattr(target, 'inst', None), utype, result['action']))
        return result
    if kind == 'z_special':
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        from damage import damage_unit
        damage_unit(actions, target, 4, source='z_special_unit')
        player = gs.players[side]
        leftmost = bool(player.hand) and getattr(player.hand[0], 'inst', None) == getattr(card_inst, 'inst', None)
        if leftmost:
            player.hq += 5
            gs.log.append(('z_special_hq_defense', side, 5))
        result = {'ok': True, 'leftmost': leftmost, 'assumption': ASSUMPTION}
        return result
    if kind == 'out_of_mist':
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        from damage import damage_unit
        damage_unit(actions, target, 1, source='out_of_the_mist')
        seized = None
        if getattr(target, 'zone', None) not in ('support', 'frontline'):
            seized = _seize_copy(actions, side, target)
        return {'ok': True, 'seized': seized, 'assumption': ASSUMPTION}
    if kind == 'hms_belfast':
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        if getattr(target, 'zone', None) not in ('support', 'frontline'):
            return {'ok': False, 'reason': '目标不在场上'}
        owner = target.owner
        owner_player = gs.players[owner]
        owner_player.remove_from_board(target)
        target.move_to('deck')
        owner_player.deck.insert(0, target)
        # 条件：**我方**卡组顶是海军牌 ⇒ 洗切该单位所有者的卡组（海军判定复用 R22 唯一入口）。
        import card_word_filters as _cwf_hms
        my_deck = gs.players[side].deck
        top_is_naval = bool(my_deck) and (
            _cwf_hms.matches_word(gs.facts, my_deck[0], '海军') is True)
        shuffled = False
        if top_is_naval:
            rng = random_ops.effect_rng(actions)
            deck = owner_player.deck
            rng.shuffle(deck)
            shuffled = True
            gs.log.append(('deck_shuffled', owner, 'hms_belfast'))
        else:
            gs.log.append(('naval_condition_false', side, 'shuffle_owner_deck'))
        return {'ok': True, 'to_deck': getattr(target, 'inst', None),
                'top_naval': top_is_naval, 'shuffled': shuffled, 'assumption': ASSUMPTION}
    if kind == 'guerilla_school':
        import random_ops as _ro_g
        enemies = [u for u in gs.players['opp' if side == 'self' else 'self'].units_on_board()
                   if u is not None]
        if not enemies:
            return {'ok': False, 'reason': '敌方没有单位'}
        rng = _ro_g.effect_rng(actions)
        victim = rng.choose(enemies)
        bounced = _bounce_to_hand(actions, victim)
        return {'ok': True, 'retreated': getattr(victim, 'inst', None), 'bounced': bounced,
                'assumption': ASSUMPTION}
    if kind == 'naval_bombard':
        if target is None:
            return {'ok': False, 'reason': '需要指定目标'}
        bounced = _bounce_to_hand(actions, target)
        return {'ok': True, 'bounced': bounced, 'assumption': ASSUMPTION}
    return None


# ── 条件手牌花费：`naval_bombardment` 的「若前线有敌方单位，具有 -2 花费」──────────
CONDITIONAL_COST_TEXTS = {
    '若前线有敌方单位，具有 -2 花费。': -2,
}


def conditional_cost_delta(gs, inst):
    """手牌里带"若…，具有 ±N 花费"的牌：按条件求值（当前只支持前线有敌方单位）。"""
    text = (gs.facts.effective_text(inst) or '')
    total = 0
    for snippet, value in CONDITIONAL_COST_TEXTS.items():
        if snippet not in text:
            continue
        enemy = 'opp' if getattr(inst, 'owner', None) == 'self' else 'self'
        has_enemy_front = any(u is not None and getattr(u, 'zone', None) == 'frontline'
                              for u in gs.players[enemy].units_on_board())
        if has_enemy_front:
            total += value
    return total
