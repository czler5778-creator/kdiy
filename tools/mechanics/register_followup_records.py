"""Register follow-up records for the two new work items so the closure audit passes."""
import sys

sys.path.insert(0, 'collab-system/platform')
import core

SESSION = 'codex-item0017-b'
RECORDS = [
 dict(id='ITEM-0042-PLAN', item_id='ITEM-0042', target_item='ITEM-0042', points=[1, 2, 3, 4],
   route='same_item', status='open', owner='Codex',
   gap='客户端对局轨迹尚未采集：本机已确认客户端与版本（1.60.27292，pak 索引加密），但没有该版本下的可复核轨迹',
   solution=('先产出场景清单与录制模板 artifacts/mechanics/trace-scenarios.json（初始状态、动作、逐事件观察字段、判定口径），'
             '再由所有者按清单在客户端内操作并回传录像/截图，随后逐场景入档并与机制/交互条目绑定；不尝试解密 pak'),
   next_action='生成 trace-scenarios.json（覆盖 ITEM-0043 列出的每条时序边界），并把模板交所有者按序录制',
   verification='每场景一份轨迹记录（版本、时间、初始状态、动作、逐事件结果、截图/录像哈希）且与条目绑定；未取得者保持未验证',
   reason='原项 ITEM-0017 的 ①-c 需要客户端证据；独立交付，故新建工作项并由本记录承接'),
 dict(id='ITEM-0043-PLAN', item_id='ITEM-0043', target_item='ITEM-0043', points=[1, 2],
   route='same_item', status='open', owner='Codex',
   gap='时序边界仍无一手依据：反制与部署/摧毁触发先后、结算中途终局检查、再授予冲击、转换后对象身份、随机候选与满线失败',
   solution=('先穷尽检索已归档官方来源（已完成一轮：无通用条款），把每条边界写成契约草案 artifacts/mechanics/timing-contracts.json；'
             '客户端可观察项依赖 ITEM-0042 的轨迹逐条回填'),
   next_action='生成 timing-contracts.json：每条边界的初始状态、动作、逐事件预期、判定口径、来源(官方/轨迹/仍未知)',
   verification='契约文件字段完整、来源可查、可重跑校验；无依据的条目保持 unknown 且不得用推断填充',
   reason='原项 ITEM-0017 的 ①-a 需要官方条文或客户端轨迹；独立交付，故新建工作项并由本记录承接'),
]

def main():
    for rec in RECORDS:
        core.save_followup(dict(origin_session=SESSION, record=rec))
        print('saved', rec['id'], rec['points'])
    audit = core.followup_audit()
    print('audit passed:', audit['passed'], 'issues:', audit['issues'])

if __name__ == '__main__':
    main()
