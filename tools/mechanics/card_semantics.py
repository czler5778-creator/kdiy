"""Per-card clause semantics for the official v218 card pool (ITEM-0017-b, aligned with ITEM-0022 DSL
and the existing pool-axes vocabulary).

Design:
  * split the official en-EN and zh-Hans effect text into clauses (sentence terminators + label colons),
  * align the two languages clause-by-clause by index and verify the counts agree,
  * tag each clause with DSL facets: trigger / effect / target / zone / unit types / quantities /
    negations / keywords granted or referenced / numbers,
  * attach the pool-axes this clause contributes to (axis research reuse),
  * anything not matched is emitted as `unknown` with the raw text — never guessed.

Outputs (deterministic; no timestamps inside the hashed payload):
  data/mechanics/card-semantics-v218/clauses-<sha>.jsonl
  data/mechanics/card-semantics-v218/summary-<sha>.json
"""
import collections, hashlib, json, pathlib, re

ROOT = pathlib.Path('.')
import sys as _sys
_sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'provenance'))
import layout as _layout
ONLINE = ROOT / 'artifacts/client/online-cards'
# 文本来源按版本登记：机制语义层锚定的是**客户端在线卡表快照**（EN/ZH 各一份，按 SHA 固定），
# 不能由卡池补丁增量推导 ⇒ 新版本必须先提供该期快照，否则 build() 直接拒绝（fail-closed）。
TEXT_SOURCES = {218: ('f9b56861c741', 'fd767652a82e')}
def _resolve_text_sources():
    """按当前版本取文本来源：先查内置表，再查派生登记（text-sources-additions.json）。"""
    raw = _layout.game_version()
    if raw in TEXT_SOURCES:
        return TEXT_SOURCES[raw]
    key = str(raw)
    if key in TEXT_SOURCES:
        return TEXT_SOURCES[key]
    additions_path = ROOT / 'data' / 'mechanics' / 'text-sources-additions.json'
    try:
        if additions_path.exists():
            entry = json.loads(additions_path.read_text(encoding='utf-8')).get(key) or {}
            sources = entry.get('sources')
            if sources:
                return tuple(sources)
    except Exception:                                # noqa: BLE001
        return None
    return None


_text_pair = _resolve_text_sources()
EN_SHA, ZH_SHA = _text_pair if _text_pair else (None, None)
OUT = _layout.semantics_dir().relative_to(_layout.ROOT)
VERSION = 'card-clauses-v1'

TRIGGERS = {
 'deployment': [r'\bdeployment\b', r'\bdeploy(?:s|ed)?\b', r'部署'],
 'destruction': [r'\bdestruction\b', r'\bwhen (?:this|it) is destroyed\b', r'亡计'],
 'pincer': [r'\bpincer\b', r'钳击'],
 'reveal': [r'\breveal\b', r'揭示'],
 'order_play': [r'\borders?\b', r'指令'],
 'countermeasure': [r'\bcountermeasure\b', r'反制'],
 'start_turn': [r'at the start of (?:your|the|each) turn', r'回合开始', r'回合开始时'],
 'end_turn': [r'at the end of (?:your|the|each) turn', r'回合结束'],
 'attack': [r'\battacks?\b', r'\bcombat damage\b', r'攻击', r'交战'],
 'operate': [r'\boperates?\b', r'\boperation\b', r'行动'],
 'move': [r'\bmoves?\b', r'\bmovement\b', r'移动', r'移至'],
 'draw': [r'\bwhen (?:you )?draw', r'抽到时', r'抽牌时'],
 'choose_one': [r'^choose\s+one', r'抉择'],
 'turn_condition': [r'\bturn\b', r'本回合', r'这回合', r'下个回合'],
 'static': [r'^(?:this unit|your units|friendly units|enemy units)\b', r'^本单位', r'^友方', r'^敌方'],
}

