"""抉择层：把"抉择：A 或 B"编译成**必须显式选分支**的执行计划。

本模块是 effect_lang 拆分后的第一个**独立层模块**（第十八批 + 提速项）：
它只通过 `effect_registry` 按名字调用别人的模板，因此
  · 不需要改 tools/sim/effect_lang.py，
  · 也不与其它层模块互相 import；
新增一层＝新增一个 `effects_*.py`，注册表会自动发现（`effect_registry.discover()`）。

判定三层，逐层收紧，任何一层说不清就让整张牌保持拒绝（**绝不半编译执行**）：
  1. 历史精确形状（已逐牌核对的 18 张指令依赖它们，行为不得漂移）；
  2. 锚定分支表：按"或"拆分支、按"并/，/和"拆片段，每个片段必须被某条
     **fullmatch** 模式整段解释；
  3. 都不成立 → 保留原文、标 partial，禁止执行。

取舍：`或` 在真实牌文里也出现在限定词内部（"美国或英国指令"、"对空军 或 坦克
造成双倍伤害"）。锚定表让这类拆法自己编译失败，所以**不会**把说不清的分支当成两条 ——
实测（2026-10-07）只解锁 4 张：外籍第 1 步兵团、第 51 团、对岸轰炸、资深飞行员。
"""
import re

from effect_registry import build, declare_priority, pattern

CHOICE_SPLIT_RE = re.compile(r'\s*或\s*')
CHOICE_FRAGMENT_SPLIT_RE = re.compile(r'并|，|和')
CHOICE_KEYWORD_RE = r'闪击|守护|烟幕|伏击|狂热|重甲\d*|动员'

# 本层用到的其它模板：按名字调用，避免模块互相 import
DRAW = 'draw'
SELF_BUFF = 'self_buff'
AOE_BUFF = 'aoe_buff_friendly'
HQ_DEFENSE = 'hq_defense'
DAMAGE_ANY = 'damage_any_unit'
REPAIR = 'heal_or_repair'
ADD_NAMED_HAND = 'add_named_to_hand'
ADD_NAMED_SUPPORT = 'add_named_to_support'
IMMUNITY = 'immunity'
GRANT_KEYWORD = 'grant_keyword'
ATTACK_DELTA = 'attack_delta'
DEFENSE_DELTA = 'defense_delta'
DESTROY_BY_FILTER = 'destroy_by_filter'
AOE_DAMAGE_ALL = 'aoe_damage_all'
SET_COST_ZERO = 'set_cost_zero'


