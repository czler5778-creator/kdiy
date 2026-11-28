"""Archive the owner's 2026-10-04 (round 3) answers and fold them into the catalog."""
import json, pathlib

REPORTS = [
 dict(id='PLAYER-027', date='2026-10-04', source='owner_reply_in_current_chat', game_version='1.60.27292',
   mechanisms=['countermeasure','order'],
   condition='两个反制被同一事件同时满足时的结算顺序',
   statement='两个反制同时满足条件时，按激活顺序触发。',
   original_question='两个反制同时满足条件，谁先结算？（按激活顺序／我方选择／随机）',
   original_answer='按激活顺序触发', status='owner_reported',
   reproducible_match_evidence=None, officially_verified=False),
 dict(id='PLAYER-028', date='2026-10-04', source='owner_reply_in_current_chat', game_version='1.60.27292',
   mechanisms=['shock','ambush','damage'],
   condition='冲击单位首次攻击伏击单位',
   statement='冲击可以无视伏击：冲击单位首次攻击伏击单位时，伏击本次完全不生效。',
   original_question='冲击与伏击同时存在时谁先？（复述确认）',
   original_answer='冲击可以无视伏击', status='owner_reported',
   reproducible_match_evidence=None, officially_verified=False, reconfirms='PLAYER-001'),
 dict(id='PLAYER-029', date='2026-10-04', source='owner_reply_in_current_chat', game_version='1.60.27292',
   mechanisms=['destruction','damage'],
   condition='亡计效果的结算方式（复述确认）',
   statement='亡计同时结算。',
   original_question='同时致死时亡计之间是否有先后？（复述确认）',
   original_answer='亡计同时结算', status='owner_reported',
   reproducible_match_evidence=None, officially_verified=False, reconfirms='PLAYER-015'),
 dict(id='PLAYER-030', date='2026-10-04', source='owner_reply_in_current_chat', game_version='1.60.27292',
   mechanisms=['hq','hq_zero_rule','damage'],
   condition='非同时归零时的胜负判定',
   statement='不是同时归零时，谁的总部归零谁输（与当前是谁的回合无关）。',
   original_question='非同时归零时的分步结算与终局检查时点？',
   original_answer='非同时下，谁归零谁输', status='owner_reported',
   reproducible_match_evidence=None, officially_verified=False),
]

CATALOG_REPLACEMENTS = [
 # T1: activation order decides
 ("'两个反制条件被同一事件同时满足时的先后顺序无官方条文、也无所有者实测记录（已穷尽检索归档来源：官方帮助/补丁页只出现上述具名修复，无通用优先级条款）；手牌溢出与被弃置反制细节未知'",
  "'两个反制被同一事件同时满足时按激活顺序触发（所有者本人对局观察 PLAYER-027，客户端1.60.27292）；官方无通用优先级条文，该顺序来自实测；手牌溢出与被弃置反制细节未知'"),
 # T2: shock ignores ambush
 ("'局部伤害交互；不计算触发能力、完整攻击合法性、再授予状态或刷新时点；文章不承诺与218同步'",
  "'冲击单位首次攻击伏击单位时，伏击本次完全不生效（所有者本人对局观察 PLAYER-028 复述确认）；不计算再授予/失去冲击、其他先攻来源与完整攻击合法性'"),
 # T3: 亡计同时结算
 ("'所有者本人对局观察 PLAYER-013/015/016，客户端 1.60.27292；仍未知：亡计效果之间的先后顺序、结算中途是否检查终局、非指令来源（攻击/能力）同时致死是否同序'",
  "'所有者本人对局观察 PLAYER-013/015/016/029，客户端 1.60.27292：亡计同时结算；仍未知：结算中途是否检查终局、非指令来源（攻击/能力）同时致死是否同序'"),
 # T4: whoever reaches zero loses
 ("'所有者本人对局观察 PLAYER-020/026，客户端 1.60.27292（Windows PC/Steam，client_version），官方帮助全文与检索未写；仍缺：终局检查是逐效果还是整个行动后；所有者已明确“输”即另一方赢，故不再追问平局'",
  "'所有者本人对局观察 PLAYER-020/026/030，客户端 1.60.27292：同时归零时当前回合方输（另一方胜），非同时归零时谁归零谁输（与回合无关）；官方帮助全文与检索未写；终局检查时点实测不可区分，不再追问'"),
]

def run():
    # 1) reports
    path = pathlib.Path('data/mechanics/player-reports.json')
    data = json.loads(path.read_text(encoding='utf-8'))
    by = {r['id']: r for r in data['reports']}
    added = []
    for rep in REPORTS:
        if rep['id'] in by:
            assert by[rep['id']] == rep, 'Do not overwrite: ' + rep['id']
        else:
            data['reports'].append(rep); added.append(rep['id'])
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('reports added', added, 'total', len(data['reports']))

    # 2) catalog
    p = pathlib.Path('tools/mechanics/catalog.py')
    t = p.read_text(encoding='utf-8')
    for old, new in CATALOG_REPLACEMENTS:
        assert old in t, old[:60]
        t = t.replace(old, new)
    # new rule: non-simultaneous zero -> loser
    anchor = "rule('simultaneous_destruction','同时致死的结算（所有者报告）'"
    assert anchor in t
    t = t.replace(anchor,
      "rule('hq_zero_rule_non_simultaneous','非同时归零的判定（所有者报告）','combat','不是同时归零时，谁的总部归零谁输，与当前是谁的回合无关。','player-reports','非同时下，谁归零谁输','所有者本人对局观察 PLAYER-030，客户端 1.60.27292；官方与客户端条文未写；与同时归零规则（当前回合方输）互补','owner_reported')\n"
      "RULES[-1]['player_report_ids']=['PLAYER-030']\n" + anchor)
    # shock/ambush wording
    t = t.replace("rule('shock','冲击','keyword','首次攻击阻止敌方反击伤害，包括伏击单位此次造成的伤害。'",
                  "rule('shock','冲击','keyword','首次攻击阻止敌方反击伤害，包括伏击单位此次造成的伤害；所有者复述确认“冲击可以无视伏击”（PLAYER-028）。'")
    p.write_text(t, encoding='utf-8')
    print('catalog updated')

if __name__ == '__main__':
    run()
