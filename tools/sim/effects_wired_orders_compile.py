# -*- coding: utf-8 -*-
"""轮 335（Lead）：把**已接线观察者/派发**的卡补上**编译模板**（编译尺通道）。

这些卡的运行路径已经存在（`order_target_dispatch` 派发或观察者层），本模块只提供
`@pattern` 模板让 `effect_lang.compile_all` 能编译出 plan——**窄匹配整卡文本**，plan 的 run
委托到既有实现，不重写结算。派发优先级：`order_target_dispatch` 先于通用编译路径，
因此不会重复执行。

已覆盖（4 张）：`betasom`／`semper_fi`／`pact_of_steel`／`carrier_battle`。
"""
from effect_registry import pattern

BETASOM_TEXT = '开发 1 张海军牌。使卡组顶的牌算作是海军，直到下个友方回合结束。'
SEMPER_FI_TEXT = '将卡组顶的前 8 张牌中的 4 张转换为“第 22 陆战团”。使其算作是海军。'
PACT_TEXT = '双方玩家抽 1 张牌，弃掉花费更低的那张，再重复三次。'
CARRIER_TEXT = '造成 3 点伤害。将“航母战”加入敌方手牌，使其所有数值 +1。'

ASSUMPTION = ('编译层只提供 plan；运行仍走既有实现（派发/观察者）。'
              '文本按卡池整卡文本逐字匹配，措辞变化即不命中（fail-closed）。')


def _ok(name, run, **extra):
    plan = {'name': name, 'run': run, 'requires_target': False,
            'basis': 'compile_bridge_to_wired_layer', 'assumption': ASSUMPTION}
    plan.update(extra)
    return plan


@pattern('betasom_compile')
def _betasom(actions, side, text, card_id=None):
    if (text or '').strip() != BETASOM_TEXT:
        return None

    def run(actions_, side_, target=None, **kw):
        import betasom_naval
        return betasom_naval.run_betasom(actions_, side_, target=target)
    return _ok('betasom_compile', run)


@pattern('semper_fi_compile')
def _semper_fi(actions, side, text, card_id=None):
    if (text or '').strip() != SEMPER_FI_TEXT:
        return None

    def run(actions_, side_, target=None, **kw):
        import named_add_round3
        return named_add_round3.run_semper_fi(actions_, side_)
    return _ok('semper_fi_compile', run)


@pattern('pact_of_steel_compile')
def _pact(actions, side, text, card_id=None):
    if (text or '').strip() != PACT_TEXT:
        return None

    def run(actions_, side_, target=None, **kw):
        import token_upgrade_round3
        return token_upgrade_round3.run_pact_of_steel(actions_, side_)
    return _ok('pact_of_steel_compile', run)


@pattern('carrier_battle_compile')
def _carrier(actions, side, text, card_id=None):
    if (text or '').strip() != CARRIER_TEXT:
        return None

    def run(actions_, side_, target=None, **kw):
        import carrier_battle_family
        return carrier_battle_family.run(actions_, side_, CARRIER_TEXT, target=target)
    return _ok('carrier_battle_compile', run, requires_target=True)
