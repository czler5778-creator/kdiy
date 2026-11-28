r"""**轮 188 批：3 张卡**（ITEM-0091；机制族＝"静态战斗保护/反制 2 张"＋"部署：复制对战词条 1 张"）。

  · `f1m2_pete`「在支援阵线时，无法被陆军攻击。」——静态规则，消费者＝`combat.Combat.attack` 入口守卫
    （见 `static_protection.blocks_ground_attack`）。
  · `1st_grenadier_regiment`「消灭对本单位以外的目标造成伤害的敌方单位。」——静态规则，消费者＝
    `damage.damage_unit` 结算后的 `static_protection.punish_damager`。
  · `2nd_infantry_regiment`「部署：获得 1 个单位的所有对战词条。」——部署效果模板：把目标单位的
    **对战词条**（`combat_keywords.KEYWORDS` 的 7 类，含 Heavy Armor 数值属性）复制给本单位。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('copy_combat_keywords',))
declare_priority(('copy_combat_keywords',))

COPY_RE = re.compile(r'^(?:部署 *[：:] *)?获得 *1 *个单位的所有对战词条 *。?$')

ASSUMPTION = ('`2nd_infantry_regiment`：对战词条＝`combat_keywords.KEYWORDS`（ambush/blitz/fury/guard/'
              'heavyArmor/shock/smokescreen），按属性原文复制（Heavy Armor 的数值档位原样带过去）；'
              '目标由部署路径传入（R41：选靶只在使用时）；目标无对战词条 ⇒ 成功但零新增')


@pattern('copy_combat_keywords')
def _copy_combat_keywords(actions, side, text, card_id):
    if COPY_RE.match((text or '').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        import combat_keywords
        gs = actions_.gs
        if target is None or not hasattr(target, 'card_id'):
            return {'ok': False, 'reason': '需要指定 1 个单位（未给 target）'}
        source_attrs = list(gs.facts.effective_attributes(target) or ())
        keywords = [attr for attr in source_attrs
                    if combat_keywords.base_attribute(attr) in combat_keywords.KEYWORDS]
        # "本单位"在部署路径上就是刚部署的实例：由调用方通过 `target` 之外的 self 侧提供
        owner_side = side_
        self_inst = gs.players[owner_side].units_on_board()[-1] if gs.players[owner_side].units_on_board() else None
        if self_inst is None:
            return {'ok': False, 'reason': '找不到刚部署的单位'}
        granted = getattr(self_inst, 'granted_keywords', None)
        if granted is None:
            granted = set()
            self_inst.granted_keywords = granted
        granted.update(keywords)
        gs.log.append(('copy_combat_keywords', side_, getattr(self_inst, 'inst', None),
                       getattr(target, 'inst', None), keywords))
        return {'ok': True, 'self': getattr(self_inst, 'inst', None),
                'target': getattr(target, 'inst', None), 'keywords': keywords,
                'assumption': ASSUMPTION}

    return {'name': 'copy_combat_keywords', 'run': run,
            'requires_target': True, 'player_target': True, 'assumption': ASSUMPTION}
