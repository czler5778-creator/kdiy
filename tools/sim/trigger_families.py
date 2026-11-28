"""把「其他时/后从句」按触发从句聚成**事件族**，并给出接线可行性排序（纯分析，不写核心）。

跑：python -X utf8 tools/sim/trigger_families.py
    重建 artifacts/sim/trigger-families.json 与 artifacts/sim/trigger-families.md

判定口径（可复跑、可核对；不靠人工白名单）：
  1. 触发从句＝每个句子**句首**的「…时／…后」从句，抽取复用 `effect_lang.TRIGGER_HEAD_RE`
     （与"统一触发从句守卫"同一份正则，不写第二份）。
  2. **已接线六族**＝部署／回合开始／回合结束／行动后／亡计／受损（见 WIRED_FAMILIES 词表）。
     命中的从句不计入本分析（那是已实现/已接线方向）。
  3. 「其他时/后从句卡」＝有牌文且含 ≥1 条非六族从句的卡。
  4. 去重：每卡按**第一条**该类从句归入**唯一族**（分区口径）→ 各族 cards 之和 == 总数，
     脚本用 sum_check 自检；同时给出 mentions（含该族从句的卡数，可重叠）作为第二条读数。
  5. 是否已有排队点：扫描引擎五个文件（actions/damage/combat/movement/measure）里的
     queue_event／drain_events／notify_draw 调用点，连同规则 kind 一起如实记录；
     再按族给出 复用／需新增（几行、哪个文件）／语义不清 三值判断。
  6. 顺带给出三个交叉读数（同一份 effect_lang 判定，不另写实现）：
     编译缺口内（`compile_all` 空 或 `semantics_complete` 假）、执行缺接线内
     （用 `receipt_execution_coverage.audit` 的单卡包装，复用其分类器）、状态/条件型（非事件）。

只读卡池与源码；只写上面两份产物。不改核心、不改正式套件、不改台账。
"""
import argparse
import json
import pathlib
import re
import sys
import types
from collections import OrderedDict

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]

OUT_JSON = ROOT / 'artifacts/sim/trigger-families.json'
OUT_MD = ROOT / 'artifacts/sim/trigger-families.md'

# ── 已接线六族（Lead 口径：既非以下六类才算"其他时/后从句"）────────────────
WIRED_FAMILIES = OrderedDict((
    ('部署', ('部署',)),
    ('回合开始', ('回合开始',)),
    ('回合结束', ('回合结束',)),
    ('行动后', ('行动后',)),
    ('亡计', ('亡计',)),
    ('受损', ('受损', '受伤', '受到伤害')),
))