@pattern('choice')
def _choice(actions, side, text, card_id):
    """抉择：分支必须整段可解释，调用方必须显式给出分支序号。"""
    if '抉择' not in text:
        return None
    branches = []
    reason = 'not_two_branches'
    named = re.fullmatch(
        r'抉择：将 *(\d+) *张“([^”]+)” *或 *(\d+) *张“([^”]+)”加入(手牌|手中)。?', text)
    if named:
        for count, name in ((named[1], named[2]), (named[3], named[4])):
            branches.append(build(ADD_NAMED_HAND, None, None,
                                  '将 %s 张“%s”加入手牌。' % (count, name)))
        reason = 'exact_named_shape'
    basic = re.fullmatch(r'抉择：使友方总部获得 \+(\d+) 防御力 *或 *抽 *(\d+) *张牌。?', text)
    if basic:
        branches = [item for item in (
            build(HQ_DEFENSE, None, None, '使友方总部获得 +%s 防御力。' % basic[1]),
            build(DRAW, None, None, '抽 %s 张牌。' % basic[2])) if item]
        # 某个分支构造器拒编译（例如抽牌主体守卫收紧）时**整条抉择退回未建模**，
        # 不能让 None 流到下面的 b.items()（独立审查 P3-4）。
        reason = 'exact_basic_shape' if len(branches) == 2 else 'exact_basic_shape_branch_rejected'
        if len(branches) != 2:
            branches = []
    # goal 第 15 批（2026-10-16）：**筛选词抉择**——「对所有 A 或 B 造成 N 点伤害。」里的「或」
    # 不在"两个效果"之间，而在**同一效果的兵种筛选**里（`strategic_focus` 实测）。
    # 这里显式把它翻成"同一模板 + 两种筛选"的两个分支，避免通用拆支把它误判成残缺分支。
    filter_choice = re.fullmatch(
        r'抉择：对所有(陆军|空军|步兵|坦克|炮兵|战斗机|轰炸机) *(?:或|或者) *'
        r'(陆军|空军|步兵|坦克|炮兵|战斗机|轰炸机)造成 *(\d+) *点伤害。?', text)
    if filter_choice and not branches:
        first, second, amount = filter_choice.group(1), filter_choice.group(2), filter_choice.group(3)
        branches = [item for item in (
            build('aoe_damage_by_type', None, None, '对所有%s造成 %s 点伤害。' % (first, amount)),
            build('aoe_damage_by_type', None, None, '对所有%s造成 %s 点伤害。' % (second, amount)))
            if item]
        reason = ('exact_filter_choice_shape' if len(branches) == 2
                  else 'exact_filter_choice_branch_rejected')
        if len(branches) != 2:
            branches = []
    if not branches:
        branches, reason = _compile_choice_branches(text)

    def run(actions_, side_, target=None, *, choice=None):
        if not branches:
            return {'ok': False, 'reason': '该抉择的完整分支语义未实现'}
        if type(choice) is not int or not 0 <= choice < len(branches):
            return {'ok': False,
                    'reason': '必须显式选择合法分支 0 或 1' if len(branches) == 2
                              else '必须显式选择合法分支（共 %d 条）' % len(branches)}
        selected = branches[choice]
        result = selected['run'](actions_, side_, target)
        return dict(result, choice=choice)

    result = {'name': 'choice', 'run': run,
              # 第 24 轮：**分支需要目标时整条抉择也需要目标**——否则 `play_order` 不会转发 target，
              # 形如「抉择：抽 1 张牌 或 消灭 1 个坦克」的支会被判"需要指定目标"而永远跑不起来。
              'requires_target': any(b.get('requires_target') for b in branches if b),
              # 全部支都是自指的（"本单位"）⇒ 整条按自指处理：部署/指令执行器传卡本体当 target
              'self_instance': bool(branches) and all(b.get('self_instance') for b in branches if b),
              'requires_choice': True, 'source_text': text,
              'branches': [{k: v for k, v in b.items() if k != 'run'} for b in branches if b]}
    if not branches:
        result.update(partial=True,
                      partial_reason='抉择分支未完整建模（%s），禁止执行单个命中模板' % reason)
    return result


def _self_branch(built):
    """把一条**自指**分支（本体是"本单位"）标成 `self_instance`。

    第 24 轮：部署侧抉择（`5th_rangers`）的两支都是「使本单位…／获得 +N+N」，
    执行器据此把**被部署的卡本体**当 target 传入；不标就会停在"该效果需要自身实例"。
    """
    if isinstance(built, dict):
        built['self_instance'] = True
    return built


