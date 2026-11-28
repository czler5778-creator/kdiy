"""Strict, serializable effect IR for ITEM-0021.

This module validates an authored semantic definition. It does not infer rules
from card wording and it does not silently execute an unknown operation.
"""
import json


class SemanticError(ValueError):
    pass


EVENTS = frozenset({'play', 'deploy', 'move', 'action_completed', 'attack', 'draw', 'damaged',
                    'destroyed', 'promoted', 'turn_start', 'turn_end'})
ZONES = frozenset({'deck', 'hand', 'support', 'frontline', 'discard', 'removed'})
KINDS = frozenset({'unit', 'hq', 'card', 'player'})
STATS = frozenset({'attack', 'defense', 'cost', 'hq_defense', 'cp', 'turn',
                   'actions_used', 'draws_this_turn'})


def _fail(path, message):
    raise SemanticError(f'{path}: {message}')


def _shape(value, required, optional, path):
    if not isinstance(value, dict):
        _fail(path, 'object required')
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    if missing:
        _fail(path, 'missing ' + ','.join(sorted(missing)))
    if extra:
        _fail(path, 'unknown ' + ','.join(sorted(extra)))


def _enum(value, choices, path):
    if not isinstance(value, str) or value not in choices:
        _fail(path, 'invalid value')


def _positive(value, path, allow_zero=False):
    if type(value) is not int or value < (0 if allow_zero else 1):
        _fail(path, 'nonnegative integer required' if allow_zero else 'positive integer required')


def _target(node, path):
    _shape(node, ('ref', 'kind'), ('side', 'zone', 'where', 'identity',
                                  'controller', 'snapshot'), path)
    _enum(node['ref'], {'source', 'actor', 'controller', 'chosen', 'event_target', 'query',
                        'last_result'}, path + '.ref')
    _enum(node['kind'], KINDS, path + '.kind')
    if node['ref'] == 'query':
        if 'side' not in node or 'zone' not in node:
            _fail(path, 'query requires side and zone')
    elif node['ref'] == 'controller':
        if node['kind'] != 'player':
            _fail(path, 'controller reference must be a player')
    elif 'side' in node or 'zone' in node:
        _fail(path, 'side/zone only valid for query')
    if 'side' in node:
        _enum(node['side'], {'self', 'enemy', 'any'}, path + '.side')
    if 'zone' in node:
        _enum(node['zone'], ZONES, path + '.zone')
        if node['kind'] == 'hq' and node['zone'] != 'support':
            _fail(path, 'hq zone must be support')
        if node['kind'] == 'player':
            _fail(path, 'player has no zone')
    if 'where' in node:
        _condition(node['where'], path + '.where')
    if 'identity' in node:
        _enum(node['identity'], {'instance', 'card_definition'}, path + '.identity')
        if node['kind'] in ('hq', 'player') and node['identity'] != 'instance':
            _fail(path, 'hq/player require instance identity')
    if 'controller' in node:
        _enum(node['controller'], {'self', 'enemy', 'any'}, path + '.controller')
    if 'snapshot' in node:
        _enum(node['snapshot'], {'live', 'event_before', 'event_after'},
              path + '.snapshot')


def _value(node, path):
    _shape(node, ('op',), ('value', 'target', 'stat', 'of', 'left', 'right'), path)
    op = node['op']
    _enum(op, {'literal', 'stat', 'count', 'add', 'subtract'}, path + '.op')
    fields = {
        'literal': {'value'}, 'stat': {'target', 'stat'},
        'count': {'of'}, 'add': {'left', 'right'},
        'subtract': {'left', 'right'},
    }[op]
    _shape(node, ('op', *fields), (), path)
    if op == 'literal':
        _positive(node['value'], path + '.value', allow_zero=True)
    elif op == 'stat':
        _target(node['target'], path + '.target')
        _enum(node['stat'], STATS, path + '.stat')
    elif op == 'count':
        _target(node['of'], path + '.of')
        if node['of']['ref'] != 'query':
            _fail(path, 'count requires query')
    else:
        _value(node['left'], path + '.left')
        _value(node['right'], path + '.right')