EFFECTS = {
 'damage': [r'\bdeal\s+\d', r'\bdeals?\b.*damage', r'造成\s*\d*\s*点伤害', r'造成.*伤害'],
 'destroy': [r'\bdestroy(?:s|ed)?\b', r'消灭', r'摧毁'],
 'draw_card': [r'\bdraws?\b', r'抽\s*\d*\s*张'],
 'repair': [r'\brepair(?:s|ed)?\b', r'\bfully repair\b', r'修复'],
 'buff': [r'\+\d', r'\bgains?\b.*\+', r'获得\s*\+', r'获得\+'],
 'debuff': [r'-\d', r'获得\s*-', r'获得-'],
 'co st': [],
 'add_unit': [r'\badd\b', r'\bcreate\b', r'加入', r'生成', r'将.*加入'],
 'move': [r'\bmoves?\b', r'\bretreats?\b', r'移至', r'撤退', r'返回'],
 'suppress': [r'\bsuppress', r'抑制'],
 'pin': [r'\bpin(?:s|ned)?\b', r'压制'],
 'convert': [r'\bconvert', r'转换'],
 'veteran': [r'\bveteran\b', r'老兵'],
 'cost_change': [r'\bcost\b', r'\bkredit', r'花费', r'指挥点'],
 'keyword_grant': [r'\bgains?\b', r'\bgive\b', r'获得', r'使其获得'],
 'salvage': [r'\bsalvage', r'收缴'],
 'discard': [r'\bdiscard', r'弃\s*\d*\s*张', r'弃牌'],
 'shuffle': [r'\bshuffle', r'洗入', r'洗回'],
 'repair_full': [r'fully repair', r'完全修复'],
 'retreat': [r'\bretreats?\b', r'撤退', r'返回.*手'],
 'loss_states': [r'\bloses?\b.*keyword', r'失去.*关键词', r'无法'],
 'upgrade': [r'\bbecomes?\b', r'升为', r'变为'],
 'untargetable': [r'cannot be targeted', r"can'?t be targeted", r'不能被.*指向', r'无法被.*指向'],
 'distribute': [r'\bdistribute\b', r'分配'],
 'put_on_top': [r'put it on top', r'置于卡组顶', r'放到卡组顶'],
 'copy_keywords': [r'combat keywords of', r'的战斗关键词', r'获得.*关键词'],
 'send_to_zone': [r'\bsend\b.*\b(hand|deck|support line|battlefield)\b', r'送回.*手', r'放回.*手', r'置.*卡组'],
 'deck_top': [r'on top of (?:your|owner\'s|their|the) deck', r'put it on top', r'置于卡组顶', r'放到卡组顶', r'放入卡组顶'],
 'deck_manip': [r'remove the top', r'remove \d+ cards from your deck', r'移出.*卡组', r'移除.*卡组顶'],
 'battlefield_remove': [r'removes? (?:target |a |all )?unit', r'removes? all units',
                        r'removes? (?:their |your |its )?\d+ most expensive',
                        r'移出战场', r'移除.*战场', r'移除.*最贵'],
 'cost_reduce': [r'costs? \d+ less', r'cost.*less', r'花费减少', r'少花', r'获得 -\d+ 花费'],
 'cancel': [r'\bcancel\b', r'取消', r'无效'],
 'duplicate': [r'\bduplicate\b', r'复制'],
 'set_value': [r'set (?:its|the) (?:cost|defense|attack)', r'设为', r'使其.*为', r'使.*(?:防御力|攻击力|花费|行动花费).*为'],
 'hand_select': [r'choose (?:a|1) (?:card|unit|tank) in hand', r'选择.*手牌', r'选择手牌'],
 'put_into_play': [r'into play', r'onto (?:the )?battlefield', r'加入战场', r'置于战场', r'放到战场'],
 'restriction': [r'cannot be attacked', r'cannot trigger', r'cannot occupy', r'无法被攻击', r'不能触发', r'只能容纳'],
 'board_fill': [r'fills? your (?:hand and )?support line', r'fills? your hand', r'填满.*支援阵线'],
 'replacement': [r'replace them with', r'替换为', r'改为'],
 'target_select': [r'\btarget (?:a|an|1)\b', r'\bchoose (?:a|1|\d)', r'选择(?:手中|敌方|朋友|友方)?\s*\d*', r'指向\s*\d*'],
 'repeat': [r'\brepeat\b', r'重复'],
 'counts_as': [r'counts as', r'也算作', r'算作是', r'至多', r'only \d+ units? can'],
 'weather': [r'\bforecast\b', r'\bstorm\b', r'\brain\b', r'\bsunny\b', r'预报', r'降雨', r'晴天', r'风暴', r'天气'],
 'discard_all': [r'discard (?:all|your entire|their) hand', r'弃掉全部手牌', r'弃掉所有', r'弃掉最左侧'],
 'zone_remove': [r'\bremove\b.*\b(unit|card|deck|battlefield|hand)\b', r'移除', r'移出'],
 'draw_until': [r'draw until', r'抽.*直到', r'抽取'],
 'hp_damage': [r'take \d+ HQ damage', r'受到\s*\d*\s*点伤害'],
 'everywhere_buff': [r'units everywhere get', r'cards in hand get', r'unit in your deck gets?', r'单位.*获得', r'手牌.*获得'],
 'cost_passive': [r'costs? \d+ (?:less|more)', r'花费', r'行动花费'],
 'zone_move': [r'to (?:your )?(?:hand|support line|deck)', r'移到卡组顶', r'加入手中', r'加入支援阵线', r'置于战场'],
 'end_turn_self': [r'end the turn', r'结束回合'],
 'deck_shuffle': [r'shuffle (?:its|the|their)', r'洗切'],
}
EFFECTS.pop('co st')

