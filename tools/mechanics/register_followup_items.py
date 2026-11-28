"""Register the two follow-up work items (order: client trace first, then timing)."""
import sys

sys.path.insert(0, 'collab-system/platform')
import core

DRAFTS = [
 dict(title='ITEM-0017-c 客户端对局轨迹采集（版本 1.60.27292）',
   module='mechanics', type='feature', status='待评估', blocks_acceptance='否', parent='ITEM-0017', direction='DIR-0001',
   clause='ITEM-0017 ①-c：无官方条文的结算边界需要客户端轨迹作为可复核证据',
   evidence=('客户端 E:\\steamm\\steamapps\\common\\KARDS（Windows PC/Steam，1.60.27292；pak 索引加密，未解包）；'
             '按固定场景清单录制“初始状态→动作→逐事件结果”，每场景一份轨迹记录并与机制/交互条目绑定'),
   owner_role='Codex',
   acceptance=('每个场景一份轨迹记录且与对应条目绑定；轨迹含版本、时间与哈希可复核；'
               '未取得的场景保持未验证；不得用自编测试冒充客户端证据')),
 dict(title='ITEM-0017-a 时序边界核实专项（官方无条文、所有者未覆盖）',
   module='mechanics', type='feature', status='待评估', blocks_acceptance='否', parent='ITEM-0017', direction='DIR-0001',
   clause='反制与部署/摧毁触发先后、结算中途终局检查、再授予冲击、转换后对象身份、随机候选与满线失败',
   evidence=('先穷尽检索已归档官方来源（已完成一轮，无通用条款），产出 artifacts/mechanics/timing-contracts.json：'
             '每条边界的初始状态、动作、逐事件预期、判定口径与来源；客户端部分依赖 ITEM-0017-c'),
   owner_role='Codex',
   acceptance=('每条边界要么有官方条文或客户端轨迹支撑，要么明确保持 unknown 且不得用推断填充；'
               '契约文件字段完整、来源可查、可重跑校验')),
]

def main():
    preview = core.preview_items({'items': DRAFTS})
    for row in preview['rows']:
        print('preview:', row['id'], row['line'][:100])
    created = core.create_items(dict(items=DRAFTS, confirm=True, rows_before=preview['rows_before']))
    ids = [r['id'] for r in created['rows']] if isinstance(created, dict) and 'rows' in created else created
    print('created:', ids)

if __name__ == '__main__':
    main()
