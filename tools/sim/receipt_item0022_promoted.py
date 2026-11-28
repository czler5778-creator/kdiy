"""Four explicit promoted contracts: actual positive, negative, boundary and replay data."""
import json
from pathlib import Path

from actions import Actions
from facts import CardFacts
from item0022_semantic_map import OUTPUT, PROMOTED, build_map, sha
from promotion import Promotion
from scenario import build_state
from deck import Deck
from randomness import Rng
from run_suites import source_hash
from item0022_semantic_map import ROOT


def snapshot(gs):
    return {side: {'hq': p.hq, 'cp': p.command_points,
                   'hand': [i.card_id for i in p.hand], 'deck': [i.card_id for i in p.deck],
                   'discard': [i.card_id for i in p.discard],
                   'support': [i.card_id if i else None for i in p.support]}
            for side, p in gs.players.items()}


def scenario(facts, bases, owner, hand=0):
    spec = {side: {'support': bases if side == owner else ['104th_infantry_regiment'],
                   'deck': ['production_order'] * 6, 'hand': ['production_order'] * (hand if side == owner else 0),
                   'cp': 3, 'slots': 3} for side in ('self', 'opp')}
    gs = build_state(facts, spec)
    gs.effect_rng = Rng(22)
    actions = Actions(gs)
    actions.deck = Deck(gs, None, seed=22)
    gs._draw_deck = actions.deck
    return gs, spec


def run(output=OUTPUT):
    mapping = build_map()
    initial_hash = source_hash(ROOT)
    facts = CardFacts()
    cases = []
    for cid, (base, text, operation, value) in PROMOTED.items():
        for owner in ('self', 'opp'):
            runs = []
            for replay in range(2):
                gs, spec = scenario(facts, [base], owner)
                before = snapshot(gs)
                inst = gs.players[owner].support[0]
                result = Promotion(gs).promote(inst)
                after = snapshot(gs)
                enemy = 'opp' if owner == 'self' else 'self'
                assert result['ok'] and inst.card_id == cid
                if operation == 'draw':
                    assert len(after[owner]['hand']) == 2 and len(after[owner]['deck']) == 4
                elif operation == 'cp':
                    assert after[owner]['cp'] == 5 and after[enemy]['cp'] == 3
                else:
                    assert after[enemy]['hq'] == 17 and after[owner]['hq'] == 20
                log = list(gs.log)
                repeat = Promotion(gs).promote(inst)
                assert not repeat['ok'] and snapshot(gs) == after and list(gs.log) == log
                runs.append({'input': spec, 'before': before, 'result': result,
                             'after': after, 'log': log, 'negative_repeat': repeat})
            assert runs[0] == runs[1], 'same seed replay differs'
            # A printed promoted effect does NOT run when deploying that veteran directly.
            direct = build_state(facts, {owner: {'hand': [cid], 'deck': ['production_order'] * 6, 'cp': 12, 'slots': 12}})
            direct.active = owner
            actions = Actions(direct)
            deployment = actions.deploy(owner, direct.players[owner].hand[0])
            assert deployment['ok']
            assert not getattr(direct, 'promotion_triggers', [])
            assert len(direct.players[owner].hand) == 0 and len(direct.players[owner].deck) == 6
            assert direct.players['opp' if owner == 'self' else 'self'].hq == 20
            cases.append({'card_id': cid, 'source_text': text, 'owner': owner,
                          'direct_deploy': {'result': {k: deployment[k] for k in ('ok', 'cost', 'index')},
                                            'event': {'kind': deployment['event'].kind,
                                                      'side': deployment['event'].side,
                                                      'source': deployment['event'].inst.inst},
                                            'after': snapshot(direct),
                                            'promoted_triggers': list(getattr(direct, 'promotion_triggers', []))},
                          'seed': 22, 'replay_equal': True, **runs[0]})
        gs, spec = scenario(facts, [base], 'self', hand=8 if operation == 'draw' else 0)
        if operation == 'cp':
            gs.players['self'].command_points = 0
            spec['self']['cp'] = 0
        if operation == 'damage':
            gs.players['opp'].hq = 2
        before = snapshot(gs)
        result = Promotion(gs).promote(gs.players['self'].support[0])
        after = snapshot(gs)
        assert result['ok']
        if operation == 'draw':
            assert len(after['self']['hand']) == 9 and len(after['self']['discard']) == 1
        elif operation == 'cp':
            assert after['self']['cp'] == 2
        else:
            assert after['opp']['hq'] <= 0
        cases.append({'card_id': cid, 'source_text': text, 'kind': 'boundary',
                      'input': spec, 'before': before, 'result': result, 'after': after,
                      'log': list(gs.log)})
    cross_runs = []
    for replay in range(2):
        gs, spec = scenario(facts, ['12th_guards_mechanised', '64_panzergrenadier'], 'self', hand=8)
        before = snapshot(gs)
        results = [Promotion(gs).promote(inst) for inst in list(gs.players['self'].support) if inst]
        after = snapshot(gs)
        assert all(r['ok'] for r in results)
        assert len(after['self']['hand']) == 9 and len(after['self']['discard']) == 1 and after['self']['cp'] == 5
        assert [r['card_id'] for r in gs.promotion_triggers] == ['12th_guards_mechanised_vet', '64_panzergrenadier_vet']
        cross_runs.append({'input': spec, 'before': before, 'results': results, 'after': after,
                           'log': list(gs.log)})
    assert cross_runs[0] == cross_runs[1]
    assert source_hash(ROOT) == initial_hash, 'source changed during execution'
    payload = {'item': 'ITEM-0022', 'inputs_sha256': mapping['inputs_sha256'],
               'sim_source_sha256': initial_hash,
               'code_sha256': {Path(__file__).name: sha(__file__)},
               'cards': list(PROMOTED), 'cases': cases, 'cross_card': cross_runs[0],
               'counts': {'positive_owner_cases': 8, 'negative_repeat_cases': 8,
                          'boundary_cases': 4, 'cross_card_cases': 1,
                          'same_seed_replays': 9, 'direct_deploy_negative_cases': 8},
               'passed': True, 'scope': 'four promoted sentences, not whole cards; simulator execution'}
    if output is not None:
        output = Path(output)
        output.mkdir(parents=True, exist_ok=True)
        (output / 'promoted-receipt.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return payload


if __name__ == '__main__':
    print(json.dumps(run()['counts'], ensure_ascii=False))
