"""缩放层：**值依赖已建模缩放依据的动态数值**（与 T7 的静态光环严格不重叠）。

为什么单列一层：拆分前 60 个模板都在 tools/sim/effect_lang.py 里，任何并行新增都要改同一个
文件。本模块只通过 `effect_registry.pattern` 注册模板，由 `effect_registry.discover()` 按
文件名自动发现——**不需要也不得**修改 effect_lang.py。

## 本层消费的缩放依据＝effect_lang 的**同一闭集**（不放宽）

`effect_lang` 里三条历史模板（`damage_scaled`／`hq_defense_scaled`／`damage_scaled_unit`）
只认三种依据，本层沿用同一份口径：

  1. **行动花费**      ＝ `facts.get(card_id)['operation_cost']`（单卡量；历史模板里写作
                        `'行动花费' in ref`，本层同口径，见 `ACTION_COST_NOTE`）
  2. **场上所有卡牌数** ＝ Σ 双方 `units_on_board()` 长度（整体量）
  3. **剩余指挥点**    ＝ `player.command_points`（单方量）

其余依据**一律拒绝**：过滤计数（"每有 1 个其他友方空军"）、词条计数（"对战词条数不小于 2"）、
位置计数（"每有 1 个相邻单位"）、事件量（"等同于修复数值"）、回合累计量（"本回合单位行动花费
的指挥点数"）都要么需要新的过滤词表／卡池字段，要么需要事件携带数值——本层没有这些口径，
猜就是近似（硬约束 1：宁可拒绝也不近似）。

## 只做**动态数值**，不碰静态光环

本层三条模板都是**一次性结算**（部署结算或事件驱动的单次结算）；"所有友方步兵具有 +1 攻击力"
这类静态光环属于 T7（effects_aura）的边界，本层连匹配都不匹配（测试里用真实静态光环牌文作反例）。

## 已编译（正例全部取自真实卡池，不手抄；逐卡 pin 见 test_sim_effects_scaling.py）

  · `buff_self_by_deployed_action_cost`：其他友方单位部署时，本单位获得等同于其行动花费的攻击力。
        正例 1st_cavalry_troop（第 1 骑兵侦察小队）
  · `damage_all_by_action_cost`：对所有单位造成等同于其行动花费的伤害。
        正例 rasputitsa（泥泞季）——"所有单位"无阵营词＝双方，与 `destroy_all_filtered`
        的既有口径一致（`spec['side'] is None → sides=('self','opp')`）
  · `buff_self_by_spent_cp`：部署：花费剩余指挥点。获得等同于花费指挥点数的攻击力和防御力。
        正例 12th_infantry_regiment（第 12 步兵团）

三条形状互不相交（事件位缩放攻击力／双方群体伤害／先花指挥点再自身 +A+B），因此
`declare_priority()` 声明的顺序＝定义顺序，且三条都排在历史 PRIORITY 之后。

## 明确拒绝（拒绝同样要可核对，测试逐卡断言本层不命中）

  · 132nd_omsk「部署：每有 1 个对战词条数不小于 2 的友方单位，获得一次 +1+1。」：
    依据＝"对战词条数不小于 2 的友方单位数"。缺：卡池 attributes 没有"对战词条"字段／
    计数语义（哪些词条算对战词条、是否含授予的词条），也没有"过滤计数"口径 → 不猜。
  · macchi_c_200「部署：每有 1 个其他友方空军，获得一次 +1+1。」：
    依据＝"其他友方空军数"（按阵营＋兵种的**过滤计数**），不在三种已建模依据内。
    缺：过滤计数口径（owner×兵种×"其他"排除自身）——本层放宽它就等于自造第二份过滤词表。
  · 48th_armored_infantry「每有 1 个相邻单位，受到的伤害 -2。」：
    双重缺口：①"相邻单位数"是位置计数（没有相邻关系口径）；②"受到的伤害 -2"是**被动减伤**，
    要在战斗/伤害结算里读取，不是一次性效果（属战斗层，非本层）。
  · 158th_bushmasters「单位被完全修复时，造成等同于修复数值的伤害，随机分配至所有敌方目标。」：
    依据＝"修复数值"（修复事件的实际修复量），不在三种已建模依据内；且需要"完全修复事件
    携带修复量"＋随机分配落点。缺：修复事件量与触发派发 → 不猜。
  · sustained_pressure「对 1 个单位造成等同于本回合单位行动花费的指挥点数的伤害。」：
    依据＝"本回合单位行动花费的指挥点数"（回合内累计量），**不是**"剩余指挥点"。
    缺：回合内行动费累计计数器 → 不猜。
  · women_at_work「选择手中 1 张美国单位。使其失去等同于其行动花费的花费。」：
    除了"其行动花费"（已建模）还要"选择手牌"的输入通道＋手牌范围／阵营过滤（均未建模）→ 拒绝。
  · 182_landwehr_vet「友方单位行动后，获得行动花费的指挥点。」（同一依据"行动花费"，
    本条**留待下一批**）：需要"行动事件携带行动费"与指挥点获取动作的合并口径；本批
    不实现，避免与资源层可能的实现重叠。

## 与历史模板的**冲突**：本层不实现（避免同一张牌被重复结算）

  · 8e_marocains「其他友方单位部署时，使友方总部获得等同于其行动花费的防御力。」已被历史模板
    `hq_defense_scaled` 命中；历史 PRIORITY 在择优顺序**头部**，层模块的 `declare_priority`
    只能排在其后，因此本层再加一条会让同一张牌被 `compile_all` 编译出两条加防效果（重复结算）。
    该牌现有的运行期缺陷（`'行动花费' in ref and target is not None` 在 `target=None` 时
    返回"未建模的缩放依据"）应在 effect_lang 里修，不在本层绕开。

随机：本层三条模板都不涉及随机（不调用 `actions.rng`，也不使用 Python 全局 random）。
"""
import re

