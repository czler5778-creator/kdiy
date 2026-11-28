"""Bind the ITEM-0042/0043 deliverables into the register and their follow-up records.

The scenario list and the timing-contract table are produced and verified; the register entries and the
PLAN records must cite the actual files (not the plan to produce them) so the closure audit and any later
reader can find them. Idempotent: re-running rewrites the same text.
"""
import json, pathlib, sys

ROOT = pathlib.Path('.')
sys.path.insert(0, str(ROOT / 'collab-system/platform'))
import core

SESSION = 'codex-item0017-screenshots'
ART = ROOT / 'artifacts/mechanics'
traces = json.loads((ART / 'trace-scenarios-verification.json').read_text(encoding='utf-8'))
contracts = json.loads((ART / 'timing-contracts-verification.json').read_text(encoding='utf-8'))
checklist = json.loads((ART / 'repro-checklist-verification.json').read_text(encoding='utf-8'))
trace_doc = json.loads((ART / 'trace-scenarios.json').read_text(encoding='utf-8'))

EVIDENCE_0042 = (
 '客户端 E:\\steamm\\steamapps\\common\\KARDS（Windows PC/Steam，1.60.27292；pak 索引加密，未解包）；'
 '场景清单与录制模板已产出：artifacts/mechanics/trace-scenarios.json（%s，%d个场景，覆盖%d类时序缺口）与模板9个必填字段；'
 '人类可照做的复现清单 artifacts/mechanics/复现清单.md（含每个场景按官方卡文索引查出的候选卡，%d条需要均有候选）；'
 '重跑 tools/mechanics/verify_trace_scenarios.py --record、render_repro_checklist.py --record → '
 'artifacts/mechanics/{trace-scenarios,repro-checklist}-verification.json（%s）；'
 '清单内不含任何已录制轨迹（recorded_traces_present=0），未取得的场景保持未验证'
 % (trace_doc['version'], traces['scenarios'], traces['gaps_covered'], checklist['needs_with_candidates'],
    traces['result']))

EVIDENCE_0043 = (
 '先穷尽检索已归档官方来源（已完成一轮，无通用条款）；契约表已产出：artifacts/mechanics/timing-contracts.json'
 '（每条边界的初始状态、动作、逐事件预期、判定口径与来源强弱；%d条边界覆盖%d条开放时序子项，U008声明为非时序缺口）；'
 '重跑 tools/mechanics/build_timing_contracts.py --record → artifacts/mechanics/timing-contracts-verification.json（%s）；'
 '当前 resolvable_now=%d、awaiting_client_trace=%d，全部 officially_verified=false；'
 '客户端部分依赖 ITEM-0042 的轨迹逐条回填'
 % (contracts['boundaries'], contracts['open_subitems_covered'], contracts['result'],
    contracts['resolvable_now'], contracts['awaiting_client_trace']))

RECORDS = [
 dict(id='ITEM-0042-PLAN', item_id='ITEM-0042', target_item='ITEM-0042', points=[1, 2, 3, 4],
   route='same_item', status='open', owner='Codex',
   gap='客户端对局轨迹尚未采集：本机已确认客户端与版本（1.60.27292，pak 索引加密），但没有该版本下的可复核轨迹',
   solution=('场景清单与录制模板已产出并校验通过（artifacts/mechanics/trace-scenarios.json，%d个场景，覆盖全部%d类时序缺口）；'
             '待所有者按清单在客户端内操作并回传录像/截图，随后逐场景入档并与机制/交互条目绑定；不尝试解密 pak'
             % (traces['scenarios'], traces['gaps_covered'])),
   next_action=('按 trace-scenarios.json 的 T1–T16 依次在本版本客户端复现，回传录屏/截图（含版本、时间、初始状态、'
                '逐事件结果与 SHA256）；回传后由 tools 入档并与条目绑定'),
   verification='每场景一份轨迹记录（版本、时间、初始状态、动作、逐事件结果、截图/录像哈希）且与条目绑定；未取得者保持未验证',
   reason='原项 ITEM-0017 的 ①-c 需要客户端证据；独立交付，故新建工作项并由本记录承接'),
 dict(id='ITEM-0043-PLAN', item_id='ITEM-0043', target_item='ITEM-0043', points=[1, 2],
   route='same_item', status='open', owner='Codex',
   gap='时序边界仍无一手依据：反制与部署/摧毁触发先后、结算中途终局检查、再授予冲击、转换后对象身份、随机候选与满线失败',
   solution=('契约表已产出并校验通过（artifacts/mechanics/timing-contracts.json，%d条边界覆盖%d条开放时序子项，'
             'resolvable_now=%d）；客户端可观察项依赖 ITEM-0042 的轨迹逐条回填'
             % (contracts['boundaries'], contracts['open_subitems_covered'], contracts['resolvable_now'])),
   next_action=('按契约表的 client_trace_pending 行逐条回填：取得轨迹后把对应边界升级为已确证或记录反例；'
                '仍无证据的行保持 unknown，不用推断填充'),
   verification='契约文件字段完整、来源可查、可重跑校验；无依据的条目保持 unknown 且不得用推断填充',
   reason='原项 ITEM-0017 的 ①-a 需要官方条文或客户端轨迹；独立交付，故新建工作项并由本记录承接'),
]


def main():
    core.update_item(dict(id='ITEM-0042', owner_role='Codex', origin_session=SESSION, evidence=EVIDENCE_0042))
    core.update_item(dict(id='ITEM-0043', owner_role='Codex', origin_session=SESSION, evidence=EVIDENCE_0043))
    for rec in RECORDS:
        core.save_followup(dict(origin_session=SESSION, record=rec))
        print('saved', rec['id'], rec['points'])
    audit = core.followup_audit()
    print(json.dumps(dict(updated=['ITEM-0042', 'ITEM-0043'], audit_passed=audit['passed'],
                          issues=audit['issues'], open_count=audit.get('open_count')), ensure_ascii=False))


if __name__ == '__main__':
    main()
