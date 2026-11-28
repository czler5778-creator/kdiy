"""行动花费光环的**编译侧**（标记／临时写入）（ITEM-0091，goal 第 10 批）。

常驻光环（`269th_rifles_vet`／`greif`／`37_mm_antiaircraft_gun`）的语义在 `action_cost_auras`
（`actions.act()` 消费），本层给它们一个**空体标记**：run 只回报 `dispatch_ref`、不做状态改动
（与 `effects_dispatch_marker` 同一口径，避免"编译通过"被当成"这里执行了效果"）。

临时光环（`a20_havoc`「部署：使友方轰炸机具有 -2 行动花费，直到回合结束。」）需要**写入**
`gs.temporary_action_cost_auras`（回合号自键，`expires_turn = gs.turn`），由 `action_cost_auras` 读取。
"""
import re

from action_cost_auras import AURA_RE as MARKER_RE, TEMP_AURA_RE as TEMP_RE, filter_supported
from effect_registry import declare_priority, pattern

declare_priority(('action_cost_zero_self', 'action_cost_zero_target',
                  'action_cost_aura_marker', 'action_cost_aura_temporary'))

DISPATCH_REF = 'rules:action_cost_auras.delta_for（消费点＝actions.Actions.act 的行动费计算）'

# 「（部署：）本回合行动花费为 0。」（自指；`6th_infantry_brigade`；goal 第 11 批）
ZERO_SELF_RE = re.compile(r'^(?:部署：|亡计：|指令：)?本回合(?:本单位)?行动花费为 *0。?$')
# 「本回合其行动花费为 0。」（对象＝触发里被指的那个单位；`1st_infantry_regiment`；触发从句会被掩码成〇）
ZERO_TARGET_RE = re.compile(r'^(?:[^，。]{0,20}[，,]\s*)?本回合其行动花费为 *0。?$')


@pattern('action_cost_zero_self')
def _action_cost_zero_self(actions, side, text, card_id):
    if ZERO_SELF_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import action_cost_auras as aca
        if target is None:
            return {'ok': False, 'reason': '需要本单位实例（自指约定）'}
        expires = aca.mark_action_cost_zero(actions_.gs, target)
        return {'ok': True, 'zero_cost_until_turn': expires, 'target': target.inst,
                'assumption': '「本回合」按回合号自键（当回合有效）'}

    return {'name': 'action_cost_zero_self', 'run': run, 'requires_target': False,
            'self_instance': True}


@pattern('action_cost_zero_target')
def _action_cost_zero_target(actions, side, text, card_id):
    if ZERO_TARGET_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import action_cost_auras as aca
        if target is None:
            return {'ok': False, 'reason': '该效果需要被指定/被触发单位的实例'}
        expires = aca.mark_action_cost_zero(actions_.gs, target)
        return {'ok': True, 'zero_cost_until_turn': expires, 'target': target.inst,
                'assumption': '「本回合」按回合号自键（当回合有效）'}

    return {'name': 'action_cost_zero_target', 'run': run, 'requires_target': True}


@pattern('action_cost_aura_marker')
def _action_cost_aura_marker(actions, side, text, card_id):
    match = MARKER_RE.match((text or '').strip())
    if match is None:
        return None
    scope, word, delta = match.group('scope'), match.group('filter').strip(), int(match.group('delta'))
    if not filter_supported(word):
        return None

    def run(actions_, side_, **_ignored):
        return {'ok': True, 'aura': {'scope': scope, 'filter': word, 'delta': delta},
                'dispatch_ref': DISPATCH_REF, 'state_changed': False,
                'note': '常驻光环在行动费计算处消费；本模板只作编译标记'}

    return {'name': 'action_cost_aura_marker', 'scope': scope, 'filter': word, 'delta': delta,
            'run': run, 'requires_target': False}


@pattern('action_cost_aura_temporary')
def _action_cost_aura_temporary(actions, side, text, card_id):
    match = TEMP_RE.match((text or '').strip())
    if match is None:
        return None
    scope, word, delta = match.group('scope'), match.group('filter').strip(), int(match.group('delta'))
    if not filter_supported(word):
        return None

    def run(actions_, side_, **_ignored):
        gs = actions_.gs
        store = getattr(gs, 'temporary_action_cost_auras', None)
        if store is None:
            store = []
            gs.temporary_action_cost_auras = store
        store.append({'owner': side_, 'scope': scope, 'filter': word, 'delta': delta,
                      'expires_turn': gs.turn, 'source': 'temporary'})
        gs.log.append(('action_cost_aura_temporary', side_, scope, word, delta, gs.turn))
        return {'ok': True, 'aura': {'scope': scope, 'filter': word, 'delta': delta},
                'expires_turn': gs.turn, 'assumption': '临时光环按回合号自键（当回合有效）'}

    return {'name': 'action_cost_aura_temporary', 'scope': scope, 'filter': word, 'delta': delta,
            'run': run, 'requires_target': False, 'self_instance': True}
