"""Deck radar: nine fixed axes, each scored 0–4 by counting cards — no weights, no win rate.

Every axis states its counting rule (`anchor`), the cards that earned the points (`contributions`)
and what would falsify the reading (`counterexample`), so the picture can be rebuilt by hand.
The same function serves 解析卡组 / 换卡前·后 (two radar objects) / 生成卡组, and the before/after
caller diffs them per axis.
"""
from collections import Counter

ROLE_ORDER = ('removal', 'denial', 'draw', 'generation', 'ramp', 'buff')
UNIT_TYPES = {'infantry', 'tank', 'artillery', 'fighter', 'bomber'}
AXES = ('启动可靠性', '资源续航', '威胁处理', '资源压制', '抗干扰与恢复',
        '终结与场面压力', '曲线与前期动作', '核心独立性', '约束与预算灵活度')
LEVEL_LABELS = {0: '无依据', 1: '薄弱', 2: '可用', 3: '良好', 4: '充足'}


# 档位表可配置；默认值就是原实现的固定阈值 2/4/6/9，改配置不改默认行为。
LEVEL_TIERS = (2, 4, 6, 9)
# 抗干扰与恢复用的是另一张计数表（可用轴数 1/2/3/4），单独列出以便一并核对敏感性。
RESILIENCE_TIERS = (1, 2, 3, 4)
# 走 LEVEL_TIERS 的四轴；抗干扰走 RESILIENCE_TIERS；其余四轴是结构判定，不经过计数档位。
LEVEL_TIER_AXES = ('资源续航', '威胁处理', '资源压制', '终结与场面压力')
RESILIENCE_TIER_AXES = ('抗干扰与恢复',)
STRUCTURAL_AXES = ('启动可靠性', '曲线与前期动作', '核心独立性', '约束与预算灵活度')
# 单档位敏感性扫描：每个档位单独 ±1、±2。
SWEEP_DELTAS = (-2, -1, 1, 2)


def _level(copies, tiers=None):
    """Map a copy count onto 0–4 with fixed thresholds (None = LEVEL_TIERS)."""
    tiers = LEVEL_TIERS if tiers is None else tiers
    score = 0
    for threshold in tiers:
        if copies >= threshold:
            score += 1
    return score


def _count_anchor(tiers):
    """Anchor sentence for one tier table; the default table reproduces the original wording."""
    return ('副本数 ' + '／'.join(str(t) for t in tiers) + ' 张对应 '
            + '／'.join(str(i) for i in range(1, len(tiers) + 1)) + ' 级（固定档位，不是一个加权分）')


COUNT_ANCHOR = _count_anchor(LEVEL_TIERS)


def _evidence(cards, ids, cards_by_id, limit=4):
    seen = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    rows = sorted((cards_by_id[i] for i in seen if i in cards_by_id), key=lambda c: (-c['count'], c['name']))
    return [c['name'] + '×' + str(c['count']) for c in rows[:limit]]


def _axis(name, score, anchor, counterexample, contributions):
    score = max(0, min(4, int(score)))
    return {'axis': name, 'score': score, 'level': LEVEL_LABELS[score], 'anchor': anchor,
            'counterexample': counterexample, 'contributions': contributions}


def _count_axes(counts, cards_by_id, roles, facts, strategy):
    """Raw counts behind the five tier-driven axes, plus the ids two of them cite as evidence.

    Kept separate from `radar` so the sensitivity sweep can re-level raw counts without rebuilding
    a whole reading; `radar` passes the same precomputed pieces in, so both paths share one rule.
    """
    role_copies = {role: sum(counts[i] for i in cards_by_id if role in roles[i]) for role in ROLE_ORDER}
    from deck_methods import compute_roles
    pressure_copies = 0
    pressure_ids = []
    for i, fact in facts.items():
        card_roles = compute_roles([{**fact, 'count': counts[i]}], Counter(), Counter())
        high_attack = fact['type'] in UNIT_TYPES and type(fact['attack']) is int and fact['attack'] >= 5
        hq_damage = '敌方总部' in (fact['effect'] or '')
        if high_attack or hq_damage or bool(card_roles.get('pressure')):
            pressure_ids.append(i)
            pressure_copies += counts[i]
    other_axes = [a for a in (strategy.get('axes') or []) if a.get('name') != strategy.get('main_axis')]
    usable_other = [a for a in other_axes if a.get('pair_count')]
    raw = {
        '资源续航': role_copies['draw'] + role_copies['generation'] + role_copies['ramp'],
        '威胁处理': role_copies['removal'],
        '资源压制': role_copies['denial'],
        '终结与场面压力': pressure_copies,
        '抗干扰与恢复': len(usable_other) + (1 if strategy.get('main_axis') != '未识别' else 0),
    }
    return raw, pressure_ids, usable_other


