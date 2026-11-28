"""Archive the client version screenshot and bind the owner's answers to it."""
import hashlib, json, pathlib, shutil
from library import ROOT, ART, OUT, write

SRC = pathlib.Path(r'C:\Users\pc\.dsh\attachments\v1\objects\ae\ae40f91ff5d4adce2495a7e458c7f036bf2475e2481078ecdd336e774a65c407')
DIR = ART / 'client-version-2026-10-04'
DEST = DIR / 'client-version-1.60.27292.png'
VERSION = '1.60.27292'
RECEIPT = DIR / 'manifest.json'
REPORTS = ['PLAYER-015', 'PLAYER-016', 'PLAYER-017', 'PLAYER-018', 'PLAYER-019',
           'PLAYER-020', 'PLAYER-021', 'PLAYER-022']

def run():
    DIR.mkdir(parents=True, exist_ok=True)
    raw = SRC.read_bytes()
    if DEST.exists():
        assert DEST.read_bytes() == raw, 'Never overwrite a changed capture'
    else:
        shutil.copyfile(SRC, DEST)
    sha = hashlib.sha256(raw).hexdigest()
    manifest = dict(schema_version=1, received_date='2026-10-04', source='owner_supplied_client_screenshot',
        file=str(DEST.relative_to(ROOT)).replace('\\', '/'), sha256=sha, bytes=len(raw),
        visible_text=['1.60.27292', 'Windows PC', '2560x1440', 'Server: live', 'Steam'],
        client_version=VERSION, platform='Windows PC', resolution='2560x1440', server='live', store='Steam',
        evidence_level='owner_supplied_client_screenshot',
        limits='截图为所有者提供；仅证明其客户端显示的版本号与平台，不含对局轨迹，未与218卡池同步比对')
    write(RECEIPT, manifest)

    path = OUT / 'player-reports.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    by = {r['id']: r for r in data['reports']}
    # bind the earlier answers to the now-known client version
    for rid in REPORTS:
        rep = by[rid]
        rep['game_version'] = VERSION
        rep['client_version_source'] = 'artifacts/mechanics/client-version-2026-10-04/manifest.json'
    # the later screenshot supersedes the earlier "no version" answer
    by['PLAYER-024']['superseded_by'] = 'PLAYER-026'
    by['PLAYER-024']['status'] = 'owner_waived_superseded'
    new = [
      dict(id='PLAYER-025', date='2026-10-04', source='owner_reply_in_current_chat', game_version=VERSION,
        mechanisms=[], condition='是否逐卡提供机制',
        statement='所有者不逐卡提供具体卡机制；逐卡语义继续由 ITEM-0022 按 0021 语义模型处理。',
        original_question='你实际用过且确定机制的卡（卡名＋触发条件＋结果＋例外）？',
        original_answer='不需要吧', status='owner_waived', reproducible_match_evidence=None,
        officially_verified=False),
      dict(id='PLAYER-026', date='2026-10-04', source='owner_reply_in_current_chat', game_version=VERSION,
        mechanisms=['hq', 'hq_zero_rule', 'damage'],
        condition='客户端版本与“输”的含义',
        statement='客户端版本 1.60.27292（Windows PC / Steam，Server: live）；双方总部同时归零时，当前回合方“输”即另一方获胜。',
        original_question='客户端版本号/更新日期？以及“谁的回合谁输”是否就是另一方赢？',
        original_answer='1.谁的回合谁输，输，你是听不懂输是什么意思吗，另一方就赢了\n3.如图，游戏版本号',
        screenshot='artifacts/mechanics/client-version-2026-10-04/client-version-1.60.27292.png',
        screenshot_sha256=sha, status='owner_reported', reproducible_match_evidence=None,
        officially_verified=False),
    ]
    for rep in new:
        if rep['id'] in by:
            assert by[rep['id']] == rep, 'Do not overwrite: ' + rep['id']
        else:
            data['reports'].append(rep)
    write(path, data)
    print('version screenshot archived sha256', sha[:16], '| reports', len(data['reports']))

if __name__ == '__main__':
    run()
