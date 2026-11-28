"""「<某方>总部获得防御力时，…」观察者（ITEM-0091 第四十四批）。

真实牌（实测 2 张）：
  · 111th_indian_brigade「友方总部获得防御力时，额外获得 1 点。」
  · 51st_recon「敌方总部获得防御力时，本单位获得等量攻击力。」

触发是 **"总部获得防御力"这一事件**，不是伤害/抽牌——因此本批新增事件类型
`hq_defense_gained`（由 HQ 加防御力的地方排队：effect_lang.hq_defense 与
effects_hq_defense.hq_defense_from_event），并由 triggers 里的规则转发到本模板。

执行侧：`run` 需要**本次获得的防御力量**（`amount=`）。111th 是固定 +1（不依赖量），
51st 需要等量 → 无 `amount` 时拒绝（不猜）。
"""
import re

from effect_registry import declare_priority, pattern

declare_priority(('hq_defense_gain_watch',))

FIXED_EXTRA_RE = re.compile(r'^友方总部获得防御力时[，,] *额外获得 *(?P<value>\d+) *点。?$')
EQUAL_ATTACK_RE = re.compile(r'^敌方总部获得防御力时[，,] *本单位获得等量攻击力。?$')
MASKED_RE = re.compile(r'^\u3007+[，,]? *(?P<rest>.+)$')


@pattern('hq_defense_gain_watch')
def _hq_defense_gain_watch(actions, side, text, card_id):
    stripped = (text or '').strip()
    kind = None
    value = None
    match = FIXED_EXTRA_RE.match(stripped)
    if match is not None:
        kind, value = 'friendly_hq_extra', int(match.group('value'))
    elif EQUAL_ATTACK_RE.match(stripped) is not None:
        kind = 'enemy_hq_to_attack'
    else:
        # 守卫掩码形式（句首从句被 〇 覆盖）：同形状返回，仅为通过守卫；
        # 真正选中的对象来自原文那次调用（带 kind）。
        masked = MASKED_RE.match(stripped)
        if masked is None:
            return None

    def run(actions_, side_, target=None, amount=None):
        if kind is None:
            return {'ok': False, 'reason': '守卫掩码形式不执行'}
        if kind == 'friendly_hq_extra':
            # 独立验证 IND-0091-005（P2）：本分支原先**完全不看 amount**，于是直接注入
            # Event('hq_defense_gained', amount=True/1.5/'2'/-1) 时照样 +1。
            # 规则入口已收紧，这里再做纵深防御：非负整数（排除 bool）且 >0。
            if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
                return {'ok': False,
                        'reason': '事件量必须是非负整数且 >0（收到 %r）' % (amount,)}
            player = actions_.gs.players[side_]
            player.hq += value
            return {'ok': True, 'added': value, 'hq_after': player.hq,
                    'note': '友方总部获得防御力时额外 +%d' % value}
        if amount is None:
            return {'ok': False, 'reason': '需要本次获得的防御力量（amount=）；本模板不猜、不填 0'}
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
            return {'ok': False, 'reason': 'amount 必须是非负整数（收到 %r）' % (amount,)}
        source = target
        if source is None:
            return {'ok': False, 'reason': '需要"本单位"实例（target=）'}
        source.attack_delta += amount
        return {'ok': True, 'attack': amount, 'target': source.inst,
                'note': '敌方总部获得防御力时，本单位获得等量攻击力'}
    return {'name': 'hq_defense_gain_watch', 'kind': kind, 'value': value,
            'run': run, 'requires_target': False}
