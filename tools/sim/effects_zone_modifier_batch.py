# -*- coding: utf-8 -*-
r"""手牌／卡组区域修饰族批（ITEM-0091，2026-10-16；族批 sweep-zone-modifier）。

族＝**非场上区（手牌／卡组）的范围修正与区域动作**（族名口径见
`tools/analysis/gap_cost_ranking.py` 的 `zone.hand_deck_modifier`：`DECK_HAND_SCOPE_RE`）。
只通过 `effect_registry.pattern` 注册模板，由 `effect_registry.discover()` 按文件名自动发现
——**不修改任何既有文件**。

## 本层的消费者纪律（为什么规则这么严）

实测两条既有执行路径都**只跑 `compile_effect` 选中的那一条模板**，没有通用多步执行器：

  · 指令：`Actions.play_order`（`tools/sim/actions.py`）→ `compiled['run']`；
  · 部署：`deploy_effects.DeployEffectRule.apply` → `effect_lang.compile_effect(text, type)`
    （亡计另有白名单：`death_clause.DEATH_TEMPLATE_GUARDS`）。

因此本层只用**已有写点**（`inst.cost_delta`／`inst.action_cost_delta`／`inst.attack_delta`／
`inst.defense_delta`／`player.hand`／`player.deck`／`player.place`／`Deck.draw`），并且要求：

  1. **模板自己吃下整段牌文**（`_zone_clauses` 必须消费完整段文本；#2～#5 用 `^…$` 整句锚定），
     所以不会出现"一半子句被静默丢掉"；
  2. **整段文本上没有任何其它模板命中**（`_no_other_template`，与 `_matches` 同一"原文∧掩码"判定）
     ⇒ 本层模板必然是 `compile_effect` 的**选中**模板，既不会与既有模板重复结算，
     也不会出现"编译进了计划却永远不被执行"的假接线；
  3. **不接带从句前缀的写法**：`亡计：`／`钳击：`／`揭示：` 前缀与句首触发/条件从句一律不命中
     ——它们各自的派发消费者不在本层（亡计要 `death_clause` 白名单，触发型要观察者，
     条件型要 `condition_slot`），接了只会"编译涨、打不出去"；
  4. 说不清就 `None`，未核实口径写进 `assumption`；随机一律走引擎 RNG（`random_ops.effect_rng`）。

## 承接的真实牌（逐卡一句；测试逐卡 pin）

  1. `zone_modifier_batch`（「使<区间>中所有<筛选>获得<修正…>」，可含逗号并列的第二个同形子句）
       · `standard_ammo`（指令）「使手中和卡组中所有友方单位获得 -1 花费和 -1 行动花费。」
       · `national_service`（指令）「使卡组中所有英国单位获得 +2 防御力，使卡组中所有英国指令和
         反制获得 -1 花费。」
  2. `draw_until_hand_size`「（双方）抽数张牌，直到手牌数为 N／与敌方相同。」
       · `phoney_war`（指令）「双方抽数张牌，直到手牌数为 8。」
       · `enigma`（指令）「抽数张牌，直到友方手牌数与敌方相同。」
  3. `enemy_hand_discard_by_cost`「敌方随机弃掉 N 张花费不大于 M 的手牌。」
       · `u375`（指令）「敌方随机弃掉 1 张花费不大于 5 的手牌。」
  4. `hand_best_cost_to_support`「将双方手牌中花费最高的单位加入各自支援阵线。」
       · `gambit`（指令）
  5. `named_into_enemy_deck`「将 N 张“X”加入敌方卡组。」
       · `expeditionary_corps`（步兵，部署）「部署：将 1 张“抵抗”加入敌方卡组。」

## 明确拒绝（逐条给出原因；测试逐条钉住）

  · **已由既有模板承接 ⇒ 本层模板抢不到选中位**（多条子句只跑一条，接了＝编译涨而不执行）：
    `special_delivery`（`draw`）／`kettenkrad`（`bounce_to_hand`）／
    `116th_infantry_regiment`（`self_buff`）／`last_ditch_force`（`attack_delta`+2）／
    `40th_cavalry_regiment`（`lose_cp`；其亡计半句另见下条）。
  · **亡计正文**：`175th_motorized`「亡计：使手牌和卡组中的所有苏联坦克获得 -1 花费。」／
    `40th_cavalry_regiment` 的亡计半句——`death_clause.DEATH_TEMPLATE_GUARDS` 是**白名单**，
    新模板要执行必须在共享文件里加一行（模板名＋守门函数）⇒ 本层不接，改由报告上交 Lead。
  · **触发/条件从句型**（缺观察者/条件槽消费者）：`m3_lee`「移至前线时，使卡组中的所有单位获得
    +1 攻击力。」（`effects_zone_move` 只把"移至前线"当效果，没有 body 派发）／
    `3rd_kure_snlf`「友方洗切友方卡组时…」／`27_fsiliers`「德国单位加入手牌时…」／
    `4th_guards_rifles`「若在手中，敌方每抽 1 张牌…」／
    `4th_brigade_nz`「部署：若手牌数小于 3，抽牌直至手牌数为 3。」（`condition_slot` 只建模
    "若有友方<筛选>"与指挥点条件，"手牌数小于 N" 未建模 ⇒ 部署路径 fail-closed）。
  · **常驻/被动但没有读取方**：`pzl_p_11`「使手牌中所有流亡牌获得 -1 花费。」／
    `big_red_one`「友方手牌花费为 4。」——手牌**花费光环**没有 `auras` 读取方（只有
    `inst.cost_delta` 这种一次性写入），且单位牌无 `部署：` 前缀 ⇒ 与
    `effects_aura` 拒绝 `pzl_p_11` 同一口径。本层因此要求：**区间词必须含「卡组」，或筛选词
    自带阵营词**（纯"手牌中所有X"的写法一律拒绝）。
  · `finnish_boys`「友方手牌无法被弃掉。」（手牌弃置豁免没有消费者）／
    `royal_scots`（随机目标改道）／`colonial_dreams`「手牌中单位数最多的玩家抽 2 张牌。」
    （并列口径未核实，不猜）／`monsoon_rain`（"手中和/或场上"二选一说不清）／
    `bletchley_park`（敌方手牌＋场上返回卡组顶，混合区间）／`corps_command`／`ijn_yamato`／
    `victory_garden`／`way_of_subjects`（授予他方引号能力，`grant_ability` 的消费面）／
    `your_courage`（第一句"使手中的协力牌获得 -1 花费"刻意不用"所有"、无阵营词 ⇒ 按上条拒绝，
    整卡因此不完整）／`front_and_homeland`／`swift_victory`（另有未建模句子 ⇒ 不半编译）。

## 未核实口径（写进 `assumption`）

  · 「使<区间>中所有…」的区间＝**施放者自己的**手牌/卡组（`敌方手牌`/`敌方卡组` 一律拒绝）；
  · 「花费」的判定用**当前花费**（`Instance.current_cost`＝印刷花费＋实例修正），
    与"印刷花费"两种读法在存在减费时不同，差异未核实；
  · 「加入敌方卡组」沿用 `effects_scaling_batch` 的既有口径：加入牌库**底**、**不洗切**
    （牌文写"加入"而非"洗入"）；
  · `gambit` 的"花费最高"并列时取**手牌顺序最靠前**的一张；某一方支援阵线已满则该方不加入；
  · `u375` 的"随机"＝引擎 RNG（裁定 R2），同一 seed 可复现。
"""
import re

