"""Register the structural hardening as a work item, and gate unregistered tools.

Two things this file fixes about my own process:
  1. The domain.py / fact_guard.py refactor was landed without a work item. It is engineering work with
     its own acceptance criteria, so it gets one (ITEM-0044) plus承接 records.
  2. "Structural changes must be registered" cannot depend on anyone remembering. `check_tool_ownership`
     below fails when a module exists in tools/ that no work item or follow-up record accounts for, and
     that check runs in test_library.py.

Run: python -X utf8 tools/mechanics/register_fact_source_item.py           # register (idempotent)
     python -X utf8 tools/mechanics/register_fact_source_item.py --check   # ownership gate only
"""
import json, pathlib, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'collab-system/platform'))

TOOLS_DIRS = ['tools/mechanics', 'tools/card_data', 'tools/client', 'tools/deck_rules', 'tools/mvp']
# Modules that legitimately belong to no work item: throwaway probes and one-shot migrations.
UNOWNED_OK = {
 'tools/mechanics/probe.py': 'small predicate helper imported by tests, not a deliverable',
 'tools/mechanics/__init__.py': 'package marker',
}

ITEM = dict(
 title='ITEM-0044 机制库事实单一来源与重复守卫（结构性加固）',
 module='mechanics', type='feature', status='待评估', blocks_acceptance='否',
 parent='ITEM-0017', direction='DIR-0001',
 clause=('结构性缺口：同一派生事实被硬编码在多处，一句所有者答复触发 8 个文件的手工改动，'
         '且其中一处被写错（把“部署”记成“部署效果”）；工具之间还存在职责重叠（清单/守卫两份实现）'),
 evidence=('tools/mechanics/domain.py（唯一 pin 定义处，含不变式 invariant_failures 与漂移检测 pin_drift）；'
           'tools/mechanics/fact_guard.py（代码中重复字面量的机械守卫，0 命中才通过）；'
           '消费方（test_library.py、verify_sourced_rules.py、verify_continuation.py、verify_item0017.py、'
           'verify_veteran_audit.py、library.py、tools/card_data/verify_item0003.py）改为从 domain 取值；'
           '重叠脚本 fact_inventory.py 已删除，合并为 fact_guard.py；'
           '登记簿 platform/data.json 与本文件即本项证据'),
 owner_role='Codex',
 acceptance=('1) 每个派生事实在代码中只有 domain.py 一处字面量定义，fact_guard.py 报告 0 处重复；'
             '2) 不变式（各分项之和可重建总数、时序覆盖数等于非时序缺口之外的开放子项数、'
             'owner 答复不得升级为 resolved）全部成立且可重跑；'
             '3) tools/ 下每个模块都能被某个工作项或承接记录归属，未登记模块使门禁失败；'
             '4) 所有判断来自产物，docstring/证据串中的计数由脚本插值而非手写'),
)

RECORDS = [
 dict(id='ITEM-0044-PLAN', item_id='ITEM-0044', target_item='ITEM-0044', points=[1, 2, 3, 4],
   route='same_item', status='open', owner='Codex',
   gap=('派生事实重复定义（已消除：fact_guard 0 命中），但仍有两类未做完：'
        'docs/INDEX.md、docs/STATE.md 与 artifacts/ 中的历史计数仍是当时快照，'
        '以及 tools/ 之外的模块归属尚未纳入门禁'),
   solution=('已把代码内重复消除并加守卫；docs 与 artifacts 是有日期的记录，按“不改写历史”处理，'
             '由 domain.pin_drift 在每次重跑时暴露它们与当前值的差异；'
             '归属门禁目前覆盖 tools/ 下五个目录，其余目录按需扩展'),
   next_action=('把 fact_guard 与 domain 纳入 verify_continuation 的哈希链（已完成），'
                '并在新增任何 tools/ 模块时先登记工作项或承接记录，否则 test_library.py 的所有权检查失败'),
   verification=('fact_guard.py 报告 0 处重复；domain.py 的 invariant_failures 为空且 pin_drift 为空；'
                 'test_library.py 的所有权检查覆盖 tools/ 下全部模块'),
   reason='本轮结构性改动此前未登记，属流程缺口；本项承接该缺口本身，避免只靠提醒'),
]


def check_tool_ownership(verbose=False):
    """Every module under the scanned tools/ directories must be accounted for by an item or a record."""
    import core
    item_blob = json.dumps(core.registry(), ensure_ascii=False)
    followups = pathlib.Path(ROOT / 'platform/followups.json')
    record_blob = followups.read_text(encoding='utf-8') if followups.exists() else ''
    blob = item_blob + record_blob
    orphans = []
    for d in TOOLS_DIRS:
        base = ROOT / d
        if not base.exists():
            continue
        for p in sorted(base.rglob('*.py')):
            rel = str(p.relative_to(ROOT)).replace('\\', '/')
            if rel in UNOWNED_OK:
                continue
            if rel not in blob and p.name not in blob:
                orphans.append(rel)
    if verbose:
        print('scanned dirs:', TOOLS_DIRS)
        print('unowned modules:', len(orphans))
        for o in orphans:
            print('  ', o)
    return orphans


def main():
    check_only = '--check' in sys.argv
    if not check_only:
        import core
        existing = {i['id'] for i in core.registry()}
        # ITEM numbers are assigned by the platform; find ours by title
        have = [i for i in core.registry() if i['title'].startswith('ITEM-0044')]
        if have:
            print('item already registered:', have[0]['id'])
            item_id = have[0]['id']
        else:
            preview = core.preview_items({'items': [ITEM]})
            for row in preview['rows']:
                print('preview:', row['id'], row['line'][:90])
            created = core.create_items(dict(items=[ITEM], confirm=True, rows_before=preview['rows_before']))
            rows = created['rows'] if isinstance(created, dict) and 'rows' in created else created
            item_id = rows[0]['id'] if rows and isinstance(rows[0], dict) else str(rows[0])
            print('created:', item_id)
        for rec in RECORDS:
            rec = dict(rec, item_id=item_id, target_item=item_id)
            core.save_followup(dict(origin_session='codex-item0017-screenshots', record=rec))
            print('saved', rec['id'])
        audit = core.followup_audit()
        print('closure audit:', audit['passed'], audit['issues'])
    orphans = check_tool_ownership(verbose=True)
    print('ownership gate:', 'PASS' if not orphans else 'FAIL')
    return 0 if not orphans else 1


if __name__ == '__main__':
    sys.exit(main())