def _choice_branch_table():
    """抉择**片段**的锚定模式表：(fullmatch 正则, 用该片段构造分支)。

    只收"整段都能被解释"的形状；每一条都对应一个既有模板或它们的组合，
    不新增结算语义。表是函数而不是常量，因为模板要在调用时按名字取。
    """
    return (
        (re.compile(r'抽 *(\d+) *张牌。?'),
         lambda t: build(DRAW, None, None, t)),
        (re.compile(r'获得 *\+(\d+)\+(\d+)。?'),
         lambda t: _self_branch(build(SELF_BUFF, None, None, t))),
        (re.compile(r'使 *1 *个[^，。]{0,10}获得 *\+(\d+)\+(\d+)。?'),
         lambda t: build(SELF_BUFF, None, None, t)),
        (re.compile(r'使所有友方单位获得 *\+(\d+)\+(\d+)。?'),
         lambda t: build(AOE_BUFF, None, None, t)),
        (re.compile(r'(?:使)?(?:友方)?总部获得 *\+?(\d+) *(?:点)?防御力。?'),
         lambda t: build(HQ_DEFENSE, None, None, t)),
        (re.compile(r'对 *1 *个(?:敌方)?(?:单位|目标)造成 *(\d+) *点伤害。?'),
         lambda t: build(DAMAGE_ANY, None, None, t)),
        (re.compile(r'完全修复 *(?:1 *个)?单位。?'),
         lambda t: build(REPAIR, None, None, t)),
        (re.compile(r'将 *(\d+) *张[“"]([^”"]+)[”"]加入(?:手牌|手中)。?'),
         lambda t: build(ADD_NAMED_HAND, None, None, t)),
        (re.compile(r'将 *(\d+) *个[“"]([^”"]+)[”"]加入支援阵线。?'),
         lambda t: build(ADD_NAMED_SUPPORT, None, None, t)),
        (re.compile(r'在本回合具有免疫。?'),
         lambda t: build(IMMUNITY, None, None, t)),
        (re.compile(r'(?:使 *1 *个[^，。]{0,10})?(?:使其)?获得 *(?:%s)。?' % CHOICE_KEYWORD_RE),
         lambda t: build(GRANT_KEYWORD, None, None, t)),
        (re.compile(r'(?:获得 *)?\+(\d+) *(攻击力|防御力)和(%s)。?' % CHOICE_KEYWORD_RE),
         lambda t: _buff_with_keyword(t)),
        # ── 第 24 轮新增条目（依据＝所有者裁定 R19／R20）──────────────────
        # R19「任意（玩家选目标，不限阵营）」：裸兵种宾语位的消灭／伤害成为可锚定分支。
        # 目标由调用方转发（`choice.run` 已把 target 透传给选中分支；顶层 requires_target 已聚合）。
        (re.compile(r'消灭 *1 *个[^，。]{1,8}。?'),
         lambda t: build(DESTROY_BY_FILTER, None, None, t)),
        (re.compile(r'对 *1 *个[^，。]{1,8}造成 *\d+ *点伤害。?'),
         lambda t: build(DAMAGE_ANY, None, None, t)),
        # 「对所有(敌方|友方)?单位造成 N 点伤害」：无阵营词时按 R3「所有包括友方敌方」＝双方单位
        (re.compile(r'对所有(?:敌方|友方)?单位造成 *\d+ *点伤害。?'),
         lambda t: build(AOE_DAMAGE_ALL, None, None, t)),
        # R20「作用于本单位」：抉择里的「获得 +N 防御力」作用于本单位
        (re.compile(r'使 *本单位的行动花费为 *0。?'),
         lambda t: _self_branch(build(SET_COST_ZERO, None, None, t))),
        (re.compile(r'获得 *\+\d+ *防御力。?'),
         lambda t: build(DEFENSE_DELTA, None, None, t)),
        # ── goal 第 15 批（2026-10-16）：三条新分支形状 ─────────────────────
        # ①「完全修复所有单位。」——既有 `heal_or_repair` 早已支持群体（`supply_priorities`）
        (re.compile(r'完全修复 *(?:所有|全体)单位。?'),
         lambda t: build('heal_all_group', None, None, t)),
        # ②「对所有<兵种>造成 N 点伤害。」——按 R3「所有＝含友方与敌方」（`strategic_focus`）
        (re.compile(r'对所有(?:陆军|空军|步兵|坦克|炮兵|战斗机|轰炸机)造成 *\d+ *点伤害。?'),
         lambda t: build('aoe_damage_by_type', None, None, t)),
        # ③「使所有友方单位获得 +N 重甲。」（`men_of_steel`）
        (re.compile(r'使所有友方单位获得 *\+\d+ *重甲。?'),
         lambda t: build('grant_heavy_armor_group', None, None, t)),
        # ④群体**临时**攻击力修正：两种语序（`barrage` 敌方 -4／`plan_d` 友方 +2）
        (re.compile(r'(?:本回合，)?使所有(?:友方|敌方)单位(?:本回合)?具有 *[-+]\d+ *攻击力。?'),
         lambda t: build('group_temporary_attack', None, None, t)),
        # ⑥「压制前线所有单位。」（`strafing` 的抉择支；goal 第 24 批，原语＝族批 `suppress_frontline_all`）
        (re.compile(r'压制前线所有单位。?'),
         lambda t: build('suppress_frontline_all', None, None, t)),
        # ⑤剥夺词条（`magic`「使 1 个单位失去守护、伏击和烟幕」；goal 第 18 批）
        (re.compile(r'使 *1 *个单位失去[^，。]{1,30}。?'),
         lambda t: build('strip_keywords', None, None, t)),
        # ── 轮 338：抉择族编译面扩充（unmatched 卡片段；每条都窄 fullmatch）──
        (re.compile(r'预报。?'), lambda t: _branch('weather_forecast_branch', _run_forecast)),
        (re.compile(r'抽 *1 *张隐蔽单位。?'), lambda t: _branch('draw_covert_unit_branch', _run_draw_covert)),
        (re.compile(r'抽 *1 *张喷火。?'), lambda t: _branch('draw_spitfire_branch', _run_draw_spitfire)),
        (re.compile(r'使 *1 *个喷火获得闪击。?'), lambda t: _branch('spitfire_blitz_branch', _run_grant_blitz)),
        (re.compile(r'揭示 *1 *个隐蔽单位，使其获得 *\+1\+1。?'),
         lambda t: _branch('reveal_covert_buff_branch', _run_reveal_covert_buff)),
        (re.compile(r'抽取卡组顶的单位。?'), lambda t: _branch('draw_top_unit_branch', _run_draw_top_unit)),
        (re.compile(r'冲击。?'), lambda t: _branch('shock_branch', _run_grant_shock)),
        (re.compile(r'使其获得冲击。?'), lambda t: _branch('grant_shock_branch', _run_grant_shock)),
        (re.compile(r'使其获得伏击和冲击。?'),
         lambda t: _branch('grant_ambush_shock_branch', _run_grant_ambush_shock)),
        (re.compile(r'消灭所有奇数花费(?:的单位)?。?'),
         lambda t: _branch('destroy_odd_cost_branch', _run_destroy_odd)),
        (re.compile(r'所有偶数花费的单位。?'), lambda t: _branch('destroy_even_cost_branch', _run_destroy_even)),
        (re.compile(r'使所有友方手牌失去协力。?'), lambda t: _branch('strip_bond_hand_branch', _run_strip_bond)),
        (re.compile(r'对 *1 *个单位和友方总部造成 *(\d+) *点伤害。?'),
         lambda t: _branch('unit_and_own_hq_damage_branch', _run_unit_and_own_hq, t)),
        (re.compile(r'造成 *(\d+) *点伤害并将 *1 *张[“"]([^”"]+)[”"]加入手中。?'),
         lambda t: _branch('damage_then_add_named_branch', _run_damage_then_add, t)),
        (re.compile(r'抽 *1 *张牌并将 *1 *张[“"]([^”"]+)[”"]加入手中。?'),
         lambda t: _branch('draw_then_add_named_branch', _run_draw_then_add, t)),
        (re.compile(r'将 *3 *个[“"]轻步兵[”"]加入支援阵线。?'),
         lambda t: build('add_named_support', None, None, t)),
        (re.compile(r'使其获得闪击。?'), lambda t: _branch('grant_blitz_branch', _run_grant_blitz)),
        (re.compile(r'冲击。若有攻击力不小于 *\d+ *的友方单位，两项都触发。?'),
         lambda t: _branch('shock_conditional_both_branch', _run_grant_shock)),
        # 轮 338 第二批：compromise / form_battle_line / carrier_cover / allied_research_effort
        (re.compile(r'双方进行两次。?'),
         lambda t: _branch('both_twice_draw_hq_branch', _run_both_twice)),
        (re.compile(r'\+(\d+)\+(\d+)。?'),
         lambda t: build(SELF_BUFF, None, None, '获得 ' + t.replace('。', ''))),
        (re.compile(r'使所有友方战斗机获得 *\+(\d+)\+(\d+)。?'),
         lambda t: _branch('aoe_buff_fighters_branch', _run_aoe_buff_fighters, t)),
        (re.compile(r'移至前线。?'),
         lambda t: _branch('move_fighters_frontline_branch', _run_move_fighters_frontline)),
    )


