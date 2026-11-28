"""「敌方指向或攻击本单位时，+N 花费」的编译侧标记（goal 第 14 批）。"""
from effect_registry import declare_priority, pattern

from targeting_surcharge import ASSUMPTION, SURCHARGE_RE, TARGETING_SURCHARGE_TEMPLATES  # noqa: F401

declare_priority(('targeting_surcharge_marker',))

DISPATCH_REF = ('rules:targeting_surcharge.surcharge_for（消费点＝combat.attack 的 act 加费 与 '
                'actions.play_order 的指向加费）')


@pattern('targeting_surcharge_marker')
def _targeting_surcharge_marker(actions, side, text, card_id):
    match = SURCHARGE_RE.match((text or '').strip())
    if match is None:
        return None
    value = int(match.group('value'))

    def run(actions_, side_, text=None, **_ignored):
        return {'ok': True, 'surcharge': value, 'dispatch_ref': DISPATCH_REF,
                'state_changed': False,
                'note': '指向/攻击加费在费用计算处消费；本模板只作编译标记',
                'assumption': ASSUMPTION}

    return {'name': 'targeting_surcharge_marker', 'value': value, 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