from actions import Mutation
from effect_lang import _parse_filter_token, mask_trigger_clauses
from effect_registry import PATTERNS, declare_priority, pattern
from facts import DECK, DISCARD, HAND, SUPPORT

PRIORITY = ('zone_modifier_batch',
            'draw_until_hand_size',
            'enemy_hand_discard_by_cost',
            'hand_best_cost_to_support',
            'named_into_enemy_deck')
declare_priority(PRIORITY)
MINE = frozenset(PRIORITY)

# 只认"打出即结算"的指令文本（无前缀）或部署前缀；亡计/钳击/揭示/抉择的前缀与从句一律不命中
# goal 第 28 批：「亡计：」前缀也接受——死亡路径的**白名单**（`death_clause.DEATH_TEMPLATE_GUARDS`）
# 才是执行守门，与既有亡计模板（如 `draw`）同口径；本层仍不接钳击/揭示/抉择从句。
_PREFIX = r'^(?:部署：|战吼：|亡计：)?'
_TAIL = r'[。；]?\s*$'
_QUOTE_RE = re.compile(r'[“”"‘’]')
# 有裁定但卡池无可用字段（R22 卡名前缀／R26 id 名单／R23 单位词条），或本层明确不做的区间/筛选
_REFUSED_WORDS = ('敌方', '对手', '明牌', '构筑之外', '海军', '特种', '精英', '主国', '流亡',
                  '随机分配', '复制')
