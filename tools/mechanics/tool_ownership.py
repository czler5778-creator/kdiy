"""Tool ownership: which work item accounts for each module, checked mechanically.

The registry explained 70 of the modules under tools/ nowhere. Naming every file in registry prose does
not scale and rots immediately, so ownership is declared as an ordered rule table instead: glob -> work
item. The gate then fails when a module matches no rule, or when a rule points at a non-existent item.

Adding a module without adding a rule (or without registering an item) is the exact failure this exists
to prevent, so the check runs in test_library.py and is re-run by the verification chain.

Run: python -X utf8 tools/mechanics/tool_ownership.py [--json]     # check
     python -X utf8 tools/mechanics/tool_ownership.py --write      # refresh platform/tool-ownership.json
"""
import argparse, collections, fnmatch, json, pathlib, sys

ROOT = pathlib.Path('.')
OUT = ROOT / 'platform/tool-ownership.json'

SCAN_DIRS = ['tools/mechanics', 'tools/card_data', 'tools/client', 'tools/deck_rules',
             'tools/mvp', 'tools/sim']

# Ordered: first match wins. `item` must exist in the registry; the check enforces that.
RULES = [
 # 轮 423（ITEM-0096 治理）：派生快照/文档计数/scratch/临时文件/学习回路来源的一致性守卫
 dict(match='tools/mechanics/reverify_pending.py', item='ITEM-0096',
      note='21 项待验证重验：候选验证器定位与实跑读数（不替验收点下结论）'),
 dict(match='tools/mechanics/timing_evidence.py', item='ITEM-0043',
      note='时序 19 条边界在四类本地来源里的取证 harvest（只报候选，不下结论）'),
 dict(match='tools/mechanics/deletion_guard.py', item='ITEM-0097',
      note='删除前四类引用检查（含代码 glob）：DELETE-SAFETY'),
 dict(match='tools/mechanics/owner_asks.py', item='ITEM-0096',
      note='向所有者提问/裁决的格式门禁（RULE-KARDS-0008）'),
 dict(match='tools/mechanics/backup_restore_drill.py', item='ITEM-0097',
      note='备份恢复演练：临时目录复制+sha256+sqlite 可读性，不碰主库'),
 dict(match='tools/mechanics/backup_retention.py', item='ITEM-0097',
      note='数据库/升级备份保留上限：超限即红，--archive 只移动不删除'),
 dict(match='tools/mechanics/orphan_ceiling.py', item='ITEM-0097',
      note='孤儿数上限：只降不升，超限即红（P4.3 D4）'),
 dict(match='tools/mechanics/orphan_disposition.py', item='ITEM-0097',
      note='孤儿数据处置表：按目录聚组给建议，不移动不删除'),
 dict(match='tools/mechanics/test_write_audit.py', item='ITEM-0096',
      note='测试写生产产物普查：按行内字面量分类 declared_receipt/test_fixture_dir/review'),
 dict(match='tools/mechanics/docs_links.py', item='ITEM-0096',
      note='文档索引体检：孤儿文档与坏引用（replace 平台未检查的 indexOrphans/brokenRefs）'),
 dict(match='tools/mechanics/data_catalog.py', item='ITEM-0097',
      note='数据目录：唯一入口（问题→先读哪份/权威/读取与再生成命令），含 --query/--check'),
 dict(match='tools/mechanics/data_unity.py', item='ITEM-0097',
      note='数据统一性核对：主库唯一/CKB 差异/派生绑定/旧源引用（阶段 4.2 与 4.4 算核）'),
 dict(match='tools/mechanics/data_inventory.py', item='ITEM-0097',
      note='数据资产盘点：分类/唯一真相候选/全量 CSV（ITEM-0097 阶段 4.1）'),
 dict(match='tools/mechanics/workspace_guard.py', item='ITEM-0096',
      note='工作区与派生快照一致性检查（挂进 items.pointers 门禁）'),
 dict(match='tools/mechanics/current_counts.py', item='ITEM-0044',
      note='当前口径计数由脚本生成；历史计数归档见 docs/history/'),
 dict(match='tools/sim/client_compare.py', item='ITEM-0030', note='独立证据与引擎检查点差异比较'),
 dict(match='tools/sim/verify_client_compare.py', item='ITEM-0030', note='玩家报告终局读数对照，不是官方实测'),
 dict(match='tools/sim/prepare_client_capture.py', item='ITEM-0030', note='客户端采集计划和未验证分母'),
 dict(match='tools/sim/test_sim_client_compare.py', item='ITEM-0030', note='差异比较和证据分级故障注入'),
 dict(match='tools/sim/assumption_evidence.py', item='ITEM-0030', note='现有规则假设来源复核及当前结论'),
 dict(match="tools/mvp/*tabs*", item="ITEM-0050", note="工作台小分页与跨页状态/键盘验证"),
 dict(match="tools/mvp/*friendly*", item="ITEM-0049", note="中文国家、自然语言输入与实际界面验证"),
 dict(match="tools/mvp/*learning*", item="ITEM-0048", note="可编辑构筑案例、版本环境检索与验证闭环"),
 dict(match='tools/mvp/test_provider_diagnostics.py', item='ITEM-0055',
      note='模型失败分类、有界重试与AI报告修正回喂的反向测试'),
 dict(match='tools/mvp/test_strategy.py', item='ITEM-0056',
      note='整组思路合成与AI整组理解契约的反向测试'),
 dict(match='tools/mvp/audit_prompt_suggestions.py', item='ITEM-0056',
      note='修改建议提示词变体的对照测量工具（含功效警告，只作筛选不作证明）'),
 dict(match='tools/mvp/corrections.py', item='ITEM-0058',
      note='所有者纠错库、三级链路（卡牌平台→协作平台→AI）与AI知识注入'),
 dict(match='tools/mvp/test_corrections.py', item='ITEM-0058',
      note='纠错接口、应用、去向覆盖与AI投递的反向测试'),
 dict(match='tools/mvp/radar_receipt.py', item='ITEM-0064',
      note='档位敏感性回执重录（数据升级后重算 baseline 并披露差异，不掩盖）'),
 dict(match='tools/mvp/radar.py', item='ITEM-0064',
      note='九轴雷达图算法、前后对照与挂载点'),
 dict(match='tools/mvp/test_radar.py', item='ITEM-0064',
      note='雷达图算法与三处接口的反向测试'),
 dict(match='tools/mvp/derive.py', item='ITEM-0068',
      note='派生池（生成卡能带来什么）与可达能力集，含未记录池的如实标记'),
 dict(match='tools/mvp/*deck_methods*', item='ITEM-0034', note='贯通构筑链的条件轴、结构检查与复测'),
 dict(match='tools/mvp/test_deck_scenarios.py', item='ITEM-0034', note='五种上手/打断的给定状态费用与副本正反核算'),
 dict(match='tools/mvp/deck_resources.py', item='ITEM-0034', note='给定上手与面板费用的静态路径核算，非完整结算'),
 dict(match='tools/mvp/*diy*', item='ITEM-0047', note='独立DIY制作评审与证据记录'),
 dict(match='tools/mechanics/domain.py', item='ITEM-0044',
      note='单一来源：唯一允许写死派生事实的地方'),
 dict(match='tools/mechanics/fact_guard.py', item='ITEM-0044',
      note='重复字面量守卫'),
 dict(match='tools/mechanics/register_fact_source_item.py', item='ITEM-0044',
      note='本项登记与归属门禁'),
 dict(match='tools/mechanics/manifest.py', item='ITEM-0044',
      note='交付清单：产物、验证命令、证明内容与哈希的唯一来源'),
 dict(match='tools/mechanics/tool_ownership.py', item='ITEM-0044',
      note='模块归属表与门禁'),
 dict(match='tools/mechanics/gates.py', item='ITEM-0044',
      note='门禁登记表：每个门禁声明覆盖与不覆盖范围'),
 dict(match='tools/mechanics/check_answer_integrity.py', item='ITEM-0044',
      note='所有者答复不得被当作已核实规则'),
 dict(match='tools/mechanics/test_pointer_gate.py', item='ITEM-0044',
      note='指向门禁的反向测试：改名后必须报错、恢复后必须转绿（证伪证据）'),
 dict(match='tools/mechanics/sync_workitems.py', item='ITEM-0044',
      note='把工作项重新指向新产物（渲染而非手打）'),
 dict(match='tools/mechanics/repoint_items_to_l4.py', item='ITEM-0044',
      note='把工作项重新指向 L4 交付物（解耦的落地脚本）'),
 dict(match='tools/mechanics/seal_dev_install_receipt.py', item='ITEM-0044',
      note='把开发检出的安装收据封到它已证明等同的发布版本'),
 dict(match='tools/mechanics/regen_collab_manifest.py', item='ITEM-0044',
      note='按发布选择规则重算协作系统 MANIFEST'),
 dict(match='tools/mechanics/sync_workitems.py', item='ITEM-0044',
      note='用 L4 渲染的证据重新指向工作项'),
 dict(match='tools/mechanics/check_item_pointers.py', item='ITEM-0044',
      note='工作项指向一致性：引用失效或哈希过期即失败'),
 dict(match='tools/mechanics/build_trace_scenarios.py', item='ITEM-0042', note='采集清单生成'),
 dict(match='tools/mechanics/verify_trace_scenarios.py', item='ITEM-0042', note='采集清单校验'),
 dict(match='tools/mechanics/render_repro_checklist.py', item='ITEM-0042', note='人可照做的复现清单'),
 dict(match='tools/mechanics/bind_trace_deliverables.py', item='ITEM-0042', note='产物写入登记册'),
 dict(match='tools/mechanics/build_timing_contracts.py', item='ITEM-0043', note='时序契约表'),
 dict(match='tools/mechanics/u008_ledger.py', item='ITEM-0022',
      note='逐卡语义台账承接 0022'),
 dict(match='tools/mechanics/card_semantics.py', item='ITEM-0017', note='b 项从句索引'),
 dict(match='tools/mechanics/classify_differences.py', item='ITEM-0017', note='b 项差异分类'),
 dict(match='tools/mechanics/review_differences.py', item='ITEM-0017', note='b 项逐卡差异判定'),
 dict(match='tools/mechanics/card_semantics_report.py', item='ITEM-0017', note='b 项报告渲染'),
 dict(match='tools/mechanics/*', item='ITEM-0017', note='机制库主体：目录/条目/来源/校验/测试'),
 dict(match='tools/client/*', item='ITEM-0017',
      note='官方在线卡池与客户端只读接入，b/② 的证据来源'),
 dict(match='tools/card_data/*', item='ITEM-0003', note='版本化卡牌数据库'),
 dict(match='tools/deck_rules/*', item='ITEM-0005', note='卡组规则与用户约束校验'),
 # 2026-10-25 轮 405／406：ITEM-0034 的五情形执行轨迹与 ITEM-0033 的盟国自动比较（显式归属，
 # 放在 tools/mvp/*、tools/sim/* 兜底规则**之前**，否则首个匹配仍会落到兜底项）。
 dict(match='tools/mvp/deck_trajectory.py', item='ITEM-0034',
      note='五种坏上手/打断情形在真实引擎里的执行轨迹、组件调整与独立轨迹'),
 dict(match='tools/sim/test_sim_deck_scenario_trajectory_405.py', item='ITEM-0034',
      note='五情形执行轨迹回归（真实部署/晋升/收益面事件）'),
 dict(match='tools/mvp/ally_selection.py', item='ITEM-0033',
      note='主国固定下的盟国自动比较/选择、硬限制与拒绝路径'),
 dict(match='tools/sim/test_sim_ally_selection_406.py', item='ITEM-0033',
      note='盟国自动比较、收益互换反例与拒绝路径回归'),
 # 轮 422（ITEM-0012 收尾）：搜索式候选＋独立批评者、模型路由实测与 A 兜底，归 ITEM-0012
 dict(match='tools/mvp/ai_search.py', item='ITEM-0012',
      note='搜索式候选（beam）＋独立结构批评者；不推导胜率'),
 dict(match='tools/mvp/model_routing.py', item='ITEM-0012',
      note='pro/flash 档位路由、真实路由实测与确定性 A 兜底'),
 dict(match='tools/mvp/strategy_e2e.py', item='ITEM-0040',
      note='从零构筑端到端本地回归集（受控响应＋真实起手/换牌读数）与真实发送授权范围'),
 dict(match='tools/sim/test_sim_strategy_e2e_407.py', item='ITEM-0040',
      note='端到端本地回归：受控路径、拒绝原因、起手换牌绑定与分级回归'),
 # 2026-10-06 纳入扫描：此前 tools/sim 不在 scan_dirs 里，49 个模拟模块**无归属也无人发现**
 # （门禁的覆盖范围本身就是个缺口）。现整目录归属 L2 主线入口。
 dict(match='tools/sim/*', item='ITEM-0091',
      note='L2 全卡全规则模拟：事实/状态/动作/触发/效果编译/对局流程、回执与回归'),
 dict(match='tools/mvp/*', item='ITEM-0001', note='MVP 交付期内建立的分析/构筑/理解模块'),
]

