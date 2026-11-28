"""目标／选择层：把"目标与范围都由牌文说清"的句式编译成可执行动作。

为什么单列一层：拆分前 60 个模板都堆在 tools/sim/effect_lang.py 里，任何并行新增都要改
同一个文件。本模块只通过 `effect_registry.pattern` 注册模板，由
`effect_registry.discover()` 按文件名自动发现——**不需要也不得**修改 effect_lang.py。

本层只有两条判定规则，两条都收紧在"说不清就拒绝"：

  1. **整张牌只有这一句效果**（`_sole_effect_match`）：命中句必须是该牌文里唯一的非从句句；
     其余句子只允许是纯触发／条件从句。像「使前线 1 个敌方单位撤退。然后若前线没有单位，
     将 2 个“第 2 伞兵旅”加入前线。」这种牌，只编译前半句会让整张牌看起来"已覆盖"——
     本层拒绝，宁可把它留给"未命中"（compile_all 的其它模板仍可各自处理别的句子）。
  2. **目标限定词整串可解释**（`_parse_filter`）：阵营／兵种／国家过滤必须被
     effect_lang 的过滤器解析整串吃下；"总部"这类混合对象、引号卡名、未登记阵营一律拒绝。

已编译（每条都有真实牌文正例，逐卡 pin 见 tools/sim/test_sim_effects_targeting.py）：
  · `damage_target_in_zone`  ：对敌方[支援阵线|前线] 1 个目标造成 N 点伤害
        正例 101st_airborne「部署：对敌方支援阵线 1 个目标造成 2 点伤害。」
  · `retreat_target_filtered`：使[战线] 1 个[阵营]<兵种/阵营过滤>撤退
        正例 raaf_lightning_f4「部署：使 1 个敌方单位撤退。」
             m16_halftrack「部署：使 1 个敌方空军或步兵撤退。」
  · `retreat_group_filtered` ：使[战线]所有[阵营]<兵种/阵营过滤>单位撤退
        正例 churchill_mk_iii_avre「部署：使所有敌方陆军撤退。」
             delaying_tactics「使前线所有单位撤退。」

**明确拒绝**的句式（卡号 → 理由，真实牌文由测试从卡池取，拒绝同样可核对）：
  · tsu_regiment「部署：指定 1 个单位。／亡计：消灭目标单位。」：只写"指定"，后续结算在
    另一句的亡计里，需要"被指认的那个单位"这一持续指认状态，本层没有该状态 → 拒绝；
  · tiger_moth「部署：使 1 个友方单位获得 +1 防御力，使其攻击力等同于其防御力。」：
    "其"指前一句刚获得防御力的那个单位（外部先行词），单独编译后半句会作用错对象；
  · 327th_pathfinders_vet「友方回合开始时，随机使 1 个敌方单位撤退。」：
    选靶交给随机，施放者不能指定 → 不是本层能编译的形状；
  · hummel「部署：若有友方坦克，使 1 个敌方单位撤退。」／list_regiment
    「部署：若友方占领了前线，使 1 个敌方单位撤退。」：条件句按无条件执行会改错状态
    （与 effect_lang 的 grant_cp_slot 同一口径）；
  · winter_offensive／winter_warfare／152mm_howitzer_gun「对所有目标造成 N 点伤害。」：
    "所有目标"是否包含双方总部、是否包含双方单位均未查证 → 拒绝；
  · a_few_good_men 等「从 3 张随机…精英单位中选择 1 张加入手牌。」：随机＋精英未建模；
  · matsue_regiment 等「选择并弃 1 张牌，…」：需要玩家选择输入，本层未建模；
  · 5e_chasseurs／chasing_shadows「指向 1 个单位，使其移至前线。」：
    "指认＋移动"的组合，本层未建模。

随机：本层三条模板都不涉及随机（不调用 rng），因此没有 Python 全局 random 依赖
（由测试对源码做静态检查）。
"""
import re

from actions import Mutation
from damage import damage_unit
from effect_registry import declare_priority, pattern
from facts import FRONTLINE, SUPPORT

# 本层模板的择优顺序（相对顺序；文件末尾用 `declare_priority(PRIORITY)` 交给注册表）。
# 为什么可以安全声明：三条模板都不与历史 PRIORITY 里的模板争抢——正例在拆分前全部是
# "未命中"牌，已逐卡 pin（测试里的 hit sets），且没有一张既有牌同时命中本层与更早的模板
# （漂移守卫 test_no_existing_card_changes_its_chosen_template 逐卡验证）。
PRIORITY = ('damage_target_in_zone', 'retreat_target_filtered', 'retreat_group_filtered')

# 牌文里的战线名 → 状态层的区常量（不能拿中文直接比 inst.zone）
ZONE_WORDS = {'前线': FRONTLINE, '支援阵线': SUPPORT}
ZONE_LABELS = {SUPPORT: '支援阵线', FRONTLINE: '前线'}
# 阵营词只收"敌方／友方"；不确定的写法一律拒绝
SIDE_WORDS = {'敌方': 'opp', '友方': 'self'}
SIDE_LABELS = {'opp': '敌方', 'self': '友方'}