UNIT_TYPES = ('infantry', 'tank', 'artillery', 'fighter', 'bomber')
EXTRA_TYPE_WORDS = {'指令': ('order',), '反制': ('countermeasure',)}
ZONE_WORDS = {'手中': 'hand', '手牌': 'hand', '卡组': 'deck', '牌库': 'deck'}
_ZONE_TOKEN = r'(?:手中|手牌|卡组|牌库)'
# goal 第 28 批：牌文有「卡组中**的**所有…」这种带「的」的写法（`175th_motorized` 的亡计正文）
_ZONE_PHRASE = r'(?P<zones>(?:' + _ZONE_TOKEN + r'(?:和|、|及)?)+)(?:中|里)?的?'
# 「使<区间>中所有<筛选>获得<修正…>」；一个句子里可以有多个这样的子句（用 ，/。 分隔）
_CLAUSE_RE = re.compile(r'使 *' + _ZONE_PHRASE + r' *所有 *(?P<filter>[^，。；]{1,24}?)'
                        r'获得 *(?P<mods>[^，。；]{1,40})')
_MOD_RE = re.compile(r'(?P<sign>[-+])?(?P<value>\d+) *(?P<field>行动花费|花费|攻击力|防御力)')
_PANEL_RE = re.compile(r'\+(?P<attack>\d+)\+(?P<defense>\d+)')
_AT_LEAST_RE = re.compile(r'，? *至少为 *\d+')

# ── #2～#5 的整句锚定（`^…$`，全句吃下 ⇒ 不会半编译）──────────────────────
_DRAW_UNTIL_RE = re.compile(
    _PREFIX + r'(?P<who>双方|友方|我方)?抽数张牌，直到'
              r'(?:(?P<equal>友方手牌数与敌方相同)|手牌数为 *(?P<size>\d+))' + _TAIL)
_ENEMY_DISCARD_RE = re.compile(
    _PREFIX + r'敌方随机弃掉? *(?P<count>\d+) *张(?P<spec>[^，。；]{0,16}?)手牌' + _TAIL)
_BEST_TO_SUPPORT_RE = re.compile(
    _PREFIX + r'将双方手牌中花费最高的单位加入各自支援阵线' + _TAIL)
_NAMED_ENEMY_DECK_RE = re.compile(
    _PREFIX + r'将 *(?P<count>\d+) *张[“"](?P<name>[^”"]+)[”"]加入敌方卡组' + _TAIL)

ZONE_ASSUMPTION = (
    '区间＝**施放者自己**的手牌/卡组（敌方手牌/卡组、明牌、构筑之外一律拒绝）；'
    '「花费」判定用**当前花费**（Instance.current_cost＝印刷花费＋实例修正），与"印刷花费"'
    '两种读法在存在减费时不同、差异未核实；写入只用既有写点（cost_delta／action_cost_delta／'
    'attack_delta／defense_delta），不新增消费者')
DRAW_UNTIL_ASSUMPTION = (
    '「抽数张牌，直到手牌数为 N」＝结算时读当前手牌数、抽 max(0, N−手牌数) 张（结算时读取，'
    '非打出时锁定）；"双方"＝两边各自补齐到 N；抽牌复用 Deck.draw（手牌上限 9／疲劳／抽牌事件'
    '同一实现）；牌库不足时按官方疲劳口径处理')
DISCARD_ASSUMPTION = (
    '「花费不大于 M」用**当前花费**判定（Instance.current_cost）；随机＝引擎 RNG'
    '（random_ops.effect_rng，裁定 R2 同种子可复现）；候选不足时能弃几张弃几张并如实回报')