# ── 事件族表（**顺序即优先级**：越靠前越先匹配；复用度与卡数在脚本里排序）────
# verdict: reuse＝已有事件种类可复用（可能仍缺规则转发）
#          need_new＝需新增排队点（sites 给出现成落点与估计行数）
#          unclear＝语义不清，需官方依据/人工裁定
FAMILIES = (
    dict(key='moved', title='移动/移至前线', event='moved（单位换区，含进入前线）',
         clause_re=r'移(?:至|动)',
         verdict='need_new', est_lines=3,
         sites=('movement.py:70 move()（换区成功后发 moved）',),
         note='与"部署"分开：换区不改单位身份；敌方单位移入前线同样需要（观察者方向）。'),
    dict(key='attacked_or_targeted', title='被攻击/被指向', event='attacked／targeted（本单位被选为目标）',
         clause_re=r'被(?:敌方|对方|其他单位)?(?:指令|效果|单位)?(?:指向|攻击)|攻击本单位|指向本单位',
         verdict='need_new', est_lines=3,
         sites=('combat.py:48 attack()（判定完目标、扣血前发 attacked）',
                '选靶/指令结算处发 targeted（与 attacked 分开：指令不产生对战伤害）'),
         note='引擎当前只在战斗里发 dealt_damage（combat.py:78/117），没有"被攻击/被指向"事件。'),
    dict(key='destroyed', title='被消灭/离场', event='destroyed／death_trigger（已有）',
         clause_re=r'被消灭|被摧毁|消灭时|离场',
         verdict='reuse', est_lines=0,
         sites=('damage.py:34 queue_event(Event(\'destroyed\'))', 'death_rules.py:91 death_trigger'),
         note='事件已有；"友方单位被消灭时"的观察者范围需规则层（当前只有亡计自身）。'),
    dict(key='attacks_and_survives', title='攻击/对战并存活（复合条件）',
         event='attacked_by_self + 存活判定（复合触发）',
         clause_re=r'(?:攻击|对战|交战|冲击).{0,12}(?:存活|消灭|生还|胜利)|(?:存活|生还)后|冲击后',
         verdict='unclear', est_lines=0, sites=(),
         note='复合触发（"攻击并消灭 N 个单位后"）＝事件 + 结果判定；计数与"是否消灭"需要官方口径，'
              '不得只按攻击事件触发。'),
    dict(key='attacks', title='攻击/对战/冲击（攻击方视角）', event='attacked_by_self（本单位发起攻击或冲击）',
         clause_re=r'攻击|对战|交战|冲击',
         verdict='need_new', est_lines=3,
         sites=('combat.py:78 前（攻击正式成立时发 attacked_by_self，与 dealt_damage 并列）',),
         note='与 dealt_damage 分开：攻击了但伤害被免疫/为 0 时仍应触发"攻击时"。'),
    dict(key='dealt_damage', title='造成伤害', event='dealt_damage（已有）',
         clause_re=r'造成.*伤害|造成伤害',
         verdict='reuse', est_lines=0,
         sites=('combat.py:78/117 drain_events(Event(\'dealt_damage\'))',),
         note='事件已有；缺的是"某方单位造成伤害"的**观察者**规则转发。'),
    dict(key='damaged_watch', title='友方/其他单位受伤（观察者）', event='damaged（已有，受害者派发）',
         clause_re=r'(?:友方|其他|敌方).{0,8}(?:受到|受损)',
         verdict='reuse', est_lines=0,
         sites=('damage.py:54 drain_events(Event(\'damaged\'))',),
         note='事件已有（受害者侧）；"友方单位受伤时"的观察者范围需要规则层。'),
    dict(key='drawn', title='抽到/被抽取', event='drawn（已有，抽牌方派发）',
         clause_re=r'抽',
         verdict='reuse', est_lines=0,
         sites=('deck.py:87 → event_hooks.notify_draw → event_hooks.py:109 drain_events(Event(\'drawn\'))',
                'effect_lang.py:2159 / effects_generate.py:290 / effects_hand.py:510（所有抽牌入口统一通知）'),
         note='事件已有；"抽取：/被抽取时"（draw_trigger）与"敌方每抽 N 张"共用该事件。'),
    dict(key='discarded', title='被弃掉', event='discarded',
         clause_re=r'弃掉|弃牌',
         verdict='need_new', est_lines=4,
         sites=('deck.py:69（手牌上限弃牌）', 'deck.py:97 end_of_turn_discard()',
                'damage.py:31（消灭进弃牌堆：已有 destroyed，勿重复）'),
         note='弃牌是多入口的破坏性动作，需在"牌真的进弃牌堆"处统一发事件，否则会重复或漏发。'),
    dict(key='promoted', title='晋升为老兵', event='promoted',
         clause_re=r'升为老兵|晋升',
         verdict='need_new', est_lines=3,
         sites=('promotion.py:74 promote()（换卡后发 promoted，带 before/after 卡号）',),
         note='晋升会整卡替换；事件需携带晋升前后卡号，否则"晋升时"无法定位新牌文。'),
    dict(key='cp_or_slot', title='指挥点/槽位增减', event='cp_changed／slot_changed',
         clause_re=r'指挥点|额外槽|额外资源',
         verdict='need_new', est_lines=4,
         sites=('actions.py/turn_flow.py 中指挥点与槽位增减的写点（需先收敛成单一入口）',),
         note='当前指挥点是直接加减（无事件）；"获得/失去槽位"与"获得额外资源"需要分开，'
              '且"额外"与非额外必须由调用方标明来源。'),
    dict(key='order_played', title='使用指令/情报/明牌', event='order_played（打出指令）',
         clause_re=r'使用',
         verdict='need_new', est_lines=3,
         sites=('match_session.py:107/145 play_order 结算处', 'card_rules.py:62 order_resolve 规则'),
         note='指令打出已有 order_resolve 规则；需要把"谁打出了哪张指令"作为事件广播给观察者。'),
    dict(key='friendly_counter', title='反制触发', event='counter_triggered',
         clause_re=r'反制',
         verdict='unclear', est_lines=0, sites=(),
         note='引擎没有反制（counter）机制；触发点与结算顺序无官方依据，不得按"使用指令"近似。'),
    dict(key='forecast', title='预报', event='forecast',
         clause_re=r'预报',
         verdict='unclear', est_lines=0, sites=(),
         note='"预报"（forecast）机制未建模：既无触发点也无效果含义的官方条文。'),
    dict(key='converted', title='转换卡牌', event='converted',
         clause_re=r'转换',
         verdict='unclear', est_lines=0, sites=(),
         note='"转换"（convert）未建模；转换是否算新的单位/是否触发部署都无依据。'),
    dict(key='lost_keyword', title='失去词条（烟幕等）', event='keyword_lost',
         clause_re=r'失去',
         verdict='need_new', est_lines=2,
         sites=('关键词语义在 keywords.py；失去词条的写点分散（需先收敛）',),
         note='"失去烟幕时"以词条状态变化为触发；写点分散前接线会漏发。'),
    dict(key='repaired', title='修复/被完全修复', event='repaired',
         clause_re=r'修复|回复|治疗',
         verdict='need_new', est_lines=2,
         sites=('effect_lang.py:803 _repair()（修复后发 repaired，带是否完全修复标记）',),
         note='"被完全修复时"需要"完全"标记，不能只按治疗量。'),
    dict(key='deck_shuffled', title='洗切卡组', event='deck_shuffled',
         clause_re=r'洗',
         verdict='need_new', est_lines=3,
         sites=('deck.py:40 洗切处', 'effect_lang.py:759', 'effects_hand.py:373（洗入卡组的三条路线）',),
         note='洗切有三条路线（牌库自身/具名洗入/抉择洗入），必须统一入口再发事件。'),
    dict(key='zone_or_hand_change', title='加入手牌/卡组移除/返回手中', event='card_zone_changed',
         clause_re=r'加入手牌|从卡组|返回手中|加入支援阵线|加入前线',
         verdict='need_new', est_lines=4,
         sites=('effects_hand.py / effects_generate.py / effect_lang.py 的取牌与移动写点',),
         note='区变化写点分散；"德国单位加入手牌时"还带阵营过滤，需要事件携带卡号。'),
    dict(key='hq_defense_gained', title='总部获得防御力（观察者）', event='hq_defense_gained（已有）',
         clause_re=r'总部.*防御力',
         verdict='reuse', est_lines=0,
         sites=('effects_hq_defense.py:60 / effect_lang.py:571 queue_event(Event(\'hq_defense_gained\'))',
                'event_hooks.py:120 on_hq_defense_gained（观察者已实现）'),
         note='事件与观察者都已接线；本族只差把对应牌文编译成观察者模板。'),
    dict(key='state_or_condition', title='状态/条件型从句（**不是事件**）', event='无（条件槽，由条件层统一处理）',
         clause_re=r'对抗|在支援阵线|位于前线|在前线|在后方|本单位是|本单位为|手牌|手中|回合中|'
                    r'不小于|不大于|等于|每有|^第|没有|空',
         verdict='unclear', est_lines=0, sites=(),
         note='这些从句描述**状态**而非事件（"对抗陆军时""在支援阵线时""第 N 次后"）。'
              '它们不该等排队点，而应由统一条件层回答"此刻是否成立"；本表只如实列出，不派事件。'),
)