# 结算时机前缀：不是效果本身，允许出现在效果句首
EFFECT_PREFIXES = ('部署：', '亡计：', '指令：')

# "整句只是一个触发／条件从句"：用于 `_sole_effect_match` 放行别的句子。
# 从句内不允许逗号（与 effect_lang.mask_trigger_clauses 同口径）。
CLAUSE_ONLY_RE = re.compile(r'^(?:[^，。]{2,44}?[时后]|(?:若|如果)[^，。]{0,40})[，,]?$')


def _other(side):
    return 'opp' if side == 'self' else 'self'


def _owner(side_, relative):
    """相对阵营（'self'/'opp'/None）→ 本局实际阵营。"""
    if relative is None:
        return None
    return side_ if relative == 'self' else _other(side_)


def _sentences(text):
    return [part.strip() for part in re.split(r'[。；]', text or '') if part.strip()]


def _strip_prefix(sentence):
    out = sentence.strip()
    changed = True
    while changed:
        changed = False
        for prefix in EFFECT_PREFIXES:
            if out.startswith(prefix):
                out = out[len(prefix):].strip()
                changed = True
    return out


def _sole_effect_match(text, regex):
    """当"整张牌只有这一句效果"时返回该句的 fullmatch，否则 None。

    拒绝优先：任何一句既不是本层模板、也不是纯触发／条件从句，就说明这张牌还有本层
    没建模的结算，整条命中作废（不把"部分语义"当完整）。
    """
    matched = None
    for sentence in _sentences(text):
        found = regex.fullmatch(_strip_prefix(sentence))
        if found is None:
            if not CLAUSE_ONLY_RE.match(sentence):
                return None
            continue
        if matched is not None:
            return None          # 两句都像本层模板 → 说不清，拒绝
        matched = found
    return matched


def _effect_lang():
    """惰性取 effect_lang（本模块在 effect_lang 的 discover() 里被 import，
    模块级 import 会造成半初始化依赖；惰性取还能在内部函数被改名时安全降级）。"""
    import effect_lang
    return effect_lang


def _parse_filter(raw):
    """把"<敌方|友方><兵种／国家过滤>"解析为 {side, types, faction}；解析不了返回 None。

    兵种／国家过滤复用 effect_lang._parse_unit_filter（同一份口径，不重写第二份）；
    取不到该内部函数时**拒绝编译**（宁可不命中，也不自己猜一份解析规则）。
    """
    parser = getattr(_effect_lang(), '_parse_unit_filter', None)
    if parser is None:
        return None
    side, rest = None, (raw or '').strip()
    for word, relative in SIDE_WORDS.items():
        if rest.startswith(word):
            side, rest = relative, rest[len(word):]
            break
    spec = parser(rest)
    if spec is None:
        return None
    return {'side': side, 'types': spec['types'], 'faction': spec['faction']}


def _filter_ok(actions_, inst, spec):
    """运行时校验兵种／国家过滤（与 effect_lang._filter_ok 同口径，独立一小份避免依赖私有名）。"""
    card = actions_.gs.facts.get(inst.card_id)
    if spec.get('types') and card['type'] not in spec['types']:
        return False
    if spec.get('faction') and card['faction'] != spec['faction']:
        return False
    return True


def _on_board(actions_, inst):
    return (getattr(inst, 'zone', None) in (SUPPORT, FRONTLINE)
            and inst in actions_.gs.players[inst.owner].lane(inst.zone))


# ── 模板 1：指定战线里的单体伤害 ─────────────────────────────
# 正例：101st_airborne「部署：对敌方支援阵线 1 个目标造成 2 点伤害。」
# 反例：stars_stripes「对敌方支援阵线所有单位造成等同于该阵线单位数的伤害。」（群体＋缩放，不命中）
ZONE_DAMAGE_RE = re.compile(r'对敌方(支援阵线|前线) *1 *个目标造成 *(\d+) *点伤害')


@pattern('damage_target_in_zone')
def _damage_target_in_zone(actions, side, text, card_id):
    """对敌方[支援阵线|前线] 1 个目标造成 N 点伤害（目标由使用者指定）。"""
    match = _sole_effect_match(text, ZONE_DAMAGE_RE)
    if not match:
        return None
    zone_word, value = match.group(1), int(match.group(2))
    zone = ZONE_WORDS[zone_word]

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        if getattr(target, 'owner', None) != _other(side_):
            return {'ok': False, 'reason': '目标阵营不符（需要敌方）'}
        if getattr(target, 'zone', None) != zone:
            return {'ok': False, 'reason': '目标不在%s' % zone_word}
        actual = damage_unit(actions_, target, value)
        actions_.mutations.append(Mutation('effect_damage', target, value=value, zone=zone))
        return {'ok': True, 'damage': actual, 'damage_requested': value,
                'target': target.inst, 'zone': zone_word}
    return {'name': 'damage_target_in_zone', 'value': value, 'zone': zone_word,
            'run': run, 'requires_target': True}