GAMBIT_ASSUMPTION = (
    '"花费最高"用**当前花费**比较，并列时取手牌顺序最靠前的一张；某方支援阵线已满则该方不加入'
    '（不挤掉既有单位）；入场的单位记 deployed_turn＝当前回合（召唤失调，与 spawn_ops 同口径）')
NAMED_DECK_ASSUMPTION = (
    '「加入敌方卡组」沿用 effects_scaling_batch 的既有口径：加入牌库**底**、**不洗切**'
    '（牌文写"加入"而不是"洗入"）；按卡名在卡池取同名第一张（与 add_named_to_hand 同口径）；'
    '新建实例（gs.new_instance），不扣费、不发 deploy 事件')

_GUARD_DEPTH = []


def _no_other_template(text):
    """整段文本上是否有**其它**模板命中（与 `effect_lang._matches` 同一"原文∧掩码"判定）。

    本层模板只在"自己是唯一承接者"时命中 ⇒ 必然是 `compile_effect` 选中的那条，
    既不会与既有模板重复结算，也不会出现"进了计划却永远不执行"的假接线。
    重入时返回 True（＝按"有别的模板"处理，fail-closed）。
    """
    if _GUARD_DEPTH:
        return True
    _GUARD_DEPTH.append(1)
    try:
        masked = mask_trigger_clauses(text)
        need = masked != text
        for name, builder in PATTERNS:
            if name in MINE:
                continue
            if not builder(None, None, text, None):
                continue
            if need and builder(None, None, masked, None) is None:
                continue
            return True
        return False
    finally:
        _GUARD_DEPTH.pop()


def _refused_words(text):
    return tuple(word for word in _REFUSED_WORDS if word in (text or ''))


def _body(text):
    """去掉部署/战吼前缀与结尾句读；带其它效果前缀（亡计/钳击/揭示/抉择/指令）返回 None。"""
    body = (text or '').strip()
    body = re.sub(r'^(?:部署：|战吼：|亡计：)\s*', '', body)
    # goal 第 28 批：「亡计：」由 `death_clause.DEATH_TEMPLATE_GUARDS` 白名单守门 ⇒ 这里放行；
    # 钳击/揭示/抉择/指令仍返回 None（各自有别的消费者，本层不越权）。
    if re.match(r'^(?:钳击：|揭示：|抉择：|指令：)', body):
        return None
    return body.strip().rstrip('。；').strip()


def _spec_note(spec):
    return {'zones': list(spec['zones']), 'side': spec.get('side'),
            'factions': list(spec['factions']) or None,
            'types': list(spec['types']) if spec['types'] else None,
            'cost_eq': spec['cost_eq'], 'cost_le': spec['cost_le'],
            'cost_parity': spec['cost_parity']}