from actions import Mutation
from damage import damage_unit
from effect_registry import declare_priority, pattern

# 第 16 轮：计数缩放需要**筛选词判定**——与部署观察者同源（`event_program` 的两个助手），
# 保证"什么筛选词有依据"只有一份口径。**必须惰性导入**：本模块在 `effect_registry.discover()`
# 期间被导入，此时 `event_program` 可能只初始化到一半（模块级导入会 ImportError）。
def _filter_helpers():
    from event_program import _filter_ok, _filter_supported
    return _filter_ok, _filter_supported


# 本层模板的择优顺序（相对顺序；文件末尾交给注册表）。形状互不相交，顺序＝定义顺序。
PRIORITY = ('buff_self_by_deployed_action_cost', 'damage_all_by_action_cost',
            'buff_self_by_spent_cp', 'self_buff_scaled')

REF_ACTION_COST = '行动花费'
REF_COMMAND_POINTS = '剩余指挥点'

# 未核实项：与 effect_lang.hq_defense_scaled 同口径取 operation_cost **原值**
ACTION_COST_NOTE = ('按官方 operation_cost 原值缩放，未计入行动费修正（action_cost_delta）'
                    '——与 effect_lang.hq_defense_scaled 同口径；未核实')

DEFAULT_SIDE_NOTE = ('牌文没有阵营词 → 双方（与 effect_lang.destroy_all_filtered 的'
                     'spec["side"] is None 口径一致）')

SPENT_CP_NOTE = ('"花费剩余指挥点"＝把本方剩余指挥点全部花掉（置 0），获得量＝花掉的数值；'
                 '未核实减费／替代支付是否影响该数值')

# ── 模板 1：事件位（被部署单位）的行动花费 → 本单位攻击力 ──────────────
# 正例 1st_cavalry_troop「其他友方单位部署时，本单位获得等同于其行动花费的攻击力。」
# 反例（必须不命中，见测试）：
#   8e_marocains「其他友方单位部署时，使友方总部获得等同于其行动花费的防御力。」（总部防御）
#   a24_banshee「部署：对 1 个敌方单位造成等同于友方剩余指挥点数的伤害。」（伤害＋剩余指挥点）
#   type_92_105mm_field_gun「所有友方步兵具有 +1 攻击力。」（静态光环＝T7 边界，无缩放依据）
BUFF_SELF_BY_DEPLOYED_COST_RE = re.compile(r'本单位获得等同于其行动花费的攻击力')
DEPLOY_TRIGGER = '其他友方单位部署时'