# Modules with no owner on purpose, each with the reason.
UNOWNED_OK = {
 'tools/mechanics/probe.py': '测试用谓词小工具，不是交付物',
}


def modules():
    out = []
    for d in SCAN_DIRS:
        base = ROOT / d
        if base.exists():
            for p in sorted(base.rglob('*.py')):
                out.append(str(p.relative_to(ROOT)).replace('\\', '/'))
    return out


def resolve(rel):
    for rule in RULES:
        if fnmatch.fnmatch(rel, rule['match']):
            return rule
    return None


def check():
    import sys as _s
    _s.path.insert(0, str(ROOT / 'collab-system/platform'))
    import core
    known = {i['id'] for i in core.registry()}
    problems, assignment = [], collections.defaultdict(list)
    for rel in modules():
        if rel in UNOWNED_OK:
            assignment['(unowned-by-design)'].append(rel)
            continue
        rule = resolve(rel)
        if rule is None:
            problems.append('no ownership rule matches %s' % rel)
            continue
        if rule['item'] not in known:
            problems.append('%s is assigned to unknown work item %s' % (rel, rule['item']))
            continue
        assignment[rule['item']].append(rel)
    for rule in RULES:
        if rule['item'] not in known:
            problems.append('ownership rule targets unknown work item %s (%s)' % (rule['item'], rule['match']))
    # a rule that matches nothing is dead weight -- it usually means a renamed directory
    for rule in RULES:
        if not any(fnmatch.fnmatch(m, rule['match']) for m in modules()):
            problems.append('ownership rule matches no module: %s' % rule['match'])
    for rel in UNOWNED_OK:
        if not (ROOT / rel).exists():
            problems.append('UNOWNED_OK names a module that no longer exists: %s' % rel)
    return problems, assignment, known


