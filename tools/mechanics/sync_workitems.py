"""Re-point the work items at the artifacts and gates that now exist.

This is the "同时修改工作项" half of the rule the pointer gate enforces: the tooling grew (domain,
fact_guard, tool_ownership, manifest, gates, answer-integrity, item-pointers), so every work item that
depends on it must be re-pointed in the same change. The text is rendered from the artifacts rather than
typed, so the counts cannot drift away from the data.
"""
import json, pathlib, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
sys.path.insert(0, str(ROOT / 'tools/mechanics'))
import core, domain, workpool
import gates as gate_registry   # import before the adapters: they used to
import manifest                # shadow this name with the L4 gates module

SESSION = 'codex-item0017-screenshots'

GATE_BY_ITEM = {}
for g in gate_registry.GATES:
    if g['id'] == 'platform.archive':
        continue
    GATE_BY_ITEM.setdefault('ITEM-0017', []).append(g['id'])
    GATE_BY_ITEM.setdefault('ITEM-0044', []).append(g['id'])
for extra, ids in (('ITEM-0042', ['chain.reproducible', 'items.pointers']),
                   ('ITEM-0043', ['chain.reproducible', 'items.pointers'])):
    GATE_BY_ITEM.setdefault(extra, []).extend(ids)

STRUCT_TOOLS = ('tools/mechanics/domain.py、tools/mechanics/fact_guard.py、tools/mechanics/tool_ownership.py、'
                'tools/mechanics/manifest.py、tools/mechanics/gates.py、tools/mechanics/check_answer_integrity.py、'
                'tools/mechanics/check_item_pointers.py、platform/tool-ownership.json、'
                'artifacts/mechanics/gates.json、artifacts/mechanics/deliverables.json、'
                'docs/DELIVERABLES.md、docs/GATES.md')


def gate_block(item):
    ids = sorted(set(GATE_BY_ITEM.get(item) or []))
    if not ids:
        return ''
    return '；门禁（%s）：%s' % (domain.gate_summary(), '、'.join(ids))


def main():
    reviewed_revision = workpool.status(core.ROOT)['revision']
    items = {i['id']: i for i in core.registry()}
    updates = []

    # ITEM-0017: append the rendered fact line and its gate list to the existing narrative
    if 'ITEM-0017' in items:
        ev = items['ITEM-0017']['evidence']
        marker = '【渲染读数】'
        ev = ev.split(marker)[0].rstrip('；; ')
        ev = ev + '；' + marker + manifest.evidence('ITEM-0017') + gate_block('ITEM-0017')
        updates.append(dict(id='ITEM-0017', owner_role='Codex', origin_session=SESSION, evidence=ev))

    # ITEM-0042 / ITEM-0043: same treatment, keeping their own narrative
    for iid in ('ITEM-0042', 'ITEM-0043'):
        if iid not in items:
            continue
        ev = items[iid]['evidence'].split('【渲染读数】')[0].rstrip('；; ')
        ev = ev + '；【渲染读数】' + manifest.evidence(iid) + gate_block(iid)
        updates.append(dict(id=iid, owner_role='Codex', origin_session=SESSION, evidence=ev))

    # ITEM-0044: the structural item itself -- list its tools and the gates it owns
    if 'ITEM-0044' in items:
        ev = ('结构性加固交付物：' + STRUCT_TOOLS + '。'
              '规则：改动工作项引用的对象后必须同步修改其指向（items.pointers 强制）；'
              '派生事实只允许在 domain.py 写死（facts.single-source 强制）；'
              '每个 tools/ 模块必须被工作项归属（tools.ownership 强制）；'
              '所有者答复不得被当作已核实规则（answers.no-promotion 强制）。'
              '【渲染读数】' + manifest.evidence('ITEM-0044') + gate_block('ITEM-0044'))
        updates.append(dict(id='ITEM-0044', owner_role='Codex', origin_session=SESSION, evidence=ev))

    # All rendered updates use the same snapshot; a competing writer refuses the whole batch.
    with workpool.transaction(core.ROOT, reviewed_revision):
        for u in updates:
            core.update_item(u)
            print('re-pointed', u['id'])
    audit = core.followup_audit()
    print(json.dumps(dict(audit_passed=audit['passed'], issues=audit['issues']), ensure_ascii=False))


if __name__ == '__main__':
    main()
