"""把所有者投喂过的卡组转成**知识型学习案例**（思路／轴／条件／缺口），而不是牌表模板。

产物（都在仓库内，可审阅）：
  data/quality/knowledge-cases/*.json   每条案例一个文件（含 code 便于复核，但 AI 侧以 strategy 为准）
  data/quality/knowledge-cases/package.json  可被 /api/learning/import 或 learning.import_package 直接导入

知识字段映射（learning.normalize 允许的字段）：
  summary       原型标签＋机制主轴＋主要轴（一句话思路）
  resource_plan 资源与曲线：费段分布、跳费/回指挥点来源
  win_condition 终结方式：组合腿/OTK 引擎/高费质量/打脸
  opening       起手与前期：低费铺场、启动件
  pitfalls      缺口与失效条件：解场/断牌/依赖配对/被移除
  axes          每条真实轴：name/role/conditions/notes/sources/payoffs/card_ids
运行：python -X utf8 tools/mvp/knowledge_cases.py --write
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
for sub in ('mvp', 'deck_rules', 'provenance'):
    sys.path.insert(0, str(ROOT / 'tools' / sub))

from engine import Catalog, validate  # noqa: E402

DECKS = [
    # 所有者校准卡组（11 套，来自 owner-deck-audit）
    # 所有者 2026-10-11 替换牌表；保留案例名以维持原确定性 ID 与历史关联。
    ('日波自炸', '%%38|5ChHjQp2tCzq;5B5Z6w6xpetFzw;p1p6zizpzs;pc'),
    ('英美米色团', None), ('日澳', None), ('英澳抽奖', None), ('美澳空手', None),
    ('美英铺场小跳', None), ('德芬车', None), ('德苏老兵', None), ('苏澳控', None), ('弹药苏', None),
    ('美英跳', None),
    # 所有者后续投喂（6 套）
    ('德英断', '%%12|2L2N2Q3b3n3X3Y4zeYgUhDianwq9qYtgu0;0l3h3joPtWvhw8;;mUoX'),
    ('德意控制', '%%17|2L2Z353b3d3n3N3O3X4zfVgUi8ianwoKoPoTp0tgu0;3ficjMmToXoYtsvhwK;;'),
    ('日德剃头', '%%31|3X5x646Brkznzv;E7EamaqDvhx3z9zd;3fg3tKzs;7a'),
    ('德法控制', '%%16|2L2Q3N3n3Y4f4zgUhaialNnDnwq9tgu0vcvgwJwLz6;2h2i2l2p3f3joPrTvh;;'),
    ('美法高油', '%%56|bCbEcPDBdkfGgJoaoctYv6vXvYyv;2lofpCpDq4q6r6rT;bPczo7;'),
    ('德美大跳', '%%15|2L2Q31343b3k3Y4o4zcqeYgLgUiajKnDnsoKqftgu0;djj1nwoPqdqe;bKmI;'),
    # 样本
    ('苏英弹药', '%%42|8CjWppqTqYt3tmwqyXz5;1ViSw8wtwwzC;1Hwoxm;9tDR'),
    ('德日移除', '%%13|3N3X4s4zeYmaoKqfqlvgwHwXxr;3fE7Eai8qDtGtsvhwAwJwNx8zd;;'),
    ('虎王 OTK', '%%1a|2Z3NE1eYjKxr;3fDJwBzdzx;4puxwKxpza;xXy9'),
    # 所有者 2026-10-06 给的"别4 OTK"（日意）：别-4"友方部署单位时本单位撤退"＋金泽联队
    # "单位不因消灭离开战场时，对敌方总部造成 2 点伤害"，配监视/海军步兵第3旅/机动防御产出部署源。
    ('别4 OTK', '%%43|frmwqDx8;7S85o2wozm;7Wg5zC;5B7Hu4uz'),
]


def load_decks(catalog):
    audit_path = ROOT / 'artifacts/item-0015/owner-deck-audit.json'
    audit = {}
    if audit_path.exists():
        for row in json.loads(audit_path.read_text(encoding='utf-8'))['decks']:
            audit[row['name']] = row['deck']
    out = []
    for name, code in DECKS:
        deck = audit.get(name) if code is None else catalog.parse(code)
        if deck is None:
            print('  跳过（找不到卡组）：', name)
            continue
        out.append((name, deck, catalog.export(deck)))
    return out


def axis_rows(catalog, result, counts):
    """把真实轴转成学习案例的 axes 结构（只引用本卡组内的官方卡 ID）。"""
    rows = []
    for axis in result['axes']:
        eid = lambda row: row if isinstance(row, str) else row['card_id']
        sources = [eid(r) for r in (axis.get('support') or []) if eid(r)]
        payoffs = [eid(r) for r in (axis.get('core') or []) if eid(r)]
        if not (sources or payoffs):
            continue
        role = 'main' if axis['name'] == (result['strategy'].get('real_mechanic_main_axis') or '') else 'auxiliary'
        conditions = []
        if axis.get('intent'):
            conditions.append('意图：%s' % axis['intent'])
        if axis.get('pair_count'):
            conditions.append('配对 %d 条' % axis['pair_count'])
        payoff_copies = sum(counts.get(i, 0) for i in payoffs)
        source_copies = sum(counts.get(i, 0) for i in sources)
        conditions.append('收益端 %d 张/%d 副本，来源端 %d 张/%d 副本'
                          % (len(payoffs), payoff_copies, len(sources), source_copies))
        rows.append({'name': axis['name'], 'role': role,
                     'conditions': '；'.join(conditions) or '未记录条件',
                     'notes': '来源：%s；收益：%s'
                              % ('、'.join(catalog.cards[i]['name'] for i in sources[:4]) or '—',
                                 '、'.join(catalog.cards[i]['name'] for i in payoffs[:4]) or '—'),
                     'sources': sources, 'payoffs': payoffs, 'card_ids': []})
    return rows[:16]


def knowledge(catalog, name, deck, result):
    """从分析结果提炼"知识"：思路、资源、终结、起手、失效条件。"""
    strategy = result['strategy']
    arche = strategy.get('archetype') or {}
    values = arche.get('values') or {}
    counts = {e['card_id']: e['count'] for e in deck['cards']}
    label = strategy.get('main_axis_label') or '未判定'
    mechanic = strategy.get('real_mechanic_main_axis') or strategy.get('main_axis') or '未判定'
    ranked = [(x['axis'], x['score'], x.get('via')) for x in arche.get('ranked') or []]
    sub = arche.get('sub_axes') or {}
    combo = arche.get('removal_combo') or {}
    guard = arche.get('guard_combo') or {}
    otk = arche.get('otk_engine') or {}

    summary = ('打法原型＝%s；机制主轴＝%s。' % (label, mechanic))
    if ranked:
        summary += '原型判定：%s。' % '；'.join('%s %.2f%s' % (a, s, '（%s）' % v if v else '') for a, s, v in ranked)
    axes_named = '、'.join(a['name'] for a in result['axes'])
    summary += ' 轴结构：%s。' % (axes_named or '未识别')
    summary += (' 这条路线的可复用点：先建立%s，再靠%s兑现；'
                % ('、'.join(list(sub)[:2]) or '基础铺场', mechanic))
    summary += '批量出现的同类卡组（11 套校准＋8 套所有者样本）显示：轴名不能替代"来源→收益"的配对判断。'

    curve = {}
    for ident, n in counts.items():
        cost = catalog.cards[ident]['cost']
        if type(cost) is int:
            curve[cost] = curve.get(cost, 0) + n
    low = sum(v for c, v in curve.items() if c <= 2)
    mid = sum(v for c, v in curve.items() if 3 <= c <= 4)
    high = sum(v for c, v in curve.items() if c >= 5)
    resource = ('费用分布：≤2 费 %d 副本、3–4 费 %d 副本、≥5 费 %d 副本。' % (low, mid, high))
    resource += '跳费来源 %d 副本、补牌与生成 %d 副本、资源压制 %d 副本。' % (
        values.get('跳费', 0), values.get('补牌与生成', 0), values.get('资源压制', 0))
    resource += '资源要点：%s。' % ('先解决"启动件能不能到手上"，再谈上限' if values.get('跳费', 0) >= 6
                                 else '以中低费持续铺场维持节奏' if low >= 12 else '靠补牌维持手牌，避免空手')

    win = []
    # 双主轴（所有者 2026-10-06 对美法高油的裁定：「两个都重要」）：跳费轴与高油轴要**并列**写出来，
    # 不能只挑一个——一个是"怎么把资源提前"，一个是"资源怎么花出收益"。
    # 直接读 result['axes'] 的原始轴数据（配对条数与兑现端 ID 都在那里），不经过转换后的行。
    raw_axes = [a for a in (result.get('axes') or [])
                if any(token in a['name'] for token in ('跳费', '高油'))]
    if len(raw_axes) >= 2:
        def _id(row):
            return row if isinstance(row, str) else row.get('card_id')
        win.append('双主轴：%s' % '；'.join(
            '%s（配对 %s 条｜兑现 %s）' % (
                a['name'], a.get('pair_count') or 0,
                '、'.join(catalog.cards[_id(r)]['name'] for r in (a.get('core') or [])[:3]
                          if _id(r) in catalog.cards) or '—')
            for a in raw_axes))
    # 机制级引擎核验（所有者口述的多体互斥循环）：把前提与各张实际费用写进知识案例。
    engine = arche.get('engine_verify') or {}
    if engine.get('available'):
        win.append('机制核验：%s；时序：%s（%s）'
                   % (engine.get('verdict'), ' '.join(engine.get('sequence') or []),
                      engine.get('scope')))
    budget = arche.get('one_turn_budget') or {}
    if budget.get('start_cost'):
        sources = [r['card'] for r in (budget.get('cp_repeatable') or [])] or list(budget.get('cp_scaling') or [])
        win.append('一回合预算：启动成本 %s／一回合上限 %s%s（%s）'
                   % (budget['start_cost'], budget.get('cp_per_turn'),
                      '，一回合内有可重复指挥点来源 %s' % '、'.join(sources) if sources
                      else '，一回合内没有可重复来源',
                      budget.get('verdict')))
    if otk.get('available'):
        win.append('OTK 引擎：%s%s' % ('、'.join(otk.get('payoff_cards') or []),
                                      '（复制件 %s）' % '、'.join(otk.get('copiers') or []) if otk.get('copiers') else ''))
    # 部署循环（所有者 2026-10-06 给的"别4 OTK"）：每次部署都让循环件离场并触发离场收益，
    # 再用产出部署源的手段反复喂它——这是与 OTK 引擎并列的**另一条收束线**。
    loop = arche.get('deployment_loop') or {}
    if loop.get('available'):
        win.append('部署循环：%s（可重复：%s）＋ 产出部署源 %s（%d 副本）——每次部署触发一次离场收益'
                   % ('、'.join(loop.get('triggers') or []),
                      '、'.join(loop.get('repeatable') or []) or '—',
                      '、'.join(loop.get('enablers') or []), loop.get('demand') or 0))
    if combo.get('available'):
        win.append('移除收益组合：收益端 %s（%s 副本）＋手段 %s'
                   % ('、'.join(combo.get('payoffs_names') or []), combo.get('demand'),
                      '、'.join(combo.get('enablers_names') or [])))
    if guard.get('available'):
        win.append('守护收益组合：守护 %s 副本＋兑现牌 %s'
                   % (guard.get('guard_copies'), '、'.join(guard.get('payoffs') or [])))
    if values.get('高费质量', 0) >= 5:
        win.append('高费质量 %d 副本作为收束' % values['高费质量'])
    # 槽损失的缩放终结（所有者 2026-10-06 指出）：日波自炸的 1 费打点震洋特攻摩托艇
    # 「失去 1 个指挥点槽。对 1 个单位造成等同于本局对战友方失去的指挥点槽数 +1 的伤害」——
    # 主动牺牲自己的槽，再用失去的槽数换缩放收益；这是**第二条独立终结线**，不能只写"OTK 需要 X 同时到位"。
    # 来源＝主动失去**自己**的槽。(?<!敌方) 只排除"使敌方失去 1 个指挥点槽"这类对手向的牌；
    # 不能用"文本里含'敌方'"来排除——那会把"对敌方总部造成…的伤害"这类**收益卡**也一起排掉。
    slot_names = [i for i in counts
                  if re.search(r'(?<!敌方)失去 *\d+ *个指挥点槽',
                               catalog.cards[i].get('effect') or '')]
    slot_payoffs = [i for i in counts
                    if re.search(r'等同于本局对战友方失去的指挥点槽数|本局对战友方失去的指挥点槽数不小于',
                                 catalog.cards[i].get('effect') or '')]
    slot_engine = {'copies': sum(counts[i] for i in slot_names),
                   'sources': [catalog.cards[i]['name'] for i in slot_names],
                   'payoffs': [catalog.cards[i]['name'] for i in slot_payoffs]}
    if slot_names and slot_payoffs:
        win.append('槽损失缩放：主动牺牲 %d 副本指挥点槽，用**本局已失去的槽数**缩放收益——%s'
                   % (slot_engine['copies'], '、'.join(slot_engine['payoffs'])))
    if values.get('总部伤害', 0) >= 3:
        win.append('对总部伤害 %d 副本（打脸路线）' % values['总部伤害'])
    if not win:
        win.append('以%s为主轴维持优势，未识别到独立终结手段' % mechanic)
    win_condition = '；'.join(win) + '。'

    opening = ('起手优先：%s。' % ('低费铺场件（≤2 费 %d 副本）＋核心启动件' % low if low >= 10
                                 else '核心启动件与解场，避免卡手' if values.get('解场能力', 0) >= 8
                                 else '按对局选择铺场或解场起手'))
    # 数量/费用只作审阅事实；不能证明该牌是启动件或缺失后必须换路线。
    singles = [i for i, n in counts.items() if n == 1
               and (catalog.cards[i]['cost'] or 0) >= 3
               and type(catalog.official_details(i)['attack']) is int]
    if singles:
        opening += '3费及以上的单例单位（各1张，是否留牌或不可替代待审）：%s。' % '、'.join(
            list(dict.fromkeys(catalog.cards[i]['name'] for i in sorted(
                singles, key=lambda i: -(catalog.cards[i]['cost'] or 0))[:4])))
    opening += '前期目标：%s。' % ('建立场上数量以放大兑现牌的收益'
                                 if any(k.startswith('buff') or k.startswith('守护') for k in sub)
                                 or values.get('防守组件', 0) >= 10
                                 else '抢节奏并用增益换场面' if values.get('增益贴膜', 0) >= 10
                                 else '稳住场面，等资源到位')

    pitfalls = []
    # 最脆弱的配对：取每条轴里"来源端或收益端只有 1 张"的关系，点名卡牌——空泛的
    # "依赖特定组件"没有检查价值。
    fragile = []
    for axis in result['axes']:
        eid = lambda row: row if isinstance(row, str) else row['card_id']
        sources = [eid(r) for r in (axis.get('support') or [])]
        payoffs = [eid(r) for r in (axis.get('core') or [])]
        thin = [i for i in sources + payoffs if counts.get(i, 0) == 1]
        if len(sources) + len(payoffs) >= 3 and len(thin) >= 2:
            fragile.append((axis['name'], thin[:3]))
    if fragile:
        axis_name, thin = fragile[0]
        # 同一卡名可能有多个 ID（老兵形态），按**卡名**去重，否则会写出重复名字。
        thin_names = list(dict.fromkeys(catalog.cards[i]['name'] for i in thin))
        pitfalls.append('「%s」含单例件 %s（各1张）；是否不可替代、缺失是否影响路线待审，数量本身不足以判定'
                        % (axis_name, '、'.join(thin_names)))
    if values.get('解场能力', 0) <= 3:
        pitfalls.append('解场只有 %d 副本：对手站住大单位时缺少应对' % values.get('解场能力', 0))
    # 返场困难（所有者 2026-10-06 对德芬车的判断）：靠坦克/炮兵出伤但没有"移至前线时"这类前线收益，
    # 被清场后坦克打不到敌方总部、很难返场。判据＝坦克占比 ≥45% 且无前线收益。
    if values.get('坦克占比', 0) >= 0.45 and not values.get('前线收益'):
        label = strategy.get('main_axis_label') or ''
        heavy = any(token in label for token in ('跳费', '组合技', '控制'))
        pitfalls.append(
            ('返场困难：%d%% 的单位副本是坦克/炮兵，且没有"移至前线时/位于前线时"的前线收益——'
             '%s' % (round(100 * values.get('坦克占比', 0)),
                     '一旦关键大单位被解，重新组织攻势要再等一轮资源' if heavy else
                     '没有前线时坦克打不到敌方总部，被清场后只能等下一波')))
    if values.get('补牌与生成', 0) <= 6 and low <= 10:
        pitfalls.append('补牌仅 %d 副本：容易打空手牌' % values.get('补牌与生成', 0))
    if slot_engine['payoffs']:
        pitfalls.append('槽损失缩放线也吃资源：%s 要先把指挥点槽"垫"下去才有伤害，'
                        '前期牺牲槽会让启动更慢；对手抢先结束时这条线来不及成长'
                        % '、'.join(slot_engine['payoffs']))
    # 部署循环的脆弱点（别4 OTK）：循环件必须在场，且要有源源不断的部署源；被解或缺牌就断。
    if (arche.get('deployment_loop') or {}).get('available'):
        loop = arche['deployment_loop']
        pitfalls.append('部署循环要先站住 %s 才有收益，而且每次循环都要消耗一个部署源'
                        '（现有 %d 副本）——循环件被解、或部署源接不上，这条线立刻停'
                        % ('、'.join(loop.get('triggers') or []), loop.get('demand') or 0))
        if not loop.get('enablers'):
            pitfalls.append('没有任何"产出部署源"的手段，循环无法自行维持')
    if otk.get('available'):
        pitfalls.append('OTK 需要 %s%s 同时到位；任一被弃/被反制则斩杀线不在'
                        % ('、'.join(otk.get('payoff_cards') or []),
                           '＋%s' % '、'.join(otk.get('copiers') or []) if otk.get('copiers') else ''))
    if combo.get('available'):
        pitfalls.append('移除收益组合要求 %s 与让单位离场的手段并存，且收益端要真的离场'
                        % '、'.join(combo.get('payoffs_names') or []))
    if values.get('资源压制', 0) >= 6:
        pitfalls.append('断水手段多但自身也吃节奏：回手/弃牌换来的优势需要后续兑现')
    if not pitfalls:
        pitfalls.append('未识别到明显单点缺口；仍需按对局验证起手与发力窗口')
    if strategy.get('archetype', {}).get('real_axis_weak'):
        pitfalls.append('真实轴本身配对不足，主轴靠原型标签解释，需实战核对')
    pitfalls_text = '；'.join(pitfalls) + '。'

    goal = '%s：以%s为主轴' % (name, mechanic)
    if sub:
        goal += '，兼顾%s' % '、'.join(list(sub)[:2])
    strategy = {'summary': summary, 'resource_plan': resource, 'win_condition': win_condition,
                'opening': opening, 'pitfalls': pitfalls_text, 'corrections': '',
                'axes': axis_rows(catalog, result, counts)}
    # 已答复字段按具体牌表覆盖，换牌表时不得沿用旧人评。
    review_path = ROOT / 'data/quality/knowledge-owner-reviews.json'
    if review_path.exists():
        for review in json.loads(review_path.read_text(encoding='utf-8'))['reviews']:
            if review['name'] != name or catalog.export(catalog.parse(review['code'])) != catalog.export(deck):
                continue
            if review.get('goal'):
                goal = review['goal']
            for field, value in review['fields'].items():
                if field not in ('opening', 'pitfalls', 'win_condition', 'summary'):
                    raise ValueError('不支持的所有者审阅字段：' + field)
                strategy[field] = value
            for axis in strategy['axes']:
                override = review.get('axis_overrides', {}).get(axis['name'])
                if override:
                    if override.get('role') not in ('main', 'auxiliary', 'candidate'):
                        raise ValueError('不支持的审阅轴职责')
                    axis['role'] = override['role']
                    axis['notes'] += '；' + override['note']
            strategy['corrections'] += '%s：%s\n' % (review['source'], review['raw_answer'])
    return {'name': '思路案例·%s' % name, 'goal': goal, 'strategy': strategy}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true', help='写入 data/quality/knowledge-cases/')
    args = parser.parse_args()
    from understanding import analyze

    catalog = Catalog()
    out_dir = ROOT / 'data/quality/knowledge-cases'
    package = {'format': 'kards-learning-cases', 'schema_version': 1, 'data': {'schema_version': 1, 'cases': []}}
    written, skipped = [], []
    for name, deck, code in load_decks(catalog):
        # 第 5 条（所有者 2026-10-06）：判定按**牌组实际模式**自动判别——两种模式都试，
        # 谁通过就用谁；只有标准通过（含无预备卡）时优先标准。
        standard = validate({'game_version': 218, 'mode': 'standard', 'deck': deck, 'constraints': {}},
                            catalog.profile)
        classic = validate({'game_version': 218, 'mode': 'classic', 'deck': deck, 'constraints': {}},
                           catalog.profile)
        if standard['valid']:
            mode = 'standard'
        elif classic['valid']:
            mode = 'classic'
        else:
            skipped.append((name, sorted({i['code'] for i in standard['issues']}
                                         | {i['code'] for i in classic['issues']})))
            continue
        result = analyze(catalog, deck, mode, '')
        payload = knowledge(catalog, name, deck, result)
        draft = {'name': payload['name'], 'code': code, 'mode': mode, 'goal': payload['goal'],
                 'strategy': payload['strategy'], 'environment': {},
                 'game_version': 218, 'release_id': catalog.release_id}
        import learning
        store = learning.LearningStore(str(out_dir / '.validate.json'))
        try:
            case = store.save(catalog, {'draft': draft})
        finally:
            tmp = out_dir / '.validate.json'
            if tmp.exists():
                tmp.unlink()
        # 确定性案例 ID：同一条知识案例反复生成时**覆盖/幂等**而不是重复入库。
        # 教训：早先用随机 UUID，重跑一次运行库就从 20 条变 40 条。
        # 打包用确定性 ID（learning.import_package 对已存在的 ID 会 skip，因此不会覆盖你在页面上的修订）。
        stable_id = hashlib.sha256(('kards-knowledge:' + name).encode('utf-8')).hexdigest()[:32]
        case_id = stable_id
        revision = dict(case['revisions'][-1])
        case = {'id': case_id, 'revisions': [revision]}
        package['data']['cases'].append({'id': case_id, 'revisions': case['revisions']})
        written.append((name, mode, case_id, payload['goal']))
        if args.write:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / ('%s.json' % re.sub(r'[^\w\u4e00-\u9fff-]', '_', name))).write_text(
                json.dumps({'name': name, 'mode': mode, 'goal': payload['goal'], 'strategy': payload['strategy'],
                            'code': code, 'note': '知识型案例：AI 侧以 strategy 为准；code 仅供人工复核'},
                           ensure_ascii=False, indent=2), encoding='utf-8')
    if args.write:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / 'package.json').write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding='utf-8')
    print('生成案例 %d 条；跳过 %d 条' % (len(written), len(skipped)))
    for name, mode, cid, goal in written:
        print('  [%s] %-12s %s | %s' % (mode, name, cid[:8], goal[:54]))
    for name, issues in skipped:
        print('  跳过 %-12s %s' % (name, issues))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