TARGETS = {
 'friendly_unit': [r'friendly unit', r'友方单位', r'我方单位'],
 'enemy_unit': [r'enemy unit', r'敌方单位'],
 'all_friendly': [r'all friendly units', r'所有友方单位'],
 'all_enemy': [r'all enemy units', r'所有敌方单位'],
 'own_hq': [r'your HQ', r'friendly HQ', r'友方总部', r'我方总部'],
 'enemy_hq': [r'enemy HQ', r'the enemy HQ', r'敌方总部'],
 'random_enemy': [r'random enemy', r'随机敌方'],
 'random_friendly': [r'random friendly', r'随机友方'],
 'adjacent': [r'adjacent', r'相邻'],
 'this_unit': [r'this unit', r'本单位'],
}

ZONES = {
 'frontline': [r'frontline', r'前线'],
 'support': [r'support line', r'支援阵线'],
 'hand': [r'hand', r'手牌', r'手中'],
 'deck': [r'\bdeck\b', r'卡组', r'牌库'],
 'battlefield': [r'battlefield', r'战场'],
 'hq': [r'\bHQ\b', r'总部'],
}

UNITS = {
 'infantry': [r'\binfantry\b', r'步兵'],
 'tank': [r'\btank', r'坦克'],
 'fighter': [r'\bfighter', r'战斗机'],
 'bomber': [r'\bbomber', r'轰炸机'],
 'artillery': [r'\bartillery\b', r'炮兵'],
}

KEYWORDS = ['ambush', 'blitz', 'fury', 'guard', 'heavy_armor', 'shock', 'smokescreen', 'bond', 'covert',
            'intel', 'salvage', 'pincer', 'alpine', 'mobilize', 'veteran', 'exile', 'develop', 'suppress',
            'pin', 'weather', 'research', 'countdown', 'immune']
KEYWORDS_ZH = {'ambush': '伏击', 'blitz': '闪击', 'fury': '奋战', 'guard': '守护', 'heavy_armor': '重甲',
 'shock': '冲击', 'smokescreen': '烟幕', 'bond': '协力', 'covert': '隐蔽', 'intel': '情报',
 'salvage': '收缴', 'pincer': '钳击', 'alpine': '山地', 'mobilize': '动员', 'veteran': '老兵',
 'exile': '流亡', 'develop': '开发', 'suppress': '抑制', 'pin': '压制', 'weather': '天气',
 'research': '研究', 'countdown': '倒计时', 'immune': '免疫'}

NEGATION = [r"\bcan'?t\b", r'\bcannot\b', r"\bdoesn'?t\b", r'\bdon\'?t\b', r'\bunless\b', r'\bno\b', r'无法', r'不能', r'除非', r'不可']

CHOOSE_MARKERS = [r'^choose\s+one\s*[-:\u2013]\s*', r'^choose\s*[-:\u2013]\s*', r'^抉择\s*[:：]\s*']
ABBREV = r'(?<!\bNo)(?<![A-Za-z])(?<![0-9])'
SPLIT_RE = re.compile(r'(?<=[.!?])(?<!\bNo\.)(?<![0-9]\.)\s+|(?<=[。！？])\s*|(?<=[:：])\s*')
LABEL_RE = re.compile(r'^\s*([A-Z][A-Za-z ]{2,20}|[\u4e00-\u9fff]{2,6})\s*[:：]\s*')

def normalize(text):
    t = text.replace('\\r\\n', ' ').replace('\\n', ' ').replace('\\r', ' ')
    t = t.replace('\u00a0', ' ').replace('\r\n', ' ').replace('\n', ' ').replace('\r', ' ')
    t = t.replace('\\"', '"').replace('\u201c', '').replace('\u201d', '')
    t = re.sub(r'\s+', ' ', t).strip()
    for marker in CHOOSE_MARKERS:
        t = re.sub(marker, '', t, flags=re.I)
    # Kredit shorthand used inside effects: "2K" / "1 K" -> 指挥点, keeps EN/ZH numbers comparable
    t = re.sub(r'(\d+)\s*K\b', r'\1 指挥点', t)
    t = t.replace(' - ', ' ')
    return t