def _parse_zone_filter(raw, zones):
    """「<友方>?<奇数|偶数花费的>?<花费不大于 N 的>?<国家>?<兵种|指令|反制>?<单位|牌>?」→ spec。

    拒绝优先：引号卡名、敌方/对手/明牌/构筑之外/海军/特种/精英/主国/流亡、并列中的未登记词。
    """
    text = (raw or '').strip()
    if not text or _QUOTE_RE.search(text):
        return None
    if _refused_words(text):
        return None
    spec = {'zones': tuple(zones), 'factions': (), 'types': None, 'side': None,
            'cost_le': None, 'cost_eq': None, 'cost_parity': None}
    for side_word, side_key in (('友方', 'self'), ('我方', 'self')):
        if text.startswith(side_word):
            spec['side'] = side_key
            text = text[len(side_word):]
            break
    if text.startswith(('敌方', '对手', '双方')):
        return None
    match = re.match(r'(奇数|偶数)花费的', text)
    if match:
        spec['cost_parity'] = 1 if match.group(1) == '奇数' else 0
        text = text[match.end():]
    else:
        match = re.match(r'花费不大于 *(\d+) *的', text)
        if match:
            spec['cost_le'] = int(match.group(1))
            text = text[match.end():]
        else:
            match = re.match(r'花费为 *(\d+) *的', text)
            if match:
                spec['cost_eq'] = int(match.group(1))
                text = text[match.end():]
    is_unit = text.endswith('单位')
    if is_unit:
        text = text[:-len('单位')]
    elif text.endswith('卡牌'):
        text = text[:-len('卡牌')]
    elif text.endswith('牌'):
        text = text[:-len('牌')]
    text = text.strip()
    if not text:
        if not is_unit and spec['cost_eq'] is None and spec['cost_le'] is None \
                and spec['cost_parity'] is None:
            return None
        if is_unit:
            spec['types'] = UNIT_TYPES
        return _zone_filter_gate(spec)
    types, factions = [], []
    for token in re.split(r'[和或、]', text):
        token = token.strip()
        if not token:
            continue
        parsed = _parse_zone_token(token)
        if parsed is None:
            return None
        token_factions, token_types = parsed
        factions.extend(token_factions)
        types.extend(token_types)
    spec['types'] = tuple(dict.fromkeys(types)) or None
    spec['factions'] = tuple(dict.fromkeys(factions))
    if is_unit and not spec['types']:
        spec['types'] = UNIT_TYPES
    if not (spec['types'] or spec['factions'] or spec['cost_eq'] is not None
            or spec['cost_le'] is not None or spec['cost_parity'] is not None):
        return None
    return _zone_filter_gate(spec)


def _parse_zone_token(token):
    """单个筛选词 → (factions, types)；判不出返回 None。

    在 `_parse_filter_token` 之外补两处它覆盖不到的拼接形：裸「指令／反制」与
    「<国家>指令／反制」（与 `effects_develop_draw_batch._parse_extra` 同一补法）。
    """
    if token in EXTRA_TYPE_WORDS:
        return ((), EXTRA_TYPE_WORDS[token])
    parsed = _parse_filter_token(token)
    if parsed is not None:
        kind, value = parsed
        if kind == 'faction':
            return ((value,), ())
        if kind == 'types':
            return ((), tuple(value))
        if kind == 'combo':
            return ((value[0],), tuple(value[1]))
        return None
    for word, extra in EXTRA_TYPE_WORDS.items():
        if token.endswith(word) and len(token) > len(word):
            head = _parse_filter_token(token[:-len(word)])
            if head is not None and head[0] == 'faction':
                return ((head[1],), tuple(extra))
    return None


def _zone_filter_gate(spec):
    """区间纪律：必须含「卡组」，或筛选词自带**归属词**（友方／我方）——纯"手牌中所有X"一律拒绝。

    理由：手牌限定的花费/面板修正若既没有区间词也没有归属词，就无法与"常驻手牌光环"
    （没有 `auras` 读取方）区分；历史 `hand_cost_delta` 也要求写明「友方手牌／敌方手牌」，
    `effects_aura` 对 `pzl_p_11` 的拒绝是同一口径。
    """
    if 'deck' in spec['zones'] or spec.get('side') == 'self':
        return spec
    return None


def _parse_mods(raw):
    """「-1 花费和 -1 行动花费」/「+2 防御力」/「+1+1」→ [(field, value)] 或 None。"""
    text = _AT_LEAST_RE.sub('', (raw or '')).strip().rstrip('。；').strip()
    out = []
    while text:
        match = _PANEL_RE.match(text)
        if match:
            out.append(('+A+D', (int(match.group('attack')), int(match.group('defense')))))
            text = text[match.end():].strip()
        else:
            match = _MOD_RE.match(text)
            if match is None:
                return None
            value = int(match.group('value'))
            if match.group('sign') == '-':
                value = -value
            field = {'花费': 'cost', '行动花费': 'action_cost',
                     '攻击力': 'attack', '防御力': 'defense'}[match.group('field')]
            out.append((field, value))
            text = text[match.end():].strip()
        if text.startswith(('和', '、', '及')):
            text = text[1:].strip()
        elif text:
            return None
    return out or None