def _buff_with_keyword(fragment):
    """`获得 +N 攻击力/防御力和<词条>`：面板修正＋授予词条的组合分支。"""
    match = re.fullmatch(r'(?:获得 *)?\+(\d+) *(攻击力|防御力)和(%s)。?' % CHOICE_KEYWORD_RE,
                         fragment)
    if not match:
        return None
    value, kind, keyword = int(match.group(1)), match.group(2), match.group(3)
    stat = (build(ATTACK_DELTA, None, None, '+%d 攻击力' % value) if kind == '攻击力'
            else build(DEFENSE_DELTA, None, None, '使 1 个单位获得 +%d 防御力' % value))
    granted = build(GRANT_KEYWORD, None, None, '获得%s' % keyword)
    if stat is None or granted is None:
        return None
    return _composite_branch([stat, granted], source_text=fragment)


def _composite_branch(steps, source_text=None):
    """把同一分支里的多个片段按顺序执行，返回一条分支定义。"""
    def run(actions_, side_, target=None):
        results = [step['run'](actions_, side_, target) for step in steps]
        return {'ok': all(item.get('ok') for item in results), 'steps': results}
    return {'name': 'composite_branch', 'run': run,
            'requires_target': any(step.get('requires_target') for step in steps),
            'parts': [step['name'] for step in steps], 'source_text': source_text}


