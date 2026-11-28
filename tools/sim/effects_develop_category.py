# -*- coding: utf-8 -*-
"""DEVELOP 类别组合逐卡实现（轮 392）：闪击战法／轰炸机黑手党／海运禁令。

只吃**整句精确文本**，避免与通用模板抢半句；每张都实现「开发 + 后续子句」。
"""
from effect_registry import pattern, declare_combined

BLITZ = '开发 1 张德国轻型坦克。将 1 张“竞争战法”加入手牌。'
BOMBER = '开发 1 张美国轰炸机。若剩余指挥点数不小于 5，对所有敌方单位造成 2 点伤害。'
SEA = '使 1 个单位获得 +1+1。若是空军，开发 1 张攻击力不大于 2 的英国空军。'
PAMS = '开发 1 张花费不大于 4 的英国指令。将其加入卡组，使其花费为 0。'
AIR_LAND_SEA = '开发 1 张卡组中的牌。失去 1 个指挥点槽。'

UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
AIR_TYPES = ('fighter', 'bomber')


def _facts_ok(actions_, side_, text):
    return actions_ is not None and getattr(actions_, 'gs', None) is not None, side_


def _dev(actions_, side_, pool, choice, label):
    import develop_capture
    return develop_capture._develop_pool(actions_, side_, pool, choice, label)


def _add_named(actions_, side_, card_id):
    from facts import HAND, HAND_LIMIT
    gs = actions_.gs
    player = gs.players[side_]
    if len(player.hand) >= HAND_LIMIT.value:
        return {'ok': False, 'reason': '手牌已满'}
    inst = gs.new_instance(card_id, side_, HAND)
    player.hand.append(inst)
    return {'ok': True, 'card_id': card_id, 'hand': inst.inst}


@pattern('devdeck_blitz')
def _blitz(actions, side, text, card_id):
    if (text or '').strip() != BLITZ:
        return None

    def run(actions_, side_, target=None, choice=None, options=None, **_kw):
        ok, _ = _facts_ok(actions_, side_, text)
        if not ok:
            return {'ok': False, 'reason': '缺少对局上下文'}
        facts = actions_.gs.facts
        pool = [cid for cid, row in facts.catalog.cards.items()
                if row.get('collectible') and row.get('faction') == 'Germany'
                and row.get('type') == 'tank' and type(row.get('cost')) is int
                and 1 <= row['cost'] <= 3]
        first = _dev(actions_, side_, pool, choice, '德国轻型坦克')
        if not first.get('ok'):
            return {'ok': False, 'reason': first.get('reason'), 'stage': 'develop'}
        added = _add_named(actions_, side_, 'contest_doctrine')
        return {'ok': bool(added.get('ok')), 'developed': first.get('developed'),
                'added': added.get('card_id'), 'stage': 'done' if added.get('ok') else 'add'}
    return {'name': 'devdeck_blitz', 'run': run, 'requires_choice': True,
            'exempt_trigger_mask': True,
            'assumption': '轻型坦克=费用1-3（R31）；开发后加入竞争战法'}


@pattern('devdeck_bomber_mafia')
def _bomber(actions, side, text, card_id):
    if (text or '').strip() != BOMBER:
        return None

    def run(actions_, side_, target=None, choice=None, options=None, **_kw):
        ok, _ = _facts_ok(actions_, side_, text)
        if not ok:
            return {'ok': False, 'reason': '缺少对局上下文'}
        facts = actions_.gs.facts
        pool = [cid for cid, row in facts.catalog.cards.items()
                if row.get('collectible') and row.get('faction') == 'USA'
                and row.get('type') == 'bomber']
        first = _dev(actions_, side_, pool, choice, '美国轰炸机')
        if not first.get('ok'):
            return {'ok': False, 'reason': first.get('reason'), 'stage': 'develop'}
        from damage import damage_unit
        from actions import Actions
        actions_ = actions_ if isinstance(actions_, Actions) else actions_
        damaged = []
        if actions_.gs.players[side_].command_points >= 5:
            for unit in list(actions_.gs.players['opp' if side_ == 'self' else 'self']
                             .units_on_board()):
                damage_unit(actions_, unit, 2)
                damaged.append(unit.inst)
        return {'ok': True, 'developed': first.get('developed'), 'damaged': damaged,
                'if_fired': actions_.gs.players[side_].command_points >= 5}
    return {'name': 'devdeck_bomber_mafia', 'run': run, 'requires_choice': True,
            'exempt_trigger_mask': True,
            'assumption': '开发后若剩余 CP≥5，对所有敌方单位造成 2 点伤害'}