def payload(problems, assignment):
    return dict(schema_version=1,
        note='模块归属表：每个 tools/ 模块必须被某条规则匹配，规则指向的工作项必须存在。'
             '由 tools/mechanics/tool_ownership.py 检查，新增模块未归属即门禁失败。',
        scan_dirs=SCAN_DIRS, rules=RULES, unowned_ok=UNOWNED_OK,
        assignment={k: sorted(v) for k, v in sorted(assignment.items())},
        counts={k: len(v) for k, v in sorted(assignment.items())},
        result='PASS' if not problems else 'FAIL', problems=problems)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--write', action='store_true')
    a = ap.parse_args()
    problems, assignment, known = check()
    data = payload(problems, assignment)
    if a.write:
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print('wrote', OUT)
    if a.json:
        print(json.dumps(data, ensure_ascii=False, indent=1))
    else:
        print('modules scanned: %d | work items owning modules: %d | result: %s'
              % (sum(len(v) for v in assignment.values()), len(assignment), data['result']))
        for item, files in sorted(assignment.items()):
            print('  %-26s %3d  %s' % (item, len(files), files[0] + (' …' if len(files) > 1 else '')))
        for p in problems:
            print('  !', p)
    return 0 if not problems else 1


if __name__ == '__main__':
    sys.exit(main())