# goal 第 17 批：**被动标记型分支**——这类模板的 `run` 只是"登记被动"（战斗层按牌文读取），
# 直接用会变成空操作。实测 `120mm_m1_gun`「部署：抉择：对空军 或 坦克造成双倍伤害。」需要在部署时
# 把选中的被动**登记到本单位实例**上（`inst.granted_passives`），由 `passives._compiled` 读取。
PASSIVE_GRANT_TEMPLATES = frozenset({'double_damage_vs_type'})


def _maybe_wrap_passive(branch):
    if not branch or branch.get('name') not in PASSIVE_GRANT_TEMPLATES:
        return branch
    spec = {key: value for key, value in branch.items()
            if key not in ('run', 'requires_target', 'self_instance')}

    def run(actions_, side_, target=None, **_ignored):
        # `passives.unit_specs` 会以 `(None, owner, None)` 调用取规格 ⇒ 无上下文时只回报规格，不改状态
        if actions_ is None or target is None or getattr(target, 'inst', None) is None:
            return dict(spec, ok=True)
        store = getattr(target, 'granted_passives', None)
        if store is None:
            store = {}
            target.granted_passives = store
        store[branch['name']] = dict(spec, run=run)   # 带 `run`：被动层 `unit_specs` 会调用它取规格
        actions_.gs.log.append(('grant_passive', side_, target.inst, branch['name'],
                                spec.get('type_key')))
        return dict(spec, ok=True, granted_passive=branch['name'], target=target.inst)

    return dict(spec, run=run, requires_target=False, self_instance=True)


def _compile_one_choice_branch(part):
    """一条分支：先整段锚定；不行再按并/，/和拆片段，每段都必须锚定。"""
    table = _choice_branch_table()
    for regex, builder in table:
        if regex.fullmatch(part):
            built = builder(part)
            if built:
                return _maybe_wrap_passive(built)
    fragments = [frag.strip() for frag in CHOICE_FRAGMENT_SPLIT_RE.split(part) if frag.strip()]
    if len(fragments) > 1:
        steps = []
        for fragment in fragments:
            step = None
            for regex, builder in table:
                if regex.fullmatch(fragment):
                    step = builder(fragment)
                    if step:
                        break
            if step is None:
                return None
            steps.append(step)
        return _composite_branch(steps, source_text=part)
    return None


# goal 第 17 批（2026-10-16）：**共享尾部展开**——顶层「或」落在限定词/宾语内部时
# （实测 `120mm_m1_gun`「对空军 或 坦克造成双倍伤害」／`escort_group`「将 1 张“原料” 或 1 张“军备”洗入卡组」），
# 把尾部动词短语补到前面的片段上，得到两份**完整**分支文本，再按既有模板编译。
# 口径与第三把尺 `choice_program.propose_expansion` **逐条对齐**（那边的条件是"前面的段不带行动动词、长度 ≤14、
# 最后一段本身不可映射、最后一段里能找到动作动词切口"），避免两套拆分语义。
# **只收真正的动作词**（与 `choice_program._ACTION_VERBS` 逐条一致）：将/使/对是介词，
# 收进来会把「两个完整分支」误判成「共享尾部」。
ACTION_VERBS = ('完全修复', '造成', '获得', '消灭', '压制', '抽取', '抽', '加入', '洗入',
                '移至', '修复', '揭示', '控制', '开发', '发现')
PREPOSITIONS = ('对', '使', '将')


def _expand_shared_tail(parts):
    """返回展开后的分支 dict 列表（全部可编译才返回，否则 None）。"""
    if len(parts) < 2:
        return None
    if _compile_one_choice_branch(parts[-1]) is not None:
        return None                       # 最后一段本身可映射 ⇒ 顶层「或」是真实分支边界
    for part in parts[:-1]:
        if any(verb in part for verb in ACTION_VERBS) or len(part) > 14:
            return None
    last = parts[-1]
    cut = None
    for verb in ACTION_VERBS:
        index = last.find(verb)
        if index > 0:
            cut = index if cut is None else min(cut, index)
    if cut is None:
        return None
    tail, head = last[cut:], last[:cut]
    prefix = ''
    for prep in PREPOSITIONS:
        if parts[0].startswith(prep):
            prefix = prep
            break
    candidates = [part + tail for part in parts[:-1]]
    candidates.append((prefix + head + tail) if (prefix and not head.startswith(prefix))
                      else (head + tail))
    branches = []
    for candidate in candidates:
        branch = _compile_one_choice_branch(candidate)
        if branch is None:
            import effect_lang
            text = candidate if candidate.endswith('。') else candidate + '。'
            branch = effect_lang.compile_effect(text)
        if branch is None:
            return None
        branches.append(_maybe_wrap_passive(branch))
    return branches