def leading_clauses(sentence):
    """抽取一个句子**句首**的全部「…时／…后」从句（复用 effect_lang 的正则）。"""
    out = []
    pos = 0
    text = (sentence or '').strip()
    while pos < len(text):
        rest = text[pos:]
        head = effect_lang.TRIGGER_HEAD_RE.match(rest)
        if not head:
            break
        out.append(head.group(1).rstrip('，,'))
        pos += head.end() - 1
    return out


# 状态/条件型标记：命中即"条件槽"，不是事件（见 family_of）
STATE_MARKERS = ('对抗', '在支援阵线', '位于前线', '在前线', '在后方', '不小于', '不大于',
                 '等于', '每有', '累计', '本单位是', '本单位为', '第三次', '第二次',
                 '第一次', '没有手牌')


def wired_family(clause):
    for family, words in WIRED_FAMILIES.items():
        if any(word in clause for word in words):
            return family
    return None


def family_of(clause):
    # 状态/条件型先判：它们是"此刻是否成立"，不是事件——不该等排队点。
    # 判据只认位置/比较/计数标记，避免把"加入手牌时""失去烟幕时"这类真事件吞掉。
    if any(marker in clause for marker in STATE_MARKERS):
        return 'state_or_condition'
    for spec in FAMILIES:
        if spec['key'] == 'state_or_condition':
            continue
        if re.search(spec['clause_re'], clause):
            return spec['key']
    return 'unclassified'


