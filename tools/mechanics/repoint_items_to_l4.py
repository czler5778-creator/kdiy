"""Re-point the project's work items at L4 deliverable ids, removing the artifact enumerations.

Before: a work item's evidence listed artifacts and hashes, so every artifact change meant editing the
work item (and one of those edits is how "部署" became "部署效果").

After: a work item names `@L4:<deliverable>`; the library resolves artifacts, verification command and
hashes at read time. Renaming an artifact now costs zero work-item edits. The item keeps its narrative
and its acceptance wording, because those are semantics and must change only when scope changes.
"""
import json, pathlib, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
sys.path.insert(0, str(ROOT / 'collab-system/platform/l4'))
sys.path.insert(0, str(ROOT / 'tools/mechanics'))
import core, l4

SESSION = 'codex-item0017-screenshots'

# Short narrative per item: no artifact paths, no counts -- those come from L4 now.
NARRATIVE = {
 'ITEM-0017': '机制知识库：官方 v218 全池只读库、来源分级与锚点复验、逐卡从句索引、所有者答复归档与边界声明',
 'ITEM-0042': '客户端对局轨迹采集：场景清单与可照做的复现清单；不含任何已录制轨迹',
 'ITEM-0043': '时序边界核实：逐条契约的初始状态/动作/预期/判定与来源强弱；只对官方条文标记 resolved',
 'ITEM-0044': ('结构性加固与 L4 层：事实单一来源、交付清单、门禁登记、指向一致性、工具归属；'
               '本项目的统一管理机制已提升为协作系统 L4 共用规则与门禁库'),
}


def main():
    decl = l4.facts.declaration(ROOT)
    by_item = {}
    for d in decl['deliverables']:
        by_item.setdefault(d['item'], []).append(d['id'])
    items = {i['id']: i for i in core.registry()}
    facts = l4.facts.compute(ROOT, decl)
    gates = l4.gates.run(ROOT, decl, exclude={'l4.pointers'})
    gate_summary = '%d个门禁：%d通过' % (gates['gates'], gates['passed'])

    for item_id, ids in sorted(by_item.items()):
        if item_id not in items:
            print('skip (not registered):', item_id)
            continue
        rendered = l4.manifest.evidence(ROOT, decl, item_id, facts=facts, gates_summary=gate_summary)
        tokens = '、'.join('@L4:%s' % i for i in ids)
        evidence = '%s；【L4 指向】%s；%s' % (NARRATIVE.get(item_id, items[item_id]['title']), tokens, rendered)
        core.update_item(dict(id=item_id, owner_role='Codex', origin_session=SESSION, evidence=evidence))
        print('re-pointed', item_id, '->', len(ids), 'L4 deliverable(s)')
    audit = core.followup_audit()
    print(json.dumps(dict(audit_passed=audit['passed'], issues=audit['issues']), ensure_ascii=False))


if __name__ == '__main__':
    main()
