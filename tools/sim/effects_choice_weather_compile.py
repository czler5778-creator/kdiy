"""**编译模板批次 1：抉择/天气族**（共享任务 task-39；通道＝编译尺，不是执行观察者层）。

本模块只做一件事：给「抉择/天气族」的牌文补**编译模板**，让编译尺能认出它们。
`@pattern` 由 `effect_registry.discover()` 自动注册（文件名 `effects_` 开头），
模板全部**窄匹配 fullmatch**；`run` 只返回"已认账/交给既有执行点"的回执或**复用既有原语**，
不 play 牌、不重写结算。

## 12 张卡与现状（实测）

  · `kingfisher`「本单位攻击敌方总部后，预报。」——**编译尺原本 unmatched**；运行时早已在
    `combat.Combat.attack` 的 face 分支接好（轮 301 R53：`weather_forecast.on_attack_hq`）。
    本模块的 `weather_forecast_marker` 让它编译得到 plans，`semantics_complete` 变 True。
  · 其余 11 张是「抉择：A 或 B」——**`effect_lang._matches` 对含「抉择」的牌文直接返回
    `[build('choice', …)]`**（见 `_matches` 第一行），因此**任何**新增模板都不可能改变它们的
    plans；而 `semantics_complete` 又对「抉择」牌文硬查 `build('choice').partial`
    ——分支表是 `effects_choice._choice_branch_table()` 的**闭集**（共享文件）。
    ⇒ 这 11 张的 `semantics_complete` **无法**由本层单独修好（证据见测试里的逐卡
    `partial_reason` 与"模拟 2 行 fallback"用例）。
    本模块改为提供**分支片段模板**（`branch_fragment_*`）：它们对整卡文本天然惰性
    （`抉择` 牌文走 choice 路径），一旦 Lead 在 `effects_choice._compile_one_choice_branch`
    末尾加 2 行「表不命中就 `effect_lang.compile_effect(part)`」的 fallback，这些片段就会被用上，
    相应卡片的 `semantics_complete` 立刻变 True（测试逐卡验证"哪几张会翻绿"）。

## 模板清单（名字唯一；`effect_registry.BY_NAME` 查重）

| 模板名 | 匹配形状 | run |
| ------ | -------- | --- |
| `weather_forecast_marker` | `本单位攻击敌方总部后，预报。`（含 `〇` 掩码形）／裸片段 `预报。` | 标记（执行点＝`weather_forecast.on_attack_hq`） |
| `branch_fragment_draw_covert_unit` | `抽 N 张隐蔽单位。` | 标记（抽牌筛选未接线） |
| `branch_fragment_draw_flame_unit` | `抽 N 张喷火。` | 标记（「喷火」筛选未建模） |
| `branch_fragment_destroy_odd_cost` | `消灭所有奇数花费`（片段，无句号） | 标记（奇数/偶数花费筛选未建模） |
| `branch_fragment_even_cost_units` | `所有偶数花费的单位。`（共享尾部片段） | 标记（同上） |
| `branch_fragment_strip_bond_hand` | `使所有友方手牌失去协力。` | 标记（「协力」效果语义未建模） |
| `branch_fragment_unit_and_own_hq_damage` | `对 1 个单位和友方总部造成 N 点伤害。` | 标记（双落点伤害原语未接线） |
| `branch_fragment_shock_conditional` | `冲击。若有攻击力不小于 N 的友方单位，两项都触发。` | 标记（"两项都触发"升级分支未建模） |
| `branch_fragment_bare_plus_buff` | `+N+N。`（`form_battle_line` 第二支的裸增益） | **复用** `self_buff`（`获得 +N+N。`） |

## assumption（未核实项，不猜）

  · 「预报」的执行口径＝R53（天气牌一方一回合一张、`weather_cards.is_weather_card`／
    `weather_effects.run`／`weather_forecast.on_attack_hq`）——本模板**只认账不执行**，
    `run` 返回 `state_changed=False` 与执行点引用。
  · 片段模板的 `run` 一律**不改状态**（标记型），因为分支真执行需要 `choice` 计划接线；
    只有 `branch_fragment_bare_plus_buff` 复用 `self_buff`（`获得 +N+N。` 的既有原语）。
  · 「喷火」「奇数/偶数花费」「协力」「两项都触发」都**没有**既有原语/语义依据 ⇒ 只认账，不猜。
"""
import re

from effect_registry import build, declare_priority, pattern

declare_priority(('weather_forecast_marker',
                  'branch_fragment_draw_covert_unit',
                  'branch_fragment_draw_flame_unit',
                  'branch_fragment_destroy_odd_cost',
                  'branch_fragment_even_cost_units',
                  'branch_fragment_strip_bond_hand',
                  'branch_fragment_unit_and_own_hq_damage',
                  'branch_fragment_shock_conditional',
                  'branch_fragment_bare_plus_buff'))

