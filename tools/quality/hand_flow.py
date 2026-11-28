"""Declared hand/resource microtrace, not KARDS combat or trigger simulation."""


def analyze(initial_hand, kredits, events):
    if type(initial_hand) is not int or initial_hand < 0 or type(kredits) is not int or kredits < 0:
        raise ValueError('Nonnegative integer hand/kredits required')
    hand = initial_hand; resources = kredits; trace = []; drawn = 0; spent_cards = 0; empty = 0
    batches = []
    for index, event in enumerate(events):
        kind = event.get('kind')
        if kind in ('draw', 'play', 'return_to_deck', 'discard'):
            count = event.get('count', 1)
            if type(count) is not int or count < 1: raise ValueError('Positive integer count required')
            if kind == 'draw':
                hand += count; drawn += count; batches.append(count)
            else:
                cost = event.get('cost', 0) if kind != 'play' else event.get('cost')
                if type(cost) is not int or cost < 0: raise ValueError('Play needs explicit cost')
                if hand < count or resources < cost: raise ValueError('Trace cannot spend unavailable hand/resources')
                hand -= count; resources -= cost; spent_cards += count
        elif kind == 'empty_check':
            empty += int(hand == 0)
        elif kind == 'gain_kredits':
            amount = event.get('amount')
            if type(amount) is not int or amount < 0: raise ValueError('Explicit resource gain required')
            resources += amount
        else: raise ValueError('Unknown hand-flow action')
        trace.append({'index':index,'kind':kind,'hand_after':hand,'kredits_after':resources,
                      'empty_condition':hand == 0})
    return {'initial_hand':initial_hand,'drawn_cards':drawn,'draw_batches':batches,
            'spent_hand_cards':spent_cards,'ending_hand':hand,'ending_kredits':resources,
            'successful_declared_empty_checks':empty,'trace':trace,
            'draw_and_empty_compatible_in_trace':drawn > 0 and empty > 0,
            'scope':'Declared aggregate hand/resource feasibility only; draw deck exhaustion, hand cap, board space, timing, actual card effects and combat are not simulated'}
