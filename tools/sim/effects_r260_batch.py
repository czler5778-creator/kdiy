"""轮 260 批：R54 随机目标（含总部）／R56 唯一条件／R60 无限重放 —— 4 张卡的模板层。

依据所有者裁定：
  · R54：随机目标＝敌方**单位∪总部**；抽到总部只造成伤害、不压制。
  · R56：唯一遇并列 ⇒ 不满足「唯一」。
  · R60：`crossfire` 无限重复，直到无单位或某次没有单位死亡（200 次护栏）。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('random_target_damage', 'unique_friendly_attack_aura',
                  'suppress_then_unique_destroy', 'repeat_until_no_death'))

RANDOM_RE = re.compile(r'^随机对 *1 *个敌方目标造成 *(?P<amount>\d+) *点伤害(?P<suppress>并压制)?。?$')
RANDOM_ATTACK_RE = re.compile(r'^随机对 *1 *个敌方目标造成等同于其攻击力的伤害。?$')
UNIQUE_AURA_RE = re.compile(r'^若本单位是唯一友方单位，具有 *\+(?P<attack>\d+) *攻击力。?$')
DAGGER_RE = re.compile(r'^压制 *1 *个单位，若其具有唯一最高的攻击力，将其消灭。?$')
CROSSFIRE_RE = re.compile(r'^对所有敌方单位造成 *1 *点伤害。若有单位被消灭，重复此效果。?$')
# 掩码形态（条件子句被替换为 〇）——compile 的第二遍会检查它。
CROSSFIRE_MASKED_RE = re.compile(r'^对所有敌方单位造成 *1 *点伤害。〇+，重复此效果。?$')

ASSUMPTION_R54 = 'R54：随机目标池＝敌方单位∪总部；抽到总部只伤害不压制（所有者 2026-10-20 裁定）'


@pattern('random_target_damage')
def _random_target_damage(actions, side, text, card_id):
    body = (text or '').strip()
    match = RANDOM_RE.match(body)
    if match is not None:
        amount = int(match.group('amount'))
        suppress = bool(match.group('suppress'))
    elif RANDOM_ATTACK_RE.match(body):
        amount = None          # 运行时取「被触发单位」的当前攻击力
        suppress = False
    else:
        return None
    import effects_random_target_hq as _rthq

    def run(actions_, side_, target=None, **_ignored):
        value = amount
        if value is None:
            source = target
            if source is None:
                return {'ok': False, 'reason': '需要攻击力来源（被触发单位）'}
            value = source.current_stats(actions_.gs.facts, actions_.gs)['attack']
        result = _rthq.apply_damage_to_random_target(actions_, side_, int(value),
                                                     suppress=suppress)
        return {'ok': True, 'amount': int(value), 'result': result,
                'assumption': ASSUMPTION_R54}

    return {'name': 'random_target_damage', 'amount': amount, 'suppress': suppress,
            'run': run, 'requires_target': False, 'assumption': ASSUMPTION_R54}


@pattern('unique_friendly_attack_aura')
def _unique_aura(actions, side, text, card_id):
    match = UNIQUE_AURA_RE.match((text or '').strip())
    if match is None:
        return None
    spec = {'attack': int(match.group('attack')), 'self_only': True,
            'condition': {'unique_friendly': True}}
    assumption = 'R56：唯一＝该方场上只有这 1 个单位；并列/多者都不算（所有者 2026-10-20 裁定）'

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'static': True, 'aura': dict(spec), 'assumption': assumption}

    return {'name': 'unique_friendly_attack_aura', 'aura': dict(spec), 'run': run,
            'requires_target': False, 'assumption': assumption}


@pattern('suppress_then_unique_destroy')
def _dagger(actions, side, text, card_id):
    if DAGGER_RE.match((text or '').strip()) is None:
        return None
    assumption = 'R56：唯一最高攻击力遇并列 ⇒ 不满足；不满足时只压制、不消灭'

    def run(actions_, side_, target=None, **_ignored):
        if target is None:
            return {'ok': False, 'reason': '需要目标单位'}
        import effects_uniqueness as _uni
        gs = actions_.gs
        target.pin(gs)
        steps = ['suppress']
        if _uni.has_unique_max_attack(gs, target.owner, target):
            from damage import destroy_unit
            destroy_unit(actions_, target, reason='the_dagger_strikes')
            steps.append('destroy')
        return {'ok': True, 'steps': steps, 'assumption': assumption}

    return {'name': 'suppress_then_unique_destroy', 'run': run,
            'requires_target': True, 'assumption': assumption}


@pattern('repeat_until_no_death')
def _crossfire(actions, side, text, card_id):
    if (CROSSFIRE_RE.match((text or '').strip()) is None
            and CROSSFIRE_MASKED_RE.match((text or '').strip()) is None):
        return None
    import effects_recursive_ref as _rr
    plan = _rr.plan_repeat_until_no_death(text)
    if plan is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        result = plan['run'](actions_, side_, target=target)
        return result

    return {'name': 'repeat_until_no_death', 'run': run,
            'requires_target': False, 'assumption': _rr.RECURSION_ASSUMPTION}
