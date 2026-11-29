# -*- coding: utf-8 -*-
"""**开发结果可捕获的组合执行器**（轮 318）。

· `baker_street_irregulars`「开发 1 张英国特种单位。若有友方突击队，额外开发 1 张英国指令。」
  ⇒ 先开发 1 张**英国特种单位**；若该方场上有**突击队**（`_commando` 结尾的特种单位），再开发 1 张**英国指令**。
· `pilot_escape`「开发 1 张主国空军。 使其获得 -1 花费和 -1 行动花费。」
  ⇒ 开发 1 张**主国**空军；该牌获得 **-1 花费**与 **-1 行动花费**。
· `the_rock_of_gibraltar`「开发 1 张敌方卡组中的牌，然后开发 1 张友方卡组中的牌。」
  ⇒ 从**敌方卡组**随机 3 张选 1 张复制入手；再从**友方卡组**随机 3 张选 1 张复制入手。
"""
import random_ops

BAKER_TEXT = '开发 1 张英国特种单位。若有友方突击队，额外开发 1 张英国指令。'
PILOT_TEXT = '开发 1 张主国空军。 使其获得 -1 花费和 -1 行动花费。'
ROCK_TEXT = '开发 1 张敌方卡组中的牌，然后开发 1 张友方卡组中的牌。'
BPF_TEXT = '从“爆破”、“计划”和“生产”中开发 1 张，开发 1 张英国海军牌。'

ASSUMPTION = ('开发＝"从对应卡池随机 3 张选 1 张"（词条规则能力类 15）；"主国"按**卡组里出现最多的阵营**判定'
              '（并列取卡组顺序先出现者）；"卡组中的牌"按**复制入手**处理（原卡留在原卡组）。')

UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
AIR_TYPES = ('fighter', 'bomber')


def plan(text):
    body = (text or '').strip()
    kind = {BAKER_TEXT: 'baker', PILOT_TEXT: 'pilot', ROCK_TEXT: 'rock',
            BPF_TEXT: 'bpf'}.get(body)
    return {'kind': kind} if kind else None


def _rng(actions):
    return random_ops.effect_rng(actions)


def _special_units(gs):
    import effect_lang
    return set(effect_lang.SPECIAL_UNIT_IDS)


def _commandos(gs):
    return {cid for cid in _special_units(gs) if cid.endswith('_commando')}


def _main_faction(gs, side):
    counts = {}
    order = []
    for card in gs.players[side].deck:
        faction = gs.facts.get(card.card_id).get('faction')
        if faction is None:
            continue
        if faction not in counts:
            counts[faction] = 0
            order.append(faction)
        counts[faction] += 1
    if not counts:
        return None
    best = max(counts.values())
    for faction in order:
        if counts[faction] == best:
            return faction
    return None


def _develop_pool(actions, side, pool, choice, label):
    gs = actions.gs
    if not pool:
        return {'ok': False, 'reason': '卡池里没有满足「%s」的牌' % label}
    options = list(_rng(actions).pick(list(pool), min(3, len(pool))))
    index = 0 if choice is None else int(choice)
    if index < 0 or index >= len(options):
        return {'ok': False, 'reason': '开发候选下标越界', 'options': options}
    picked = options[index]
    from facts import HAND_LIMIT
    if len(gs.players[side].hand) >= int(HAND_LIMIT.value):
        return {'ok': False, 'reason': '手牌已满', 'options': options}
    inst = gs.new_instance(picked, side, 'hand')
    gs.players[side].hand.append(inst)
    gs.log.append(('develop_capture', side, inst.inst, picked, choice))
    return {'ok': True, 'options': options, 'developed': picked, 'inst': inst}


def run(actions, side, text, target=None, choice=None, card_inst=None):
    spec = plan(text)
    if spec is None:
        return None
    gs = actions.gs
    kind = spec['kind']
    if kind == 'baker':
        special = _special_units(gs)
        britain_special_units = [cid for cid in special
                                 if gs.facts.get(cid).get('faction') == 'Britain'
                                 and gs.facts.get(cid).get('type') in UNIT_TYPES]
        first = _develop_pool(actions, side, britain_special_units, choice, '英国特种单位')
        if not first.get('ok'):
            return first
        out = {'ok': True, 'first': first['developed'], 'first_inst': first['inst'].inst}
        has_commando = any(u is not None and u.card_id in _commandos(gs)
                           for u in gs.players[side].units_on_board())
        if has_commando:
            britain_orders = [cid for cid in gs.facts.catalog.cards
                              if gs.facts.get(cid).get('faction') == 'Britain'
                              and gs.facts.get(cid).get('type') == 'order']
            second = _develop_pool(actions, side, britain_orders, choice, '英国指令')
            if not second.get('ok'):
                return second
            out['second'] = second['developed']
            out['second_inst'] = second['inst'].inst
        out['assumption'] = ASSUMPTION
        return out
    if kind == 'pilot':
        faction = _main_faction(gs, side)
        if faction is None:
            return {'ok': False, 'reason': '卡组为空，无法判定主国'}
        pool = [cid for cid, row in gs.facts.catalog.cards.items()
                if row.get('faction') == faction and row.get('type') in AIR_TYPES]
        developed = _develop_pool(actions, side, pool, choice, '主国空军')
        if not developed.get('ok'):
            return developed
        inst = developed['inst']
        inst.cost_delta = (getattr(inst, 'cost_delta', 0) or 0) - 1
        inst.action_cost_delta = (getattr(inst, 'action_cost_delta', 0) or 0) - 1
        gs.log.append(('pilot_escape_mods', side, inst.inst, -1, -1))
        return {'ok': True, 'developed': developed['developed'], 'inst': inst.inst,
                'main_faction': faction, 'cost_delta': -1, 'action_cost_delta': -1,
                'assumption': ASSUMPTION}
    if kind == 'bpf':
        import card_word_filters as _cwf_bpf
        # 官方牌文：爆破／计划／生产；加急生产不是候选。
        named = ['blast', 'plan', 'production']
        first = _develop_pool(actions, side, named, choice, '爆破/计划/生产')
        if not first.get('ok'):
            return first
        naval = [cid for cid in gs.facts.catalog.cards
                 if _cwf_bpf.matches_word(gs.facts, cid, '海军') is True
                 and gs.facts.get(cid).get('faction') == 'Britain']
        second = _develop_pool(actions, side, naval, choice, '英国海军牌')
        if not second.get('ok'):
            return {'ok': False, 'reason': second.get('reason'),
                    'first': first.get('developed')}
        return {'ok': True, 'first': first['developed'], 'second': second['developed'],
                'assumption': ASSUMPTION}
    # rock
    enemy = 'opp' if side == 'self' else 'self'
    enemy_pool = list({c.card_id for c in gs.players[enemy].deck})
    first = _develop_pool(actions, side, enemy_pool, choice, '敌方卡组')
    if not first.get('ok'):
        return first
    own_pool = list({c.card_id for c in gs.players[side].deck})
    second = _develop_pool(actions, side, own_pool, choice, '友方卡组')
    if not second.get('ok'):
        return {'ok': False, 'reason': second.get('reason'), 'first': first.get('developed')}
    return {'ok': True, 'from_enemy': first['developed'], 'from_own': second['developed'],
            'assumption': ASSUMPTION}