def _card_matches(facts, card_id, spec):
    card = facts.get(card_id)
    if spec['factions'] and card['faction'] not in spec['factions']:
        return False
    if spec['types'] and card['type'] not in spec['types']:
        return False
    cost = card['cost']
    if spec['cost_le'] is not None and not (type(cost) is int and cost <= spec['cost_le']):
        return False
    if spec['cost_eq'] is not None and cost != spec['cost_eq']:
        return False
    if spec['cost_parity'] is not None and not (type(cost) is int and cost % 2 == spec['cost_parity']):
        return False
    return True


def _zone_instances(gs, side_, zones):
    player = gs.players[side_]
    out = []
    for zone in zones:
        bucket = player.hand if zone == 'hand' else player.deck
        for inst in bucket:
            if inst not in out:
                out.append(inst)
    return out


def _apply_mods(inst, mods):
    applied = []
    for field, value in mods:
        if field == '+A+D':
            attack, defense = value
            inst.attack_delta += attack
            inst.defense_delta += defense
            applied.append(('panel', attack, defense))
        elif field == 'cost':
            inst.cost_delta += value
            applied.append(('cost', value))
        elif field == 'action_cost':
            inst.action_cost_delta += value
            applied.append(('action_cost', value))
        elif field == 'attack':
            inst.attack_delta += value
            applied.append(('attack', value))
        elif field == 'defense':
            inst.defense_delta += value
            applied.append(('defense', value))
    return applied


@pattern('zone_modifier_batch')
def _zone_modifier_batch(actions, side, text, card_id):
    """「使<手牌/卡组>中所有<筛选>获得<±N 花费/行动花费/攻防>…」（可含逗号并列的多个子句）。"""
    full = text or ''
    if _refused_words(full):
        return None
    body = _body(full)
    if not body:
        return None
    matches = list(_CLAUSE_RE.finditer(body))
    if not matches:
        return None
    if _CLAUSE_RE.sub('', body).strip(' \t\r\n，,。；;'):
        return None                      # 还有本层没建模的内容 ⇒ 不半编译
    clauses = []
    for match in matches:
        zones = [ZONE_WORDS[token] for token in
                 re.findall(_ZONE_TOKEN, match.group('zones'))]
        zones = tuple(dict.fromkeys(zones))
        spec = _parse_zone_filter(match.group('filter'), zones)
        if spec is None:
            return None
        mods = _parse_mods(match.group('mods'))
        if mods is None:
            return None
        clauses.append((spec, mods, match.group(0)))
    if _no_other_template(full):
        return None

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法判定手牌/卡组'}
        gs = actions_.gs
        facts = gs.facts
        base = {'name': 'zone_modifier_batch', 'clauses': [_spec_note(spec) for spec, _, _ in clauses],
                'assumption': ZONE_ASSUMPTION}
        changed, empty_clauses = [], []
        for spec, mods, raw in clauses:
            hit = 0
            for inst in _zone_instances(gs, side_, spec['zones']):
                if not _card_matches(facts, inst.card_id, spec):
                    continue
                applied = _apply_mods(inst, mods)
                hit += 1
                changed.append({'inst': inst.inst, 'card_id': inst.card_id,
                                'zone': inst.zone, 'applied': applied,
                                'cost_delta': inst.cost_delta,
                                'action_cost_delta': inst.action_cost_delta,
                                'attack_delta': inst.attack_delta,
                                'defense_delta': inst.defense_delta})
                actions_.mutations.append(Mutation('zone_modifier_batch', inst, by=side_,
                                                   zone=inst.zone, mods=applied))
                gs.log.append(('zone_modifier_batch', side_, inst.inst, inst.card_id,
                               inst.zone, tuple(applied)))
            if hit == 0:
                empty_clauses.append(raw)
        return dict(base, ok=True, changed=changed, count=len(changed),
                    clauses_applied=len(clauses) - len(empty_clauses),
                    clauses_empty=empty_clauses)

    return {'name': 'zone_modifier_batch', 'run': run, 'requires_target': False,
            'clauses': len(clauses), 'assumption': ZONE_ASSUMPTION}


