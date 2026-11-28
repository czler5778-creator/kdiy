r"""**轮 178 批：4 张卡**（ITEM-0091；机制族＝"静态词条光环"＋"静态改兵种通道"＋"限时限制"）。

  · `67th_baranovichi`「友方"轻步兵"具有山地。」——静态词条光环：aura `{keywords: ('alpine',), name_prefix: '轻步兵'}`，
    读取方＝`combat.Combat.keywords`（`auras` 的 `keywords` 槽，已有消费点）。
  · `savoia_cavalleria`「也算作是坦克。」——**不带模板**：语义已在 `static_type_rewrite`（auras 的类型过滤与
    effect_lang 的伤害类型判定都消费它）⇒ 走 `card_rule_channels` 的"静态改兵种"通道认账（通道差异，不是缺口）。
  · `elusive_force`「下个敌方回合中，敌方无法使用指令。」——限时限制 `no_orders`（`timed_restriction` 账本＋`play_order` 守卫）。
  · `mud`「下个敌方回合，所有陆军无法攻击。」——限时限制 `no_ground_attack`（`combat.attack` 守卫）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('aura_light_infantry_alpine', 'timed_no_orders', 'timed_no_ground_attack'))
declare_priority(('aura_light_infantry_alpine', 'timed_no_orders', 'timed_no_ground_attack'))

AURA_RE = re.compile(r'^友方“[^”]+”具有山地 *。?$')
NO_ORDERS_RE = re.compile(r'^下个敌方回合中 *[，,]\s*敌方无法使用指令 *。?$')
NO_GROUND_ATTACK_RE = re.compile(r'^下个敌方回合 *[，,]\s*所有陆军无法攻击 *。?$')

ASSUMPTION = ('`67th_baranovichi`：名字按 `name_prefix` 匹配（牌文引号名"轻步兵"＝token 卡名）；'
              '`elusive_force`/`mud`：窗口沿用 `timed_restriction` 既有口径（登记回合之后的那个目标方回合，回合结束到期）；'
              '"陆军"＝兵种 infantry/tank/artillery')


@pattern('aura_light_infantry_alpine')
def _aura_light_infantry_alpine(actions, side, text, card_id):
    if AURA_RE.match((text or '').strip()) is None:
        return None
    aura = {'keywords': ['alpine'], 'name_prefix': '轻步兵'}

    def run(actions_, side_, target=None, **_ignored):
        return {'ok': True, 'static': True, 'aura': dict(aura), 'assumption': ASSUMPTION}

    return {'name': 'aura_light_infantry_alpine', 'aura': dict(aura), 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}


@pattern('timed_no_orders')
def _timed_no_orders(actions, side, text, card_id):
    if NO_ORDERS_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import timed_restriction
        timed_restriction.add(actions_, side_, {'no_orders': True})
        return {'ok': True, 'flags': {'no_orders': True}, 'assumption': ASSUMPTION}

    return {'name': 'timed_no_orders', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('timed_no_ground_attack')
def _timed_no_ground_attack(actions, side, text, card_id):
    if NO_GROUND_ATTACK_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import timed_restriction
        timed_restriction.add(actions_, side_, {'no_ground_attack': True})
        return {'ok': True, 'flags': {'no_ground_attack': True}, 'assumption': ASSUMPTION}

    return {'name': 'timed_no_ground_attack', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}