def _condition(node, path):
    _shape(node, ('op',), ('items', 'item', 'left', 'right', 'relation', 'of'), path)
    op = node['op']
    _enum(op, {'all', 'any', 'not', 'compare', 'exists'}, path + '.op')
    fields = {'all': {'items'}, 'any': {'items'}, 'not': {'item'},
              'compare': {'left', 'right', 'relation'}, 'exists': {'of'}}[op]
    _shape(node, ('op', *fields), (), path)
    if op in ('all', 'any'):
        if not isinstance(node['items'], list) or not node['items']:
            _fail(path, 'nonempty condition list required')
        for i, item in enumerate(node['items']):
            _condition(item, f'{path}.items[{i}]')
    elif op == 'not':
        _condition(node['item'], path + '.item')
    elif op == 'compare':
        _enum(node['relation'], {'eq', 'ne', 'lt', 'le', 'gt', 'ge'}, path + '.relation')
        _value(node['left'], path + '.left')
        _value(node['right'], path + '.right')
    else:
        _target(node['of'], path + '.of')


def _duration(node, path):
    _shape(node, ('kind',), ('turns', 'event', 'source'), path)
    _enum(node['kind'], {'instant', 'turns', 'until_event'}, path + '.kind')
    fields = {'instant': set(), 'turns': {'turns'},
              'until_event': {'event', 'source'}}[node['kind']]
    _shape(node, ('kind', *fields), (), path)
    if 'turns' in node:
        _positive(node['turns'], path + '.turns')
    if 'event' in node:
        _enum(node['event'], EVENTS, path + '.event')
        _target(node['source'], path + '.source')


def _effect(node, path):
    _shape(node, ('op',), ('steps', 'condition', 'then', 'otherwise', 'target',
                          'value', 'destination', 'stat', 'duration', 'options',
                          'pool', 'count', 'event', 'veteran_card_id'), path)
    op = node['op']
    _enum(op, {'sequence', 'if', 'damage', 'draw', 'move', 'retreat', 'promote',
               'modify', 'choose', 'random', 'emit'}, path + '.op')
    fields = {
        'sequence': {'steps'}, 'if': {'condition', 'then'},
        'damage': {'target', 'value'}, 'draw': {'target', 'value'},
        'move': {'target', 'destination'},
        'retreat': {'target'}, 'promote': {'target', 'veteran_card_id'},
        'modify': {'target', 'stat', 'value', 'duration'},
        'choose': {'options', 'count'}, 'random': {'pool', 'count'},
        'emit': {'event', 'target'},
    }[op]
    optional = {'otherwise'} if op == 'if' else set()
    _shape(node, ('op', *fields), optional, path)
    if op == 'sequence':
        if not isinstance(node['steps'], list) or not node['steps']:
            _fail(path, 'nonempty ordered steps required')
        for i, step in enumerate(node['steps']):
            _effect(step, f'{path}.steps[{i}]')
    elif op == 'if':
        _condition(node['condition'], path + '.condition')
        _effect(node['then'], path + '.then')
        if 'otherwise' in node:
            _effect(node['otherwise'], path + '.otherwise')
    elif op in ('damage', 'draw', 'move', 'retreat', 'promote', 'modify', 'emit'):
        _target(node['target'], path + '.target')
        if node['target'].get('snapshot', 'live') != 'live':
            _fail(path, 'write target must use live state')
        kind = node['target']['kind']
        allowed = {'damage': {'unit', 'hq'}, 'draw': {'player'},
                   'move': {'unit', 'card'}, 'retreat': {'unit'},
                   'promote': {'unit'}, 'modify': {'unit', 'hq', 'player'},
                   'emit': KINDS}[op]
        if kind not in allowed:
            _fail(path, f'illegal {op} target kind')
        if op in ('damage', 'draw', 'modify'):
            _value(node['value'], path + '.value')
        if op == 'move':
            _enum(node['destination'], ZONES, path + '.destination')
        if op == 'promote':
            if not isinstance(node['veteran_card_id'], str) or not node['veteran_card_id']:
                _fail(path, 'veteran card ID required')
        if op == 'modify':
            _enum(node['stat'], STATS, path + '.stat')
            _duration(node['duration'], path + '.duration')
        if op == 'emit':
            _enum(node['event'], EVENTS, path + '.event')
    else:
        key = 'options' if op == 'choose' else 'pool'
        _target(node[key], path + '.' + key)
        if node[key]['ref'] != 'query':
            _fail(path, key + ' requires query')
        _positive(node['count'], path + '.count')


def _promotions(node):
    if node['op'] == 'promote':
        yield node['veteran_card_id']
    elif node['op'] == 'sequence':
        for step in node['steps']:
            yield from _promotions(step)
    elif node['op'] == 'if':
        yield from _promotions(node['then'])
        if 'otherwise' in node:
            yield from _promotions(node['otherwise'])


