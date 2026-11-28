"""授予消费者源码结构自检；不证明行为正确或官方校准。

按函数 AST 检查状态读取，注释/文档字符串不算消费者。
与现有端到端授予行为测试配合使用，禁止将此结果称为全卡可执行。
"""
import ast
from pathlib import Path

SIM = Path(__file__).resolve().parent
# goal 第 26 批：`has_restriction` 是常驻限制的**统一判定入口**（标志 ∪ 牌文）；
# 经它间接读取也算消费者，但入口函数本身必须被钉住（见 `ENTRY_CONTRACTS`）。
RESTRICTION_ENTRY = 'has_restriction'

CONTRACTS = {
    '无法撤退': ('actions.py', 'Actions.retreat', ('protect_flags', RESTRICTION_ENTRY)),
    '无法被抑制': ('effect_lang.py', '_apply_inhibit', ('protect_flags', RESTRICTION_ENTRY)),
    '无法攻击敌方总部': ('combat.py', 'Combat.attack', ('protect_flags', RESTRICTION_ENTRY)),
    'deathrattle': ('death_rules.py', 'resolve_death', 'granted_deathrattles'),
    'deathrattle_multiplier': ('death_rules.py', 'death_multiplier_sources', 'granted_flags'),
    'hq_damage_threshold': ('damage.py', 'damage_hq', 'hq_abilities'),
    'hq_reset': ('turn_flow.py', 'TurnFlow.begin', 'hq_abilities'),
    # 轮 134（W-02 余量）：**触发型授予**的两条逐片消费者——两条都必须真的按授予片段派发
    # （`granted_ability_text`），否则"授予写进去了但永不触发"就是空头。
    'unit_ability_hq_damage': ('event_hooks.py', '_dispatch_hq_damage_clause', 'granted_ability_text'),
    'unit_ability_attack_after': ('event_hooks.py', 'on_unit_attacked', 'granted_ability_text'),
    # 轮 135（W-02 余量）：回合时序授予片段的消费者（begin ⑤ 段本就逐片读；end 新增 ④-b 段）。
    'unit_ability_turn_start': ('turn_flow.py', 'TurnFlow.begin', 'granted_ability_text'),
    'unit_ability_turn_end': ('turn_flow.py', 'TurnFlow.end', 'granted_ability_text'),
    # 轮 142（W-02 余量）：被授予的相邻光环——读取方按目标实例的相邻来源累加
    'unit_ability_adjacent_aura': ('effects_adjacent_grant.py', '_plan_for', 'granted_ability_text'),
    # 轮 143（W-02 余量）：总部开发触发能力——读取方在开发成功后读 gs.hq_abilities
    'hq_develop_ability': ('effects_develop_event.py', 'after_resolve', 'hq_abilities'),
    # 轮 144（W-02 余量）：总部回合开始能力——turn_flow 两个执行器读 hq_abilities
    'hq_turn_start_ability': ('turn_flow.py', 'TurnFlow.begin', 'hq_abilities'),
    # 轮 189：**被动形状授予**（`long_range_desert_group`「消灭受到本单位伤害的单位。」）——
    # 消费者＝`suppress_passives.on_damage` 逐条读 `granted_ability_text`。
    'unit_ability_passive': ('suppress_passives.py', 'on_damage', 'granted_ability_text'),
}

# 轮 135：触发型授予的**触发头 → 必须存在的消费者契约**（逐头校验，防止"只做了一半"）。
TRIGGER_HEAD_REQUIREMENTS = {
    '本单位攻击敌方总部后': ('unit_ability_attack_after',),
    '本单位对敌方总部造成伤害时': ('unit_ability_hq_damage',),
    '友方回合开始时': ('unit_ability_turn_start',),
    '友方回合结束时': ('unit_ability_turn_end',),
}


def _function(source, qualified):
    node = ast.parse(source)
    for name in qualified.split('.'):
        node = next((item for item in node.body
                     if isinstance(item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                     and item.name == name), None)
        if node is None:
            return None
    return node


# 统一入口本身必须**确实读标志**（否则"经入口间接读取"会变成空头支票）
ENTRY_CONTRACTS = {
    '统一入口读标志': ('effects_restriction_conjunction.py', RESTRICTION_ENTRY, 'protect_flags'),
}


def _reads(node, field):
    """`field` 可以是单个名字，也可以是**可接受写法**的元组（任一命中即算）。"""
    if node is None:
        return False
    fields = field if isinstance(field, tuple) else (field,)
    for item in ast.walk(node):
        if (isinstance(item, ast.Attribute) and isinstance(item.ctx, ast.Load)
                and item.attr in fields):
            return True
        if isinstance(item, ast.Call) and isinstance(item.func, ast.Name) and item.func.id in fields:
            return True                                   # 直接调用统一入口
        if (isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute)
                and item.func.attr in fields):
            return True                                   # 模块限定调用（_restrictions.has_restriction）
        if (isinstance(item, ast.Call) and isinstance(item.func, ast.Name)
                and item.func.id == 'getattr' and len(item.args) >= 2
                and isinstance(item.args[1], ast.Constant) and item.args[1].value in fields):
            return True
    return False


def consumer_checks(sources=None):
    """sources 可注入源码用于反例；缺文件/函数/语法错误均故障安全失败。"""
    checks = {}
    for key, (filename, function, field) in {**CONTRACTS, **ENTRY_CONTRACTS}.items():
        try:
            source = sources[filename] if sources is not None else (SIM / filename).read_text(encoding='utf-8')
            ok = _reads(_function(source, function), field)
            reason = '' if ok else '消费者函数缺失或未读取授予状态'
        except (OSError, KeyError, SyntaxError) as exc:
            ok, reason = False, type(exc).__name__
        checks[key] = {'ok': ok, 'file': filename, 'function': function, 'field': field, 'reason': reason}
    return checks


def check_plan(plan, checks):
    kind = plan.get('kind')
    if kind == 'restriction':
        required = plan.get('flags') or ['unknown_restriction']
    elif kind == 'hq_damage_threshold':
        required = [kind, 'hq_reset']
    elif kind == 'hq_turn_start_ability':
        required = ['hq_turn_start_ability']
    elif kind == 'hq_develop_ability':
        required = ['hq_develop_ability']
    elif kind == 'unit_ability' and plan.get('shape') == 'adjacent_aura':
        required = ['unit_ability_adjacent_aura']
    elif kind == 'unit_ability' and plan.get('shape') == 'passive':
        required = ['unit_ability_passive']
    elif kind == 'unit_ability' and plan.get('shape') == 'trigger':
        # 轮 134/135（W-02 余量）：按**触发头**要求对应的逐片消费者（防止只写不派发／只做一半）。
        head = plan.get('trigger_head')
        required = list(TRIGGER_HEAD_REQUIREMENTS.get(
            head, ('unit_ability_hq_damage', 'unit_ability_attack_after')))
    else:
        required = [kind]
    missing = [key for key in required if not checks.get(key, {}).get('ok')]
    return {'ok': not missing, 'kind': kind, 'required': list(required), 'missing': missing}
