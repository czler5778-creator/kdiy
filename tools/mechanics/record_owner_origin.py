"""Mark the owner's 2026-10-04 answers as first-hand play observations (idempotent)."""
import json
from library import OUT, write

ORIGIN_NOTE = '所有者确认全部为其本人实际对局观察（owner_played），仍非官方条文、无版本号与录像轨迹'
MARKED = ['PLAYER-015', 'PLAYER-016', 'PLAYER-017', 'PLAYER-018', 'PLAYER-019', 'PLAYER-020', 'PLAYER-021', 'PLAYER-022']
CONFIRM = dict(id='PLAYER-023', date='2026-10-04', source='owner_reply_in_current_chat', game_version=None,
    mechanisms=[],
    condition='上述 8 条答复的来源等级',
    statement='上述 8 条答复全部由所有者本人实际操作得出（非观看视频或第三方转述）。',
    original_question='已答的 7 条里，哪些是你亲手打出来的，哪些是看视频/解说来的？',
    original_answer='都是我打的', status='owner_played',
    reproducible_match_evidence=None, officially_verified=False,
    applies_to=MARKED)

def run():
    path = OUT / 'player-reports.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    by = {r['id']: r for r in data['reports']}
    for rid in MARKED:
        rep = by[rid]
        rep['reported_origin'] = 'owner_played'
        rep['origin_note'] = ORIGIN_NOTE
    if 'PLAYER-023' not in by:
        data['reports'].append(CONFIRM)
    else:
        assert by['PLAYER-023'] == CONFIRM, 'Do not overwrite a different confirmation'
    write(path, data)
    print('marked', MARKED, 'and appended PLAYER-023; total', len(data['reports']))

if __name__ == '__main__':
    run()