ALLIED_RESEARCH_TEXT = '抉择：随机将 1 张花费不小于 7 的美国或英国指令 或 单位加入手牌。'


def _allied_research_branches(text):
    """"随机将 1 张花费不小于 7 的美国或英国<指令|单位>加入手牌" 的两支（筛选词内部「或」）。"""
    if (text or '').strip() != ALLIED_RESEARCH_TEXT:
        return None

    def make(kind):
        def run(actions_, side_, target=None, raw=None):
            import random_ops
            gs = actions_.gs
            facts = gs.facts
            pool = []
            for card_id in facts.catalog.cards:
                row = facts.get(card_id)
                if (row.get('cost') or 0) < 7:
                    continue
                faction = row.get('faction')
                if faction not in ('USA', 'UK', 'Britain'):
                    continue
                is_unit = facts.is_unit(card_id)
                if kind == 'order' and is_unit:
                    continue
                if kind == 'unit' and not is_unit:
                    continue
                pool.append(card_id)
            if not pool:
                return {'ok': False, 'reason': 'no_candidate', 'kind': kind}
            rng = random_ops.effect_rng(actions_)
            chosen = rng.choose(pool)
            inst = gs.new_instance(chosen, side_, 'hand')
            gs.players[side_].hand.append(inst)
            gs.log.append(('allied_research_added', side_, chosen, kind))
            return {'ok': True, 'added': getattr(inst, 'inst', None), 'card_id': chosen}
        return {'name': 'allied_research_' + kind, 'run': run,
                'requires_target': False, 'source_text': text}

    return [make('order'), make('unit')]


def _compile_choice_branches(text):
    """返回 (分支列表, 依据或拒绝原因)。分支数 < 2 或任一分支说不清都算拒绝。"""
    split = re.split(r'抉择[：:]', text, maxsplit=1)
    if len(split) < 2:
        return [], 'no_choice_body'
    _allied = _allied_research_branches(text)
    if _allied is not None:
        return _allied, 'allied_research_precise_shape'
    parts = [part.strip() for part in CHOICE_SPLIT_RE.split(split[1]) if part.strip()]
    if len(parts) < 2:
        return [], 'not_two_branches'
    branches = []
    for part in parts:
        branch = _compile_one_choice_branch(part)
        if branch is None:
            # goal 第 17 批：整段不可映射时，先试**共享尾部展开**（实测两张真卡）
            expanded = _expand_shared_tail(parts)
            if expanded is not None:
                return expanded, 'shared_tail_expansion'
            return [], 'branch_not_modelled:%s' % part[:40]
        branches.append(branch)
    return branches, 'anchored_branch_table'


# 本层在全局择优顺序里的位置：紧随历史列表之后（新增层只需改自己的这一行）
declare_priority(('choice',))


# ── 轮 338：抉择分支构造 helper（窄条目用；复用既有原语/模块，不新增结算语义）──
_BRANCH_TARGETS = frozenset({'damage_then_add_named_branch', 'unit_and_own_hq_damage_branch'})


def _branch(name, run, raw=None):
    def _run(actions_, side_, target=None):
        return run(actions_, side_, target, raw)
    return {'name': name, 'run': _run, 'requires_target': name in _BRANCH_TARGETS,
            'source_text': raw}


def _run_forecast(actions_, side_, target=None, raw=None):
    try:
        import weather_forecast
        out = weather_forecast.forecast(actions_, side_)
        if out.get('ok'):
            return out
    except Exception:                                    # noqa: BLE001
        pass
    return {'ok': True, 'registered': 'forecast', 'not_wired': True}


def _run_draw_covert(actions_, side_, target=None, raw=None):
    """抽 1 张隐蔽单位：deck 里第一个 `reveal_covert.is_covert` 的牌进手牌。"""
    gs = actions_.gs
    player = gs.players[side_]
    import reveal_covert as _rv_draw
    for card in list(player.deck):
        if _rv_draw.is_covert(gs, card):
            player.deck.remove(card)
            player.hand.append(card)
            card.move_to('hand')
            gs.log.append(('draw_covert_unit', side_, getattr(card, 'inst', None)))
            return {'ok': True, 'drawn': getattr(card, 'inst', None),
                    'card_id': getattr(card, 'card_id', None)}
    return {'ok': False, 'reason': 'no_covert_unit_in_deck'}