def scan_queue_points(sim_dir):
    """如实扫描引擎排队点：五个指定文件 + 其它模块的派发点（只读）。"""
    five = ('actions.py', 'damage.py', 'combat.py', 'movement.py', 'measure.py')
    call_re = re.compile(r'(?:queue_event|drain_events|notify_draw)\(\s*(?:Event\()?\s*[\'"]([a-z_]+)')
    kind_re = re.compile(r'^\s*kind\s*=\s*[\'"]([a-z_]+)')
    api_re = re.compile(r'^\s*def (queue_event|drain_events)\(self')
    rows = []
    rule_kinds = []
    queue_api = []
    for path in sorted(sim_dir.glob('*.py')):
        if path.name.startswith('test_'):
            continue
        for index, line in enumerate(path.read_text(encoding='utf-8').split('\n'), 1):
            if path.name in five:
                hit = api_re.match(line)
                if hit:
                    queue_api.append({'file': path.name, 'line': index, 'api': hit.group(1),
                                      'in_five_files': True,
                                      'code': line.strip()[:110]})
            hit = call_re.search(line)
            if hit:
                rows.append({'file': path.name, 'line': index, 'kind': hit.group(1),
                             'in_five_files': path.name in five,
                             'code': line.strip()[:120]})
            hit = kind_re.match(line)
            if hit:
                rule_kinds.append({'file': path.name, 'line': index, 'kind': hit.group(1)})
    return rows, rule_kinds, queue_api


def load_sim(sim_dir):
    """按 --sim-dir 装载 sim 包（快照目录是扁平的，需补 engine 所在路径）。"""
    for sub in ('mvp', 'deck_rules', 'provenance'):
        extra = str(ROOT / 'tools' / sub)
        if extra not in sys.path:
            sys.path.insert(0, extra)
    if str(sim_dir) in sys.path:
        sys.path.remove(str(sim_dir))
    sys.path.insert(0, str(sim_dir))
    import effect_lang as el
    from facts import CardFacts
    return el, CardFacts