@pattern('draw_until_hand_size')
def _draw_until_hand_size(actions, side, text, card_id):
    """「（双方）抽数张牌，直到手牌数为 N／与敌方相同。」"""
    match = _DRAW_UNTIL_RE.match((text or '').strip())
    if match is None:
        return None
    who = match.group('who')
    equal = match.group('equal') is not None
    size = None if equal else int(match.group('size'))
    if _no_other_template(text):
        return None

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法抽牌'}
        gs = actions_.gs
        deck = getattr(actions_, 'deck', None)
        if deck is None or getattr(deck, 'gs', None) is not gs:
            return {'ok': False, 'reason': '未接入整局牌库上下文，无法抽牌'}
        base = {'name': 'draw_until_hand_size', 'who': who, 'equal_to_enemy': equal,
                'target_size': size, 'assumption': DRAW_UNTIL_ASSUMPTION}
        sides = ['self', 'opp'] if who == '双方' else [side_]
        results = {}
        for each in sides:
            player = gs.players[each]
            want = len(gs.players['opp' if each == 'self' else 'self'].hand) if equal else size
            need = want - len(player.hand)
            if need <= 0:
                results[each] = {'drawn': [], 'count': 0, 'target': want,
                                 'reason': '手牌数已达到目标（零改动）'}
                continue
            drawn = deck.draw(each, need, actions=actions_)
            results[each] = {'drawn': list(drawn['drawn']), 'count': len(drawn['drawn']),
                             'target': want, 'fatigue_damage': drawn['fatigue_damage']}
        return dict(base, ok=True, sides=results,
                    drawn=[inst for row in results.values() for inst in row['drawn']])

    return {'name': 'draw_until_hand_size', 'run': run, 'requires_target': False,
            'who': who, 'equal_to_enemy': equal, 'size': size,
            'assumption': DRAW_UNTIL_ASSUMPTION}


@pattern('enemy_hand_discard_by_cost')
def _enemy_hand_discard_by_cost(actions, side, text, card_id):
    """「敌方随机弃掉 N 张花费不大于 M 的手牌。」（随机源＝引擎 RNG）"""
    match = _ENEMY_DISCARD_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    raw = match.group('spec').strip()
    if count < 1:
        return None
    cost_le = cost_eq = None
    if raw:
        inner = re.match(r'^花费不大于 *(\d+) *的$', raw)
        if inner is not None:
            cost_le = int(inner.group(1))
        else:
            inner = re.match(r'^花费为 *(\d+) *的$', raw)
            if inner is None:
                return None
            cost_eq = int(inner.group(1))
    if _no_other_template(text):
        return None

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法判定敌方手牌'}
        gs = actions_.gs
        facts = gs.facts
        opponent = 'opp' if side_ == 'self' else 'self'
        player = gs.players[opponent]
        base = {'name': 'enemy_hand_discard_by_cost', 'count': count,
                'cost_le': cost_le, 'cost_eq': cost_eq,
                'assumption': DISCARD_ASSUMPTION}
        pool = [inst for inst in player.hand if _cost_ok(inst, facts, cost_le, cost_eq)]
        if not pool:
            return dict(base, ok=True, discarded=[], reason='敌方手牌没有满足花费限定的牌（零改动）')
        import random_ops
        rng = random_ops.effect_rng(actions_)
        picked = []
        candidates = list(pool)
        for _ in range(min(count, len(candidates))):
            chosen = rng.choose(candidates)
            candidates.remove(chosen)
            picked.append(chosen)
        for inst in picked:
            player.hand.remove(inst)
            inst.move_to(DISCARD)
            player.discard.append(inst)
            actions_.mutations.append(Mutation('enemy_hand_discard_by_cost', inst,
                                               by=side_, owner=opponent))
            gs.log.append(('enemy_hand_discard_by_cost', side_, inst.inst, inst.card_id))
        return dict(base, ok=True, discarded=[inst.inst for inst in picked],
                    card_ids=[inst.card_id for inst in picked],
                    shortfall=count - len(picked), pool_size=len(pool))

    return {'name': 'enemy_hand_discard_by_cost', 'count': count,
            'cost_le': cost_le, 'cost_eq': cost_eq, 'run': run,
            'requires_target': False, 'assumption': DISCARD_ASSUMPTION}


def _cost_ok(inst, facts, cost_le, cost_eq):
    if cost_le is None and cost_eq is None:
        return True
    cost = inst.current_cost(facts)
    return cost == cost_eq if cost_eq is not None else cost <= cost_le