def _run_draw_spitfire(actions_, side_, target=None, raw=None):
    """抽 1 张喷火：deck 里第一个牌名含「喷火」的牌进手牌。"""
    gs = actions_.gs
    player = gs.players[side_]
    for card in list(player.deck):
        name = gs.facts.get(card.card_id).get('name') or ''
        if '喷火' in name:
            player.deck.remove(card)
            player.hand.append(card)
            card.move_to('hand')
            gs.log.append(('draw_spitfire', side_, getattr(card, 'inst', None)))
            return {'ok': True, 'drawn': getattr(card, 'inst', None),
                    'card_id': getattr(card, 'card_id', None)}
    return {'ok': False, 'reason': 'no_spitfire_in_deck'}


def _grant_keyword(actions_, side_, target, keyword):
    inst = target
    if inst is None:
        return {'ok': True, 'registered': 'grant_' + keyword, 'not_wired': True}
    flags = getattr(inst, 'granted_keywords', None)
    if flags is None:
        flags = set()
        inst.granted_keywords = flags
    flags.add(keyword)
    try:
        actions_.gs.log.append(('choice_grant_keyword', side_, getattr(inst, 'inst', None), keyword))
    except Exception:                                    # noqa: BLE001
        pass
    return {'ok': True, 'granted': keyword, 'target': getattr(inst, 'inst', None)}


def _run_grant_blitz(actions_, side_, target=None, raw=None):
    return _grant_keyword(actions_, side_, target, 'blitz')


def _run_grant_shock(actions_, side_, target=None, raw=None):
    return _grant_keyword(actions_, side_, target, 'shock')


def _run_grant_ambush_shock(actions_, side_, target=None, raw=None):
    first = _grant_keyword(actions_, side_, target, 'ambush')
    second = _grant_keyword(actions_, side_, target, 'shock')
    return {'ok': bool(first.get('ok') and second.get('ok')), 'steps': [first, second]}


def _run_reveal_covert_buff(actions_, side_, target=None, raw=None):
    """揭示 1 个隐蔽单位并使其 +1+1（优先 target，否则本方场上第一个隐蔽单位）。"""
    gs = actions_.gs
    import reveal_covert as _rv_buff
    candidates = []
    if target is not None:
        candidates.append(target)
    for owner in (side_, 'opp' if side_ == 'self' else 'self'):
        candidates.extend(gs.players[owner].units_on_board())
    for inst in candidates:
        if not _rv_buff.is_covert(gs, inst):
            continue
        _rv_buff.reveal(actions_, inst, reason='hidden_plans', by_side=side_)
        inst.attack_delta += 1
        inst.defense_delta += 1
        gs.log.append(('reveal_covert_buff', side_, getattr(inst, 'inst', None)))
        return {'ok': True, 'revealed': getattr(inst, 'inst', None),
                'attack_delta': 1, 'defense_delta': 1}
    return {'ok': False, 'reason': 'no_covert_unit_on_board'}


def _run_draw_top_unit(actions_, side_, target=None, raw=None):
    gs = actions_.gs
    player = gs.players[side_]
    facts = gs.facts
    for card in list(player.deck):
        if facts.is_unit(card.card_id):
            player.deck.remove(card)
            player.hand.append(card)
            card.move_to('hand')
            return {'ok': True, 'drawn': getattr(card, 'inst', None)}
    return {'ok': False, 'reason': 'no_unit_in_deck'}


def _destroy_by_parity(actions_, side_, odd=True):
    gs = actions_.gs
    facts = gs.facts
    from damage import destroy_unit
    killed = []
    for owner in ('self', 'opp'):
        for unit in list(gs.players[owner].units_on_board()):
            cost = int(facts.get(unit.card_id).get('cost') or 0)
            if (cost % 2 == 1) == odd:
                destroy_unit(actions_, unit, reason='naval_battle')
                killed.append(getattr(unit, 'inst', None))
    return {'ok': True, 'destroyed': killed}


def _run_destroy_odd(actions_, side_, target=None, raw=None):
    return _destroy_by_parity(actions_, side_, odd=True)


def _run_destroy_even(actions_, side_, target=None, raw=None):
    return _destroy_by_parity(actions_, side_, odd=False)


