# -*- coding: utf-8 -*-
"""关键词特例 × 反击矩阵：从既有词条条目推导（不再单独追问组合规则）。

所有者 2026-10-27：「各词条的孤立解释足够了。你要问的都已经在里面了。」
即：组合规则由各词条条目直接推导，本文件把推导结果逐条落盘，供查询与核对。

产物：data/mechanics/keyword-counter-interactions-423.json
跑：python -X utf8 tools/mechanics/keyword_counter_interactions_423.py --write
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIB = ROOT / 'data/mechanics/library-v219.json'
OUT = ROOT / 'data/mechanics/keyword-counter-interactions-423.json'

ROWS = [
    {'keyword': 'ambush', 'zh': '伏击',
     'attack_side': '无影响（伏击是防守方能力）',
     'counter_side': '每轮首次被攻击时**先造成伤害**（等于先手反击）；若该伤害消灭攻击者，攻击者的反击不发生；'
                     '本轮已用过伏击后再被攻击按普通结算。',
     'matrix_effect': '把“防守方反击”格改写为“伏击先手伤害 + 普攻反击”：有伏击时先结算伏击伤害，再按 5×5 矩阵结算；'
                      '若伏击击杀攻击者则矩阵反击不执行。',
     'source': 'library: ambush；官方文章 support-360026413871'},
    {'keyword': 'shock', 'zh': '冲击',
     'attack_side': '首次攻击不承受敌方反击伤害',
     'counter_side': '不涉及',
     'matrix_effect': '攻击方有冲击且为首次攻击时，矩阵中“防守方反击”一律按 **0** 处理（含伏击造成的伤害，'
                      '官方文章＋客户端词条＋PLAYER-001/028）。',
     'source': 'library: shock；PLAYER-028'},
    {'keyword': 'smokescreen', 'zh': '烟幕',
     'attack_side': '可以攻击（攻击后失去烟幕）',
     'counter_side': '**不能被单位攻击**，因此不进入 5×5 矩阵的被攻击格；仍可受指令伤害。',
     'matrix_effect': '整行/整列按“不可选中”处理：普通单位攻击无法指定烟幕单位；攻击/移动后失去烟幕，恢复为普通格。',
     'source': 'library: smokescreen；客户端词条'},
    {'keyword': 'guard', 'zh': '守护',
     'attack_side': '无影响',
     'counter_side': '不改变反击伤害；只改变“可选中目标”：同线相邻单位与总部受保护，轰炸机/炮兵可绕过。',
     'matrix_effect': '矩阵本身不变，只限制“谁可以被指定为攻击目标”；守护单位自身被攻击时仍按 5×5 矩阵反击。',
     'source': 'library: guard；support-360026238532'},
    {'keyword': 'heavyArmor', 'zh': '重甲',
     'attack_side': '造成的伤害减少 X（对单位伤害；默认不减少指令伤害，KV-2 例外使其也降指令伤害）',
     'counter_side': '反击也是单位造成的伤害 → 反击伤害减少 X；卡面写明“伤害无视重甲”的（三号突击炮 G 型）不受减免。',
     'matrix_effect': '矩阵的“反击伤害数值”减 X（叠加上限 3，客户端词条）；不改变“是否反击”的判定。',
     'source': 'library: heavyArmor；support-360026532571；客户端词条；三号突击炮 G 型/KV-2 卡文'},
    {'keyword': 'fury', 'zh': '奋战',
     'attack_side': '每回合可攻击两次（每次付费）',
     'counter_side': '不涉及',
     'matrix_effect': '同一攻击者可对矩阵发起两次攻击；每次都按 5×5 正常结算反击。',
     'source': 'library: fury；support-360026228852'},
    {'keyword': 'blitz', 'zh': '闪击',
     'attack_side': '在“部署或加入”的回合即可行动一次（加入不触发部署效果；额度/费用/重复获得同部署）',
     'counter_side': '不涉及',
     'matrix_effect': '不改变反击矩阵；只决定“何时能发起攻击”。',
     'source': 'library: blitz；PLAYER-081/082/083'},
    {'keyword': 'pin', 'zh': '钉住',
     'attack_side': '被钉住单位**不能移动或攻击**',
     'counter_side': '被攻击时**仍然可以反击**（PLAYER-087）；钉住只限制其主动移动/攻击。',
     'matrix_effect': '矩阵中该单位无法作为攻击方；作为防守方时按 5×5 矩阵正常反击（PLAYER-087）。',
     'source': 'library: pin；vocabulary；PLAYER-087'},
    {'keyword': 'suppress', 'zh': '抑制',
     'attack_side': '移除关键词与能力、重置攻防；被抑制的冲击/伏击等不再生效。触发先后见 matrix_effect。',
     'counter_side': '重置攻防但**不修复既有伤害**（PLAYER-014：3/5 受 2 伤后为 3/3）。',
     'matrix_effect': '使用指令后结算抑制：对“使用指令时”的触发先触发其效果；对“指令使用后”的触发先被抑制（PLAYER-088）；随后按移除关键词/重置攻防后的数值走 5×5 矩阵。',
     'source': 'library: suppress；PLAYER-014/088'},
    {'keyword': 'covert', 'zh': '隐蔽',
     'attack_side': '隐蔽时不受普通指令、反制、单位能力影响；攻击后揭示。',
     'counter_side': '被攻击后揭示；揭示后按普通单位进入矩阵。群体效果默认不影响隐蔽（PLAYER-089）。',
     'matrix_effect': '隐蔽期间不受普通单位/指令/反制/群体效果影响（卡面特别声明除外）；揭示后恢复普通格。',
     'source': 'library: covert；客户端词条；PLAYER-089'},
    {'keyword': 'suppress_vs_covert', 'zh': '抑制 × 隐蔽',
     'attack_side': '只有 HIT THE DROP POINT 的抑制可影响隐蔽（卡文「可影响隐蔽单位」；PLAYER-089：其他抑制不自动可选中隐蔽）。',
     'counter_side': '不涉及反击',
     'matrix_effect': '隐蔽的“不可被普通效果选中”对抑制例外：抑制类效果可直接选中并抑制隐蔽单位，'
                      '抑制后按普通单位进入矩阵。',
     'source': 'library: suppress_vs_covert；官方卡文；PLAYER-089'},
    {'keyword': 'mobilize', 'zh': '动员',
     'attack_side': '回合开始获得 +1/+1；受到实际伤害后失去动员但保留既有增益；重甲完全阻止伤害可保留。',
     'counter_side': '受到的反击伤害属于实际伤害 → 会失去动员（除非重甲完全阻止）。',
     'matrix_effect': '不改变反击判定；只影响受伤后是否失去动员。',
     'source': 'library: mobilize；客户端词条'},
    {'keyword': 'veteran', 'zh': '老兵',
     'attack_side': '晋升后重置花费/攻防并清除既有伤害',
     'counter_side': '晋升后的攻防按新形态参与矩阵反击',
     'matrix_effect': '矩阵判定用晋升后的数值；不改变“是否反击”。',
     'source': 'library: veteran；PLAYER 词条文档'},
    {'keyword': 'salvage', 'zh': '缴获',
     'attack_side': '摧毁单位后获得 1/1 复制到手牌（部署费≤3）',
     'counter_side': '不涉及反击',
     'matrix_effect': '不改变矩阵；只影响击杀后的收益。',
     'source': 'library: salvage；客户端词条'},
    {'keyword': 'intel', 'zh': '情报',
     'attack_side': '揭示随机敌方手牌 X 张；额外情报叠加',
     'counter_side': '不涉及',
     'matrix_effect': '不改变矩阵。',
     'source': 'library: intel；support-27798653639321'},
    {'keyword': 'alpine', 'zh': '山地',
     'attack_side': '部署或添加时按其他山地数量 +1/+1',
     'counter_side': '按加成后的攻防参与反击',
     'matrix_effect': '不改变“是否反击”；只影响数值。',
     'source': 'library: alpine；allegiance-decks'},
    {'keyword': 'bond', 'zh': '羁绊',
     'attack_side': '从手牌打出时若本回合开始未控制同国单位，总部受士气伤害',
     'counter_side': '不涉及',
     'matrix_effect': '不改变矩阵。',
     'source': 'library: bond；morale'},
    {'keyword': 'pincer', 'zh': '钳击',
     'attack_side': '条件生效期间按词条原文；不推导通用结算',
     'counter_side': '不涉及反击矩阵',
     'matrix_effect': '不改变矩阵（仅检索标签）。',
     'source': 'library: pincer；客户端词条'},
]


def build():
    lib = json.loads(LIB.read_text(encoding='utf-8'))
    mechanisms = lib.get('mechanisms') or {}
    rows = []
    for row in ROWS:
        entry = mechanisms.get(row['keyword'])
        if not entry:
            raise SystemExit('缺少词条：' + row['keyword'])
        rows.append({**row,
                     'entry_statement': entry.get('statement'),
                     'entry_status': entry.get('status'),
                     'derived_from_entry': True})
    return {
        'schema': 1, 'task': 'keyword-counter-interactions', 'round': 423,
        'basis': '所有者 2026-10-27：「各词条的孤立解释足够了。你要问的都已经在里面了。」'
                 '→ 组合规则由各词条条目直接推导，不另立组合问题。',
        'rows': rows,
        'rules': [
            '只做“从既有条目推导”，不引入新结论；每条 interaction 都指回 library 条目原文。',
            '条目未写明的保持“未说明”（例：钉住是否影响反击）。',
            '卡牌明确例外优先于本表。',
        ],
        'notes': ['本表不改写 5×5 基础反击矩阵（PLAYER-080），只说明关键词如何改写单次结算。',
                  '烟幕/守护/隐蔽改变的是“能否被选中”，不是“是否反击”。'],
    }


def main(argv=None):
    payload = build()
    if '--write' in (argv or sys.argv):
        OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print(json.dumps({'written': True, 'rows': len(payload['rows'])}, ensure_ascii=False))
    else:
        print(json.dumps({'rows': len(payload['rows'])}, ensure_ascii=False))


if __name__ == '__main__':
    sys.exit(main())
