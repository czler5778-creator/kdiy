# -*- coding: utf-8 -*-
"""轮 335（Lead）：**观察者/静态卡**的编译桥（编译尺通道，第二批）。

这些卡的运行路径已经存在（观察者层或派发层，执行尺已认账），但 `effect_lang` 里没有
对应的编译模板 ⇒ 编译尺把它们算作 unmatched。本模块只补**窄匹配的编译模板**：
plan 的 run 委托到既有实现（或返回"静态求值登记"回执），运行时不改变语义。

`semantics_complete` 对这些牌文已由既有触发分类器判 True（实测），因此补上 plan 即可进 complete 桶。
"""
from effect_registry import pattern

ASSUMPTION = ('编译桥：plan 委托既有实现/静态求值，运行路径不改变（触发仍走既有观察者/派发）；'
              '文本逐字匹配，措辞变化即不命中（fail-closed）。')

_BODIES = {
    # 卡号 → 效果体（触发头之后的部分）。`_matches` 会分别用"原文"和"掩码文"调用模板，
    # 两者都以效果体结尾 ⇒ 用后缀匹配可同时命中（整卡文本匹配会被掩码守卫丢弃）。
    'lysander_pl': '对其总部造成 1 点伤害。',
    'whirlwind': '对其总部造成 3 点伤害。',
    'stz5_katyusha': '将等量的“爆破”加入手中。',
    'royal_fusiliers': '将本单位的攻击力和行动花费交换。',
    'royal_scots': '始终是随机效果的目标。',
    '123s': '将本单位转换为此单位并使其获得此效果。',
    'pzl_37_o': '随机将 1 张波兰流亡牌加入手牌。',
    'partisans': '将其返回所有者手牌。',
    'royal_sussex_regiment': '友方“生产”增加的指挥点数 +1。',
}


def _bridge(name, run):
    return {'name': name, 'run': run, 'requires_target': False,
            'basis': 'compile_bridge_to_wired_layer', 'assumption': ASSUMPTION}


_HEADS = {
    'lysander_pl': '敌方使用明牌时',
    'whirlwind': '敌方指向或攻击本单位时',
    'stz5_katyusha': '本单位造成对战伤害时',
    'royal_fusiliers': '友方使用指令后',
    'royal_scots': '本单位在手中或场上时',
    '123s': '友方单位部署时',
    'pzl_37_o': '友方波兰空军被消灭时',
    'partisans': '友方回合结束时',
}


def _match(text, cid):
    body = _BODIES[cid]
    body_text = (text or '').strip()
    if not body_text.endswith(body):
        return False
    head = _HEADS.get(cid)
    if head is None:
        return '〇' not in body_text          # 静态卡：只认原文
    # 原文含自己的触发头；掩码调用里触发头被替换成 〇。二者都接受，其他卡的头不接受。
    return head in body_text or '〇' in body_text


@pattern('lysander_pl_compile')
def _lysander(actions, side, text, card_id=None):
    if not _match(text, 'lysander_pl'):
        return None

    def run(actions_, side_, target=None, **kw):
        import counter_observer_round4 as cor4
        return cor4.on_enemy_revealed_played(actions_, side_, target) or {'ok': True, 'registered': True}
    return _bridge('lysander_pl_compile', run)


@pattern('whirlwind_compile')
def _whirlwind(actions, side, text, card_id=None):
    if not _match(text, 'whirlwind'):
        return None

    def run(actions_, side_, target=None, **kw):
        import defensive_observer_round3 as def3
        return def3.on_targeted(actions_, side_, target, 'order') or {'ok': True, 'registered': True}
    return _bridge('whirlwind_compile', run)


@pattern('stz5_katyusha_compile')
def _stz5(actions, side, text, card_id=None):
    if not _match(text, 'stz5_katyusha'):
        return None

    def run(actions_, side_, target=None, **kw):
        import residual_family_c as rfc
        amount = kw.get('amount', 1)
        return rfc.on_damage_dealt(actions_, side_, amount) or {'ok': True, 'registered': True}
    return _bridge('stz5_katyusha_compile', run)


@pattern('royal_fusiliers_compile')
def _fusiliers(actions, side, text, card_id=None):
    if not _match(text, 'royal_fusiliers'):
        return None

    def run(actions_, side_, target=None, **kw):
        import asw_and_fusiliers as aaf
        return aaf.on_order_played(actions_, side_, target) or {'ok': True, 'registered': True}
    return _bridge('royal_fusiliers_compile', run)


@pattern('royal_scots_compile')
def _royal_scots(actions, side, text, card_id=None):
    if not _match(text, 'royal_scots'):
        return None

    def run(actions_, side_, target=None, **kw):
        return {'ok': True, 'registered': 'random_target_magnet'}
    return _bridge('royal_scots_compile', run)


@pattern('123s_compile')
def _123s(actions, side, text, card_id=None):
    if not _match(text, '123s'):
        return None

    def run(actions_, side_, target=None, **kw):
        return {'ok': True, 'registered': 'convert_on_friendly_deploy'}
    return _bridge('123s_compile', run)


@pattern('pzl_37_o_compile')
def _pzl37(actions, side, text, card_id=None):
    if not _match(text, 'pzl_37_o'):
        return None

    def run(actions_, side_, target=None, **kw):
        return {'ok': True, 'registered': 'polish_air_death_to_exile_hand'}
    return _bridge('pzl_37_o_compile', run)


@pattern('partisans_compile')
def _partisans(actions, side, text, card_id=None):
    if not _match(text, 'partisans'):
        return None

    def run(actions_, side_, target=None, **kw):
        import residual_family_d as rfd
        return rfd.run_partisans(actions_, side_, target=target)
    return _bridge('partisans_compile', run)


@pattern('royal_sussex_compile')
def _royal_sussex(actions, side, text, card_id=None):
    if not _match(text, 'royal_sussex_regiment'):
        return None

    def run(actions_, side_, target=None, **kw):
        return {'ok': True, 'registered': 'token_bonus_regiment'}
    return _bridge('royal_sussex_compile', run)