CARD_KINGFISHER = 'kingfisher'
FORECAST_DISPATCH = ('weather_forecast.on_attack_hq（combat.Combat.attack 的 face 分支，'
                     '轮 301 R53）；天气牌本体＝weather_effects.run（Actions.play_order）')
ASSUMPTION = (
    '编译认账模板：run 只回执/复用既有原语，不 play 牌、不改状态；「预报」执行点＝R53 天气通道'
    '（weather_forecast／weather_effects／weather_cards）；抉择分支片段依赖 Lead 在 '
    'effects_choice._compile_one_choice_branch 补"表不命中→compile_effect"的 fallback；'
    '「喷火」「奇数/偶数花费」「协力」「两项都触发」无既有语义 ⇒ 只认账不猜')

# 触发从句掩码形（`mask_trigger_clauses` 把「本单位攻击敌方总部后，」掩成 〇）
_KINGFISHER_RE = re.compile(r'^(?:〇+[，,]\s*)?(?:本单位攻击敌方总部后[，,]\s*)?预报。?$')
_DRAW_COVERT_RE = re.compile(r'^抽 *\d+ *张隐蔽单位。?$')
_DRAW_FLAME_RE = re.compile(r'^抽 *\d+ *张喷火。?$')
_ODD_COST_RE = re.compile(r'^消灭所有奇数花费。?$')
_EVEN_COST_RE = re.compile(r'^所有偶数花费的单位。?$')
_STRIP_BOND_RE = re.compile(r'^使所有友方手牌失去协力。?$')
_UNIT_AND_HQ_RE = re.compile(r'^对 *1 *个单位和友方总部造成 *\d+ *点伤害。?$')
_SHOCK_COND_RE = re.compile(
    r'^冲击。(?:(?:若有攻击力不小于 *\d+ *的友方单位，)|(?:〇+[，,]))'
    r'两项都触发。?$')
_BARE_PLUS_RE = re.compile(r'^\+\d+\+\d+。?$')


def _marker(kind, dispatch_ref, **extra):
    """标记型模板的 `run` 工厂：只回执、不改状态（编译尺认账用）。"""
    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'recognized': True, 'state_changed': False,
                'kind': kind, 'dispatch_ref': dispatch_ref,
                'assumption': ASSUMPTION, **extra}
    return run


@pattern('weather_forecast_marker')
def _weather_forecast_marker(actions, side, text, card_id):
    """`kingfisher`「本单位攻击敌方总部后，预报。」＋裸片段「预报。」（含 `〇` 掩码形）。"""
    stripped = (text or '').strip()
    if _KINGFISHER_RE.fullmatch(stripped) is None:
        return None
    whole_card = stripped.startswith('本单位') or stripped.startswith('〇')
    return {'name': 'weather_forecast_marker', 'run': _marker('forecast', FORECAST_DISPATCH),
            'requires_target': False, 'whole_card': bool(whole_card),
            'dispatch_ref': FORECAST_DISPATCH, 'assumption': ASSUMPTION}