@pattern('hand_best_cost_to_support')
def _hand_best_cost_to_support(actions, side, text, card_id):
    """「将双方手牌中花费最高的单位加入各自支援阵线。」（gambit）"""
    match = _BEST_TO_SUPPORT_RE.match((text or '').strip())
    if match is None:
        return None
    if _no_other_template(text):
        return None

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法判定双方手牌'}
        gs = actions_.gs
        facts = gs.facts
        base = {'name': 'hand_best_cost_to_support', 'zones': ['hand'],
                'destination': SUPPORT, 'assumption': GAMBIT_ASSUMPTION}
        placed = {}
        for each in ('self', 'opp'):
            player = gs.players[each]
            units = [inst for inst in player.hand if facts.is_unit(inst.card_id)]
            if not units:
                placed[each] = {'placed': [], 'reason': '该方手牌里没有单位（零改动）'}
                continue
            best = None
            for inst in units:
                if best is None or inst.current_cost(facts) > best[0]:
                    best = (inst.current_cost(facts), inst)
            cost, best = best
            if player.free_slots(SUPPORT) <= 0:
                placed[each] = {'placed': [], 'card_id': best.card_id,
                                'reason': '该方支援阵线已满（零改动）'}
                continue
            player.hand.remove(best)
            slot = player.place(best, SUPPORT)
            if slot is None:                    # 预检后不可达；真出现就如实报错
                return dict(base, ok=False, reason='支援阵线在置入时已满，加入失败')
            best.deployed_turn = gs.turn         # 召唤失调口径（同 spawn_ops.spawn_unit）
            actions_.mutations.append(Mutation('hand_best_cost_to_support', best, by=each,
                                               zone=SUPPORT, slot=slot, cost=best.current_cost(facts)))
            gs.log.append(('hand_best_cost_to_support', each, best.inst, best.card_id, slot))
            placed[each] = {'placed': [best.inst], 'card_id': best.card_id, 'slot': slot,
                            'cost': best.current_cost(facts)}
        return dict(base, ok=True, sides=placed,
                    placed=[row['placed'][0] for row in placed.values() if row.get('placed')])

    return {'name': 'hand_best_cost_to_support', 'run': run, 'requires_target': False,
            'zones': ('hand',), 'destination': SUPPORT, 'assumption': GAMBIT_ASSUMPTION}


@pattern('named_into_enemy_deck')
def _named_into_enemy_deck(actions, side, text, card_id):
    """「将 N 张“X”加入敌方卡组。」（新建实例，加牌库底、不洗切）"""
    match = _NAMED_ENEMY_DECK_RE.match((text or '').strip())
    if match is None:
        return None
    count = int(match.group('count'))
    name = match.group('name').strip()
    if count < 1 or not name:
        return None
    if _no_other_template(text):
        return None

    def run(actions_, side_, target=None, **_ignored):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法判定卡池'}
        gs = actions_.gs
        facts = gs.facts
        found = [cid for cid, raw in facts.catalog.cards.items() if raw.get('name') == name]
        base = {'name': 'named_into_enemy_deck', 'card_name': name, 'count': count,
                'destination': 'opp_deck', 'assumption': NAMED_DECK_ASSUMPTION}
        if not found:
            return dict(base, ok=False, added=[], reason='卡池里没有“%s”' % name)
        opponent = 'opp' if side_ == 'self' else 'self'
        player = gs.players[opponent]
        made = []
        for _ in range(count):
            inst = gs.new_instance(found[0], opponent, DECK)
            player.deck.append(inst)
            made.append(inst.inst)
            actions_.mutations.append(Mutation('named_into_enemy_deck', inst, by=side_,
                                               owner=opponent, zone=DECK))
            gs.log.append(('named_into_enemy_deck', side_, inst.inst, inst.card_id, opponent))
        return dict(base, ok=True, added=made, card_id=found[0],
                    deck_size=len(player.deck))

    return {'name': 'named_into_enemy_deck', 'count': count, 'card_name': name,
            'run': run, 'requires_target': False, 'assumption': NAMED_DECK_ASSUMPTION}
