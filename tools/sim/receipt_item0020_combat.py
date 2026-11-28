"""Reproducible PLAYER-044/046 combat timing receipt."""
import json
from pathlib import Path

from actions import Actions
from combat import Combat
from effect_lang import compile_effect
from facts import CardFacts
from scenario import build_state

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'artifacts/sim/item0020-combat-timing-20261011.json'


def run():
    facts = CardFacts()
    shock_input = {'self': {'cp': 20, 'support': ['102nd_rifles']},
                   'opp': {'support': ['mito_regiment', 'mito_regiment']}}
    gs = build_state(facts, shock_input)
    actions = Actions(gs)
    attacker = gs.players['self'].units_on_board()[0]
    attacker.granted_keywords.update({'shock', 'fury'})
    target1, target2 = gs.players['opp'].units_on_board()
    first = Combat(actions).attack('self', attacker, target=target1)
    after_first = {'shock_effective': 'shock' in facts.effective_attributes(attacker),
                   'actions_used': attacker.action_used}
    grant = compile_effect('使其获得冲击。')['run'](actions, 'self', target=attacker)
    second = Combat(actions).attack('self', attacker, target=target2)
    shock_log = list(gs.log)

    ambush_input = {'self': {'cp': 20, 'support': ['102nd_rifles']},
                    'opp': {'support': ['mito_regiment']}}
    ags = build_state(facts, ambush_input)
    aa = Actions(ags)
    au = ags.players['self'].units_on_board()[0]
    at = ags.players['opp'].units_on_board()[0]
    at.granted_keywords.add('ambush')
    ambush = Combat(aa).attack('self', au, target=at)
    checks = {'first_shock_exempted': first.get('shock') and first['counter'] == 0,
              'shock_consumed': not after_first['shock_effective'],
              'regrant_succeeded': grant['ok'],
              'second_shock_exempted': second.get('shock') and second['counter'] == 0,
              'no_extra_action': after_first['actions_used'] == 1 and attacker.action_used == 2,
              'ambush_killed_before_attack_damage': (
                  au.zone == 'discard' and at.damage == 0 and
                  ambush.get('attack_damage_cancelled_by_ambush') is True)}
    report = {'item': 'ITEM-0020', 'sources': ['PLAYER-044', 'PLAYER-046',
              'data/mechanics/用户游戏词条规则-2026-10-04.md'],
              'shock': {'initial': shock_input, 'first': first, 'after_first': after_first,
                        'grant': grant, 'second': second, 'event_log': shock_log},
              'ambush': {'initial': ambush_input, 'result': ambush,
                         'attacker_zone': au.zone, 'target_damage': at.damage,
                         'event_log': ags.log},
              'checks': checks, 'result': 'PASS' if all(checks.values()) else 'FAIL'}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n',
                      encoding='utf-8')
    print(json.dumps({'result': report['result'], 'checks': checks,
                      'path': str(OUTPUT.relative_to(ROOT))}, ensure_ascii=False))
    return 0 if report['result'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(run())