@pattern('branch_fragment_draw_covert_unit')
def _branch_fragment_draw_covert_unit(actions, side, text, card_id):
    """抉择片段：`抽 N 张隐蔽单位。`（`hidden_plans` 第一支）。"""
    stripped = (text or '').strip()
    if _DRAW_COVERT_RE.fullmatch(stripped) is None:
        return None
    return {'name': 'branch_fragment_draw_covert_unit',
            'run': _marker('draw_covert', '抽牌筛选原语（隐蔽单位词条）未接线'),
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('branch_fragment_draw_flame_unit')
def _branch_fragment_draw_flame_unit(actions, side, text, card_id):
    """抉择片段：`抽 N 张喷火。`（`refit` 第一支）。"""
    stripped = (text or '').strip()
    if _DRAW_FLAME_RE.fullmatch(stripped) is None:
        return None
    return {'name': 'branch_fragment_draw_flame_unit',
            'run': _marker('draw_flame', '「喷火」筛选词/词条未建模'),
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('branch_fragment_destroy_odd_cost')
def _branch_fragment_destroy_odd_cost(actions, side, text, card_id):
    """抉择片段：`消灭所有奇数花费`（`naval_battle` 第一支，原文无句号）。"""
    stripped = (text or '').strip()
    if _ODD_COST_RE.fullmatch(stripped) is None:
        return None
    return {'name': 'branch_fragment_destroy_odd_cost',
            'run': _marker('destroy_odd_cost', '奇数花费筛选的群体消灭原语未建模'),
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('branch_fragment_even_cost_units')
def _branch_fragment_even_cost_units(actions, side, text, card_id):
    """抉择片段（共享尾部）：`所有偶数花费的单位。`（`naval_battle` 第二支）。"""
    stripped = (text or '').strip()
    if _EVEN_COST_RE.fullmatch(stripped) is None:
        return None
    return {'name': 'branch_fragment_even_cost_units',
            'run': _marker('destroy_even_cost', '偶数花费筛选的群体消灭原语未建模'
                                              '（共享尾部片段，动词在第一支）'),
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('branch_fragment_strip_bond_hand')
def _branch_fragment_strip_bond_hand(actions, side, text, card_id):
    """抉择片段：`使所有友方手牌失去协力。`（`rationing` 第一支）。"""
    stripped = (text or '').strip()
    if _STRIP_BOND_RE.fullmatch(stripped) is None:
        return None
    return {'name': 'branch_fragment_strip_bond_hand',
            'run': _marker('strip_bond_hand', '「协力」效果语义未建模（keywords.UNRESOLVED）'),
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('branch_fragment_unit_and_own_hq_damage')
def _branch_fragment_unit_and_own_hq_damage(actions, side, text, card_id):
    """抉择片段：`对 1 个单位和友方总部造成 N 点伤害。`（`red_dawn` 第一支）。"""
    stripped = (text or '').strip()
    if _UNIT_AND_HQ_RE.fullmatch(stripped) is None:
        return None
    return {'name': 'branch_fragment_unit_and_own_hq_damage',
            'run': _marker('unit_and_own_hq_damage', '双落点（单位＋己方总部）伤害原语未接线'),
            'requires_target': False, 'requires_source': True,
            'assumption': ASSUMPTION}


@pattern('branch_fragment_shock_conditional')
def _branch_fragment_shock_conditional(actions, side, text, card_id):
    """抉择片段：`冲击。若有攻击力不小于 N 的友方单位，两项都触发。`（`shock_tactics` 第二支）。"""
    stripped = (text or '').strip()
    if _SHOCK_COND_RE.fullmatch(stripped) is None:
        return None
    return {'name': 'branch_fragment_shock_conditional',
            'run': _marker('shock_conditional', '「两项都触发」的条件升级分支未建模'),
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('branch_fragment_bare_plus_buff')
def _branch_fragment_bare_plus_buff(actions, side, text, card_id):
    """抉择片段：裸 `+N+N。`（`form_battle_line` 第二支）——**复用** `self_buff`。"""
    stripped = (text or '').strip()
    match = _BARE_PLUS_RE.fullmatch(stripped)
    if match is None:
        return None
    value = stripped.rstrip('。')
    inner = build('self_buff', None, None, '获得 %s。' % value)
    if inner is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        return dict(inner['run'](actions_, side_, target),
                    delegated_to='self_buff', source_text=stripped)

    return {'name': 'branch_fragment_bare_plus_buff', 'run': run,
            'requires_target': bool(inner.get('requires_target')),
            'delegates_to': 'self_buff', 'assumption': ASSUMPTION}


# ── 诊断/证据（测试与 Lead 复核用；只读）────────────────────────────────
CHOICE_CARDS = ('us_weather_bureau', 'allied_research_effort', 'form_battle_line',
                'hidden_plans', 'planned_attack', 'refit', 'spars', 'naval_battle',
                'rationing', 'red_dawn', 'shock_tactics')
BATCH_CARDS = (CARD_KINGFISHER,) + CHOICE_CARDS


def choice_parts(text):
    """`抉择：A 或 B` → 分支片段列表（与 `effects_choice._compile_choice_branches` 同一拆法）。"""
    import effects_choice
    split = re.split(r'抉择[：:]', text or '', maxsplit=1)
    if len(split) < 2:
        return []
    return [part.strip() for part in effects_choice.CHOICE_SPLIT_RE.split(split[1])
            if part.strip()]


def explain_choice(text):
    """逐卡读数：每个片段能否被既有锚定表／既有模板／本层模板解释。"""
    import effect_lang
    import effects_choice
    rows = []
    for part in choice_parts(text):
        fragment = part if part.endswith('。') else part + '。'
        table = effects_choice._compile_one_choice_branch(part)
        via_template = effect_lang.compile_effect(fragment)
        rows.append({'part': part,
                     'anchored_table': (table or {}).get('name') if table else None,
                     'via_compile_effect': (via_template or {}).get('name')
                     if via_template else None})
    return rows


def choice_blocker(text):
    """`build('choice')` 的现状：`(partial, partial_reason, 分支数)`。"""
    import effect_lang
    choice = effect_lang.build('choice', None, None, text or '', None)
    return (bool((choice or {}).get('partial')),
            (choice or {}).get('partial_reason'),
            len((choice or {}).get('branches') or []))