def tier_inputs(catalog, deck, mode='standard', strategy=None):
    """The raw counts the two tier tables turn into levels, keyed by axis name."""
    counts = Counter({e['card_id']: e['count'] for e in deck['cards']})
    cards_by_id = {i: {**catalog.cards[i], 'count': n} for i, n in counts.items()}
    facts = {i: catalog.official_details(i) for i in counts}
    from understanding import _roles
    roles = _roles(cards_by_id)
    if strategy is None:
        from understanding import analyze
        strategy = analyze(catalog, deck, mode, '')['strategy']
    return _count_axes(counts, cards_by_id, roles, facts, strategy)[0]


def threshold_sensitivity(catalog, decks, deltas=SWEEP_DELTAS, mode='standard'):
    """How far the nine-axis reading moves when one tier threshold is moved at a time.

    `decks` is a list of {'name', 'deck', 'strategy'?}. One tier of one table is shifted per sweep
    (default ±1/±2); every tier-driven axis is re-levelled from its raw count and any 0–4 level
    change is reported as a flip. No weights, no notion of a "better" threshold — dependency only.
    """
    prepared = []
    for row in decks:
        strategy = row.get('strategy')
        if strategy is None:
            from understanding import analyze
            strategy = analyze(catalog, row['deck'], mode, '')['strategy']
        reading = radar(catalog, row['deck'], mode, strategy, row['name'])
        counts = Counter({e['card_id']: e['count'] for e in row['deck']['cards']})
        cards_by_id = {i: {**catalog.cards[i], 'count': n} for i, n in counts.items()}
        facts = {i: catalog.official_details(i) for i in counts}
        from understanding import _roles
        roles = _roles(cards_by_id)
        raw = _count_axes(counts, cards_by_id, roles, facts, strategy)[0]
        prepared.append({'name': row['name'], 'baseline': {a['axis']: a['score'] for a in reading['axes']},
                         'raw': raw})
    tables = ((('LEVEL_TIERS', LEVEL_TIERS, LEVEL_TIER_AXES),
               ('RESILIENCE_TIERS', RESILIENCE_TIERS, RESILIENCE_TIER_AXES)))
    sweeps = []
    for table_name, table, axes in tables:
        for index in range(len(table)):
            for delta in deltas:
                moved = list(table)
                moved[index] = table[index] + delta
                flips = []
                for item in prepared:
                    for axis in axes:
                        before = item['baseline'][axis]
                        after = _level(item['raw'][axis], tuple(moved))
                        if after != before:
                            flips.append({'deck': item['name'], 'axis': axis, 'before': before,
                                          'after': after, 'copies': item['raw'][axis]})
                sweeps.append({'tier_table': table_name, 'tier_index': index, 'value': table[index],
                               'delta': delta, 'tiers': moved, 'flips': flips, 'flip_count': len(flips),
                               'monotonic': all(moved[i] < moved[i + 1] for i in range(len(moved) - 1))})
    stability = {}
    for sweep in sweeps:
        key = '%s[%d]=%d' % (sweep['tier_table'], sweep['tier_index'], sweep['value'])
        row = stability.setdefault(key, {'tier_table': sweep['tier_table'], 'tier_index': sweep['tier_index'],
                                         'default_value': sweep['value'], 'flips_by_delta': {},
                                         'flips_by_axis': {}, 'affected_decks': [],
                                         'monotonic_flips': 0, 'non_monotonic_deltas': []})
        row['flips_by_delta']['%+d' % sweep['delta']] = sweep['flip_count']
        if sweep['monotonic']:
            row['monotonic_flips'] += sweep['flip_count']
        elif '%+d' % sweep['delta'] not in row['non_monotonic_deltas']:
            row['non_monotonic_deltas'].append('%+d' % sweep['delta'])
        for flip in sweep['flips']:
            row['flips_by_axis'][flip['axis']] = row['flips_by_axis'].get(flip['axis'], 0) + 1
            if flip['deck'] not in row['affected_decks']:
                row['affected_decks'].append(flip['deck'])
    for row in stability.values():
        row['total_flips'] = sum(row['flips_by_delta'].values())
        row['affected_deck_count'] = len(row['affected_decks'])
    return {'tier_tables': {'LEVEL_TIERS': list(LEVEL_TIERS), 'RESILIENCE_TIERS': list(RESILIENCE_TIERS)},
            'tier_axes': {'LEVEL_TIERS': list(LEVEL_TIER_AXES), 'RESILIENCE_TIERS': list(RESILIENCE_TIER_AXES)},
            'structural_axes': list(STRUCTURAL_AXES), 'deltas': list(deltas),
            'baseline': {item['name']: item['baseline'] for item in prepared},
            'raw_counts': {item['name']: item['raw'] for item in prepared},
            'sweeps': sweeps, 'stability': stability}


