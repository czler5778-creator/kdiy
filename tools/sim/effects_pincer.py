"""钳击加成的编译侧标记（goal 第 20 批）。"""
import re

from effect_registry import declare_priority, pattern

from pincer_rules import ASSUMPTION, PINCER_TEMPLATES, bonus_for, pincer_body  # noqa: F401
from pincer_rules import active as pincer_active, has_pincer

declare_priority(('pincer_ability_marker', 'pincer_bonus_marker'))

DISPATCH_REF = ('rules:pincer_rules（消费点＝facts.current_stats 的面板攻防、actions.act 的行动费、'
                'combat.Combat.keywords 的词条/重甲）')


@pattern('pincer_bonus_marker')
def _pincer_bonus_marker(actions, side, text, card_id):
    if pincer_body(text) is None:
        return None
    spec = None
    if actions is not None and getattr(actions, 'gs', None) is not None:
        spec = None                      # 编译期不查状态：只按牌文解析
    body = pincer_body(text)
    from pincer_rules import parse_bonus
    spec = parse_bonus(body)
    if spec is None:
        return None                      # 加成语义说不清 ⇒ 整条拒绝（不猜）

    def run(actions_, side_, text=None, **_ignored):
        return {'ok': True, 'spec': dict(spec), 'dispatch_ref': DISPATCH_REF,
                'state_changed': False,
                'note': '钳击加成在配对生效时由 pincer_rules 动态提供；本模板只作编译标记',
                'assumption': ASSUMPTION}

    return {'name': 'pincer_bonus_marker', 'spec': dict(spec), 'run': run,
            'requires_target': False, 'pincer_gated': True,
            'assumption': ASSUMPTION}


MASKED_BODY_RE = re.compile(r'^〇+[，,]\s*(?P<body>.+)$')


def _gated_body(text):
    """取出「钳击：」后面的能力文本；**掩码形态**（整段前缀换成〇）也要认得。

    `effect_lang._matches` 的通用守卫要求"掩码后仍命中"，而触发型钳击的前缀
    （`钳击：本单位攻击时，`）会被 `mask_trigger_clauses` 整段换成〇 ⇒ 必须两种形态都接。
    """
    body = pincer_body(text)
    if body is not None:
        return body
    match = MASKED_BODY_RE.match((text or '').strip())
    if match is None:
        return None
    return match.group('body').rstrip('。')


@pattern('pincer_ability_marker')
def _pincer_ability_marker(actions, side, text, card_id):
    """「钳击：<触发型能力>。」——把内层能力包一层配对门控。"""
    body = _gated_body(text)
    if body is None:
        return None
    from pincer_rules import parse_bonus
    if parse_bonus(body) is not None:
        return None                       # 常驻加成归 `pincer_bonus_marker`
    import effect_lang
    inner = effect_lang.compile_effect(body if body.endswith('。') else body + '。')
    if inner is None and re.match(r'^\+\d+ *花费$', body.strip()):
        # 掩码调用只留下尾部（`+2 花费`）：用**规范前缀**把整句重建后再编译
        # （触发面的前缀由 `targeting_surcharge` 的消费者按"被指向/被攻击"语境判定）
        inner = effect_lang.compile_effect('敌方指向或攻击本单位时，%s。' % body.strip())
    if not inner or inner.get('name') in ('pincer_ability_marker', 'pincer_bonus_marker'):
        # 「无法被压制。」这类 body 没有独立模板，但消费者已存在（`pincer_rules.immune_to_pin`
        # 由 `Instance.pin` 调用）⇒ 给它一个**空体标记**，语义由那个消费点承担。
        if '无法被压制' in body:
            def run_marker(actions_, side_, target=None, **kwargs):
                return {'ok': True, 'pincer_gated': True, 'state_changed': False,
                        'dispatch_ref': 'rules:pincer_rules.immune_to_pin（消费点＝facts.Instance.pin）',
                        'note': '免疫压制在 Instance.pin 处消费；本模板只作编译标记'}
            return {'name': 'pincer_ability_marker', 'inner': 'pin_immunity',
                    'run': run_marker, 'requires_target': False, 'pincer_gated': True,
                    'assumption': ASSUMPTION}
        return None

    def run(actions_, side_, target=None, **kwargs):
        if actions_ is None or getattr(actions_, 'gs', None) is None:
            return {'ok': True, 'pincer_gated': True, 'note': '只回报规格（无对局上下文）'}
        source = kwargs.get('self_instance')
        if source is None:
            source = target
        if source is None or not pincer_active(actions_.gs, source):
            return {'ok': False, 'reason': '钳击未生效（需要配对同伴在场且未被压制）',
                    'pincer_gated': True}
        result = inner['run'](actions_, side_, target, **kwargs)
        return dict(result, pincer_gated=True)

    return {'name': 'pincer_ability_marker', 'inner': inner['name'], 'run': run,
            'requires_target': bool(inner.get('requires_target')),
            'self_instance': bool(inner.get('self_instance')),
            'requires_choice': bool(inner.get('requires_choice')),
            'pincer_gated': True, 'assumption': ASSUMPTION}


# 触发前缀／掩码前缀容忍：牌文可能有「本单位攻击并存活后，」或掩码后的「〇〇…，」
# （时机由 `event_hooks` 的攻击后钩子负责，本模板只解释 body）。
PINCER_GROUP_BUFF_RE = re.compile(
    r'^(?:[^，。]{0,24}[，,]\s*)?使其他友方钳击单位获得 *\+(\d+)\+?(\d*)。?$')


@pattern('pincer_group_buff')
def _pincer_group_buff(actions, side, text, card_id):
    """「使其他友方钳击单位获得 +N+N。」——给**除施放者外**的友方钳击单位加成。

    来源（`5_panzergrenadier`：「钳击：本单位攻击并存活后，使其他友方钳击单位获得 +1+1。」）；
    门控由 `pincer_ability_marker` 包装（外层），本模板只做"加给其他钳击单位"。
    """
    match = PINCER_GROUP_BUFF_RE.match((text or '').strip())
    if match is None:
        return None
    attack = int(match.group(1))
    defense = int(match.group(2)) if match.group(2) else attack

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        source = target
        if source is None or getattr(source, 'inst', None) is None:
            return {'ok': False, 'reason': '该效果需要施放者实例（以排除自身）'}
        touched = []
        for inst in list(gs.players[side_].units_on_board()):
            if inst is source or not has_pincer(gs, inst):
                continue
            inst.attack_delta += attack
            inst.defense_delta += defense
            touched.append(inst.inst)
        gs.log.append(('pincer_group_buff', side_, source.inst, attack, defense,
                       sorted(touched)))
        return {'ok': True, 'attack': attack, 'defense': defense, 'touched': touched,
                'pincer_gated': True,
                'assumption': '只作用于"其他友方钳击单位"（不含施放者本人）；加成按面板写回'}

    return {'name': 'pincer_group_buff', 'attack': attack, 'defense': defense,
            'run': run, 'requires_target': False, 'self_instance': True,
            'pincer_gated': True, 'assumption': ASSUMPTION}
