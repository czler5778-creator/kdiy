r"""**轮 184 批：4 张卡**（ITEM-0091；机制族＝"重放非指向部署 2 张"＋"伤害＋牌库增益 1 张"＋"双方移除最贵 2 张 1 张"）。

  · `air_escort`「触发所有友方单位的非指向部署。」——指令：对每个友方在场单位，重放其**自身**「部署：…」效果中
    **不需要目标**的那些（复用 `effect_lang.compile_effect` 与 `facts.effective_text`）。
  · `savoiamarchetti_sm_79`「部署：触发 1 个友方单位的非指向部署。」——部署效果：对**选定的** 1 个友方单位做同一件事。
  · `swift_victory`「造成 3 点伤害。使敌方卡组中的所有单位获得 +3 攻击力。」——指令·选靶；
    "造成 3 点伤害"按 KARDS 惯例由**玩家指定 1 个单位**（ASSUMPTION 注明）；随后敌方**卡组中**所有单位 +3 攻击。
  · `monsoon_rain`「双方移除手中和/或场上 2 张花费最高的卡牌。」——双方各自从"手牌＋场上"按花费降序取 2 张移除
    （手牌→弃牌堆，场上→消灭）；"和/或"按**合并候选**处理（ASSUMPTION 注明）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern
from facts import DISCARD

declare_combined(('trigger_all_nontargeted_deploys', 'trigger_one_nontargeted_deploy',
                  'damage_then_enemy_deck_attack', 'both_remove_two_most_expensive'))
declare_priority(('trigger_all_nontargeted_deploys', 'trigger_one_nontargeted_deploy',
                  'damage_then_enemy_deck_attack', 'both_remove_two_most_expensive'))

ALL_DEPLOYS_RE = re.compile(r'^(?:部署 *[：:] *)?触发所有友方单位的非指向部署 *。?$')
ONE_DEPLOY_RE = re.compile(r'^(?:部署 *[：:] *)?触发 *1 *个友方单位的非指向部署 *。?$')
SWIFT_RE = re.compile(r'^造成 *3 *点伤害 *。\s*使敌方卡组中的所有单位获得 *\+3 *攻击力 *。?$')
MONSOON_RE = re.compile(r'^双方移除手中和/或场上 *2 *张花费最高的卡牌 *。?$')

DEPLOY_HEAD_RE = re.compile(r'^\s*(?:部署|战吼)\s*[：:]')
ASSUMPTION = ('重放只跑**编译成功且不需要目标**的部署效果（需目标/抉择的如实跳过并计入 skipped）；'
              '`swift_victory` 的"造成 3 点伤害"按玩家指定 1 个单位结算；'
              '`monsoon_rain` 的"和/或"按**手牌＋场上合并候选**按花费降序取 2（同花费按先手牌后场上、再按实例序）；'
              '手牌被移除＝进弃牌堆，场上被移除＝消灭')


def _deploy_body(gs, inst):
    """该实例牌文里「部署：…」的主体；不是部署头则 None。"""
    text = gs.facts.effective_text(inst) or ''
    match = DEPLOY_HEAD_RE.match(text)
    if not match:
        return None
    return text[match.end():].strip()


def _replay_one(actions_, side_, source_inst):
    """重放一个单位的非指向部署效果；返回结果 dict。"""
    import effect_lang
    gs = actions_.gs
    body = _deploy_body(gs, source_inst)
    if body is None:
        return {'inst': source_inst.inst, 'skipped': '不是部署效果'}
    compiled = effect_lang.compile_effect(body, gs.facts.get(source_inst.card_id).get('type'))
    if compiled is None:
        return {'inst': source_inst.inst, 'skipped': '部署效果编译不出'}
    if compiled.get('requires_target'):
        return {'inst': source_inst.inst, 'skipped': '部署效果需要目标'}
    try:
        return {'inst': source_inst.inst, 'ok': True,
                'result': compiled['run'](actions_, side_)}
    except Exception as exc:                             # noqa: BLE001
        return {'inst': source_inst.inst, 'error': '%s: %s' % (type(exc).__name__, exc)}


@pattern('trigger_all_nontargeted_deploys')
def _trigger_all_nontargeted_deploys(actions, side, text, card_id):
    if ALL_DEPLOYS_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        results = [_replay_one(actions_, side_, inst)
                   for inst in list(gs.players[side_].units_on_board())]
        gs.log.append(('air_escort_replayed', side_, len(results)))
        return {'ok': True, 'results': results, 'assumption': ASSUMPTION}

    return {'name': 'trigger_all_nontargeted_deploys', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('trigger_one_nontargeted_deploy')
def _trigger_one_nontargeted_deploy(actions, side, text, card_id):
    if ONE_DEPLOY_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个友方单位（未给 target）'}
        if getattr(target, 'owner', None) != side_:
            return {'ok': False, 'reason': '目标必须是友方单位'}
        result = _replay_one(actions_, side_, target)
        gs.log.append(('savoiamarchetti_replayed', side_, result))
        return {'ok': True, 'result': result, 'assumption': ASSUMPTION}

    return {'name': 'trigger_one_nontargeted_deploy', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('damage_then_enemy_deck_attack')
def _swift_victory(actions, side, text, card_id):
    if SWIFT_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        from damage import damage_unit
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个单位（未给 target）'}
        damage_result = damage_unit(actions_, target, 3, source='swift_victory')
        enemy = 'opp' if side_ == 'self' else 'self'
        touched = []
        for inst in gs.players[enemy].deck:
            inst.attack_delta += 3
            touched.append(inst.inst)
        gs.log.append(('swift_victory', side_, getattr(target, 'inst', None), len(touched)))
        return {'ok': True, 'damage': damage_result, 'deck_units': touched,
                'assumption': ASSUMPTION}

    return {'name': 'damage_then_enemy_deck_attack', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}


@pattern('both_remove_two_most_expensive')
def _monsoon_rain(actions, side, text, card_id):
    if MONSOON_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, resolving=None, **_ignored):
        from damage import destroy_unit
        gs = actions_.gs
        removed = []
        for player_side in ('self', 'opp'):
            player = gs.players[player_side]
            candidates = []
            for order, inst in enumerate(player.hand):
                if inst is resolving:
                    continue  # 正在结算的这张不算候选（play_order 结算后还会移除它）
                cost = int(gs.facts.get(inst.card_id).get('cost') or 0) + int(inst.cost_delta)
                candidates.append((cost, 0, order, 'hand', inst))
            for order, inst in enumerate(player.units_on_board()):
                cost = int(gs.facts.get(inst.card_id).get('cost') or 0) + int(inst.cost_delta)
                candidates.append((cost, 1, order, 'board', inst))
            candidates.sort(key=lambda row: (-row[0], row[1], row[2]))
            for cost, _kind, _order, zone, inst in candidates[:2]:
                if zone == 'hand':
                    player.hand.remove(inst)
                    inst.zone = DISCARD
                    player.discard.append(inst)
                else:
                    destroy_unit(actions_, inst, 'effect_destroy')
                removed.append({'side': player_side, 'card_id': inst.card_id, 'cost': cost,
                                'zone': zone})
        gs.log.append(('monsoon_rain', side_, len(removed)))
        return {'ok': True, 'removed': removed, 'assumption': ASSUMPTION}

    return {'name': 'both_remove_two_most_expensive', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