def validate(document, *, card_text, card_id, card_version, rules_version,
             promotion_links=None):
    """Validate a complete definition against independently supplied card facts.

    The returned document is a JSON round trip, so callers cannot mutate the
    original after validation. No partial program is returned on failure.
    """
    _shape(document, ('schema_version', 'card_id', 'card_version',
                      'rules_version', 'source', 'trigger', 'effect'), (), '$')
    if document['schema_version'] != 1:
        _fail('$.schema_version', 'unsupported version')
    for key, expected in (('card_id', card_id), ('card_version', card_version),
                          ('rules_version', rules_version)):
        if document[key] != expected:
            _fail('$.' + key, 'version or identity mismatch')
    source = document['source']
    _shape(source, ('clause', 'start', 'end'), (), '$.source')
    if not isinstance(card_text, str) or type(source['start']) is not int or \
            type(source['end']) is not int or not 0 <= source['start'] < source['end'] <= len(card_text) or \
            card_text[source['start']:source['end']] != source['clause']:
        _fail('$.source', 'clause span does not match original text')
    _shape(document['trigger'], ('event', 'priority', 'count_scope', 'snapshot'),
           ('condition',), '$.trigger')
    trigger = document['trigger']
    _enum(trigger['event'], EVENTS, '$.trigger.event')
    _positive(trigger['priority'], '$.trigger.priority', allow_zero=True)
    _enum(trigger['count_scope'], {'unlimited', 'per_turn', 'per_instance',
                                   'per_game'}, '$.trigger.count_scope')
    _enum(trigger['snapshot'], {'event_before', 'event_after'},
          '$.trigger.snapshot')
    if 'condition' in trigger:
        _condition(trigger['condition'], '$.trigger.condition')
    _effect(document['effect'], '$.effect')
    for veteran_id in _promotions(document['effect']):
        if not isinstance(promotion_links, dict) or promotion_links.get(card_id) != veteran_id:
            _fail('$.effect', 'promotion relation missing or mismatched')
    try:
        return json.loads(json.dumps(document, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise SemanticError('document is not JSON serializable') from exc


def access_contract(document):
    """Return a conservative state access contract for a validated document.

    This is a static contract for integration and conflict checks, not an
    executor or a claim that the existing simulator obeys it yet.
    """
    reads = {'event.snapshot.' + document['trigger']['snapshot'],
             'event.kind', 'source.instance_id', 'source.controller'}
    writes = set()
    scope = document['trigger']['count_scope']
    if scope != 'unlimited':
        reads.add('trigger_count.' + scope)
        writes.add('trigger_count.' + scope)

    def target(node):
        reads.add(node['ref'] + '.instance_id')
        if 'zone' in node or node['ref'] == 'query':
            reads.add('instances.zone')
        if 'controller' in node or node['ref'] == 'controller':
            reads.add('instances.controller')
        if 'where' in node:
            condition(node['where'])

    def value(node):
        op = node['op']
        if op == 'stat':
            target(node['target'])
            reads.add('stats.' + node['stat'])
        elif op == 'count':
            target(node['of'])
        elif op in ('add', 'subtract'):
            value(node['left'])
            value(node['right'])

    def condition(node):
        op = node['op']
        if op in ('all', 'any'):
            for item in node['items']:
                condition(item)
        elif op == 'not':
            condition(node['item'])
        elif op == 'compare':
            value(node['left'])
            value(node['right'])
        else:
            target(node['of'])

    def effect(node):
        op = node['op']
        if op == 'sequence':
            for step in node['steps']:
                effect(step)
        elif op == 'if':
            condition(node['condition'])
            effect(node['then'])
            if 'otherwise' in node:
                effect(node['otherwise'])
        elif op in ('choose', 'random'):
            target(node['options' if op == 'choose' else 'pool'])
            reads.add('player.choice' if op == 'choose' else 'rng.state')
            writes.add('selection.last_result' if op == 'choose' else 'rng.state')
        else:
            target(node['target'])
            if 'value' in node:
                value(node['value'])
            if op == 'damage':
                reads.add('target.defense')
                writes.add('target.damage')
            elif op == 'draw':
                reads.update({'player.deck', 'player.hand'})
                writes.update({'player.deck', 'player.hand'})
            elif op in ('move', 'retreat'):
                reads.add('target.zone')
                writes.add('target.zone')
            elif op == 'promote':
                reads.add('target.card_definition')
                writes.add('target.card_definition')
            elif op == 'modify':
                reads.add('stats.' + node['stat'])
                writes.add('stats.' + node['stat'])
                if node['duration']['kind'] != 'instant':
                    writes.add('scheduled_effects')
            elif op == 'emit':
                writes.add('event_queue')

    if 'condition' in document['trigger']:
        condition(document['trigger']['condition'])
    effect(document['effect'])
    return {'reads': sorted(reads), 'writes': sorted(writes)}
