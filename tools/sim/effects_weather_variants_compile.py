# -*- coding: utf-8 -*-
"""W-15：27 张天气变体中**剩余 8 张**的编译模板（轮 346）。

背景：`weather_effects.VARIANTS` 已按 R53 实现了全部 27 张的**执行**语义，其中 8 张
只有执行、没有编译模板 ⇒ 编译尺对天气族读作"未编译"，且通用编译路径可能把
「使所有敌方单位获得 -1 攻击力」误判成自方目标（目标误判）。本层给这 8 张补**精确整句模板**
（先按去空格规范化文本比对，命中即整句认账），`run` 委托 `weather_effects.run` 的同一实现，
保证「编译得到什么」与「执行做什么」同源。

8 张：
  wx_blue_sky_2b 使所有友方单位具有 +1 攻击力和 -1 行动花费，直到回合结束。
  wx_blue_sky_2c 本回合，友方单位部署时，使其随机对 1 个敌方目标造成等同于其攻击力的伤害。
  wx_blue_sky_4a 本回合，使所有单位获得 +3 攻击力。回合结束后，压制未攻击的友方单位。
  wx_blue_sky_6c 本回合，友方空军行动花费为 0，攻击时也对敌方总部造成伤害。
  wx_gale_2b     随机使 1 张敌方手牌获得 +1 花费，随机使 1 张友方卡牌获得 -1 花费。
  wx_gale_6b     使所有单位撤退。
  wx_mist_2c     使所有敌方单位获得 -1 攻击力。
  wx_mist_6b     使所有单位的攻击力、防御力和行动花费为 2。
"""
import re

from effect_registry import declare_priority, pattern

import weather_effects

declare_priority((
    'weather_friendly_stats_op_temp',
    'weather_deploy_random_damage',
    'weather_all_units_temp_pin_unattacked',
    'weather_air_free_hq_hit',
    'weather_hand_cost_swap',
    'weather_all_units_retreat',
    'weather_enemy_attack_down',
    'weather_all_units_stats_op_two',
))

ASSUMPTION = ('R53：天气变体按牌文执行；本层只补**编译模板**，run 委托 weather_effects.run，'
              '保证编译与执行同源；「所有单位」含双方、按牌文，不做目标替换。')


def _norm(text):
    value = (text or '')
    value = value.replace('\u3000', ' ')
    value = re.sub(r'\s+', '', value)
    return value


# 规范化文本 → (模板名, weather_cards 变体 id)
SPELLS = {
    '使所有友方单位具有+1攻击力和-1行动花费，直到回合结束。': (
        'weather_friendly_stats_op_temp', 'wx_blue_sky_2b'),
    '本回合，友方单位部署时，使其随机对1个敌方目标造成等同于其攻击力的伤害。': (
        'weather_deploy_random_damage', 'wx_blue_sky_2c'),
    '本回合，使所有单位获得+3攻击力。回合结束后，压制未攻击的友方单位。': (
        'weather_all_units_temp_pin_unattacked', 'wx_blue_sky_4a'),
    '本回合，友方空军行动花费为0，攻击时也对敌方总部造成伤害。': (
        'weather_air_free_hq_hit', 'wx_blue_sky_6c'),
    '随机使1张敌方手牌获得+1花费，随机使1张友方卡牌获得-1花费。': (
        'weather_hand_cost_swap', 'wx_gale_2b'),
    '使所有单位撤退。': ('weather_all_units_retreat', 'wx_gale_6b'),
    '使所有敌方单位获得-1攻击力。': ('weather_enemy_attack_down', 'wx_mist_2c'),
    '使所有单位的攻击力、防御力和行动花费为2。': (
        'weather_all_units_stats_op_two', 'wx_mist_6b'),
}


class _Stub:
    """weather_effects.run 只需要 `.card_id`（用于查 VARIANTS）。"""

    __slots__ = ('card_id', 'inst')

    def __init__(self, card_id):
        self.card_id = card_id
        self.inst = '__weather__'


def _build(name, variant_id):
    def run(actions_, side_, target=None, choice=None, **_ignored):
        result = weather_effects.run(actions_, side_, _Stub(variant_id),
                                     target=target, choice=choice)
        if result is None:
            return {'ok': False, 'reason': '天气变体未在 weather_effects.VARIANTS 中'}
        result = dict(result)
        result['template'] = name
        result.setdefault('assumption', ASSUMPTION)
        return result

    return {'name': name, 'run': run, 'requires_target': False,
            'assumption': ASSUMPTION, 'weather_variant': variant_id}


def _first_sentence(norm_text):
    for mark in ('。', '．', '.'):
        if mark in norm_text:
            return norm_text.split(mark)[0] + mark
    return norm_text


def _shared(actions, side, text, card_id):
    norm = _norm(text)
    spelt = SPELLS.get(norm)
    if spelt is None:
        # 多句变体（如 wx_blue_sky_4a）：按**首句**匹配，整张变体仍由同一模板认账。
        head = _first_sentence(norm)
        for key, value in SPELLS.items():
            if _first_sentence(key) == head and head:
                spelt = value
                break
    if spelt is None:
        return None
    return _build(*spelt)


@pattern('weather_friendly_stats_op_temp')
def _friendly_stats_op(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    return compiled if compiled and compiled['name'] == 'weather_friendly_stats_op_temp' else None


@pattern('weather_deploy_random_damage')
def _deploy_damage(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    return compiled if compiled and compiled['name'] == 'weather_deploy_random_damage' else None


@pattern('weather_all_units_temp_pin_unattacked')
def _temp_pin(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    return compiled if compiled and compiled['name'] == 'weather_all_units_temp_pin_unattacked' else None


@pattern('weather_air_free_hq_hit')
def _air_free(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    return compiled if compiled and compiled['name'] == 'weather_air_free_hq_hit' else None


@pattern('weather_hand_cost_swap')
def _hand_cost(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    return compiled if compiled and compiled['name'] == 'weather_hand_cost_swap' else None


@pattern('weather_all_units_retreat')
def _retreat(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    return compiled if compiled and compiled['name'] == 'weather_all_units_retreat' else None


@pattern('weather_enemy_attack_down')
def _enemy_attack(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    return compiled if compiled and compiled['name'] == 'weather_enemy_attack_down' else None


@pattern('weather_all_units_stats_op_two')
def _stats_op_two(actions, side, text, card_id):
    compiled = _shared(actions, side, text, card_id)
    return compiled if compiled and compiled['name'] == 'weather_all_units_stats_op_two' else None
