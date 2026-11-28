"""Contextual, versioned card evaluation; separates facts from heuristic judgments."""
import argparse
import copy
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools/provenance'))
from store import load
import hashlib

RUBRIC = ROOT/'data/quality/card-rubric-v1.json'
UNITS = {'infantry', 'tank', 'artillery', 'fighter', 'bomber'}


class Evaluator:
    def __init__(self, catalog, plan=None):
        self.catalog = catalog
        self.rubric = json.loads(RUBRIC.read_text(encoding='utf-8'))
        self.release = load(ROOT/'data/provenance/releases', catalog.release_id)
        self.plan = plan
        if plan is not None:
            if not isinstance(plan, dict) or plan.get('schema_version') != 1:
                raise ValueError('Plan schema_version must be 1')
            if not all(isinstance(plan.get(k), str) and plan[k].strip() for k in ('id', 'name', 'win_condition')):
                raise ValueError('Plan id/name/win_condition required')
            if plan.get('base', 'tempo') not in self.rubric['styles']:
                raise ValueError('Unknown numerical baseline')
            weights = plan.get('weights', {})
            if set(weights) - {'attack', 'defense', 'operation', 'curve_target', 'roles', 'keywords', 'types'}:
                raise ValueError('Unknown weight dimension')
            for key, value in weights.items():
                values = value.values() if key in ('roles', 'keywords', 'types') and isinstance(value, dict) else [value]
                if any(type(v) not in (int, float) or not (-20 <= v <= 20) for v in values):
                    raise ValueError('Weights must be finite numbers between -20 and 20')
            if weights.get('curve_target', 1) < 0: raise ValueError('Negative curve target')
            for rule in plan.get('role_rules', []):
                if not rule.get('role') or not rule.get('pattern') or not rule.get('interpretation'):
                    raise ValueError('Custom role needs pattern and interpretation')
                re.compile(rule['pattern'])
            for edge in plan.get('synergies', []):
                if not edge.get('enabler') or not edge.get('beneficiaries') or not edge.get('reason'):
                    raise ValueError('Synergy needs enabler/beneficiaries/reason')
                if any(i not in catalog.cards for i in [edge['enabler']]+edge['beneficiaries']):
                    raise ValueError('Synergy must use official captured IDs')
                if type(edge.get('weight')) not in (int,float) or not 0 <= edge['weight'] <= 10:
                    raise ValueError('Synergy weight must be 0..10')

    def weights(self, style):
        if self.plan is None:
            if style not in self.rubric['styles']: raise ValueError('Use a preset or supply an open plan')
            return self.rubric['styles'][style]
        result = copy.deepcopy(self.rubric['styles'][self.plan.get('base', 'tempo')])
        for key, value in self.plan.get('weights', {}).items():
            if isinstance(value, dict): result[key].update(value)
            else: result[key] = value
        return result

    def features(self, card_id):
        c = self.catalog.cards[card_id]
        raw = self.release['cards'][card_id]['json']
        english = (raw.get('text') or {}).get('en-EN') or ''
        roles = {}
        def role(name, pattern):
            match = re.search(pattern, english, re.I)
            if match: roles[name] = match.group()
        # Local lexical roles: preserve matching original text, never claim full interpretation.
        role('draw', r'\bdraw (?:a|\d+) cards?')
        if 'draw' in roles and 'frontline' in english.lower():
            roles['frontline_draw'] = roles.pop('draw')
        role('frontline_buff', r'moves? into the frontline.{0,80}(?:give|gain).{0,50}attack')
        role('discount', r'reduce (?:its|their|the) cost(?:s)? by \d+')
        role('removal', r'(?:destroy|deal \d+ damage to) (?:an? |all )enemy units?')
        role('hq_damage', r'deal \d+ damage to (?:the |an? )enemy HQ')
        role('heal', r'(?:restore|repair) .{0,35}(?:friendly|your|HQ)')
        role('generation', r'add .{0,70} to your hand')
        role('veteran', r'becomes? veteran')
        if 'frontline_buff' not in roles:
            role('buff', r'(?:give|grant) (?:an? |all )friendly .{0,35}\+\d+')
        for rule in (self.plan or {}).get('role_rules', []):
            role(rule['role'], rule['pattern'])
        attrs = raw.get('attributes') or []
        keys = []
        for attr in attrs:
            key = attr.lower().split(':')[0].replace('_', '')
            if key in self.weights('tempo')['keywords']: keys.append(key)
        conditional = bool(re.search(r'\b(if|when|whenever|after|at the (?:start|end))\b', english, re.I))
        return {'id': card_id, 'name': c['name'], 'type': c['type'], 'cost': c['cost'],
                'attack': raw.get('attack'), 'defense': raw.get('defense'),
                'operation_cost': raw.get('operationCost'), 'keywords': sorted(set(keys)),
                'raw_attributes': attrs, 'effect': c['effect'], 'english_effect': english,
                'roles': roles, 'conditional': conditional,
                'effect_status': 'tagged_partial' if roles else 'unparsed_or_not_provided'}

    def evaluate(self, card_id, style, deck, mode='standard', constraints=None, hand_flow=None):
        if mode not in ('standard', 'classic'): raise ValueError('Unsupported mode')
        c = self.catalog.cards[card_id]; f = self.features(card_id)
        w = self.weights(style); limits = self.rubric['limits']
        entries = [e for e in deck['cards'] if e['card_id'] != card_id]
        facts = [(self.features(e['card_id']), e['count'], self.catalog.cards[e['card_id']]) for e in entries]
        total = sum(n for _, n, _ in facts) or 1
        unit_count = sum(n for x, n, _ in facts if x['type'] in UNITS)
        front_count = sum(n for x, n, _ in facts if x['type'] in ('infantry', 'tank'))
        german_discount = sum(n for x, n, card in facts if card['faction'] == 'Germany' and
                              x['type'] in UNITS and isinstance(x['cost'], int) and x['cost'] > 1)
        german_front = sum(n for x, n, card in facts if card['faction'] == 'Germany' and x['type'] in ('infantry', 'tank'))
        curve1 = sum(n for x, n, _ in facts if x['cost'] == 1)
        components = []; unknown = []
        def add(dimension, value, reason):
            components.append({'dimension': dimension, 'value': round(value, 4), 'reason': reason})
        cost = f['cost']
        if type(cost) is not int or cost < 0:
            return {'card_id': card_id, 'score': None, 'unknown': ['Deployment cost missing'], 'facts': f}
        if f['type'] in UNITS:
            if any(type(f[k]) is not int for k in ('attack', 'defense', 'operation_cost')):
                unknown.append('Unit attack/defense/operation missing; no zero imputation')
            else:
                body = (w['attack']*f['attack'] + w['defense']*f['defense'])/(cost+1)
                add('body', min(limits['stat_cap'], body), '官方攻防按部署费归一；攻防权重随思路变化')
                add('operation', -w['operation']*f['operation_cost'], '行动费影响连续交换/前线推进，费用越高惩罚越大')
        else:
            add('non_unit', 0, '指令/反制不使用攻防模板，依效果角色与费用评价')
        add('type', w['types'].get(f['type'], 0), '单位类型/指令类型的初始战术适配权重')
        add('keywords', min(limits['keyword_cap'], sum(w['keywords'].get(k, 0) for k in f['keywords'])),
            '闪击/冲击/守护等分别加权；未计完整交互与叠加时序')
        effect_total = 0
        for role, evidence in f['roles'].items():
            weight = w['roles'].get(role, 0)
            support = 1.0
            if role == 'frontline_draw': support = front_count/total
            elif role == 'frontline_buff': support = german_front/total
            elif role == 'discount':
                # Exact German/minimum-1 clause only; other discount scopes stay conditional.
                support = german_discount/total if 'german unit' in f['english_effect'].lower() else limits['conditional_discount']
            elif role == 'buff': support = unit_count/total
            elif f['conditional']: support = limits['conditional_discount']
            custom_rule = next((r for r in (self.plan or {}).get('role_rules', []) if r['role'] == role), None)
            if custom_rule and 'support' in custom_rule:
                selector = custom_rule['support']
                support = sum(n for x, n, card in facts if
                              (not selector.get('types') or x['type'] in selector['types']) and
                              (not selector.get('faction') or card['faction'] == selector['faction']) and
                              (not selector.get('min_cost') or (isinstance(x['cost'], int) and x['cost'] >= selector['min_cost'])))/total
            same_role = sum(n for x, n, _ in facts if role in x['roles'])
            saturation = 1/(1+same_role/limits['role_saturation_copies'])
            value = weight*support*saturation
            effect_total += value
            add('role:'+role, value, '原文标签：'+evidence+'；支持比例='+str(round(support, 3))+
                '；已有同角色副本='+str(same_role)+'。支持比例是卡组构成代理，非触发概率')
        if effect_total > limits['effect_cap']:
            add('effect_cap', limits['effect_cap']-effect_total, '限制多个效果标签叠加，避免重复放大')
        if f['effect'] and not f['roles']: unknown.append('Effect text unparsed; no claim of full quality ranking')
        if not f['english_effect'] and not f['raw_attributes']: unknown.append('No effect supplied; cannot prove absence of abilities')
        add('curve', -max(0, cost-w['curve_target'])*limits['curve_penalty_per_cost'], '费用高于本思路初始目标的曲线代价')
        if w['curve_target'] <= 2 and cost == 1 and curve1 < 8:
            add('curve_need', 0.8, '整组1费副本少于启发式阈值8，补1费启动点')
        counts = Counter({e['card_id']:e['count'] for e in deck['cards']})
        interactions = []
        for edge in (self.plan or {}).get('synergies', []):
            if card_id == edge['enabler']: partners = edge['beneficiaries']
            elif card_id in edge['beneficiaries']: partners = [edge['enabler']]
            else: continue
            copies = sum(counts[i] for i in partners if i != card_id)
            value = edge['weight'] * min(1, copies/4)
            add('synergy:'+edge['role'], value, edge['reason']+'；关联副本='+str(copies)+'；存在性代理，非真实连锁结算')
            interactions.append({'role':edge['role'],'partners':partners,'present_copies':copies,
                                 'basis':'owner strategy + captured card text; interaction not battle-tested'})
        flow = None
        if hand_flow is not None:
            from hand_flow import analyze
            flow = analyze(hand_flow['initial_hand'], hand_flow['kredits'], hand_flow['events'])
            if 'empty_hand' in (self.plan or {}).get('mechanism_needs', []):
                add('hand_resource_cycle', 1.0 if flow['draw_and_empty_compatible_in_trace'] else 0,
                    '声明的手牌动作轨迹可同时补牌/归零则给循环适配分；不验证实际触发时序')
        elif 'empty_hand' in (self.plan or {}).get('mechanism_needs', []):
            unknown.append('Empty-hand plan requires hand/resource sequence; no automatic penalty for drawing')
        trial = {**deck, 'cards': [{'card_id':k, 'count':v} for k, v in sorted((counts+Counter({card_id:1})).items())]}
        from validator import validate
        report = validate({'game_version':self.catalog.profile['game_version'], 'mode':mode,
                           'deck':trial, 'original_deck':deck, 'constraints':constraints or {}}, self.catalog.profile)
        # This is an add-slot precheck, not a valid 40-card replacement plan.
        issues = [i for i in report['issues'] if i['code'] != 'DECK_SIZE']
        return {'card_id':card_id, 'name':c['name'], 'style':style,
                'score':round(sum(x['value'] for x in components), 4), 'components':components,
                'facts':f, 'unknown':unknown, 'confidence':'partial' if unknown or f['effect'] else 'heuristic',
                'interactions':interactions, 'hand_flow':flow,
                'add_slot_precheck': {'eligible':not issues, 'issues':issues,
                                     'scope':'单张加位预筛，换卡组合仍须完整校验；不自动改组'},
                'source':{'game_version':self.catalog.profile['game_version'], 'release':self.catalog.release_id,
                          'evaluator_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                          'rubric_version':self.rubric['version'], 'rubric_sha256':hashlib.sha256(RUBRIC.read_bytes()).hexdigest()},
                'plan': {'id':self.plan['id'], 'name':self.plan['name'], 'win_condition':self.plan['win_condition'],
                         'sha256':hashlib.sha256(json.dumps(self.plan, sort_keys=True, ensure_ascii=False).encode()).hexdigest()} if self.plan else {'preset':style},
                'scope':'相同整组/思路下的相对适配分；未知效果可能改变排序，无胜率含义'}

    def rank(self, ids, style, deck, mode='standard', constraints=None, hand_flow=None):
        rows = [self.evaluate(i, style, deck, mode, constraints, hand_flow) for i in ids]
        return sorted(rows, key=lambda x: (x['score'] is None, -(x['score'] or 0), x['card_id']))


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT/'tools/mvp'))
    from engine import Catalog
    from feedback import load_case
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', default='item0009-owner_confirmed')
    parser.add_argument('--reference', help='Owner-supplied strategy ID, e.g. us-au-empty-hand')
    parser.add_argument('--style', choices=['aggro', 'tempo', 'control'], default='tempo', help='Optional numerical preset')
    parser.add_argument('--plan', type=Path, help='Open strategy plan, not restricted to preset archetypes')
    parser.add_argument('--hand-flow', type=Path, help='Declared hand/resource microtrace JSON')
    parser.add_argument('cards', nargs='+')
    args = parser.parse_args(); catalog = Catalog()
    if args.reference:
        audit = json.loads((ROOT/'artifacts/item-0015/owner-deck-audit.json').read_text(encoding='utf-8'))
        if audit.get('local_release') != catalog.release_id: raise ValueError('Owner deck audit is stale; rerun against bound release')
        row = next(r for r in audit['decks'] if r['id'] == args.reference)
        if row['parse_status'] != 'pass': raise ValueError('Unresolved owner code')
        case = {'before':row['deck'],'request':{'mode':'standard','constraints':{}}}
        if not args.plan: args.plan = ROOT/'data/quality/plans'/('owner-'+args.reference+'.json')
    else: case = load_case(args.case)
    plan = json.loads(args.plan.read_text(encoding='utf-8')) if args.plan else None
    flow = json.loads(args.hand_flow.read_text(encoding='utf-8')) if args.hand_flow else None
    result = Evaluator(catalog, plan).rank(args.cards, args.style, case['before'], case['request']['mode'], case['request']['constraints'], flow)
    print(json.dumps(result, ensure_ascii=False, indent=2))