@pattern('devdeck_sea_embargo')
def _sea(actions, side, text, card_id):
    if (text or '').strip() != SEA:
        return None

    def run(actions_, side_, target=None, choice=None, options=None, **_kw):
        ok, _ = _facts_ok(actions_, side_, text)
        if not ok:
            return {'ok': False, 'reason': '缺少对局上下文'}
        if target is None:
            return {'ok': False, 'reason': '需要指定 1 个友方单位'}
        target.attack_delta = (getattr(target, 'attack_delta', 0) or 0) + 1
        target.defense_delta = (getattr(target, 'defense_delta', 0) or 0) + 1
        air = actions_.gs.facts.get(target.card_id).get('type') in AIR_TYPES
        developed = None
        if air:
            facts = actions_.gs.facts
            pool = [cid for cid, row in facts.catalog.cards.items()
                    if row.get('collectible') and row.get('faction') == 'Britain'
                    and row.get('type') in AIR_TYPES
                    and type(row.get('attack')) is int and row['attack'] <= 2]
            result = _dev(actions_, side_, pool, choice, '英国空军（攻击≤2）')
            if not result.get('ok'):
                return {'ok': False, 'reason': result.get('reason'), 'stage': 'develop'}
            developed = result.get('developed')
        return {'ok': True, 'buffed': target.inst, 'is_air': air, 'developed': developed}
    return {'name': 'devdeck_sea_embargo', 'run': run, 'requires_target': True,
            'requires_choice': True, 'exempt_trigger_mask': True,
            'assumption': '先 +1+1；若目标是空军，再开发英国攻击≤2空军'}


declare_combined(('devdeck_blitz', 'devdeck_bomber_mafia', 'devdeck_sea_embargo'))


@pattern('devdeck_pams')
def _pams(actions, side, text, card_id):
    if (text or '').strip() != PAMS:
        return None

    def run(actions_, side_, target=None, choice=None, options=None, **_kw):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文'}
        gs = actions_.gs
        facts = gs.facts
        pool = [cid for cid, row in facts.catalog.cards.items()
                if row.get('collectible') and row.get('faction') == 'Britain'
                and row.get('type') == 'order'
                and type(row.get('cost')) is int and row['cost'] <= 4]
        first = _dev(actions_, side_, pool, choice, '英国指令（费用≤4）')
        if not first.get('ok'):
            return {'ok': False, 'reason': first.get('reason'), 'stage': 'develop'}
        picked = first['developed']
        inst = gs.new_instance(picked, side_, 'deck')
        inst.cost_delta = -(facts.get(picked).get('cost') or 0)  # 使其花费为 0
        gs.players[side_].deck.append(inst)
        rng = getattr(actions_, 'rng', None)
        if rng is not None:
            gs.players[side_].deck[:] = rng.shuffle(gs.players[side_].deck)
        return {'ok': True, 'developed': picked, 'deck_card': inst.inst,
                'cost_delta': inst.cost_delta, 'shuffled': rng is not None}
    return {'name': 'devdeck_pams', 'run': run, 'requires_choice': True,
            'exempt_trigger_mask': True,
            'assumption': '开发英国费用≤4指令；复制加入卡组且费用为 0（R14 洗切）'}


declare_combined(('devdeck_pams',))


@pattern('devdeck_air_land_sea')
def _air_land_sea(actions, side, text, card_id):
    if (text or '').strip() != AIR_LAND_SEA:
        return None

    def run(actions_, side_, target=None, choice=None, options=None, **_kw):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文'}
        gs = actions_.gs
        pool = sorted({c.card_id for c in gs.players[side_].deck})
        first = _dev(actions_, side_, pool, choice, '卡组中的牌')
        if not first.get('ok'):
            return {'ok': False, 'reason': first.get('reason'), 'stage': 'develop'}
        import effect_lang
        slot_plan = effect_lang.build('lose_cp_slot', actions_, side_,
                                      '失去 1 个指挥点槽。', None)
        slot_result = slot_plan['run'](actions_, side_) if slot_plan else {'ok': False}
        return {'ok': bool(slot_result.get('ok')), 'developed': first.get('developed'),
                'slot_result': slot_result}
    return {'name': 'devdeck_air_land_sea', 'run': run, 'requires_choice': True,
            'exempt_trigger_mask': True,
            'assumption': '从友方卡组复制 1 张加入手牌；然后失去 1 个指挥点槽'}


declare_combined(('devdeck_air_land_sea',))
