"""一次性脚本：为 ITEM-0091 本轮（第六批效果模板）登记缺口承接记录。

跑：python -X utf8 tools/sim/register_item0091_followups.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'collab-system/platform'))

import core  # noqa: E402
import followups  # noqa: E402

NOW = '2026-10-06T16:10:00+00:00'
SESSION = 'dsh-item0091-batch6-20261006'

ROWS = [
    dict(
        id='ITEM-0091-BATCH-PROGRESS', item_id='ITEM-0091', points=[1, 2, 3],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='第六批后仍有 735 张（529 完全未命中＋206 仅效果）不能编译；'
            '"真正写出执行规则的牌"仍为 8 张（模板命中只到"牌文可编译"，不等于已实现）',
        solution='继续按 effect_lang.coverage_multi() 与 effects_catalog.unimplemented_with_tags() '
                 '排序成批推进：每批新增模板或逐牌规则、补测试、重跑十六套与门禁、'
                 '把新数字写回登记册与 docs/STATE.md；同时按 engines.unresolved_attrs() 逐张写出执行规则',
        next_action='下一批从"未命中且含高频句式"的牌文取样（本轮已把取样候选与拒绝清单落进 '
                    'artifacts/sim/effect-coverage.json），先量化候选再实现；'
                    '每批结束后把 complete／partial／unmatched 三个数写回本条',
        verification='python -X utf8 tools/sim/receipt_effect_coverage.py --write；'
                     '十六套 python -X utf8 tools/sim/test_sim_*.py；'
                     'python -X utf8 tools/mechanics/gates.py；'
                     'artifacts/sim/effect-coverage.json 的 current/delta 字段',
        reason='RULE-KARDS-0002/0003：验收口径是"798 张降到 0"，未达标不得只报状态；'
               '本条属原项范围内继续执行',
    ),
    dict(
        id='ITEM-0091-CLIENT-TRACE', item_id='ITEM-0091', points=[3],
        status='open', route='dependency', target_item='ITEM-0030', owner='Codex',
        gap='验收口径要求的 ITEM-0030 官方客户端对照仍未完成：现无客户端可重跑轨迹'
            '（ITEM-0042 采集清单 recorded_traces_present=0），模拟器规则无法与客户端实测对齐',
        solution='按 ITEM-0042 的场景清单在官方客户端 1.60.27292 上采集轨迹（需要所有者操作或授权），'
                 '把实测事件序列转成机器可比较预期，再与引擎逐条对照关闭差异；'
                 '证据不足时保持 officially_verified=false，不编造预期',
        next_action='继续做不依赖客户端的部分：把本轮的拒绝清单与"未建模规则"整理成'
                    '可判定的对照条目，等轨迹到位即可直接比对；'
                    '需要所有者出手的只有"在客户端按清单打一场并留下回执"这一步',
        verification='artifacts/mechanics/trace-scenarios.json、timing-contracts.json 中 '
                     'recorded_traces_present 字段由 0 变为非 0，且对照差异逐条关闭',
        reason='RULE-KARDS-0002：这是真实阻塞（缺客户端证据），但没有阻挡其余批次推进',
    ),
    dict(
        id='ITEM-0091-REMOVE-LAYER', item_id='ITEM-0091', points=[1, 2],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='「移除」机制未实现：机制库 data/mechanics/机制索引.md 把 remove 定为 card_text_only'
            '（不推导通用结算算法），且真实牌文都带延迟返回条件'
            '（"直到本单位离开战场"／"下个友方回合开始时返回"），需要延迟效果层才能如实执行',
        solution='先补齐延迟效果层（进场/离场挂钩＋按回合时点结算的挂起效果），再实现 remove 的'
                 '两个去向（返回战场／返回手牌）与来源离场联动；不在层缺失时用"立即消灭"近似',
        next_action='在 tools/sim 里新增"延迟效果队列"模块与测试（本文件同批的 bounce_to_hand 已把'
                    '"延迟返回"明确拒绝，可作反例基线）',
        verification='新增延迟层测试（挂起→时点结算→返回）＋移除类卡牌的编译数与执行回执；'
                     'python -X utf8 tools/sim/test_sim_*.py',
        reason='RULE-KARDS-0002：本轮明确拒绝编译而不是近似，拒绝理由必须可追踪',
    ),
    dict(
        id='ITEM-0091-QUALIFIER-GAPS', item_id='ITEM-0091', points=[1],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='以下句式因"说不清"被拒绝编译：精英单位（卡池 attributes 无该字段）、'
            '位置条件（"与 2 单位相邻的"）、"随机＋限定条件"组合、'
            '"和其他同名单位／和其相邻单位"这类额外范围',
        solution='逐类补数据或补语义：精英需要确认它对应哪个字段（查官方/客户端）；'
                 '位置条件与额外范围需要给目标选择器加谓词；随机＋限定需要把筛选后的候选交给 rng',
        next_action='先按牌文频次确认这些句式各覆盖多少张，再决定先补哪一类；'
                    '补之前保持拒绝（拒绝清单已进回执）',
        verification='refusals 清单里对应条目由 compiled=None 变为具体模板名，且新增正反测试',
        reason='RULE-KARDS-0002：拒绝是如实状态，但必须有承接方与下一步',
    ),
    dict(
        id='ITEM-0091-TRIGGER-CLAUSE-AUDIT', item_id='ITEM-0091', points=[3],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='本轮审计发现"把触发从句当成效果"是一类**系统性**误判：已修消灭家族与'
            '"授予他方的引号能力"两处，但其余 50 个模板没有统一守卫，可能仍有同类误命中',
        solution='给所有模板加统一的"匹配位置"守卫：模板返回匹配区间，'
                 '由 compile_effect/compile_all 统一剔除落在触发从句或授予能力内的命中；'
                 '并加一个全池审计断言（触发从句命中数必须为 0）',
        next_action='把模板构造器改为可返回 (匹配区间, 结果)，或在 effect_lang 里加集中的'
                    '"位置后置校验"；先在测试里用真实卡池跑一遍，把命中数列成清单再改',
        verification='新增全池审计测试：对每张牌文，若唯一命中落在"…时/后"从句内则必须不编译；'
                     'python -X utf8 tools/sim/test_sim_effect_lang.py',
        reason='RULE-KARDS-0002：本轮只修了已发现的两处，剩余风险必须登记而不是默认干净',
    ),
    dict(
        id='ITEM-0091-IMMUNITY-SETTLEMENT', item_id='ITEM-0091', points=[2],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='免疫模板只登记状态（instance.immunity／总部 protect_flags），'
            '**伤害豁免未接入战斗与效果结算**，持续时间（本回合/敌方回合中/直到回合结束）也不清除；'
            '现有依据只是客户端百科截图（明确"不是实际对局结算证据"）',
        solution='接入统一伤害入口（combat._apply_damage 与效果伤害），并按回合层清理持续时间；'
                 '在接入前先取得更硬的规则依据（官方文本或客户端实测），避免按未核实规则改状态',
        next_action='查官方是否给出免疫的结算表述；有则按来源标签接入并写正反测试，'
                    '没有则保持"只登记"并在回执里继续声明 not_wired',
        verification='免疫单位的伤害豁免测试（战斗伤害与效果伤害各一）＋持续时间清理测试；'
                     'artifacts/sim/effect-coverage.json 的 not_wired 字段',
        reason='RULE-KARDS-0002：未接入的部分已经写在模板返回值里，不能让读者以为是完整的',
    ),
    dict(
        id='ITEM-0091-INHIBIT-PARTIAL', item_id='ITEM-0091', points=[2],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='「抑制」（Suppress）在机制库里仍是 partial：官方网页说"移除关键词和能力、重置攻防"，'
            '本轮只把被抑制状态记在独立字段（inhibited），重置攻防与移除关键词都没落地；'
            '且它与「压制」（Pin）的差别（压制挡移动/攻击）尚未接入合法性检查',
        solution='按机制库 partial 边界逐条实现：抑制→重置攻防/移除关键词（需要"最大防御力"概念），'
                 '压制→禁止移动与攻击；两条都接到 movement／combat 的合法性检查上',
        next_action='先确认"重置攻防"对既有伤害的处理（机制库明确不得解释为修复），'
                    '再用现有 movement.can_act 接入压制限制并补正反测试',
        verification='压制阻止移动/攻击的正反测试；抑制重置攻防的测试；'
                     'tools/sim/keywords.py 与机制库条目状态同步',
        reason='RULE-KARDS-0002：机制库自己标 partial，实现不得宣称已完整',
    ),
]


def main():
    items = core.registry()
    for row in ROWS:
        row = dict(row, updated_at=NOW, origin_session=SESSION)
        followups.upsert(str(ROOT), row, items)
        print('upserted', row['id'])
    data = followups.load(str(ROOT))
    mine = [r for r in data['records'] if r['item_id'] == 'ITEM-0091']
    print('ITEM-0091 承接记录：%d 条' % len(mine))
    for row in mine:
        print('  %-36s %-8s %s' % (row['id'], row['status'], row['gap'][:40]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
