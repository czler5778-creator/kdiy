# -*- coding: utf-8 -*-
"""219 补丁两张新牌文的编译/执行接线（2026-10 平衡补丁迁移前置）。

背景：`patch-regression-358.json` 实测这两张新牌文**编译不出**，直接切 219 会让编译尺退化：
  · `yokosuka_e14y`：新文「部署：预报。」（旧文还带"若指挥点数为 0，抽 1 张牌"）
  · `tactical_retreat`：新文「使 1 个花费不大于 4 的友方德国单位撤退。将 1 张复制加入手中。」
    （旧文是反制「友方单位被攻击时…返回手中」；219 改为**指令**）

本模块：
  1. 给两张新牌文补**精确整句模板**（编译尺认账）；
  2. `deploy_forecast_only` 的执行委托 `weather_forecast.forecast`（与既有「部署：预报」同源）；
     `retreat_then_copy` 用 `actions.retreat`（撤退去向/山地免疫按既有规则）＋复制入手；
  3. 与 `weather_forecast.on_deploy` 联动：219 的 yokosuka 是"整卡只有部署：预报"，因此把
     「文本恰为 部署：预报。」的卡纳入部署触发（218 的 yokosuka 因还有抽牌句仍不触发，保持原行为）。

注意：模板只在**卡池牌文确实变成新文**时命中（当前 218 牌文不会命中）；本层不切版本。
"""
import re

from effect_registry import declare_priority, pattern

ASSUMPTION = ('2026-10 补丁两张新牌文按补丁说明接线：yokosuka_e14y「部署：预报」= 部署成功触发一次预报；'
              'tactical_retreat（指令）＝选择 1 个花费≤4 的友方德国单位撤退（actions.retreat 既有规则），'
              '再把该单位 1 张复制加入手中。补丁依据见 artifacts/mechanics/sources/kards-patch-2026-10-15/delta.json。')

declare_priority(('deploy_forecast_only', 'retreat_then_copy'))

DEPLOY_FORECAST_TEXT = '部署：预报。'
RETREAT_THEN_COPY_TEXT = '使 1 个花费不大于 4 的友方德国单位撤退。将 1 张复制加入手中。'


def _norm(text):
    value = (text or '').replace('\u3000', ' ')
    return re.sub(r'\s+', '', value)


def _deploy_forecast_plan():
    def run(actions_, side_, target=None, choice=None, **_ignored):
        import weather_forecast
        gs = actions_.gs
        if getattr(gs, '_patch219_forecast_done', False):
            return {'ok': True, 'skipped': 'forecast_already_done_by_deploy_hook'}
        gs._patch219_forecast_done = True
        result = weather_forecast.forecast(actions_, side_)
        return {'ok': True, 'result': result, 'template': 'deploy_forecast_only'}

    return {'name': 'deploy_forecast_only', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


def _retreat_then_copy_plan():
    def run(actions_, side_, target=None, choice=None, **_ignored):
        gs = actions_.gs
        player = gs.players[side_]
        candidates = []
        for unit in player.units_on_board():
            row = gs.facts.get(unit.card_id)
            cost = row.get('cost')
            if (row.get('faction') == 'Germany' and isinstance(cost, int) and cost <= 4):
                candidates.append(unit)
        chosen = None
        if target is not None:
            chosen = next((u for u in candidates if u.inst == getattr(target, 'inst', target)), None)
        if chosen is None:
            chosen = candidates[0] if candidates else None
        if chosen is None:
            return {'ok': False, 'reason': '没有花费≤4的友方德国单位可撤退'}
        card_id = chosen.card_id
        retreat = actions_.retreat(side_, chosen)
        if not retreat.get('ok'):
            return retreat
        copy = gs.new_instance(card_id, side_, 'hand')
        player.hand.append(copy)
        gs.log.append(('retreat_then_copy', side_, chosen.inst, copy.inst, card_id))
        try:
            from actions import Mutation
            actions_.mutations.append(Mutation('retreat_then_copy', chosen))
        except Exception:                                  # noqa: BLE001
            pass
        return {'ok': True, 'retreated': getattr(chosen, 'inst', None),
                'copied': getattr(copy, 'inst', None), 'card_id': card_id,
                'template': 'retreat_then_copy'}

    return {'name': 'retreat_then_copy', 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION}


@pattern('deploy_forecast_only')
def _deploy_forecast(actions, side, text, card_id):
    if _norm(text) != _norm(DEPLOY_FORECAST_TEXT):
        return None
    return _deploy_forecast_plan()


@pattern('retreat_then_copy')
def _retreat_copy(actions, side, text, card_id):
    norm = _norm(text)
    if not norm.startswith(_norm(RETREAT_THEN_COPY_TEXT)[:18]):
        return None
    if _norm(RETREAT_THEN_COPY_TEXT) not in norm:
        return None
    return _retreat_then_copy_plan()