def radar(catalog, deck, mode='standard', strategy=None, label='', tiers=None, resilience_tiers=None):
    """Nine-axis reading of one deck. `strategy` is analyze()'s plan when already computed.

    `tiers` / `resilience_tiers` override the tier tables (default: LEVEL_TIERS / RESILIENCE_TIERS).
    """
    tiers = tuple(LEVEL_TIERS if tiers is None else tiers)
    resilience_tiers = tuple(RESILIENCE_TIERS if resilience_tiers is None else resilience_tiers)
    count_anchor = _count_anchor(tiers)
    counts = Counter({e['card_id']: e['count'] for e in deck['cards']})
    cards_by_id = {i: {**catalog.cards[i], 'count': n} for i, n in counts.items()}
    facts = {i: catalog.official_details(i) for i in counts}
    from understanding import _roles
    roles = _roles(cards_by_id)
    role_ids = {role: [i for i in cards_by_id if role in roles[i]] for role in ROLE_ORDER}
    if strategy is None:
        from understanding import analyze
        strategy = analyze(catalog, deck, mode, '')['strategy']
    facets = strategy.get('multi_facet') or {}
    plan = strategy
    curve = Counter()
    for i, n in counts.items():
        curve[facts[i]['cost']] += n
    cheap = sum(n for cost, n in curve.items() if type(cost) is int and cost <= 2)
    expensive = sum(n for cost, n in curve.items() if type(cost) is int and cost >= 5)
    # 受档位表影响的五轴共用一次计数（终结与场面压力按原文识别：总部伤害／高攻单位／压制类指令）。
    raw, pressure_ids, usable_other = _count_axes(counts, cards_by_id, roles, facts, strategy)
    # 曲线与前期动作：0–1 费有牌，且没有单一费用堆叠。
    cheapest = min((cost for cost in curve if type(cost) is int), default=None)
    early = curve.get(0, 0) + curve.get(1, 0) + curve.get(2, 0)
    pile = max((n for cost, n in curve.items() if type(cost) is int), default=0)
    curve_score = 0
    if cheapest is not None and cheapest <= 1:
        curve_score += 1
    if early >= 8:
        curve_score += 1
    if early >= 14:
        curve_score += 1
    if pile <= 12:
        curve_score += 1
    if pile <= 8:
        curve_score += 1
    # 抗干扰：主轴之外还识别到几条轴，且这些轴不全是单侧（计数表见 RESILIENCE_TIERS）。
    resilience = _level(raw['抗干扰与恢复'], tiers=resilience_tiers)
    resilience_anchor = ('主轴之外可用的轴数（含主轴本身）：' + '／'.join(str(t) for t in resilience_tiers)
                         + ' 条对应 ' + '／'.join(str(i) for i in range(1, len(resilience_tiers) + 1)))
    # 约束与预算灵活度：盟国、预备卡、精英数量、以及收藏/预算约束是否给出。
    elite = sum(counts[i] for i, fact in facts.items() if fact['rarity'] == 'Elite')
    reserved = sum(counts[i] for i, fact in facts.items() if fact['reserved'])
    flexibility = 4
    if deck.get('ally') is None:
        flexibility -= 0  # 纯主国不扣分：不强迫填盟国
    if reserved and mode != 'classic':
        flexibility -= 1
    if elite >= 3:
        flexibility -= 1
    if elite >= 5:
        flexibility -= 1
    flexibility = max(0, min(4, flexibility))
    from understanding import axis_members
    axis_rows = strategy.get('axes') or []
    main_id = strategy.get('main_axis_id')
    main_axis = (next((a for a in axis_rows if main_id and a.get('id') == main_id), None)
                 or next((a for a in axis_rows if a.get('name') == plan.get('main_axis')), None))
    main_sources, main_payoffs = axis_members(main_axis) if main_axis else ([], [])
    source_copies = sum(counts[i] for i in main_sources if i in counts)
    payoff_copies = sum(counts[i] for i in main_payoffs if i in counts)
    # 启动可靠性按结构分层：轴存在 → 有收益端 → 两侧都有 → 另有可用辅助轴。
    startup_score = 0
    if plan.get('main_axis') and plan['main_axis'] != '未识别':
        startup_score = 1
        if main_payoffs:
            startup_score = 2
        if main_sources and main_payoffs:
            startup_score = 3
        if startup_score >= 3 and any(a.get('pair_count') for a in (strategy.get('axes') or [])
                                      if a.get('name') != plan.get('main_axis')):
            startup_score = 4
    axes = [
        _axis('启动可靠性', startup_score,
              '主轴识别到 1 层=轴存在；2 层=有收益端；3 层=来源与收益都有；4 层=另有可用辅助轴',
              '来源或收益被对手处理、或同一张牌要同时充当两侧时，等级不成立',
              ([plan.get('main_axis') or '未识别'] +
               [f'来源{source_copies}张', f'收益{payoff_copies}张'] +
               _evidence(cards_by_id, main_sources + main_payoffs, cards_by_id, limit=3))),
        _axis('资源续航', _level(raw['资源续航'], tiers),
              '补牌／生成／跳费类文字副本数：' + count_anchor,
              '补牌到手但当回合卸不掉、或费用不足时，"有来源"不等于可用资源',
              _evidence(cards_by_id, (role_ids['draw'] + role_ids['generation'] + role_ids['ramp']), cards_by_id)),
        _axis('威胁处理', _level(raw['威胁处理'], tiers),
              '消灭／对单位伤害／撤退／抑制／回手类文字副本数：' + count_anchor,
              '回手与抑制只买到时间：对手可重打或到期恢复时，威胁仍在',
              _evidence(cards_by_id, role_ids['removal'], cards_by_id)),
        _axis('资源压制', _level(raw['资源压制'], tiers),
              '弃牌／阻止抽牌／阻止加槽／回手让对方重付费用类副本数：' + count_anchor,
              '对手手牌已满或费用充裕时，压制收益下降；压制不能替代处理威胁',
              _evidence(cards_by_id, role_ids['denial'], cards_by_id)),
        _axis('抗干扰与恢复', resilience,
              resilience_anchor,
              '多轴争用同一手牌或行动费时，"多轴"反而是负担',
              [a.get('name') for a in usable_other[:4]]),
        _axis('终结与场面压力', _level(raw['终结与场面压力'], tiers),
              '可对敌方总部造成伤害、或基础攻击力≥5 的单位／指令副本数：' + count_anchor,
              '高攻与总部伤害不等于已证明斩杀；需要前提条件与对手干扰后的核算',
              _evidence(cards_by_id, pressure_ids, cards_by_id)),
        _axis('曲线与前期动作', curve_score,
              '0–1 费有牌 +1；2 费及以下 ≥8 张 +1、≥14 张 +1；最大单费堆叠 ≤12 张 +1、≤8 张 +1',
              '曲线只是线索：费用结构合理不代表打法能运转，也不保证上手',
              [f'{cost}费×{n}' for cost, n in sorted(curve.items(), key=lambda kv: (type(kv[0]) is not int, kv[0]))
               if type(cost) is int and cost <= 3][:4]),
        _axis('核心独立性',
              4 if (main_sources and main_payoffs) else (2 if (main_sources or main_payoffs) else 0),
              '主轴来源与收益齐备=4；只有一侧=2；主轴未识别或两侧都没有=0',
              '主轴齐备也可能被单张关键牌绑定；此处只看两侧是否存在，不计算上手概率',
              ([f'来源{source_copies}张', f'收益{payoff_copies}张'] +
               (['两侧齐备'] if (main_sources and main_payoffs) else
                (['只有一侧'] if (main_sources or main_payoffs) else ['两侧都未识别'])))),
        _axis('约束与预算灵活度', flexibility,
              '基础 4；含标准模式不可用的预备卡 −1；精英 ≥3 张 −1、≥5 张再 −1（纯主国不扣分）',
              '这是合法性／预算视角，不是强度：扣分只说明构筑选择余地更小',
              [f'精英{elite}张', f'预备{reserved}张', '盟国' + (deck.get('ally') or '无')]),
    ]
    return {'schema_version': 1, 'kind': 'deck_radar', 'label': label or (plan.get('label') or ''),
            'mode': mode, 'game_version': catalog.profile['game_version'], 'release_id': catalog.release_id,
            'scale': {'min': 0, 'max': 4, 'labels': LEVEL_LABELS},
            'axes': axes, 'curve': {str(k): v for k, v in sorted(curve.items(), key=lambda kv: str(kv[0]))},
            'scope': '九轴按固定计数规则打分（无权重、无总分），同一副牌同样输入得到同样读数；'
                     '分数反映"识别到的量"，不是强度、不是胜率，也不含对手与实战信息'}


