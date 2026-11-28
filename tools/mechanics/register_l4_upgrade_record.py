"""Register the L4 + cross-project upgrade work and its one open remainder.

Two things happen here:
  * the new tooling is given an owning work item (RULE-L4-0005: an unowned module fails the gate);
  * the one thing that is genuinely NOT done -- shot-game's own L4 adoption and runtime-contract migration
    -- is registered as an open承接 record with acceptance and a next action, instead of being described
    in prose and forgotten.
"""
import json, pathlib, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
import core

SESSION = 'codex-item0017-screenshots'

RECORD = dict(
 id='ITEM-0044-L4C', item_id='ITEM-0044', target_item='ITEM-0044', points=[1, 2, 3],
 route='same_item', status='open', owner='Codex',
 gap=('shot-game 项目实例只完成了**程序侧**升级（1.1.4 → 1.3.2，managed/verified），其 runtime-contract '
      '仍是缺失状态：该项目尚未声明 L4 采纳（`platform/l4.json`）与其 closure_rule，因此 L4 门禁、'
      '指向一致性、判据目录都无法在该项目启用。'),
 solution=('程序侧阻塞已解除：`project_upgrade.preview` 不再硬编码 KARDS 专用规则 id，改为读取项目声明的 '
           '`closure_rule`，未声明时回退历史 id。剩下的是 shot-game 自身的采纳工作：按本项目做法在该项目建立 '
           '`platform/l4.json`（facts 指向其自审脚本、deliverables 登记其交付物、gates 采纳 L4 内置门禁与其 '
           'DG 判据、rules 采纳目录、closure_rule 指向其治理规则 RULE-0010），再 preview/apply 迁移标记。'),
 next_action=('在 shot-game 建立 platform/l4.json 并声明 closure_rule，然后 '
              'python project_upgrade.py preview/apply 迁移其 runtime-contract 到 contract 3 + l4=1；'
              '完成后 `l4_cli.py report` 应在其绑定项目上通过'),
 verification=('shot-game 的 runtime-contract.json 含 contract 3 与 l4=1；在该项目运行 '
               '`python platform/l4_cli.py report` 结果为 PASS；其 DG-1…DG-24 判据以 L4 判据形式登记且带级别与已知边界'),
 reason='跨项目采纳涉及另一个项目的规则体系与工作项，不能由本项目代其决定；程序侧阻塞已在本轮解除',
)


def main():
    # ownership for the tools added this round
    p = ROOT / 'tools/mechanics/tool_ownership.py'
    text = p.read_text(encoding='utf-8')
    marker = " dict(match='tools/mechanics/check_item_pointers.py', item='ITEM-0044',"
    extra = (" dict(match='tools/mechanics/repoint_items_to_l4.py', item='ITEM-0044',\n"
             "      note='把工作项重新指向 L4 交付物（解耦的落地脚本）'),\n"
             " dict(match='tools/mechanics/seal_dev_install_receipt.py', item='ITEM-0044',\n"
             "      note='把开发检出的安装收据封到它已证明等同的发布版本'),\n"
             " dict(match='tools/mechanics/regen_collab_manifest.py', item='ITEM-0044',\n"
             "      note='按发布选择规则重算协作系统 MANIFEST'),\n"
             " dict(match='tools/mechanics/sync_workitems.py', item='ITEM-0044',\n"
             "      note='用 L4 渲染的证据重新指向工作项'),\n")
    if 'repoint_items_to_l4.py' not in text:
        text = text.replace(marker, extra + marker, 1)
        p.write_text(text, encoding='utf-8')
        print('ownership rules added')
    else:
        print('ownership rules already present')

    core.save_followup(dict(origin_session=SESSION, record=RECORD))
    print('saved', RECORD['id'], RECORD['points'])
    audit = core.followup_audit()
    print(json.dumps(dict(audit_passed=audit['passed'], issues=audit['issues'],
                          open_count=audit.get('open_count')), ensure_ascii=False))


if __name__ == '__main__':
    main()
