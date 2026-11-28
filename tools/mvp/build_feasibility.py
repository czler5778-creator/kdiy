"""Exact resource feasibility for captured rules; no strategy evaluation."""
from collections import Counter


def solve(catalog, deck, mode, constraints, pool):
    rules = catalog.profile['rules']
    core = Counter()
    for e in deck['cards']:
        core[e['card_id']] += e['count']
    remaining = rules['non_hq_count'] - sum(core.values())
    ally_core = sum(n for k, n in core.items()
                    if deck['main'] not in {catalog.cards[k]['faction'], catalog.cards[k]['exile']})
    ally_room = rules['ally_max'] - ally_core
    reserved = any(catalog.cards[k]['reserved'] for k in core)
    policy = constraints.get('inventory_policy', 'ignore')
    inventory = constraints.get('inventory', {})
    budgets = constraints.get('wildcards', {})
    combined = {(0, 0, bool(reserved)): ()}
    visited = 0
    for rarity, limit in rules['copy_limits'].items():
        price = rules['wildcard_cost_by_rarity'].get(rarity)
        if policy == 'craft' and (type(price) is not int or price < 0 or
                                  type(budgets.get(rarity)) is not int):
            return {'status': 'indeterminate', 'reason': '成本或预算未知，不能证明无解'}
        spent = sum(max(0, n - inventory.get(k, 0)) * price for k, n in core.items()
                    if catalog.cards[k]['rarity'] == rarity) if policy == 'craft' else 0
        budget = budgets[rarity] - spent if policy == 'craft' else 0
        states = {(0, 0, False): (0, ())}
        for c in pool:
            if c['rarity'] != rarity:
                continue
            ident = c['card_id']
            cap = limit - core[ident]
            owned = inventory.get(ident, 0 if constraints.get('inventory_complete') else None)
            if policy != 'ignore' and owned is None:
                continue  # Unknown copies are not usable by the existing validator.
            free = max(0, owned - core[ident]) if policy != 'ignore' else cap
            if policy == 'owned_only':
                cap = min(cap, free)
            ally = deck['main'] not in {c['faction'], c['exile']}
            next_states = dict(states)
            for (total, allies, reserve), (cost, path) in states.items():
                for n in range(1, min(cap, remaining - total) + 1):
                    a = allies + n * ally
                    paid = cost + (max(0, n - free) * price if policy == 'craft' else 0)
                    if a > ally_room or paid > budget:
                        continue
                    key = (total + n, a, reserve or bool(c['reserved']))
                    if key not in next_states or paid < next_states[key][0]:
                        next_states[key] = (paid, path + ((ident, n),))
            states = next_states
            visited += len(states)
        next_combined = {}
        for (total, allies, reserve), path in combined.items():
            for (n, a, r), (_, additions) in states.items():
                if total + n <= remaining and allies + a <= ally_room:
                    next_combined.setdefault((total + n, allies + a, reserve or r), path + additions)
        combined = next_combined
    require_reserve = mode == 'classic' and rules['classic_requires_reserve']
    for (total, _, reserve), path in combined.items():
        if total == remaining and (reserve or not require_reserve):
            counts = core.copy()
            for ident, n in path:
                counts[ident] += n
            return {'status': 'feasible', 'deck': {**deck, 'cards': [
                {'card_id':k, 'count':n} for k, n in sorted(counts.items()) if n]},
                'states_visited': visited}
    maximum = max((n for n, _, r in combined if r or not require_reserve), default=0)
    if policy != 'ignore' and not constraints.get('inventory_complete'):
        return {'status': 'indeterminate', 'reason': '已知收藏没有完整方案；未列拥有数未知，不能证明实际收藏无解',
                'states_visited': visited}
    return {'status': 'infeasible', 'code': 'RESOURCE_COMBINATION_CONFLICT',
            'message': '国家、重复上限、核心、已知收藏、分稀有度预算及经典预备要求不能同时组成39张',
            'required_additions': remaining, 'maximum_compatible_additions': maximum,
            'states_visited': visited, 'scope': '官方218候选与当前程序规则；不判断策略目标可行性'}