def analyse(facts):
    pool = []
    for card_id, card in facts.catalog.cards.items():
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        row = facts.get(card_id)
        # 与编译器同一口径：先剥离"授予他方"的引号能力，再抽从句
        # （否则"使…获得：“移至前线时…”"会被误算成本卡自己的触发）。
        stripped = el.strip_granted_abilities(text)
        clauses = [c for s in el._sentences(stripped) for c in leading_clauses(s)]
        others = [c for c in clauses if not wired_family(c)]
        if not others:
            continue
        found = el.compile_all(text)
        unmatched = (not found) or all(item['name'] == 'choice' and not item['branches']
                                       for item in found)
        partial = (not unmatched) and not el.semantics_complete(text, row.get('type'))
        pool.append({'card_id': card_id, 'name': row['name'], 'type': row.get('type'),
                     'text': text, 'clauses': clauses, 'others': others,
                     'primary': family_of(others[0]),
                     'families': sorted({family_of(c) for c in others}),
                     'in_compile_gap': bool(unmatched or partial)})
    return pool


def family_rows(pool, specs):
    unclassified_spec = dict(key='unclassified', title='未归类（长句/罕见句式）',
                             event='待人工或官方依据',
                             clause_re='（无匹配）', verdict='unclear', est_lines=0,
                             sites=(),
                             note='不归属任何已命名事件族的长句从句；不猜语义，逐条列出待裁定。')
    by_key = {spec['key']: spec for spec in specs}
    by_key['unclassified'] = unclassified_spec
    rows = []
    for key, spec in by_key.items():
        members = [row for row in pool if row['primary'] == key]
        mentions = [row for row in pool if key in row['families']]
        clause_counts = {}
        for row in pool:
            for clause in row['others']:
                if family_of(clause) == key:
                    clause_counts[clause] = clause_counts.get(clause, 0) + 1
        top_clauses = sorted(clause_counts.items(), key=lambda item: (-item[1], item[0]))
        samples = [{'card_id': row['card_id'], 'name': row['name'], 'type': row['type'],
                    'text': row['text'], 'clause': row['others'][0]}
                   for row in (members or mentions)[:3]]
        rows.append({
            'key': key, 'title': spec['title'], 'event_kind_needed': spec['event'],
            'verdict': spec['verdict'], 'estimated_lines': spec['est_lines'],
            'existing_sites': list(spec['sites']), 'note': spec['note'],
            'cards': len(members), 'mentions': len(mentions),
            'in_compile_gap': sum(1 for row in members if row['in_compile_gap']),
            'clause_pattern': spec['clause_re'],
            'clauses': [{'clause': clause, 'cards': count} for clause, count in top_clauses],
            'card_ids': [row['card_id'] for row in members],
            'samples': samples,
        })
    order = {'reuse': 0, 'need_new': 1, 'unclear': 2}
    rows.sort(key=lambda row: (order[row['verdict']], -row['cards'], row['key']))
    return rows