# ── 模板 2：指定战线／阵营／兵种的单体撤退 ───────────────────
# 正例：raaf_lightning_f4「部署：使 1 个敌方单位撤退。」
#       m16_halftrack「部署：使 1 个敌方空军或步兵撤退。」
# 反例（必须不命中）：airdrop（"然后…"第二段结算）／hummel（条件从句）／
#       327th_pathfinders_vet（随机选靶）／zamo_uprising「使 1 个单位撤退。」（裸句式留给 retreat_one）
RETREAT_ONE_RE = re.compile(r'使 *(?:(前线|支援阵线) *)?1 *个([^，。]{0,12}?)撤退')


@pattern('retreat_target_filtered')
def _retreat_target_filtered(actions, side, text, card_id):
    """使[战线] 1 个[阵营]<兵种/国家过滤>撤退（目标由使用者指定）。

    至少要有战线／阵营／兵种之一：裸「使 1 个单位撤退」交给既有 `retreat_one`，
    避免同一张牌被两个模板同时命中（compile_all 的调用方可能逐条执行）。
    """
    match = _sole_effect_match(text, RETREAT_ONE_RE)
    if not match:
        return None
    zone_word, raw = match.group(1), match.group(2)
    spec = _parse_filter(raw)
    if spec is None:
        return None
    if not (zone_word or spec['side'] or spec['types'] or spec['faction']):
        return None
    zone = ZONE_WORDS[zone_word] if zone_word else None

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要指定目标'}
        wanted = _owner(side_, spec['side'])
        if wanted and getattr(target, 'owner', None) != wanted:
            return {'ok': False, 'reason': '目标阵营不符（需要%s）' % SIDE_LABELS[spec['side']]}
        if zone is not None and getattr(target, 'zone', None) != zone:
            return {'ok': False, 'reason': '目标不在%s' % zone_word}
        if not _on_board(actions_, target):
            return {'ok': False, 'reason': '目标不在场上'}
        if not _filter_ok(actions_, target, spec):
            return {'ok': False,
                    'reason': '目标兵种／国家不符（%s）' % (spec['types'] or spec['faction'],)}
        result = actions_.retreat(target.owner, target)
        return dict(result, target=target.inst)
    return {'name': 'retreat_target_filtered', 'zone': zone_word, 'side': spec['side'],
            'types': spec['types'], 'faction': spec['faction'], 'run': run,
            'requires_target': True}


# ── 模板 3：指定战线／阵营／兵种的群体撤退 ───────────────────
# 正例：churchill_mk_iii_avre「部署：使所有敌方陆军撤退。」
#       delaying_tactics「使前线所有单位撤退。」
# 反例（必须不命中）：l640「亡计：使所有友方单位撤退。」（既有 retreat_target 的群体形）、
#       black_prince／repel_the_attack／seaborne_invasion（同一张牌还有未建模结算）
RETREAT_ALL_RE = re.compile(r'使 *(?:(前线|支援阵线) *)?所有 *([^，。]{0,14}?)撤退')


@pattern('retreat_group_filtered')
def _retreat_group_filtered(actions, side, text, card_id):
    """使[战线]所有[阵营]<兵种/国家过滤>单位撤退（不需要指定目标）。

    至少要有战线／非友方阵营／兵种之一：裸「使所有友方单位撤退」交给既有
    `retreat_target` 的群体形，避免两模板对同一张牌重复命中。
    """
    match = _sole_effect_match(text, RETREAT_ALL_RE)
    if not match:
        return None
    zone_word, raw = match.group(1), match.group(2)
    spec = _parse_filter(raw)
    if spec is None:
        return None
    if not (zone_word or spec['types'] or spec['faction'] or spec['side'] == 'opp'):
        return None
    zone = ZONE_WORDS[zone_word] if zone_word else None

    def run(actions_, side_, target=None):
        wanted = _owner(side_, spec['side'])
        sides = (wanted,) if wanted else (side_, _other(side_))
        results, retreated, blocked = [], [], []
        for victim_side in sides:
            for inst in list(actions_.gs.players[victim_side].units_on_board()):
                if zone is not None and inst.zone != zone:
                    continue
                if not _filter_ok(actions_, inst, spec):
                    continue
                one = actions_.retreat(victim_side, inst)
                results.append(one)
                if one.get('ok'):
                    retreated.append(inst.inst)
                else:
                    blocked.append({'inst': inst.inst, 'reason': one.get('reason')})
        return {'ok': True, 'retreated': retreated, 'blocked': blocked,
                'scope': {'zone': zone_word, 'side': spec['side'],
                          'types': spec['types'], 'faction': spec['faction']},
                'results': results}
    return {'name': 'retreat_group_filtered', 'zone': zone_word, 'side': spec['side'],
            'types': spec['types'], 'faction': spec['faction'], 'run': run,
            'requires_target': False}


# 本层在全局择优顺序里的位置：紧随已有层声明之后（新增层只需改自己的这一行）。
declare_priority(PRIORITY)
