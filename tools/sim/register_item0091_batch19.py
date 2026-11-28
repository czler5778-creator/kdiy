"""第十九批（提速：拆分/并行/泛化/收尾自动化）的缺口承接登记。

跑：python -X utf8 tools/sim/register_item0091_batch19.py
沿用 `followups.upsert`（同 id 自动保留 history），不假改既有缺口状态。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'collab-system/platform'))

import core  # noqa: E402
import followups  # noqa: E402

NOW = '2026-10-07T03:05:00+08:00'
SESSION = 'dsh-item0091-batch19-20261007'

ROWS = [
    dict(
        id='ITEM-0091-BATCH-PROGRESS', item_id='ITEM-0091', points=[1, 2, 3, 4],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='第十九批（提速）：complete 826→850、partial 205→208、unmatched 522→495、'
            '编译缺口 727→**703**、模板 62→69；27 套 478 项零跳过。'
            '其中抉择锚定泛化 +4（实测，不是我先前推断的 28——那 28 张"失败句为 0"的牌'
            '大多数分支需要尚未实现的机制）；两个并行层 +23（目标/选择 5、生成/检索 18）。'
            'effect_lang 已拆为注册表＋层模块，零行为漂移由全池 1553 张逐卡规则等价证明。'
            '整项与官方客户端对照仍未完成。',
        solution='继续按能力层并行开批次（不再逐句式扫长尾）：下一步触发/观察者（84 张）与'
                 '延迟（35 张）各一名成员，Lead 只做集成与收尾；新增模板一律写进各自 '
                 'effects_*.py 层模块，收尾统一走 tools/sim/batch_close.py。',
        next_action='Codex 下一批：①触发/观察者层（先做"…时/后 从句 + 已被分类的触发"里'
                    '效果侧可编译的部分，事件层未就绪的保持拒绝）；②延迟效果队列'
                    '（同时解掉 ITEM-0091-REMOVE-LAYER 与 4 张延迟亡计）。',
        verification='python -X utf8 tools/sim/batch_close.py --facts artifacts/sim/batch<N>-facts.json；'
                     'artifacts/sim/effect-coverage.json 的 current/delta；'
                     'artifacts/sim/batch19-layer-delta.json（逐卡归因）',
        reason='RULE-KARDS-0002/0003：验收口径是"剩余 703 张降到 0"，未达标不得只报状态',
    ),
    dict(
        id='ITEM-0091-BATCH-CLOSE-AUTOMATION', item_id='ITEM-0091', points=[1, 3],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='收尾自动化 tools/sim/batch_close.py 已交付并真跑过一次（batch 19：回归→三回执→'
            '门禁→STATE/INDEX→登记册，一条命令），但**流水线仍缺两步**：'
            '①独立审查（本批只有 Lead 用全池快照逐卡复核队友自报，23/23 一致，但不是第三方审查）；'
            '②缺口承接登记（platform/followups.json）仍需人工/脚本另跑；'
            '③改前快照未自动化，本批因同轮内拆分而没有字节级改前副本（已在 '
            'artifacts/sim/batch19-before/ROLLBACK.md 如实登记为过程缺陷）。',
        solution='把三步纳入 batch_close：收尾时自动落 artifacts/sim/batch<N>-before（对将被修改的'
                 '既有文件），调用 followups.upsert 登记 facts 里的缺口行，并把"独立审查"作为'
                 '一个必须回答的字段（未做的批次在回执里标 review=absent）。',
        next_action='Codex 下一批先补 before 快照自动化与 followups 自动登记（两者都不依赖外部输入），'
                    '独立审查改为按需触发（改动跨 3 个以上模块或涉及状态迁移时必跑）。',
        verification='tools/sim/test_sim_batch_close.py 的正反用例扩充（before 快照存在、'
                     '缺口行被 upsert、review=absent 时回执如实标注）；'
                     'artifacts/sim/batch<N>-gates.json 与 platform/followups.json 的对应读数',
        reason='RULE-KARDS-0002：提速工具本身的不完整必须登记，不能因为"已经省时间"就当成完成',
    ),
    dict(
        id='ITEM-0091-LAYER-UNSTATED', item_id='ITEM-0091', points=[1],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='两个并行层的模板带未说明项（已写进返回值 assumption，但仍是未核实口径）：'
            '①生成/检索的卡池是否应含 collectible=false 的衍生/晋升形态（现按 tools/mvp/derive.py '
            '只取 collectible）；②"开发"在池 <3 张时是否全部展示（现实牌例池恒为 3）；'
            '③draw_filtered 取牌后是否洗切、牌库同名顺序（与 draw_named 同口径：按牌库序取前 N、不洗切）；'
            '④条件从句不由模板层强制（如 Ar 196 的"若友方单位数不大于敌方单位"），沿用编译层既有口径。',
        solution='并入 ITEM-0043 的口径核实清单，并在生成/检索层补"池口径来自 derive.py 唯一来源"的'
                 '断言，避免 tools/sim 与 tools/mvp 两处各写一份卡池筛选。',
        next_action='Codex 把四条写进 artifacts/mechanics/timing-contracts.json 的可判定条目；'
                    '池口径改为一处来源（derive.py）后重跑 generate 层测试与全池快照。',
        verification='timing-contracts.json 出现这些条目且被客户端轨迹关闭；'
                     'test_sim_effects_generate.py 增加"池口径来自单一来源"的断言',
        reason='RULE-KARDS-0002：有未说明项的实现必须可追踪，且不得被当成已核实规则',
    ),
    dict(
        id='ITEM-0091-DEVELOP-CATEGORY', item_id='ITEM-0091', points=[1],
        status='open', route='linked_item', target_item='ITEM-0044', owner='Codex',
        gap='"按类别开发"整类 16 张被拒绝：牌文点名的是**子类别**（海军牌／特种单位／中型或重型'
            '坦克／主国空军）、**主国**或**运行时卡组**，而这些口径现在只存在于 '
            'tools/mvp/derive.py。在 tools/sim 里另写一份＝两处口径漂移，因此整类拒绝而不是近似。',
        solution='由 ITEM-0044（派生事实唯一来源）把子类别/主国/运行时卡组的判定提升为共享来源，'
                 'tools/sim 只消费不复制；之后再实现这 16 张。',
        next_action='Codex 先量化这 16 张各自需要哪一个口径（子类别/主国/卡组），把需要共享的事实'
                    '列成清单交给 ITEM-0044；在共享来源落地前保持拒绝。',
        verification='derive.py 的口径被 tools/sim 直接引用（无重复表）；这 16 张的 compile 结果'
                     '由 None 变为具体模板名，且新增正反测试',
        reason='RULE-KARDS-0002：拒绝是如实状态，但必须给出实现路径与承接方',
    ),
]


def main():
    items = core.registry()
    for row in ROWS:
        followups.upsert(str(ROOT), dict(row, updated_at=NOW, origin_session=SESSION), items)
        print('upserted', row['id'])
    data = followups.load(str(ROOT))
    mine = [r for r in data['records'] if r['item_id'] == 'ITEM-0091']
    print('ITEM-0091 承接记录：%d 条' % len(mine))
    for row in mine:
        print('  %-38s %-8s %s' % (row['id'], row['status'], row['gap'][:44]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