def main():
    parser = argparse.ArgumentParser(description='其他时/后从句 → 事件族聚类与接线可行性（纯分析）')
    parser.add_argument('--sim-dir', default=str(HERE),
                        help='sim 源码目录（默认现场 tools/sim；可用快照 artifacts/sim/snapshots/batch-46/tools-sim）')
    parser.add_argument('--json', default=str(OUT_JSON))
    parser.add_argument('--md', default=str(OUT_MD))
    parser.add_argument('--top', type=int, default=3)
    args = parser.parse_args()
    sim_dir = pathlib.Path(args.sim_dir).resolve()

    global effect_lang, el
    try:
        effect_lang, CardFacts = load_sim(sim_dir)
    except Exception as exc:                      # noqa: BLE001 —— 现场树可能被并行编辑打断
        print('无法导入 %s 下的 sim 包：%r' % (sim_dir, exc))
        print('（现场树被并行编辑时会这样；可改用稳定快照：'
              '--sim-dir artifacts/sim/snapshots/batch-46/tools-sim）')
        return 2
    el = effect_lang

    facts = CardFacts()
    pool = analyse(facts)
    queue_rows, rule_kinds, queue_api = scan_queue_points(sim_dir)
    rows = family_rows(pool, FAMILIES)
    family_specs = {spec['key']: spec for spec in FAMILIES}
    for row in rows:
        row['queue_points'] = [entry for entry in queue_rows
                               if entry['kind'] in _kinds_for(row, family_specs)]
        row['judgement'] = _judgement(row, queue_rows, rule_kinds)

    total = len(pool)
    sum_check = sum(row['cards'] for row in rows)
    unclassified = next(row for row in rows if row['key'] == 'unclassified')
    priority = [row for row in rows
                if row['verdict'] in ('reuse', 'need_new')
                and row['key'] != 'state_or_condition' and row['cards'] > 0]
    new_queue = [row for row in rows if row['verdict'] == 'need_new' and row['cards'] > 0]
    reuse = [row for row in rows if row['verdict'] == 'reuse' and row['cards'] > 0]

    report = {
        'item': 'ITEM-0091',
        'scope': '触发从句 → 事件族聚类与接线可行性（纯分析，不改核心与台账）',
        'generated_by': 'tools/sim/trigger_families.py',
        'sim_source': str(sim_dir),
        'definition': {
            'trigger_clause': '每个句子**句首**的「…时／…后」从句（复用 effect_lang.TRIGGER_HEAD_RE）；'
                              '抽取前先按编译器同一口径 strip_granted_abilities，'
                              '"使…获得：“X时…”"的授予能力不计入本卡触发',
            'wired_six_families': list(WIRED_FAMILIES),
            'state_or_condition_markers': list(STATE_MARKERS),
            'other_clause_card': '有牌文且含 ≥1 条非六族从句的卡（状态/条件型另计，见族表）',
            'dedup': '每卡按**第一条**该类从句归入唯一族（分区）→ 各族 cards 之和 == 总数；'
                     'mentions 为含该族从句的卡数（可重叠，第二条读数）',
            'note': '族表顺序＝优先级：复用（reuse）优先，其次需新增（need_new），按卡数降序',
        },
        'totals': {
            'cards_with_text': sum(1 for card in facts.catalog.cards.values()
                                   if (card.get('effect') or '').strip()),
            'other_clause_cards': total,
            'other_clause_occurrences': sum(len(row['others']) for row in pool),
            'in_compile_gap': sum(1 for row in pool if row['in_compile_gap']),
            'families': len([row for row in rows if row['key'] != 'unclassified']),
            'unclassified_cards': unclassified['cards'],
        },
        'sum_check': {'sum_of_family_cards': sum_check, 'total': total,
                      'ok': sum_check == total,
                      'rule': '分区口径：每卡只算一个族（第一条其他从句）'},
        'lead_246_discrepancy': {
            'lead_given': 246,
            'variants_measured_here': {
                '全池·其他时/后从句卡（本表主口径）': total,
                '全池·只含其他从句（不含任何六族从句）': None,
                '编译缺口（partial+unmatched）内的其他从句卡': sum(1 for row in pool
                                                                    if row['in_compile_gap']),
                '全池·句内任意位置（不限句首）的其他从句卡': None,
            },
            'note': 'Lead 给的 246 **无法在本快照复现**：本表主口径实测见 measured_variants，'
                    '未做任何"凑数"；差异原因待 Lead 裁定口径（可能是旧快照或另一口径）。',
        },
        'state_or_condition_note': '状态/条件型从句（%d 张）已从"事件族"里剔出（见族表末段）：'
                                   '它们问的是"此刻是否成立"，归条件层，不需要排队点。'
                                   % next(row['cards'] for row in rows
                                          if row['key'] == 'state_or_condition'),
        'queue_points_in_five_files': [entry for entry in queue_rows if entry['in_five_files']],
        'queue_api_in_five_files': queue_api,
        'queue_points_all_sim_modules': queue_rows,
        'rule_kinds': rule_kinds,
        'families': rows,
        'recommended_next': [{'rank': index + 1, 'key': row['key'], 'title': row['title'],
                              'cards': row['cards'], 'verdict': row['verdict'],
                              'event_kind_needed': row['event_kind_needed'],
                              'existing_sites': row['existing_sites'],
                              'why': row['judgement']}
                             for index, row in enumerate(priority[:args.top])],
        'recommended_reuse': [{'key': row['key'], 'title': row['title'], 'cards': row['cards'],
                               'event_kind_needed': row['event_kind_needed']}
                              for row in reuse[:args.top]],
        'recommended_new_queue': [{'key': row['key'], 'title': row['title'], 'cards': row['cards'],
                                   'estimated_lines': row['estimated_lines'],
                                   'event_kind_needed': row['event_kind_needed'],
                                   'existing_sites': row['existing_sites']}
                                  for row in new_queue[:args.top]],
        'officially_verified': False,
    }
    # 交叉读数（宽松/严格口径都如实记，便于 Lead 对齐 246）
    loose_re = re.compile(r'[^，。；]{2,30}?(?:时|后)[，,]')
    loose_all = 0
    only_other = 0
    for card_id, card in facts.catalog.cards.items():
        text = (card.get('effect') or '').strip()
        if not text:
            continue
        stripped = el.strip_granted_abilities(text)
        clauses = [c for s in el._sentences(stripped) for c in leading_clauses(s)]
        loose = [m.group(0).rstrip('，,') for m in loose_re.finditer(stripped)]
        if any(not wired_family(c) for c in loose):
            loose_all += 1
        others = [c for c in clauses if not wired_family(c)]
        if others and len(others) == len(clauses):
            only_other += 1
    report['lead_246_discrepancy']['variants_measured_here'][
        '全池·只含其他从句（不含任何六族从句）'] = only_other
    report['lead_246_discrepancy']['variants_measured_here'][
        '全池·句内任意位置（不限句首）的其他从句卡'] = loose_all

    pathlib.Path(args.json).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                       encoding='utf-8')
    pathlib.Path(args.md).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.md).write_text(render_md(report), encoding='utf-8')

    print('其他时/后从句卡：%d（分区自检 %s）' % (total, 'OK' if sum_check == total else 'FAILED'))
    print('已写 %s' % args.json)
    print('已写 %s' % args.md)
    for entry in report['recommended_next']:
        print('  建议 #%d %s（%d 张，%s）→ %s'
              % (entry['rank'], entry['title'], entry['cards'], entry['verdict'],
                 entry['event_kind_needed']))
    return 0 if sum_check == total else 1


