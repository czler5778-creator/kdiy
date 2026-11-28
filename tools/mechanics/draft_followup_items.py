"""Draft the two follow-up work items (a: timing boundaries, c: client match traces).

Writes a preview file first; the platform append still goes through its own
preview/confirm API, so nothing is added to the registry by this script.
"""
import json, pathlib

PREVIEW = pathlib.Path('artifacts/mechanics/followup-items-preview.json')

ITEMS = [
 dict(title='ITEM-0017-a 时序边界核实专项（无一手依据的结算顺序）',
   scope=('对 ITEM-0017 中“官方无条文、所有者未覆盖”的结算边界逐条产出可重跑对照契约：'
          '反制与部署触发/摧毁触发的先后、结算中途是否检查终局、再授予/失去冲击、'
          '转换后对象身份（首次类能力是否重置）、随机候选重复与权重、满支援线时“加入支援线”的失败/改投。'),
   evidence_goal=('每条边界：初始状态 + 动作 + 逐事件预期 + 判定口径 + 来源（官方条文或客户端轨迹），'
                  '并保存可重跑断言文件；无法取得依据的条目保持 unknown 且不得用推断填充。'),
   next_action=('按已归档官方来源穷尽检索一遍（已完成一次），产出契约草案文件 '
                'artifacts/mechanics/timing-contracts.json；客户端轨迹部分等 c 项到位后逐条录制。'),
   owner='Codex',
   depends_on=['ITEM-0017-c'],
   points=[1]),
 dict(title='ITEM-0017-c 客户端对局轨迹采集（版本 1.60.27292）',
   scope=('在已确认的客户端（E:\\steamm\\steamapps\\common\\KARDS，Windows PC/Steam，版本 1.60.27292）'
          '上，按固定场景清单录制“初始状态→动作→逐事件结果”的可复核轨迹，并把轨迹入档、'
          '与机制库条目逐条绑定。'),
   evidence_goal=('每个场景一份轨迹记录（时间、版本、初始状态、动作序列、逐事件结果、截图或录像哈希），'
                  '并与对应机制条目/交互条目绑定；解包客户端 pak 不在范围内（索引加密）。'),
   next_action=('先产出场景清单与录制模板 artifacts/mechanics/trace-scenarios.json；'
                '待所有者按清单在客户端内操作并回传录像/截图后逐条入档。'),
   owner='Codex',
   depends_on=[],
   points=[1]),
]

def run():
    PREVIEW.parent.mkdir(parents=True, exist_ok=True)
    PREVIEW.write_text(json.dumps(dict(note='Preview only; registry append must use the platform preview/confirm API.',
        items=ITEMS), ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('wrote', PREVIEW, '| items:', [i['title'].split()[0] for i in ITEMS])

if __name__ == '__main__':
    run()
