"""Record that the owner waived providing the client version (idempotent)."""
import json
from library import OUT, write

WAIVER = dict(id='PLAYER-024', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
    mechanisms=['hq_defense_report', 'max_value', 'hq_zero_rule', 'hq_no_full_repair', 'artillery'],
    condition='是否提供客户端版本号/更新日期',
    statement='所有者不提供客户端版本号/更新日期；相关结论保持“版本未知、非官方”标注，不再追问。',
    original_question='客户端版本号或更新日期是多少？（用于把结论绑定到具体版本）',
    original_answer='不需要吧', status='owner_waived',
    reproducible_match_evidence=None, officially_verified=False,
    consequence='PLAYER-015..022 全部保持 game_version=null；本项目不据此绑定任何版本，也不声称与 218 同步。')

def run():
    path = OUT / 'player-reports.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    by = {r['id']: r for r in data['reports']}
    if 'PLAYER-024' in by:
        assert by['PLAYER-024'] == WAIVER, 'Do not overwrite a different waiver'
    else:
        data['reports'].append(WAIVER)
    write(path, data)
    print('waiver recorded; total reports', len(data['reports']))

if __name__ == '__main__':
    run()