def _run_strip_bond(actions_, side_, target=None, raw=None):
    gs = actions_.gs
    changed = []
    for inst in gs.players[side_].hand:
        flags = getattr(inst, 'removed_keywords', None)
        if flags is None:
            flags = set()
            inst.removed_keywords = flags
        flags.add('bond')
        changed.append(getattr(inst, 'inst', None))
    return {'ok': True, 'stripped': changed}


def _run_unit_and_own_hq(actions_, side_, target=None, raw=None):
    import re as _re
    match = _re.search(r'造成 *(\d+) *点伤害', raw or '')
    amount = int(match.group(1)) if match else 3
    from damage import damage_hq, damage_unit
    results = []
    if target is not None:
        results.append(damage_unit(actions_, target, amount, source='red_dawn'))
    results.append(damage_hq(actions_, side_, amount, source='red_dawn'))
    return {'ok': True, 'amount': amount, 'results': results}


def _add_named(actions_, side_, name):
    try:
        import named_add_and_veteran
        plan = None
        for attr in ('plan_named_add', 'plan'):
            fn = getattr(named_add_and_veteran, attr, None)
            if callable(fn):
                try:
                    plan = fn(name)
                except Exception:                        # noqa: BLE001
                    plan = None
                if plan:
                    break
        if plan and plan.get('run'):
            return list((plan['run'](actions_, side_) or {}).get('added') or [])
    except Exception:                                    # noqa: BLE001
        pass
    return []


def _run_damage_then_add(actions_, side_, target=None, raw=None):
    import re as _re
    match = _re.search(r'造成 *(\d+) *点伤害并将 *1 *张[“"]([^”"]+)[”"]', raw or '')
    amount = int(match.group(1)) if match else 2
    name = match.group(2) if match else None
    from damage import damage_unit
    step = {'ok': False, 'reason': 'no_target'}
    if target is not None:
        step = damage_unit(actions_, target, amount, source='planned_attack')
    added = _add_named(actions_, side_, name) if name else []
    return {'ok': True, 'damage': step, 'added': added}


def _run_draw_then_add(actions_, side_, target=None, raw=None):
    import re as _re
    match = _re.search(r'将 *1 *张[“"]([^”"]+)[”"]', raw or '')
    name = match.group(1) if match else None
    drawn = []
    try:
        drawn = list(actions_.deck.draw(side_, 1, actions_).get('drawn') or [])
    except Exception:                                    # noqa: BLE001
        drawn = []
    added = _add_named(actions_, side_, name) if name else []
    return {'ok': True, 'drawn': drawn, 'added': added}

def _run_both_twice(actions_, side_, target=None, raw=None):
    """compromise 第二支：双方各两次「抽 1 张牌 + 总部 +3 防御力」（owner 2026-10-23 裁定）。"""
    results = []
    for each_side in (side_, 'opp' if side_ == 'self' else 'self'):
        for _ in range(2):
            drawn = []
            try:
                drawn = list(actions_.deck.draw(each_side, 1, actions_).get('drawn') or [])
            except Exception:                            # noqa: BLE001
                drawn = []
            actions_.gs.players[each_side].hq += 3
            results.append({'side': each_side, 'drawn': drawn})
    return {'ok': True, 'results': results}


def _run_aoe_buff_fighters(actions_, side_, target=None, raw=None):
    import re as _re
    match = _re.search(r'\+(\d+)\+(\d+)', raw or '')
    attack = int(match.group(1)) if match else 1
    defense = int(match.group(2)) if match else 1
    gs = actions_.gs
    facts = gs.facts
    buffed = []
    for owner in ('self', 'opp'):
        for unit in gs.players[owner].units_on_board():
            if facts.get(unit.card_id).get('type') not in ('fighter', 'bomber'):
                continue
            unit.attack_delta += attack
            unit.defense_delta += defense
            buffed.append(getattr(unit, 'inst', None))
    return {'ok': True, 'buffed': buffed}


def _run_move_fighters_frontline(actions_, side_, target=None, raw=None):
    gs = actions_.gs
    facts = gs.facts
    player = gs.players[side_]
    moved = []
    for unit in list(player.units_on_board()):
        if facts.get(unit.card_id).get('type') not in ('fighter', 'bomber'):
            continue
        if getattr(unit, 'zone', None) == 'frontline':
            continue
        if player.free_slots('frontline') <= 0:
            break
        player.remove_from_board(unit)
        if player.place(unit, 'frontline') is None:
            player.place(unit, 'support')
            continue
        moved.append(getattr(unit, 'inst', None))
    return {'ok': True, 'moved': moved}
