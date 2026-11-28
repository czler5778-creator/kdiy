"""Archive the owner's 2026-10-04 answers as player reports (idempotent)."""
import json
from library import ROOT, OUT, write

REPORTS = [
 dict(id='PLAYER-015', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
   mechanisms=['destruction','deployment','damage'],
   condition='多个单位在同一结算中被同时消灭，各自带亡计（摧毁效果）',
   statement='亡计同时生效；亡计生效时被消灭的单位不算已离场。',
   original_question='多个单位同时被消灭时亡计怎么执行？A、B 同时还是逐个？顺序怎么定？亡计生效时 A、B 是否已算离场？',
   original_answer='同时，生效时不算离场', status='player_reported',
   reproducible_match_evidence=None, officially_verified=False),
 dict(id='PLAYER-016', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
   mechanisms=['destruction','damage'],
   condition='两个单位同时受到致死伤害',
   statement='双方都进入消灭流程且同时进行，两者之间互不影响。',
   original_question='两个单位同时受到致死伤害时双方都进亡计流程吗？会出现“先被消灭的一方其亡计看不到另一方”吗？',
   original_answer='都会，且是同时进行，两者之间不会影响', status='player_reported',
   reproducible_match_evidence=None, officially_verified=False),
 dict(id='PLAYER-017', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
   mechanisms=['artillery','bomber','damage'],
   condition='被攻击方的反击；例：轰炸机或炮兵攻击炮兵',
   statement='被攻击时会反击；例外是“轰炸机和炮兵攻击炮兵”时炮兵不反击；反击伤害会触发受到伤害类效果。',
   original_question='炮兵被攻击时会反击吗？除既有表述外有哪些具体卡会无视反击？反击伤害会触发“受到伤害”类效果吗？',
   original_answer='被攻击会反击，除轰炸机和炮兵攻击炮兵，是', status='player_reported',
   reproducible_match_evidence=None, officially_verified=False),
 dict(id='PLAYER-018', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
   mechanisms=['salvage','copy','convert'],
   condition='复制/收缴产生的单位',
   statement='复制为白板：不保留任何原有效果；但复制体自身卡面写明的效果会有。',
   original_question='复制体保留原单位的增益与既有伤害吗？单位回手再部署，身上的增益是否清除？',
   original_answer='均不会保留任何效果，就是白板复制（自己的效果会有）', status='player_reported',
   reproducible_match_evidence=None, officially_verified=False),
 dict(id='PLAYER-019', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
   mechanisms=['hq','hq_defense_report'],
   condition='总部初始防御数值',
   statement='总部初始防御为20。',
   original_question='总部初始防御是20吗？标准模式与其他模式一致吗？',
   original_answer='是', status='player_reported',
   reproducible_match_evidence=None, officially_verified=False),
 dict(id='PLAYER-020', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
   mechanisms=['hq','damage'],
   condition='双方总部同时归零',
   statement='当前是谁的回合，谁就输。',
   original_question='双方总部同时归零时准确表述是“当前行动方输”还是“回合方输”？可能平局吗？终局检查时点？',
   original_answer='当前是谁的回合就是谁输', status='player_reported',
   reproducible_match_evidence=None, officially_verified=False),
 dict(id='PLAYER-021', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
   mechanisms=['damage','buff','kredits','hq'],
   condition='数值上限：花费、行动花费、攻击、防御',
   statement='所有数值上限均为99（花费、行动花费、攻击、防御）。',
   original_question='总部防御有硬上限吗？所有数值的上限是多少？',
   original_answer='99为上限，所有的数值都是99为上限（花费，行动花费，攻击，防御）', status='player_reported',
   reproducible_match_evidence=None, officially_verified=False),
 dict(id='PLAYER-022', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
   mechanisms=['repair','hq'],
   condition='“完全修复”是否适用于总部',
   statement='总部没有“完全修复”这一概念：修复是单位的效果，总部不适用。',
   original_question='总部被完全修复时回到初始值还是99上限？',
   original_answer='总部没有完全修复的概念', status='player_reported',
   reproducible_match_evidence=None, officially_verified=False),
]

def run():
    path = OUT / 'player-reports.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    existing = {r['id']: r for r in data['reports']}
    added = []
    for rep in REPORTS:
        if rep['id'] in existing:
            assert existing[rep['id']] == rep, 'Do not overwrite a different owner report: ' + rep['id']
        else:
            data['reports'].append(rep); added.append(rep['id'])
    write(path, data)
    print('added', added, 'total reports', len(data['reports']))

if __name__ == '__main__':
    run()
