"""第二十批（卡类型触发判定＋光环/缩放层）的缺口承接登记。

跑：python -X utf8 tools/sim/register_item0091_batch20.py
沿用 followups.upsert（同 id 自动保留 history）。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'collab-system/platform'))

import core  # noqa: E402
import followups  # noqa: E402

NOW = '2026-10-07T03:20:00+08:00'
SESSION = 'dsh-item0091-batch20-20261007'

ROWS = [
    dict(
        id='ITEM-0091-BATCH-PROGRESS', item_id='ITEM-0091', points=[1, 2, 3, 4],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='第二十批：complete 850→**1006**、partial 208→**71**、unmatched 495→**476**、'
            '编译缺口 703→**547**（−156）、模板 69→80；29 套 544 项零跳过。'
            '其中最大一块是**卡类型接入触发判定**（指令打出即结算）：partial→complete 138 张，'
            '快照逐卡证明 131 张仅 partial 标记 True→False、**模板序列 0 变化**；'
            '两个并行层（光环 effects_aura.py 16 张、缩放 effects_scaling.py 3 张）新命中 19 张，'
            '与队友自报 19/19 一致、既有牌换模板 0 张。整项与官方客户端对照仍未完成。',
        solution='继续按实测选层并行：先修队友发现的两处**历史模板语义错位**（见 '
                 'ITEM-0091-HISTORICAL-TEMPLATE-MISMATCH），再把 4 条被动伤害修正接进 combat.py，'
                 '然后按剩余未命中的真实聚类挑下一层（不再派"实测只有一两张"的层）。',
        next_action='Codex 下一批：①修 attack_delta 对群光环、"友方指令造成的伤害 +1" 的语义错位；'
                    '②把 effects_aura 的 4 条被动接进 combat.py（战斗层共享文件，单写者）；'
                    '③重跑全池快照与全部套件，收尾走 batch_close.py。',
        verification='python -X utf8 tools/sim/batch_close.py --facts artifacts/sim/batch<N>-facts.json；'
                     'artifacts/sim/batch20-layer-delta.json（逐卡归因：131 翻转＋19 新命中＋0 换模板）；'
                     'artifacts/sim/effect-coverage.json 的 order_trigger_basis 与 10 条自检',
        reason='RULE-KARDS-0002/0003：验收口径是"剩余 547 张降到 0"，未达标不得只报状态',
    ),
    dict(
        id='ITEM-0091-ORDER-TRIGGER-RULE', item_id='ITEM-0091', points=[1],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='新口径「指令（order）打出即结算」对 243 张指令生效，规则是"句内无 '
            '回合开始时/回合结束时/下个/直到/每回合 即视为触发已知"。'
            '**尚未逐张核对**这 243 张的第二句是否真的打出即结算（例如是否属于"打出时先看某个条件"'
            '或"授予手牌/卡组的能力"），也没有官方条文或客户端轨迹支撑该口径。'
            '8 张含时序标记的指令仍正确保持 partial。',
        solution='逐张抽样核对（至少覆盖 243 张里每类句式各 5 张），把这 243 张的清单落成回执；'
                 '并入 ITEM-0043 的口径核实清单，等客户端轨迹到位后关闭。',
        next_action='Codex 生成"指令打出即结算"的逐卡清单（卡号＋牌文＋判据句），'
                    '按句式聚类抽样核对；发现反例就把该句式从规则里排除并补反例测试。',
        verification='新增回执列出 243 张与判据句；反例句式有对应拒绝测试；'
                     'timing-contracts.json 出现该口径条目',
        reason='RULE-KARDS-0002：这条口径放大了 complete 数字，必须能被逐张审计而不是只报总数',
    ),
    dict(
        id='ITEM-0091-HISTORICAL-TEMPLATE-MISMATCH', item_id='ITEM-0091', points=[1],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='队友（光环层）实测发现两处**历史模板语义错位**：'
            '①"所有友方步兵具有 +1 攻击力"（九二式野战炮／九七式中战车）被 `attack_delta` 命中，'
            '而该模板是"指定一个目标 +1 攻击力"，群光环被编译成单体指定；'
            '②"友方指令造成的伤害 +1"（J1N1／H6K／晴岚特攻）被 `damage_bonus_vs` 命中，语义错位。'
            '两者都在 `PRIORITY_HEAD`，层模块排在其后无法覆盖，所以错误语义仍在原地生效。',
        solution='在 effect_lang 的对应模板里加"范围守卫"：`attack_delta` 遇"所有友方/群"字样拒绝，'
                 '`damage_bonus_vs` 遇"友方指令造成的伤害"这类被动口径拒绝；'
                 '由新层提供正确模板。改动会让 complete 下降（指标变严），必须如实记录。',
        next_action='Codex 下一批先量化这两类各覆盖多少张，再逐模板加守卫＋补正反测试，'
                    '并按惯例把"变严了多少"写进 effect-coverage.json。',
        verification='两个模板的守卫有反例测试（原句不再命中）；'
                     '受影响的卡在新层下被正确编译；effect-coverage.json 记录 strictness 变化',
        reason='RULE-KARDS-0002：把"能编译"当成"编译对了"是本项目反复踩的坑，必须登记并修',
    ),
    dict(
        id='ITEM-0091-AURA-PASSIVE-NOT-WIRED', item_id='ITEM-0091', points=[2],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='光环层 4 条"受到的伤害"类被动（P-39 对战减伤、加州第 2 团对战伤害上限、'
            '海军陆战队第 2 营对战伤害翻倍、第 593 连总部减伤）**只登记 passive spec，'
            'combat.py 尚未消费**（返回值 not_wired=True）；缩放层也未接触发派发'
            '（模板运行期须调用方显式传 target=/deployed=）。'
            '另有未核实口径：缩放层"其行动花费"取 operation_cost 原值、未计 action_cost_delta；'
            '光环层 `defense_set` 会清掉 temporary_buffs 的防御分量（口径未与官方核对）。',
        solution='把 4 条被动接进战斗伤害入口（与既有 damage_multiplier_vs/damage_bonus_vs 同源消费），'
                 '并给缩放层的两个运行期参数接上真实调用方；三条口径并入 ITEM-0043 核实清单。',
        next_action='Codex 下一批把被动接进 combat.py（单写者，改前先落 before 快照），'
                    '并补"伤害修正实际生效"的正反测试；口径项保持 officially_verified=false。',
        verification='combat.py 消费 passive spec 的测试（减伤/上限/翻倍各一）；'
                     'not_wired 标志由 True 变 False；timing-contracts.json 记录三条口径',
        reason='RULE-KARDS-0002：登记了 passive spec 不等于生效，必须写清未接线',
    ),
    dict(
        id='ITEM-0091-COVERAGE-DEFINITIONS', item_id='ITEM-0091', points=[1],
        status='open', route='same_item', target_item='ITEM-0091', owner='Codex',
        gap='项目里同时存在两套 "partial" 口径：'
            '①快照（effect_snapshot）按 `compile_effect` 返回对象上的 partial 标记；'
            '②覆盖率（coverage_multi）按"效果命中但 semantics_complete=False"，并把**被拒绝的抉择牌**'
            '算作 unmatched。2026-10-07 实测两者在部分集合上相差约 25 张（含被拒抉择），'
            '这是拆分前就存在的差异，容易让读者把两处数字当成同一口径。',
        solution='统一为一份定义（建议以 coverage_multi 为准，快照改调 coverage 的判定），'
                 '或在两处回执里显式声明差异集合；不得让同一批报告出现两个"partial"。',
        next_action='Codex 下一批把 effect_snapshot 的 partial 判定改为复用 coverage_multi 的规则，'
                    '并在回执里断言两处数字一致（可失败的检查）。',
        verification='新增断言"快照 partial 集合 == 覆盖率 partial 集合"；回执里不再出现数字不一致',
        reason='RULE-KARDS-0002：口径不一致会让后续所有数字对照失去意义，必须登记',
    ),
]


def main():
    items = core.registry()
    for row in ROWS:
        followups.upsert(str(ROOT), dict(row, updated_at=NOW, origin_session=SESSION), items)
        print('upserted', row['id'])
    data = followups.load(str(ROOT))
    mine = [r for r in data['records'] if r['item_id'] == 'ITEM-0091']
    print('ITEM-0091 承接记录：%d 条（open %d）'
          % (len(mine), sum(1 for r in mine if r.get('status', 'open') == 'open')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
