r"""**轮 215 批：`73rd_infantry_regiment` 部署重放**（ITEM-0091）。

牌文：「部署：触发上个友方回合开始后所有被消灭的友方单位的亡计。」

实现口径：
  · 账本＝轮 212 新增的 `gs.destroyed_log`（每张被消灭单位记 turn/inst/card_id/owner；不查 facts）；
  · 「上个友方回合开始后」按**该方最近一次回合起点**：`cutoff = 当前回合 − (0 若该方行动中，否则 1)`，
    取 `turn >= cutoff` 且 `owner == 该方` 的记录，按死亡顺序重放；
  · 重放＝对每条记录用 `death_clause.death_plan` 取可执行步骤并 `run`（与印刷亡计同一路径）；
    不可执行（占位/未接线卡）跳过并记日志，不静默；
  · 假设（写入回执）：官方「上回合开始后」的精确锚点未核实；重放期间再触发的亡计不再二次重放
    （`gs.replaying_deathrattles` 防重入）。
"""
import re

from effect_registry import declare_combined, declare_priority, pattern

declare_combined(('deploy_replay_recent_friendly_deathrattles',))
declare_priority(('deploy_replay_recent_friendly_deathrattles',))

# 两种形态都要吃：①编译尺读**整句**（含「部署：」前缀）；②运行时 `DeployTailCompiledRule` 执行的是
# 前缀之后的**尾部**（不含“部署：”）⇒ 前缀做成可选。
REPLAY_RE = re.compile(
    r'^(?:部署 *[：:] *)?触发上个友方回合开始后所有被消灭的友方单位的亡计 *。?$')

ASSUMPTION = ('「上个友方回合开始后」按该方最近一次回合起点'
              '（cutoff = 当前回合 − (0 若该方行动中，否则 1)）判定；'
              '重放沿用 `death_clause.death_plan` 的可执行步骤（与印刷亡计同路径）；'
              '重放期间再触发的亡计不再二次重放（防重入）')


@pattern('deploy_replay_recent_friendly_deathrattles')
def _deploy_replay_recent(actions, side, text, card_id):
    if REPLAY_RE.match((text or '').replace('\r', ' ').strip()) is None:
        return None

    def run(actions_, side_, target=None, **_ignored):
        gs = actions_.gs
        if getattr(gs, 'replaying_deathrattles', False):
            return {'ok': True, 'replayed': 0, 'reason': '防重入：重放中不再重放',
                    'assumption': ASSUMPTION}
        cutoff = gs.turn - (0 if getattr(gs, 'active', None) == side_ else 1)
        entries = [row for row in (getattr(gs, 'destroyed_log', None) or [])
                   if row.get('owner') == side_ and int(row.get('turn') or 0) >= cutoff
                   and row.get('card_id')]
        gs.replaying_deathrattles = True
        replayed = []
        skipped = []
        try:
            import death_clause
            for row in entries:
                try:
                    eff_text = (gs.facts.get(row['card_id']).get('effect') or '')
                except Exception:                        # noqa: BLE001
                    eff_text = ''
                steps, refusal = (death_clause.executable_plan(row['card_id'], eff_text)
                                  if eff_text else (None, 'missing_text'))
                if not steps:
                    skipped.append(row['card_id'])
                    gs.log.append(('deathrattle_replay_skipped', side_, row['card_id'],
                                   row['inst'], refusal))
                    continue
                victim = next((i for i in gs.all_instances()
                               if getattr(i, 'inst', None) == row.get('inst')), None)
                for step in steps:
                    if step.get('self_instance'):
                        step['run'](actions_, side_, victim)
                    else:
                        step['run'](actions_, side_, None)
                replayed.append(row['card_id'])
                gs.log.append(('deathrattle_replayed', side_, row['card_id'], row['inst']))
        finally:
            gs.replaying_deathrattles = False
        gs.log.append(('deploy_deathrattle_replay_73rd', side_, list(replayed)))
        return {'ok': True, 'replayed': replayed, 'skipped': skipped,
                'cutoff_turn': cutoff, 'assumption': ASSUMPTION}

    return {'name': 'deploy_replay_recent_friendly_deathrattles', 'run': run,
            'requires_target': False, 'assumption': ASSUMPTION}
