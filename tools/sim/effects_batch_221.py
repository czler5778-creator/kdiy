r"""**轮 221 批：`tsu_regiment` 目标存储族**（ITEM-0091）。

牌文：「部署：指定 1 个单位。亡计：消灭目标单位。」

实现口径：
  · 部署句 `指定 1 个单位。` → 模板 `deploy_store_target`（声明 `player_target`）：把玩家在
    `Actions.deploy(target=…)` 里给出的目标**存到被部署实例上**（`inst.stored_target`）；
    没有给目标 ⇒ **fail-closed**（`ok=False, reason=需要目标`，零改动）；
  · 亡计句 `消灭目标单位。` → 模板 `death_destroy_stored_target`（`self_instance`）：死亡路径把死亡实例当 target 传入，
    读 `stored_target`，若该单位**仍在场**则消灭，否则如实记日志（不静默）。
  · 假设（写入回执）：官方「目标单位」指向部署时选定的那个实例（唯一自然解释）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('deploy_store_target', 'death_destroy_stored_target'))
declare_priority(('deploy_store_target', 'death_destroy_stored_target'))

# 部署模板必须能吃**整卡文本**（`DeployEffectRule` 只编译整卡）：部署句必选、亡计句可选。
STORE_RE = re.compile(
    r'^(?:部署 *[：:] *)?指定 *1 *个单位 *。?'
    r'(?:\s*(?:亡计 *[：:] *)?消灭目标单位 *。?)?$')
DESTROY_RE = re.compile(r'^(?:亡计 *[：:] *)?消灭目标单位 *。?$')


def _norm(text):
    """清掉真实 CR/LF 与**字面** `\\r`／`\\n` 序列（卡池数据里两种都有）。"""
    raw = text or ''
    for token in ('\r', '\n', '\\r', '\\n'):
        raw = raw.replace(token, ' ')
    return raw.strip()

ASSUMPTION = ('「目标单位」＝部署时 `Actions.deploy(target=…)` 选定的实例（存于 `inst.stored_target`）；'
              '亡计时该实例仍在场才消灭（否则记日志跳过）；部署未给目标 ⇒ fail-closed 零改动')


@pattern('deploy_store_target')
def _deploy_store_target(actions, side, text, card_id):
    if STORE_RE.match(_norm(text)) is None:
        return None

    def run(actions_, side_, target=None, source=None, **_ignored):
        gs = actions_.gs
        if target is None:
            return {'ok': False, 'reason': '需要目标（部署时未指定）', 'assumption': ASSUMPTION}
        # 部署执行器通过 `requires_source` 把**被部署实例**作为 source 传入；兜底才全盘找同卡实例。
        inst = source
        if inst is None:
            candidates = []
            for player in gs.players.values():
                candidates.extend(player.units_on_board())
            inst = next((u for u in reversed(candidates) if u.card_id == card_id), None)
        if inst is None:
            return {'ok': False, 'reason': '找不到被部署的本单位', 'assumption': ASSUMPTION}
        # `Instance` 有 __slots__（不能设任意属性）⇒ 目标存到对局侧账本，按**被部署实例 id** 索引。
        store = getattr(gs, 'stored_targets', None)
        if store is None:
            store = {}
            gs.stored_targets = store
        target_inst = getattr(target, 'inst', None)
        target_card = getattr(target, 'card_id', None)
        store[inst.inst] = (target_inst, target_card)
        gs.log.append(('deploy_store_target', inst.inst, target_inst, target_card))
        return {'ok': True, 'stored_target': target_inst,
                'card_id': target_card, 'assumption': ASSUMPTION}

    return {'name': 'deploy_store_target', 'run': run, 'player_target': True,
            'requires_target': True, 'requires_source': True, 'assumption': ASSUMPTION}


@pattern('death_destroy_stored_target')
def _death_destroy_stored_target(actions, side, text, card_id):
    if DESTROY_RE.match(_norm(text)) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        store = getattr(gs, 'stored_targets', None) or {}
        entry = store.pop(getattr(target, 'inst', None), None) if target is not None else None
        stored = entry[0] if entry else None
        if not stored:
            gs.log.append(('death_destroy_stored_target_none',
                           getattr(target, 'inst', None)))
            return {'ok': True, 'destroyed': None, 'reason': '没有已存目标',
                    'assumption': ASSUMPTION}
        victim = next((u for u in gs.all_instances()
                       if getattr(u, 'inst', None) == stored
                       and getattr(u, 'zone', None) in ('support', 'frontline')), None)
        if victim is None:
            gs.log.append(('death_destroy_stored_target_gone', getattr(target, 'inst', None), stored))
            return {'ok': True, 'destroyed': None, 'reason': '目标已不在场',
                    'assumption': ASSUMPTION}
        import damage
        damage.destroy_unit(actions_, victim, reason='亡计:tsu_regiment')
        gs.log.append(('death_destroy_stored_target', getattr(target, 'inst', None), victim.inst,
                       victim.card_id))
        return {'ok': True, 'destroyed': victim.inst, 'card_id': victim.card_id,
                'assumption': ASSUMPTION}

    return {'name': 'death_destroy_stored_target', 'run': run,
            'self_instance': True, 'requires_target': False,
            # 目标来自实例状态（部署时存下），不是外部先行词 ⇒ 允许绕过 external_antecedent。
            'stored_target': True, 'assumption': ASSUMPTION}