def attach(catalog, report, deck, mode='standard', strategy=None, before=None, label='', before_label='调整前'):
    """Put the radar (and, when a previous deck is given, the before/after diff) on a value report.

    All three chains (解析卡组／换卡／生成卡组) share value_report, so one attachment point keeps the
    picture identical everywhere instead of each page computing its own.
    """
    if not isinstance(report, dict) or not isinstance(deck, dict):
        return report
    report['radar'] = radar(catalog, deck, mode, strategy, label)
    if isinstance(before, dict):
        report['radar_before'] = radar(catalog, before, mode, label=before_label)
        report['radar_comparison'] = compare(report['radar_before'], report['radar'])
    return report


def compare(before, after):
    """Per-axis before/after for a modification; the caller draws both on one radar."""
    if not before or not after:
        return None
    old = {row['axis']: row for row in before['axes']}
    new = {row['axis']: row for row in after['axes']}
    rows = []
    for name in AXES:
        if name not in old or name not in new:
            continue
        delta = new[name]['score'] - old[name]['score']
        rows.append({'axis': name, 'before': old[name]['score'], 'after': new[name]['score'], 'delta': delta,
                     'direction': ('上升' if delta > 0 else '下降' if delta < 0 else '不变'),
                     'before_level': old[name]['level'], 'after_level': new[name]['level']})
    return {'axes': rows,
            'risen': [r['axis'] for r in rows if r['delta'] > 0],
            'fallen': [r['axis'] for r in rows if r['delta'] < 0],
            'unchanged': [r['axis'] for r in rows if r['delta'] == 0],
            'scope': '逐轴前后对照；上升/下降只说明识别到的量变化，不证明策略变强或胜率变化'}