_UNKNOWN = object()          # "触发从句解析器不可用"（≠ "没有触发从句"）


def _trigger_clause(text):
    """抽取句首触发从句（复用 effect_lang 的**单一实现**，不重写第二份）。

    惰性 import：本模块在 effect_lang 的 `discover()` 里被 import，模块级 import 会
    造成半初始化依赖（与 effects_targeting 同做法）。取不到该内部函数时返回 `_UNKNOWN`，
    调用方必须**拒绝编译**（与 effects_targeting 的"取不到解析器就拒绝"同口径）。
    """
    import effect_lang
    extract = getattr(effect_lang, 'extract_trigger_clause', None)
    if extract is None:
        return _UNKNOWN
    return extract(text)


@pattern('buff_self_by_deployed_action_cost')
def _buff_self_by_deployed_action_cost(actions, side, text, card_id):
    """其他友方单位部署时，本单位获得等同于其行动花费的攻击力。

    为什么"其"＝触发事件里的被部署单位：牌文只在**友方部署**这句里出现先行词。因此编译时
    若句首另有**别的**触发从句，本模板返回 None（"其"可能指别人，不猜）；掩掉触发从句后
    本模板仍须命中（统一守卫不变式），所以只对"存在但不是部署触发"的从句拒绝。

    运行契约（本层**未接入触发派发**，调用方须显式传入事件主体）：
      · `target`   ＝本单位自身实例（与历史 `self_buff` 的 target 口径一致）
      · `deployed` ＝本次部署的**友方单位**实例（触发事件主体；关键字参数）
    缺任一项都返回 `{'ok': False, ...}`，不改状态。
    """
    if not BUFF_SELF_BY_DEPLOYED_COST_RE.search(text or ''):
        return None
    clause = _trigger_clause(text)
    if clause is _UNKNOWN:
        return None                       # 解析器不可用 → 无法核对"其"的先行词，拒绝
    if clause is not None and DEPLOY_TRIGGER not in clause:
        return None
    based_on = '其行动花费（触发事件里的被部署单位）'

    def run(actions_, side_, target=None, *, deployed=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取行动花费'}
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例（本单位）'}
        if deployed is None:
            return {'ok': False,
                    'reason': '该效果需要触发事件里的"被部署友方单位"'
                              '（本层未接入触发派发，调用方须显式传入 deployed=）'}
        if getattr(deployed, 'owner', None) != side_:
            return {'ok': False, 'reason': '被部署的不是本方单位，牌文的"其他友方单位"不成立'}
        facts = actions_.gs.facts
        if not facts.is_unit(deployed.card_id):
            return {'ok': False, 'reason': '被部署的不是单位，无法取行动花费（不猜）'}
        op = facts.get(deployed.card_id)['operation_cost']
        if type(op) is not int:
            return {'ok': False, 'reason': '该单位没有官方行动费记录，无法缩放（不猜）'}
        target.attack_delta += op
        actions_.mutations.append(Mutation('buff_scaled', target, value=op,
                                          based_on=REF_ACTION_COST,
                                          source_inst=deployed.inst))
        return {'ok': True, 'attack': op, 'based_on': based_on,
                'target': target.inst, 'deployed': deployed.inst,
                'assumption': ACTION_COST_NOTE}

    return {'name': 'buff_self_by_deployed_action_cost', 'run': run,
            'requires_target': False, 'requires_event_subject': 'deployed',
            'trigger_clause': clause, 'based_on': based_on,
            'assumption': ACTION_COST_NOTE}


# ── 模板 2：每个单位各自的行动花费 → 对每个单位的伤害 ────────────────
# 正例 rasputitsa「对所有单位造成等同于其行动花费的伤害。」
# 反例（必须不命中，见测试）：
#   type_92_105mm_field_gun「所有友方步兵具有 +1 攻击力。」（静态光环）
#   「对所有敌方单位造成 2 点伤害。」（固定值，非缩放）
DAMAGE_ALL_BY_ACTION_COST_RE = re.compile(r'对所有单位造成等同于其行动花费的伤害')


@pattern('damage_all_by_action_cost')
def _damage_all_by_action_cost(actions, side, text, card_id):
    """对所有单位造成等同于**各自**行动花费的伤害（"其"＝被伤害的那个单位）。

    "所有单位"没写阵营 → 双方（与 `destroy_all_filtered` 同口径，见模块常量说明）。
    没有官方行动费记录的单位**不猜**：跳过并写进返回值的 `skipped`。
    """
    if not DAMAGE_ALL_BY_ACTION_COST_RE.search(text or ''):
        return None

    def run(actions_, side_, target=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法读取行动花费'}
        facts = actions_.gs.facts
        actual, hits, skipped = {}, [], []
        # 亡计同批（验证方 IND-B51-001）：本执行器是**真群体消灭**路径，必须开批次，
        # 否则同批离场的「友方亡计触发两次」来源不被计入 → 结果**依赖阵线顺序**。
        import death_rules as _dr
        _dr.begin_death_batch(actions_.gs)
        try:
            for relative in ('self', 'opp'):
                victim_side = side_ if relative == 'self' else ('opp' if side_ == 'self' else 'self')
                for inst in list(actions_.gs.players[victim_side].units_on_board()):
                    op = facts.get(inst.card_id)['operation_cost']
                    if type(op) is not int:
                        skipped.append({'inst': inst.inst, 'reason': '没有官方行动费记录（不猜）'})
                        continue
                    actual[inst.inst] = damage_unit(actions_, inst, op)
                    actions_.mutations.append(Mutation('effect_damage', inst, value=op,
                                                       scaled=REF_ACTION_COST, aoe=True))
                    hits.append(inst.inst)
        finally:
            _dr.end_death_batch(actions_.gs)
        return {'ok': True, 'hits': hits, 'actual_damage': actual, 'skipped': skipped,
                'based_on': '其行动花费（每个单位各自的行动花费）',
                'scope': DEFAULT_SIDE_NOTE, 'assumption': ACTION_COST_NOTE}

    return {'name': 'damage_all_by_action_cost', 'run': run, 'requires_target': False,
            'based_on': '其行动花费（每个单位各自的行动花费）',
            'scope': DEFAULT_SIDE_NOTE, 'assumption': ACTION_COST_NOTE}


# ── 模板 3：剩余指挥点 → 自身 +A+B ──────────────────────────────────
# 正例 12th_infantry_regiment「部署：花费剩余指挥点。获得等同于花费指挥点数的攻击力和防御力。」
# 反例（必须不命中，见测试）：
#   获得 +2+3（固定值 self_buff）／p38d_lightning「所有友方轰炸机具有 +2 攻击力。」（静态光环）
# 整张两句话必须同时命中：只编译后半句会"不花指挥点就加面板"。
SPENT_CP_RE = re.compile(r'部署：花费剩余指挥点。\s*'
                         r'获得等同于花费指挥点数的攻击力和防御力。?\s*$')


@pattern('buff_self_by_spent_cp')
def _buff_self_by_spent_cp(actions, side, text, card_id):
    """部署：花掉全部剩余指挥点，本单位获得等同于**花掉数值**的攻击力和防御力。

    运行契约：`target`＝本单位自身实例（部署事件的卡本体，与 `self_buff` 同口径）。
    `target is None` 时**先把拒绝返回、不花指挥点**（失败不得改状态）。
    """
    if not SPENT_CP_RE.match((text or '').strip()):
        return None

    def run(actions_, side_, target=None):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': False, 'reason': '缺少对局上下文，无法花费指挥点'}
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例（本单位）'}
        player = actions_.gs.players[side_]
        spent = player.command_points
        player.command_points = 0
        target.attack_delta += spent
        target.defense_delta += spent
        actions_.mutations.append(Mutation('buff_scaled', target, value=spent,
                                          based_on=REF_COMMAND_POINTS, spent_cp=True))
        return {'ok': True, 'spent': spent, 'attack': spent, 'defense': spent,
                'based_on': '花费指挥点数（＝花掉的剩余指挥点）',
                'command_points_after': player.command_points,
                'assumption': SPENT_CP_NOTE}

    return {'name': 'buff_self_by_spent_cp', 'run': run, 'requires_target': False,
            'self_instance': True,
            'based_on': '花费指挥点数（＝花掉的剩余指挥点）',
            'assumption': SPENT_CP_NOTE}


# ── 第 16 轮：**计数缩放**（「每有 1 个<筛选>单位，获得一次 +N+M」）──────────
# 依据（task-20 的 S1 族逐卡读数）：这批卡的语义是**可判定的**——数场上（或前线）满足筛选词的
# 单位个数，按个数重复施加一次性 buff；筛选词走 effect_lang 的既有一份口径（判不出来就拒绝）。
# 与既有三条缩放模板**形状互不相交**（那三条的依据是行动花费／场上总数／剩余指挥点）。
BUFF_PER_UNIT_RE = re.compile(
    r'^(?:部署|战吼)\s*[：:]\s*(?P<zone>前线)?每有\s*1\s*个(?P<other>其他)?(?P<side>友方|敌方)?'
    r'(?P<filter>[^，。]{0,8}?)(?:单位)?[，,]?\s*获得一次\s*\+(?P<atk>\d+)\+(?P<def>\d+)[。.]?$')


@pattern('self_buff_scaled')
def _self_buff_scaled(actions, side, text, card_id):
    """「[前线]每有 1 个[其他][友方|敌方]<筛选>单位，获得一次 +N+M」→ 本单位按其个数加 buff。

    运行契约：`target`＝本单位自身实例（部署事件卡本体），`target is None` ⇒ 拒绝且零状态改动。
    """
    match = BUFF_PER_UNIT_RE.match((text or '').strip())
    if not match:
        return None
    _filter_ok, _filter_supported = _filter_helpers()
    filter_word = (match.group('filter') or '').strip()
    if filter_word and not _filter_supported(filter_word):
        return None                      # 筛选词无依据 ⇒ 整条拒绝（不猜）
    side_word = match.group('side')
    if side_word is None and not filter_word:
        # 「每有 1 个单位」——没有阵营词也没有筛选词，语义含糊 ⇒ 拒绝
        return None
    zone = match.group('zone')
    other_only = bool(match.group('other'))
    atk, defe = int(match.group('atk')), int(match.group('def'))

    def run(actions_, side_, target=None):
        if target is None:
            return {'ok': False, 'reason': '该效果需要自身实例（本单位）'}
        gs = actions_.gs
        wanted = side_ if side_word != '敌方' else ('opp' if side_ == 'self' else 'self')
        counted = []
        for inst in gs.players[wanted].units_on_board():
            if other_only and inst is target:
                continue
            if zone == '前线' and inst.zone != 'frontline':
                continue
            if filter_word and not _filter_ok(actions_, inst, filter_word):
                continue
            counted.append(inst.inst)
        times = len(counted)
        if times:
            target.attack_delta += atk * times
            target.defense_delta += defe * times
            actions_.mutations.append(Mutation('buff_scaled', target, value=times,
                                               attack=atk * times, defense=defe * times,
                                               based_on='每有 1 个%s%s单位'
                                                        % (match.group('other') or '',
                                                           filter_word or side_word or '')))
        return {'ok': True, 'times': times, 'attack': atk * times, 'defense': defe * times,
                'counted': counted,
                'basis': '每有 1 个%s%s单位（%s）' % (match.group('other') or '',
                                                     filter_word or side_word or '',
                                                     zone or '全场')}

    return {'name': 'self_buff_scaled', 'run': run, 'requires_target': False,
            'self_instance': True,
            'assumption': '按被数对象的**个数**重复施加一次性 buff（不猜别的依据）'}


# 本层在全局择优顺序里的位置：三条都排在历史 PRIORITY 之后（测试守卫）
declare_priority(PRIORITY)
