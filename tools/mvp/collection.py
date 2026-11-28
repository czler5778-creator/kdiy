"""Explicit user-selected collection files; no account or filesystem access."""
from collections import Counter
from engine import InputError


def normalize(value, profile):
    if not isinstance(value, dict):
        raise InputError('收藏文件必须为JSON对象')
    allowed = {'schema_version', 'game_version', 'inventory_policy', 'inventory', 'inventory_complete', 'wildcards'}
    if set(value)-allowed:
        raise InputError('收藏包含未支持字段：'+','.join(sorted(set(value)-allowed)))
    if type(value.get('schema_version')) is not int or value['schema_version'] != 1:
        raise InputError('收藏格式版本必须为1')
    if type(value.get('game_version')) is not int or value['game_version'] != profile['game_version']:
        raise InputError('收藏卡池版本不匹配，请按当前官方卡池纠错')
    policy = value.get('inventory_policy')
    if policy not in ('owned_only', 'craft'):
        raise InputError('收藏策略必须为owned_only或craft')
    inventory = value.get('inventory')
    if not isinstance(inventory, dict) or type(value.get('inventory_complete')) is not bool:
        raise InputError('需要拥有数量对象和明确的收藏完整性')
    for ident, count in inventory.items():
        if ident not in profile['cards'] or not profile['cards'][ident]['collectible']:
            raise InputError('不是当前官方可收藏卡牌：'+str(ident))
        if type(count) is not int or count < 0:
            raise InputError('拥有数量必须为非负整数：'+ident)
    budget = value.get('wildcards', {})
    if not isinstance(budget, dict):
        raise InputError('万能牌预算必须为对象')
    for rarity, count in budget.items():
        if rarity not in profile['rules']['copy_limits'] or type(count) is not int or count < 0:
            raise InputError('万能牌预算的稀有度或数量无效：'+rarity)
    if policy == 'owned_only' and budget:
        raise InputError('仅自有策略不使用合成预算，请选craft')
    return {**value, 'inventory': dict(inventory), 'wildcards': dict(budget)}


def costs(profile):
    return {'unit': '各稀有度万能牌', 'by_rarity': profile['rules']['wildcard_cost_by_rarity'],
            'source': profile['sources']['wildcards'], 'game_version': profile['game_version'],
            'profile_version': profile['profile_version'], 'verified_at': profile['verified_at'],
            'scope': '保存的官方规则快照；未知费用不补零，不执行合成'}


def report(value, deck, profile):
    collection = normalize(value, profile)
    counts = Counter()
    if not isinstance(deck, dict) or not isinstance(deck.get('cards'), list):
        raise InputError('需要卡组cards数组')
    for entry in deck['cards']:
        if not isinstance(entry, dict) or entry.get('card_id') not in profile['cards']:
            raise InputError('卡组含未知官方卡牌ID')
        if type(entry.get('count')) is not int or entry['count'] <= 0:
            raise InputError('卡组数量必须为正整数')
        counts[entry['card_id']] += entry['count']
    missing = {}; unknown_owned = []; unknown_costs = []; required = Counter()
    for ident, count in counts.items():
        owned = collection['inventory'].get(ident, 0 if collection['inventory_complete'] else None)
        if owned is None:
            unknown_owned.append(ident); continue
        deficit = max(0, count-owned)
        if not deficit: continue
        missing[ident] = deficit
        card = profile['cards'][ident]; rarity = card['rarity']
        price = profile['rules']['wildcard_cost_by_rarity'].get(rarity)
        if not card['collectible'] or type(price) is not int or price < 0:
            unknown_costs.append(ident)
        else:
            required[rarity] += deficit*price
    unknown_budget = [r for r in required if r not in collection['wildcards']]
    exceeded = {r: n-collection['wildcards'][r] for r,n in required.items()
                if r in collection['wildcards'] and n > collection['wildcards'][r]}
    return {'missing_cards': missing, 'unknown_owned': unknown_owned, 'unknown_costs': unknown_costs,
            'known_wildcards_required': dict(required),
            'wildcards_required': None if unknown_owned or unknown_costs else dict(required),
            'unknown_budget': unknown_budget, 'budget_exceeded': exceeded, 'cost_provenance': costs(profile)}
