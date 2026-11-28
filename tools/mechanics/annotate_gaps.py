"""Annotate the unresolved register (in place, via exec + rewrite)."""
import json, pathlib

ANSWERS = {
 'U001': (['指令→检查已激活反制→触发则忽略弃置（官方how-to-play＋反制帮助）',
           '同一张反制可多张激活、各自按条件触发（官方补丁具名修复，archival-notes）',
           '两个反制被同一事件同时满足时按激活顺序触发（PLAYER-027）'],
          ['反制与部署触发/摧毁触发之间的排序（官方无条文、所有者未覆盖）'],
          ['support-360026754851', 'support-360026404872', 'archival-notes', 'player-reports']),
 'U002': (['伏击每轮首次先伤害、用过即按普通攻击结算（官方ambush帮助）',
           '冲击首次攻击阻止伏击伤害／冲击无视伏击（官方shock文章＋客户端词条＋PLAYER-001/028）',
           '同时致死双方都进消灭流程且互不影响（PLAYER-016）'],
          ['连锁终局与再授予/失去冲击的细节', '非冲击来源下伏击与反击的交互'],
          ['support-360026413871', 'shock-detail', 'client-encyclopedia-2026-10-04', 'player-reports']),
 'U003': (['空牌库抽牌递增、士气伤害不可减少或转移（官方hands帮助＋所有者词条文档综合5）',
           '协力造成的也是士气伤害（所有者词条文档能力8）'],
          ['与协力共用计数按同一机制处理；“一局内是否重置”未获单独条文'],
          ['support-360026500332', 'user-rule-document-2026-10-04', 'player-reports']),
 'U004': (['老兵重置花费/攻击/防御（所有者词条文档能力23＋官方veteran文章）',
           '永久重甲增益在晋升时重置（官方2026-01补丁）',
           '钳击“直到其中一个单位离场或失去钳击”（所有者词条文档能力30＋PLAYER-005/006）'],
          ['晋升前临时/永久增益与行动状态的继承', '光环与行动计数的继承', '客户端轨迹对照'],
          ['veteran-introduction', 'january-2026', 'user-rule-document-2026-10-04', 'player-reports']),
 'U005': (['抑制重置攻击力/最大防御力/行动花费（客户端词条＋PLAYER-014）',
           '转换重置伤害/花费/其他效果（客户端词条）',
           '复制为白板、不保留原有效果但保留自身效果（PLAYER-018）'],
          ['转换后“对象身份”是否重置（首次类能力）', '光环与触发先后'],
          ['salvage', 'client-encyclopedia-2026-10-04', 'player-reports']),
 'U006': (['满手9张自动弃牌（官方hands帮助）', '开发为随机3张选1张（所有者词条文档能力15）'],
          ['候选池重复与随机权重', '满支援线时“加入支援线”的失败/改投行为'],
          ['support-360026500332', 'user-rule-document-2026-10-04']),
 'U007': (['五兵种约束矩阵（官方帮助＋客户端词条＋218类型计数）',
           '指挥点每回合+1至12、回合开始调整至槽数、槽位硬上限24（用户词条文档＋客户端词条）',
           '总部初始防御20（PLAYER-009/019）'],
          ['非同时归零的分步结算', '完整兵种移动/反击矩阵的剩余例外'],
          ['support-360026757171', 'vocabulary', 'client-encyclopedia-2026-10-04', 'player-reports']),
 'U008': (['1646张卡原文/属性完整保留并全部标 unparsed（ITEM-0003只读库）'],
          ['1553张有英文效果文本的逐卡逐子句语义', '93张英文效果原始缺失（不得视为无能力）'],
          ['u008-per-card-ledger.json', 'data/cards/official-*.sqlite3']),
 'U009': (['采用“攻击两次”口径：官方Fury帮助＋战斗关键词概要＋客户端词条＋所有者词条文档能力12',
           '旧官网how-to-play的 operate twice 文本保留可查'],
          ['“第二次操作改为移动”仍无依据（按采用口径处理，不列为阻塞缺口）'],
          ['support-360026228852', 'combat-keywords', 'user-rule-document-2026-10-04']),
 'U010': (['步兵部署回合“移动或攻击”、坦克“先移动再攻击”、闪击仅部署回合一次（官方Blitz帮助）'],
          ['非闪击单位的等待回合与重复授予闪击的表现'],
          ['support-360026414011']),
 'U011': (['指令→检查已激活反制→触发则忽略弃置（官网how-to-play＋反制帮助）',
           '反制部署可退还费用（官方反制帮助）', '指令可延迟生效（官方Orders帮助）',
           '两个反制同时满足时按激活顺序（PLAYER-027）'],
          ['反制与部署/摧毁触发之间的排序'],
          ['how-to-play', 'support-360026404872', 'support-360026754851', 'player-reports']),
 'U012': (['总部初始防御20（PLAYER-009/019）',
           '同时归零：当前回合方输即另一方胜（PLAYER-020/026）',
           '非同时归零：谁归零谁输（PLAYER-030）',
           '所有数值上限99（PLAYER-021）'],
          ['可重跑对局轨迹', '终局检查时点（实测不可区分）'],
          ['player-reports', 'artifacts/mechanics/client-version-2026-10-04/manifest.json']),
 'U013': (['已具备明确客户端版本1.60.27292（截图归档＋SHA256）与逐条对照所需字段清单'],
          ['该版本下的实际对局轨迹（本机无客户端；所有者未提供录像）'],
          ['artifacts/mechanics/client-version-2026-10-04/manifest.json']),
}

def run():
    p = pathlib.Path('tools/mechanics/catalog.py')
    t = p.read_text(encoding='utf-8')
    start = t.index('UNRESOLVED=[')
    ns = {}
    exec(t[start:], ns)                      # executes UNRESOLVED=[...] and nothing after it
    items = ns['UNRESOLVED']
    assert [u['id'] for u in items] == sorted(ANSWERS), [u['id'] for u in items]
    end = len(t)                        # the register is the last construct in the file
    for u in items:
        a, o, e = ANSWERS[u['id']]
        u['answered'], u['open_items'], u['evidence'] = a, o, e
    lines = ['UNRESOLVED=[']
    for u in items:
        lines.append(' dict(id=%r,topic=%r,reason=%r,mechanisms=%r,\n      answered=%r,open_items=%r,evidence=%r),'
                     % (u['id'], u['topic'], u['reason'], u['mechanisms'], u['answered'], u['open_items'], u['evidence']))
    lines.append(']')
    t = t[:start] + '\n'.join(lines) + t[end:]
    p.write_text(t, encoding='utf-8')
    print('annotated', len(items), 'gaps; open_items total', sum(len(u['open_items']) for u in items))

if __name__ == '__main__':
    run()