def split_clauses(text, lang):
    text = normalize(text)
    if not text:
        return []
    parts = SPLIT_RE.split(text)
    out = []
    for p in parts:
        p = p.strip(' -\u2013')
        if not p:
            continue
        out.append(p)
    return out

NAME_NUMBER_RE = re.compile(r'\b\d+(?:st|nd|rd|th)\b|\b\d+\s*(?:mm|cm|pdr|pounder|in)\b|\b(?:[A-Z][A-Za-z\u00c0-\u024f]*\s+){0,3}\d+\b|[\u4e00-\u9fff]{0,4}\d+\s*(?:掷弹兵|步兵团|团|营|连|师|空军|装甲掷弹兵|猎兵团|毫米|磅)')
IMPLICIT_QUANTITY = re.compile(r'\b(?:a|an|one)\b', re.I)

CAPS_NAME_RE = re.compile(r"\b[A-Z0-9][A-Z0-9'\-]*[es]?(?:\s+[A-Z0-9][A-Z0-9'\-]*[es]?){0,4}\b")

def effect_numbers(text, lang):
    """Numbers that describe an effect quantity; digits inside card/unit names are dropped first."""
    text = CAPS_NAME_RE.sub(' # ', text)
    cleaned = re.sub(r'\([^)]*\)', ' # ', text)
    cleaned = NAME_NUMBER_RE.sub(' # ', cleaned)
    nums = sorted(set(int(x) for x in re.findall(r'\d+', cleaned)))
    return nums

def match_any(pats, text, flags=re.I):
    for p in pats:
        m = re.search(p, text, flags)
        if m:
            return p, m.group(0)
    return None, None

def classify(pool, text):
    hits = []
    for name, pats in pool.items():
        pat, frag = match_any(pats, text)
        if pat:
            hits.append(dict(label=name, pattern=pat, matched=frag))
        if len(hits) >= 4:
            break
    return hits

def axes_for(text, en_text):
    axes = []
    low = text.lower()
    if re.search(r'operation cost|行动花费|行动费', low): axes.append('high_operation')
    if re.search(r'\bmove|移动|移至', low): axes.append('operation')
    if re.search(r'discard|弃牌|弃 \d', low): axes.append('denial')
    if re.search(r'\battack\b|攻击', low): axes.append('attack4')
    if re.search(r'veteran|老兵', low): axes.append('veteran')
    if re.search(r'convert|转换', low): axes.append('transform')
    if re.search(r'return|回手|撤退|retreat|destroy|消灭', low): axes.append('removal')
    if re.search(r'order|指令', low): axes.append('order_play')
    if re.search(r'deal \d|damage|伤害|wounded|受伤', low): axes.append('wounded')
    if re.search(r'repair|修复', low): axes.append('repair')
    if re.search(r'smokescreen|烟幕', low): axes.append('smoke_loss')
    if re.search(r'pincer|钳击', low): axes.append('pincer')
    if re.search(r'alpine|山地', low): axes.append('alpine')
    if re.search(r'mobilize|动员', low): axes.append('mobilize')
    return sorted(set(axes))

def load(sha, zh=False):
    name = f'online-cards-{"zh-" if zh else ""}{sha}.json'
    data = json.loads((ONLINE / name).read_text(encoding='utf-8'))
    return {i.get('json', i)['id']: i.get('json', i) for i in data}

def text_sources(version=None):
    raw = _layout.game_version() if version is None else version
    if raw in TEXT_SOURCES:
        return TEXT_SOURCES[raw]
    key = str(raw)
    if key in TEXT_SOURCES:
        return TEXT_SOURCES[key]
    # 轮 369：218 以后允许通过 data/mechanics/text-sources-additions.json 登记派生文本来源
    # （provenance 必须在字段里写明，派生≠官方抓取；见 tools/mechanics/derive_219_text_capture.py）。
    additions_path = ROOT / 'data' / 'mechanics' / 'text-sources-additions.json'
    try:
        if additions_path.exists():
            additions = json.loads(additions_path.read_text(encoding='utf-8'))
            entry = additions.get(key)
            if entry and entry.get('sources'):
                return list(entry['sources'])
    except Exception:                                # noqa: BLE001
        return None
    return None