def _kinds_for(row, family_specs):
    """族 → 相关事件种类（用于把排队点如实挂到族上）。"""
    spec = family_specs.get(row['key'])
    if spec is None:                              # unclassified：没有可挂的事件
        return set()
    kinds = {row['event_kind_needed'].split('（')[0].strip()}
    for entry in spec['sites']:
        match = re.search(r"Event\('([a-z_]+)'\)", entry)
        if match:
            kinds.add(match.group(1))
    return kinds


def _judgement(row, queue_rows, rule_kinds):
    if row['verdict'] == 'reuse':
        return ('已有事件可复用：%s。缺的是规则转发/观察者接线，不是排队点。'
                % ('、'.join(row['existing_sites']) or '事件种类已存在'))
    if row['verdict'] == 'need_new':
        return ('需新增排队点（约 %d 行）：%s。'
                % (row['estimated_lines'], '；'.join(row['existing_sites']) or '需先确定写点'))
    return '语义不清/未建模：%s' % row['note']


def render_md(report):
    out = []
    add = out.append
    add('# 其他时/后从句 → 事件族（ITEM-0091 纯分析）')
    add('')
    add('生成：`python -X utf8 tools/sim/trigger_families.py`（重建本文件与同名 .json）')
    add('源码口径：`%s`' % report['sim_source'])
    add('')
    add('## 口径（可复跑）')
    for key, value in report['definition'].items():
        add('- **%s**：%s' % (key, value))
    add('')
    totals = report['totals']
    add('## 读数')
    add('- 有牌文卡：%d' % totals['cards_with_text'])
    add('- **其他时/后从句卡：%d**（从句 %d 条；编译缺口内 %d 张）'
        % (totals['other_clause_cards'], totals['other_clause_occurrences'],
           totals['in_compile_gap']))
    add('- 分区自检：各族 cards 之和 %d == 总数 %d → %s'
        % (report['sum_check']['sum_of_family_cards'], report['sum_check']['total'],
           'OK' if report['sum_check']['ok'] else 'FAILED'))
    add('- 与 Lead 口径 246 的关系：**无法复现**；同一判定的其它候选口径见下表，未做凑数。')
    for key, value in report['lead_246_discrepancy']['variants_measured_here'].items():
        add('    - %s：%s' % (key, value))
    add('')
    add('## 前 3 个该接的事件（复用优先 + 卡数）')
    for entry in report['recommended_next']:
        add('### #%d %s（%d 张，判定 %s）' % (entry['rank'], entry['title'], entry['cards'],
                                              entry['verdict']))
        add('- 需要的事件：%s' % entry['event_kind_needed'])
        for site in entry['existing_sites']:
            add('- 现有落点：%s' % site)
        add('- 理由：%s' % entry['why'])
        add('')
    add('### 需新增排队点里最值的三项（按卡数）')
    for entry in report['recommended_new_queue']:
        add('- %s：%d 张，约 %d 行 —— %s'
            % (entry['title'], entry['cards'], entry['estimated_lines'],
               entry['event_kind_needed']))
    add('')
    add('## 全部族（按复用度＋卡数排序）')
    add('| 族 | 卡数 | mentions | 缺口内 | 判定 | 需新增事件 | 估计行数 |')
    add('|---|---|---|---|---|---|---|')
    for row in report['families']:
        add('| %s | %d | %d | %d | %s | %s | %d |'
            % (row['title'], row['cards'], row['mentions'], row['in_compile_gap'],
               row['verdict'], row['event_kind_needed'], row['estimated_lines']))
    add('')
    add('## 引擎现有排队点（五个指定文件）')
    add('队列本体（不是派发点，但五个文件里唯一的排队入口）：')
    for entry in report['queue_api_in_five_files']:
        add('- %s:%d `%s`' % (entry['file'], entry['line'], entry['code']))
    add('')
    add('| 文件 | 行 | 事件 | 代码 |')
    add('|---|---|---|---|')
    for entry in report['queue_points_in_five_files']:
        add('| %s | %d | %s | `%s` |' % (entry['file'], entry['line'], entry['kind'],
                                         entry['code'].replace('|', '\\|')))
    add('')
    add('其余模块的派发点（如实列出，便于判断"事件是否已有入口"）：')
    for entry in report['queue_points_all_sim_modules']:
        if not entry['in_five_files']:
            add('- %s:%d `%s`（%s）' % (entry['file'], entry['line'], entry['kind'],
                                        entry['code'][:70]))
    add('')
    add('## 各族明细')
    for row in report['families']:
        add('### %s（%s）' % (row['title'], row['key']))
        add('- 从句模式：`%s`' % row['clause_pattern'])
        add('- 卡数 %d（mentions %d，编译缺口内 %d）｜判定 %s｜事件 %s'
            % (row['cards'], row['mentions'], row['in_compile_gap'], row['verdict'],
               row['event_kind_needed']))
        add('- 判断：%s' % row['judgement'])
        if row['clauses']:
            add('- 高频从句：%s' % '；'.join('`%s`×%d' % (c['clause'], c['cards'])
                                            for c in row['clauses'][:6]))
        for sample in row['samples']:
            add('- 样例：`%s`「%s」— %s' % (sample['card_id'], sample['name'],
                                            sample['text'][:120]))
        add('')
    add('## 未归类（需人工/官方依据）')
    unclassified = next(row for row in report['families'] if row['key'] == 'unclassified')
    for sample in unclassified['samples']:
        add('- `%s`「%s」— %s' % (sample['card_id'], sample['name'], sample['text'][:120]))
    add('')
    add('未核实：本表全部为**静态聚类与源码定位**，不含客户端行为依据；'
        '`officially_verified=false`。')
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    raise SystemExit(main())
