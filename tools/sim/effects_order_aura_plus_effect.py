# -*- coding: utf-8 -*-
"""**静态光环句 + 可执行效果句**（轮 292）：指令牌文里"前一句是常驻光环、后一句是效果"。

真实卡：
  · `daring_strike`「每有 1 个友方流亡单位，具有 -2 花费。对 1 个目标造成 2 点伤害。」
    第一句是**常驻花费光环**（已由 `effects_static_batch2` 的 `count_aura` 每帧求值并进 `auras.cost_delta`），
    第二句是打出时的一次性伤害。

口径（不半执行）：
  · 逐句切分；**每句**必须属于且仅属于以下两类之一：
    ①常驻光环句：`effects_static_batch2.parse(sentence)` 或 `auras._compiled_auras(sentence)` 命中；
    ②可编译效果句：`effect_lang.compile_effect(sentence)` 命中；
  · 任一判不出 ⇒ `plan=None`（交回既有 fail-closed）；
  · 执行时**只跑效果句**（光环句已由光环层生效，不重复写状态），并按模板声明透传 target。
"""
import re

import auras
import effect_lang
import effects_static_batch2

ASSUMPTION = ('句子级：光环句由既有光环层生效（执行时跳过，不重复写），效果句逐句执行；'
              '任一句判不出 ⇒ 整条拒绝（不半执行）。')


def _sentences(text):
    return [s.strip() for s in re.split(r'。', text or '') if s.strip()]


def _is_aura_sentence(sentence):
    try:
        if effects_static_batch2.parse(sentence) is not None:
            return True
    except Exception:                                    # noqa: BLE001
        pass
    try:
        return bool(auras._compiled_auras(sentence))
    except Exception:                                    # noqa: BLE001
        return False


# 轮 292：**精确白名单**（先只接逐卡核验过的一张；新卡逐条评估后再加入，不按形状泛化）。
VERIFIED_TEXTS = {
    '每有 1 个友方流亡单位，具有 -2 花费。对 1 个目标造成 2 点伤害。',
}


def plan(text):
    body = (text or '').strip()
    if body not in VERIFIED_TEXTS:
        return None
    sentences = _sentences(text)
    if len(sentences) < 2:
        return None
    aura_sentences = []
    effect_plans = []
    for sentence in sentences:
        if _is_aura_sentence(sentence):
            aura_sentences.append(sentence)
            continue
        compiled = effect_lang.compile_effect(sentence, 'order')
        if compiled is None or not compiled.get('run'):
            return None
        effect_plans.append({'sentence': sentence, 'compiled': compiled})
    if not aura_sentences or not effect_plans:
        return None
    return {'aura_sentences': aura_sentences, 'effects': effect_plans}


def run(actions, side, text, target=None, choice=None):
    parsed = plan(text)
    if parsed is None:
        return None
    results = []
    for item in parsed['effects']:
        compiled = item['compiled']
        kwargs = {}
        if compiled.get('requires_target'):
            kwargs['target'] = target
        if choice is not None and compiled.get('requires_choice'):
            kwargs['choice'] = choice
        result = compiled['run'](actions, side, **kwargs)
        results.append({'sentence': item['sentence'], 'template': compiled['name'],
                        'result': result})
        if not result or not result.get('ok'):
            return {'ok': False, 'reason': (result or {}).get('reason'),
                    'effects': results, 'assumption': ASSUMPTION}
    return {'ok': True, 'aura_sentences': parsed['aura_sentences'],
            'effects': results, 'assumption': ASSUMPTION}