def missing_text_sources(version=None):
    pair = text_sources(version)
    if pair is None:
        return ['在线卡表（EN）', '在线卡表（ZH）']
    return [name for name, sha in zip(('在线卡表（EN）', '在线卡表（ZH）'), pair)
            if not (ONLINE / ('online-cards-%s%s.json' % ('zh-' if name.endswith('ZH）') else '', sha))).exists()]


def build():
    missing = missing_text_sources()
    if missing:
        raise SystemExit('缺少 %s 期的文本来源 %s：机制语义层不能由补丁增量推导，请先提供该期在线卡表快照'
                         % (_layout.game_version(), '、'.join(missing)))
    en, zh = load(EN_SHA), load(ZH_SHA, zh=True)
    records = []
    stats = collections.Counter()
    for cid in sorted(en):
        e, z = en[cid], zh[cid]
        en_text = (e.get('text') or {}).get('en-EN') or ''
        zh_text = (z.get('text') or {}).get('zh-Hans') or ''
        if not en_text.strip() and not zh_text.strip():
            stats['cards_without_effect_text'] += 1
            records.append(dict(card_id=cid, clauses=[], clauses_en=0, clauses_zh=0, aligned=True,
                effect_text_present=False))
            continue
        stats['cards_with_effect_text'] += 1
        def clean(clauses, lang):
            out = []
            for c in clauses:
                c = c.strip()
                # stray punctuation / quote fragments carry no meaning of their own
                if re.fullmatch(r'[\s"\'\u201c\u201d.,;:!?\-]*', c):
                    continue
                # a label that lost its body gets merged into the following clause
                if re.fullmatch(r'[A-Za-z ]{2,20}[:：]', c) or re.fullmatch(r'[\u4e00-\u9fff]{2,6}[:：]', c):
                    out.append(('LABEL', c))
                    continue
                out.append(('TEXT', c))
            merged, pending = [], None
            for kind, c in out:
                if kind == 'LABEL':
                    pending = c
                    continue
                merged.append((pending + ' ' + c).strip() if pending else c)
                pending = None
            if pending:
                merged.append(pending)
            return merged

        en_cl = clean(split_clauses(en_text, 'en'), 'en')
        zh_cl = clean(split_clauses(zh_text, 'zh'), 'zh')

        def label_of(s, lang):
            m = LABEL_RE.match(s)
            if not m:
                return None
            raw = m.group(1).strip().lower().replace(' ', '_')
            return raw

        title_text = ' '.join(str(x) for x in [((e.get('title') or {}).get('en-EN') or ''),
                                                ((z.get('title') or {}).get('zh-Hans') or '')])
        title_digits = set(re.findall(r'\d+', title_text))

        def annotate(clauses, lang):
            out = []
            for i, s in enumerate(clauses):
                triggers = classify(TRIGGERS, s)
                effects = classify(EFFECTS, s)
                target = classify(TARGETS, s)
                zone = classify(ZONES, s)
                units = classify(UNITS, s)
                if lang == 'en':
                    kws = [k for k in KEYWORDS if re.search(r'\b' + k.replace('_', '[ _]') + r'\b', s, re.I)]
                else:
                    kws = [k for k in KEYWORDS if KEYWORDS_ZH[k] in s]
                nums = [n for n in effect_numbers(s, lang) if str(n) not in title_digits]
                neg = bool(match_any(NEGATION, s)[0])
                bare = s.strip(' .。').lower().replace(' ', '_')
                if not effects and bare in KEYWORDS:
                    effects = [dict(label='keyword_grant', pattern='bare_keyword', matched=s.strip(' .。'))]
                    kws = [bare]
                if not effects and not kws and not triggers and not target:
                    status = 'unknown'
                elif effects and (triggers or target or zone):
                    status = 'parsed'
                else:
                    status = 'partial'
                out.append(dict(index=i, label=label_of(s, lang), status=status, text=s,
                    triggers=triggers, effects=effects, target=target, zone=zone, unit_types=units,
                    keywords=kws, negation=neg, numbers=nums, axes=axes_for(s, s)))
            return out

        en_ann = annotate(en_cl, 'en')
        zh_ann = annotate(zh_cl, 'zh')
        en_nums = sorted(set(n for c in en_ann for n in c['numbers']))
        zh_nums = sorted(set(n for c in zh_ann for n in c['numbers']))
        extra_en = [n for n in en_nums if n not in zh_nums]
        extra_zh = [n for n in zh_nums if n not in en_nums]
        en_kws = sorted(set(k for c in en_ann for k in c['keywords']))
        zh_kws = sorted(set(k for c in zh_ann for k in c['keywords']))
        en_neg = any(c['negation'] for c in en_ann)
        zh_neg = any(c['negation'] for c in zh_ann)
        numbers_agree = en_nums == zh_nums
        keywords_agree = set(en_kws) == set(zh_kws)
        negation_agree = en_neg == zh_neg
        for c in en_ann + zh_ann:
            stats['clauses_total'] += 1
            if c['status'] == 'unknown':
                stats['clauses_unknown_' + ('en' if c in en_ann else 'zh')] += 1
            else:
                stats['clauses_parsed_' + ('en' if c in en_ann else 'zh')] += 1
            if c['negation']:
                stats['clauses_with_negation'] += 1
        if not numbers_agree:
            stats['cards_numbers_disagree'] += 1
        if not keywords_agree:
            stats['cards_keywords_disagree'] += 1
        if not negation_agree:
            stats['cards_negation_disagree'] += 1
        records.append(dict(card_id=cid, name=(e.get('title') or {}).get('en-EN'),
            name_zh=(z.get('title') or {}).get('zh-Hans'),
            type=e.get('type'), nation=e.get('faction'), set=e.get('set'), rarity=e.get('rarity'),
            kredits=e.get('kredits'), operation_cost=e.get('operationCost'),
            attack=e.get('attack'), defense=e.get('defense'), attributes=e.get('attributes') or [],
            effect_text_present=True,
            clause_count_en=len(en_ann), clause_count_zh=len(zh_ann), clauses=en_ann, clauses_zh=zh_ann,
            cross_language=dict(numbers_agree=numbers_agree, keywords_agree=keywords_agree,
                negation_agree=negation_agree, en_numbers=en_nums, zh_numbers=zh_nums,
                extra_in_en=extra_en, extra_in_zh=extra_zh,
                en_keywords=en_kws, zh_keywords=zh_kws)))
    payload = json.dumps(records, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    sha = hashlib.sha256(payload).hexdigest()
    OUT.mkdir(parents=True, exist_ok=True)
    jsonl = OUT / f'clauses-{sha[:12]}.jsonl'
    with open(jsonl, 'w', encoding='utf-8') as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + '\n')
    total_clauses = sum((len(r['clauses']) if isinstance(r.get('clauses'), list) else 0) +
                        (len(r['clauses_zh']) if isinstance(r.get('clauses_zh'), list) else 0) for r in records)
    axes_count = collections.Counter()
    for r in records:
        for c in (r['clauses'] if isinstance(r.get('clauses'), list) else []) + \
                 (r['clauses_zh'] if isinstance(r.get('clauses_zh'), list) else []):
            for a in c['axes']:
                axes_count[a] += 1
    summary = dict(version=VERSION, game_version=_layout.game_version(), source_en_sha=EN_SHA, source_zh_sha=ZH_SHA,
        cards=len(records), cards_with_effect_text=stats['cards_with_effect_text'],
        cards_without_effect_text=stats['cards_without_effect_text'],
        clauses=total_clauses,
        clauses_parsed_en=stats['clauses_parsed_en'], clauses_unknown_en=stats['clauses_unknown_en'],
        clauses_parsed_zh=stats['clauses_parsed_zh'], clauses_unknown_zh=stats['clauses_unknown_zh'],
        clauses_with_negation=stats['clauses_with_negation'],
        cards_numbers_disagree=stats['cards_numbers_disagree'],
        cards_keywords_disagree=stats['cards_keywords_disagree'],
        cards_negation_disagree=stats['cards_negation_disagree'],
        cards_cross_language_agree=sum(1 for r in records if r.get('cross_language') and
            r['cross_language']['numbers_agree'] and r['cross_language']['keywords_agree']),
        axes_clause_counts=dict(sorted(axes_count.items())),
        content_sha256=sha, jsonl=str(jsonl),
        limitations=('Clause labels are extracted from the official text of each language independently; they are '
                     'an index, not an executable semantics. Clauses that match nothing stay `unknown` with their raw '
                     'text. Cross-language checks are card-level set comparisons (numbers/keywords/negation), not '
                     'clause alignment. No timing queue, priority or per-card exception is claimed.'))
    (OUT / f'summary-{sha[:12]}.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (OUT / 'LATEST').write_text(sha[:12] + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=1)[:2200])
    return summary

if __name__ == '__main__':
    build()
