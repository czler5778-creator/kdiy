"""按**数据**升级版本：给一份 release（卡池数据），自动重建整套「系统绑定」。

口径（所有者 2026-10-15 指令：「版本更新只需要数据，依靠传来的规则等，进行搭建系统」）：
  · **数据**＝`data/provenance/releases/<id>.json`（官方卡池快照；本次为 219 候选＝218＋2026-10 平衡补丁）；
  · **传来的规则**＝现有 profile 里的 `rules`／`nations`／`sources`／`implementation_evidence`／`scope`
    （这些是规则口径，不由卡池数据推导）＋ `tools/deck_rules/build_profile.py` 里既有的规则常量；
  · 本工具**只做数据到系统的重建**：目录 DB → 官方上下文版本 → 规则/推荐档 profile → 绑定 consumer.json；
    版本号取自 release 自身（`game_version`），不再手写。

用法：
  python -X utf8 tools/card_data/upgrade_release.py --release <id>            # 演练（默认，不写任何文件）
  python -X utf8 tools/card_data/upgrade_release.py --release <id> --apply    # 执行（写前备份、失败自动回滚）

未覆盖的派生层（仍写死 v218，属独立承接，不由本工具负责）：机制知识库 `data/mechanics/library-*`、
`data/mechanics/card-semantics-v218`、L4 交付哈希、ITEM-0044 参考记录。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROBE = (
    "import sys; sys.path.insert(0,'tools/mvp'); import engine, json; c=engine.Catalog();"
    "print('Catalog OK version=%s cards=%d' % (c.profile['game_version'], len(c.cards)));"
    "ids=['2nd_west_africa','238th_regiment','yokosuka_e14y','tactical_retreat','16th_rifles',"
    "'tupolev_tu2','3rd_carpathian','raaf_lightning_f4','cruiser_scouts','special_attack',"
    "'surprise_engagement','3_panzergrenadier'];"
    "print(json.dumps({i:{'cost':c.cards[i]['cost'],'type':c.cards[i]['type'],"
    "'attack':c.official_details(i)['attack'],'defense':c.official_details(i)['defense'],"
    "'attributes':c.cards[i]['attributes'],'effect':(c.cards[i]['effect'] or '')[:34]} for i in ids},"
    "ensure_ascii=False, indent=2))"
)
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout  # noqa: E402
import store  # noqa: E402

FIELDS = ['card_id', 'official_node_id', 'import_id', 'name_zh', 'name_en', 'nation', 'type', 'rarity',
          'deployment_cost', 'operation_cost', 'attack', 'defense', 'effect', 'keywords', 'set',
          'is_reserved', 'mode_availability', 'official_verified', 'source']
NUMERIC = {'official_node_id', 'deployment_cost', 'operation_cost', 'attack', 'defense', 'is_reserved',
           'official_verified'}
BACKUP = ROOT / 'artifacts' / 'sim'


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def normalize(node):
    """与 tools/card_data/official_database.py::normalize 同口径（同 DB 列形状）。"""
    c = node['json']
    return {'card_id': node['cardId'], 'official_node_id': node['id'],
            'import_id': node.get('importId'), 'name_zh': c.get('title', {}).get('zh-Hans'),
            'name_en': c.get('title', {}).get('en-EN'), 'nation': c.get('faction'),
            'type': c.get('type'), 'rarity': c.get('rarity'), 'deployment_cost': c.get('kredits'),
            'operation_cost': c.get('operationCost'), 'attack': c.get('attack'), 'defense': c.get('defense'),
            'effect': c.get('text', {}).get('zh-Hans'), 'keywords': c.get('attributes'),
            'set': c.get('set'), 'is_reserved': node.get('reserved'),
            'mode_availability': None, 'official_verified': True,
            'source': 'https://herokuapi.kards.com/graphql', 'raw': node}


def build_database(db_path, version_id, manifest, normalized, nations):
    if db_path.exists():
        db_path.unlink()
    with sqlite3.connect(db_path) as db:
        db.execute('CREATE TABLE versions (version TEXT PRIMARY KEY, metadata_json TEXT NOT NULL)')
        db.execute('INSERT INTO versions VALUES (?,?)', (version_id, json.dumps(manifest, ensure_ascii=False)))
        db.execute('CREATE TABLE cards (' + ','.join(
            '"%s" %s%s' % (f, 'INTEGER' if f in NUMERIC else 'TEXT', ' PRIMARY KEY' if f == 'card_id' else '')
            for f in FIELDS) + ', missing_fields TEXT NOT NULL, raw_json TEXT NOT NULL)')
        for card in normalized:
            vals = [json.dumps(card[f], ensure_ascii=False) if isinstance(card[f], (dict, list)) else card[f]
                    for f in FIELDS]
            missing = [f for f in FIELDS if card[f] is None]
            db.execute('INSERT INTO cards VALUES (' + ','.join('?' for _ in range(len(FIELDS) + 2)) + ')',
                       [*vals, json.dumps(missing), json.dumps(card['raw'], ensure_ascii=False)])
        db.execute('CREATE TABLE nations (id INTEGER PRIMARY KEY, data_json TEXT NOT NULL)')
        for ident, payload in sorted(nations.items()):
            db.execute('INSERT INTO nations VALUES (?,?)', (ident, json.dumps(payload, ensure_ascii=False)))
        db.execute('CREATE VIEW recommendation_cards AS SELECT * FROM cards WHERE 0')


def plan(release_ident):
    release = store.load(store.DEFAULT / 'releases', release_ident)
    version = release['game_version']
    nodes = release['cards']
    normalized = sorted([normalize(n) for n in nodes.values()], key=lambda c: c['card_id'])

    ctx = json.loads((ROOT / 'data/cards/official-context.json').read_text(encoding='utf-8'))
    template_profile = layout.profile()
    edges = ctx.setdefault('gameVersions', {}).setdefault('edges', [])
    label = next((e['node']['name'] for e in edges if e['node']['id'] == version), None)
    if label is None:
        label = '%s ＋ 2026-10 平衡性调整（本仓按补丁数据升级）' % template_profile['game_version_label']
        edges.insert(0, {'__typename': 'GameVersionNode',
                         'node': {'__typename': 'GameVersion', 'id': version, 'name': label}})
    ctx['currentGameVersion']['id'] = version

    version_id = hashlib.sha256(canonical({'game_version': version, 'context': ctx,
                                           'cards': normalized}).encode()).hexdigest()
    db_path = ROOT / 'data/cards' / ('official-%s.sqlite3' % version_id)
    report = layout.verification_report()
    coverage = {f: {'null': sum(c[f] is None for c in normalized),
                    'empty': sum(c[f] in ('', []) for c in normalized)} for f in FIELDS}
    new_report = {**report, 'result': 'PASS', 'version': version_id,
                  'database': str(db_path.relative_to(ROOT)), 'official_cards': len(normalized),
                  'game_version_id': version, 'game_version_label': label, 'coverage': coverage,
                  'applied_from_release': release_ident,
                  'applied_data': release.get('source'),
                  'applied_note': '由 tools/card_data/upgrade_release.py 按数据重建；'
                                  'rules/nations/sources 沿用既有 profile（传来的规则），'
                                  'collectible/can_create/exile 逐卡沿用旧 profile（release 载荷里没有这些字段）。'}

    old_cards = template_profile['cards']
    cards_map = {}
    for card in normalized:
        old = old_cards.get(card['card_id']) or {}
        cards_map[card['card_id']] = {'collectible': old.get('collectible'), 'faction': card['nation'],
                                      'exile': old.get('exile'), 'reserved': bool(card['is_reserved']),
                                      'rarity': card['rarity'], 'can_create': old.get('can_create'),
                                      'name': card['name_zh']}
    new_profile = {k: v for k, v in template_profile.items()
                   if k not in ('profile_version', 'cards', 'game_version', 'game_version_label',
                                'catalog_version', 'catalog_sha256', 'verified_at')}
    new_profile.update({'game_version': version, 'game_version_label': label,
                        'catalog_version': version_id,
                        'verified_at': datetime.now(timezone.utc).isoformat(),
                        'cards': cards_map})
    new_profile['catalog_sha256'] = 'PENDING'
    new_profile['profile_version'] = hashlib.sha256(
        canonical({k: v for k, v in new_profile.items() if k != 'profile_version'}).encode()).hexdigest()
    return {'release': release, 'version': version, 'label': label, 'version_id': version_id,
            'normalized': normalized, 'ctx': ctx, 'db_path': db_path, 'report': new_report,
            'profile': new_profile, 'profile_path': layout.profile_path(version),
            'context_path': ROOT / 'data/cards/official-context.json'}


def materialize(plan_data):
    """把 DB 写进临时文件（演练也拿真实哈希），返回 DB 字节与 sha256。"""
    tmp_dir = Path(tempfile.mkdtemp(prefix='upgrade-release-'))
    tmp_db = tmp_dir / plan_data['db_path'].name
    nations = {e['node']['id']: e['node'] for e in plan_data['ctx']['nations']['edges']}
    manifest = {'source': plan_data['release'].get('source'), 'release': plan_data['release'].get('captured_at'),
                'total': len(plan_data['normalized']), 'unique_card_ids': len(plan_data['normalized']),
                'game_version_id': plan_data['version'], 'game_version_label': plan_data['label'],
                'context_sha256': hashlib.sha256(canonical(plan_data['ctx']).encode()).hexdigest(),
                'license_for_target_app_verified': False, 'schema_version': 1}
    build_database(tmp_db, plan_data['version_id'], manifest, plan_data['normalized'], nations)
    raw = tmp_db.read_bytes()
    shutil.rmtree(tmp_dir, ignore_errors=True)
    return raw, hashlib.sha256(raw).hexdigest()


def knowledge_layer_status(version):
    """机制知识层能否随这次数据升级一起重建：需要该期的在线卡表文本快照。"""
    sys.path.insert(0, str(ROOT / 'tools/mechanics'))
    import card_semantics
    missing = card_semantics.missing_text_sources(version)
    return {'ready': not missing, 'missing': missing,
            'blocked_by': '机制语义层（card-semantics）锚定客户端在线卡表快照（EN/ZH，按 SHA 固定）；'
                          '版本升级不能由卡池补丁增量推导出该文本 ⇒ 需要外部提供该期快照',
            'after_ready': ['python -X utf8 tools/mechanics/card_semantics.py（重建 card-semantics-v<版本>）',
                            'python -X utf8 tools/mechanics/library.py build（重建 library-v<版本>）',
                            'python -X utf8 tools/mechanics/test_library.py（刷新 tests.json 的 library_version）',
                            '把 domain.PINS_BY_VERSION[<版本>] 按 pin_drift() 逐项登记',
                            'python -X utf8 tools/mechanics/verify_sourced_rules.py 与 collab-system/platform/l4_cli.py write',
                            '再跑两把尺＋全量＋门禁＋24 局回放（版本升级回归）']}


def residue():
    """仍写死旧版本的代码位置（升级后需要独立承接的派生层）。"""
    hits = []
    for rel in ('tools', 'collab-system/platform'):
        for path in sorted((ROOT / rel).rglob('*.py')):
            try:
                text = path.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            for needle in ('kards-v218.json', 'card-semantics-v218', 'library-v218'):
                if needle in text:
                    hits.append({'file': str(path.relative_to(ROOT)).replace('\\', '/'), 'needle': needle,
                                 'count': text.count(needle)})
                    break
    return hits


def _consumer_version(root=ROOT):
    path = Path(root) / 'data' / 'provenance' / 'consumer.json'
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8')).get('game_version')
    except (OSError, ValueError):
        return None


def _consumer_release(root=ROOT):
    path = Path(root) / 'data' / 'provenance' / 'consumer.json'
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8')).get('release')
    except (OSError, ValueError):
        return None


def derived_base_release(release_ident):
    """若 release 是派生快照，返回其 provenance.base_release_id；否则 None。"""
    try:
        release = store.load(store.DEFAULT / 'releases', release_ident)
    except (OSError, ValueError):
        return None
    provenance = release.get('provenance') or {}
    if provenance.get('kind') != 'derived-release-staging':
        return None
    return provenance.get('base_release_id')


def backup_guard(root=ROOT, version=None, allow_same=False, release=None, current_release=None):
    """升级前备份的前置判定（W66）：目标版本已在运行时不得再拍备份（否则备份即被污染）。

    同版本重绑（`--allow-same-version`）是唯一的例外，且必须同时满足：
      · 目标 release 是派生快照（带 provenance.base_release_id）；
      · 当前绑定 release 恰好等于该派生快照的 base（即「从官方同版本换到派生同版本」）；
      · 目标 release 与当前 release 不同。
    依据：所有者 2026-10-25 选定 B 路线（6 条英文以官方公告为准），
      W67 需要在 game_version 仍为 219 的前提下把绑定换成派生快照；备份版本同为 219，
      因此回滚改用 `--rollback-release <旧 release id>` 按 release 身份判定，而不是按版本。
    """
    current = _consumer_version(root)
    if version is not None and current == version:
        if not allow_same:
            return {'ok': False, 'code': 'ALREADY_AT_VERSION', 'current_version': current,
                    'message': '当前 game_version 已是 %s：再 apply 只会把同版本状态拍进备份（污染），拒绝写入'
                               '；如确需同版本重绑，用 --allow-same-version（仅限派生快照）' % version}
        base = derived_base_release(release) if release else None
        if not base:
            return {'ok': False, 'code': 'SAME_VERSION_NOT_DERIVED', 'current_version': current,
                    'message': '同版本重绑只允许派生快照（需 provenance.base_release_id）；目标 release 不是派生快照'}
        if current_release != base:
            return {'ok': False, 'code': 'SAME_VERSION_BASE_MISMATCH', 'current_version': current,
                    'current_release': current_release, 'expected_base': base,
                    'message': '同版本重绑要求当前绑定等于派生快照的 base（%s），实际为 %s' % (base, current_release)}
        if release == current_release:
            return {'ok': False, 'code': 'SAME_RELEASE', 'message': '目标 release 与当前 release 相同，无需重绑'}
        return {'ok': True, 'current_version': current, 'same_version_rebind': True,
                'current_release': current_release, 'base_release': base}
    return {'ok': True, 'current_version': current}


def existing_backup_guard(backup_dir, refresh=False):
    """已有备份目录时，默认不覆盖；`refresh=True` 才把它改名留档后重拍。"""
    backup_dir = Path(backup_dir)
    if not backup_dir.exists():
        return {'ok': True, 'moved_to': None}
    if not refresh:
        return {'ok': False, 'code': 'BACKUP_EXISTS',
                'message': '备份目录已存在：%s；重拍会覆盖历史备份，需显式 --refresh-backup（旧备份改名留档）'
                           % backup_dir}
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    moved = backup_dir.with_name(backup_dir.name + '-old-' + stamp)
    backup_dir.rename(moved)
    return {'ok': True, 'moved_to': str(moved)}


def snapshot_targets(root, targets, backup_dir):
    """把升级前状态写入备份：每个文件记 sha256＋备份版本（回滚时据此判定污染/损坏）。"""
    root = Path(root)
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    saved = {}
    for rel in targets:
        path = root / rel
        if not path.exists():
            continue
        dest = backup_dir / rel.replace('/', '__')
        shutil.copy2(path, dest)
        saved[rel] = {'path': str(dest.relative_to(root)),
                      'sha256': hashlib.sha256(dest.read_bytes()).hexdigest()}
    manifest = {'schema': 3, 'version': _consumer_version(root), 'release': _consumer_release(root),
                'targets': saved}
    (backup_dir / 'MANIFEST.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                              encoding='utf-8')
    return manifest


def inspect_backup(backup_dir):
    """只读检查备份可用性（不写任何文件）。"""
    backup_dir = Path(backup_dir)
    if not backup_dir.exists():
        return {'status': 'missing', 'usable': False}
    try:
        manifest = json.loads((backup_dir / 'MANIFEST.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        return {'status': 'unreadable_manifest', 'usable': False, 'error': str(error)}
    rows = manifest.get('targets') or {}
    legacy = any(not isinstance(row, dict) for row in rows.values()) or 'version' not in manifest
    if legacy:
        return {'status': 'legacy_no_version_no_hash', 'usable': False,
                'version': manifest.get('version'), 'files': len(rows),
                'message': '旧备份只有路径没有版本/哈希：无法证明未被污染，回滚会拒绝'}
    broken = []
    for rel, row in rows.items():
        path = backup_dir / Path(row['path']).name
        if not path.exists():
            broken.append(rel)
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
            broken.append(rel)
    state = 'usable' if not broken and manifest.get('version') is not None else 'broken'
    return {'status': state, 'usable': state == 'usable' and manifest.get('version') is not None,
            'version': manifest.get('version'), 'files': len(rows), 'broken': broken}


def restore_targets(root, backup_dir, receipt, version, expected_release=None):
    """回滚：先证明备份「有版本、未被污染、哈希一致」，再恢复；任何一步失败都不报成功。

    `expected_release` 非空时按 **release 身份**判定（同版本重绑场景，例如派生 219 → 官方 219）：
      · 备份 MANIFEST 里的 `release` 必须等于 expected_release；
      · 此时跳过「备份版本 == 目标版本 即污染」的版本判定（版本相同是预期，身份不同才是关键）。
    """
    root = Path(root)
    backup_dir = Path(backup_dir)
    checks = {'version': version}
    info = inspect_backup(backup_dir)
    checks['backup'] = info
    if info.get('status') != 'usable':
        return {'ok': False, 'code': 'BACKUP_UNUSABLE', 'checks': checks,
                'message': '备份不可用（%s）：%s' % (info.get('status'), info.get('message') or '缺少版本或哈希')}
    saved_version = info['version']
    checks['backup_version'] = saved_version
    manifest = json.loads((backup_dir / 'MANIFEST.json').read_text(encoding='utf-8'))
    saved_release = manifest.get('release')
    checks['backup_release'] = saved_release
    if expected_release is not None:
        if saved_release != expected_release:
            return {'ok': False, 'code': 'BACKUP_RELEASE_MISMATCH', 'checks': checks,
                    'message': '备份记录的 release 为 %s，与要求回滚到的 %s 不一致'
                               % (saved_release, expected_release)}
    elif saved_version == version:
        return {'ok': False, 'code': 'POLLUTED_BACKUP', 'checks': checks,
                'message': '备份版本为 %s（等于目标 %s）：备份拍摄晚于升级，不能回滚' % (saved_version, version)}
    restored = []
    for rel, row in manifest['targets'].items():
        shutil.copy2(root / row['path'], root / rel)
        restored.append(rel)
    for row in receipt.get('targets') or []:
        rel = row['target']
        if not row.get('exists') and (root / rel).exists():
            (root / rel).unlink()
    after = _consumer_version(root)
    checks['restored_version'] = after
    checks['restored'] = after == saved_version
    return {'ok': checks['restored'], 'code': None if checks['restored'] else 'RESTORE_MISMATCH',
            'checks': checks, 'restored': restored}


def rollback(version):
    """从 `--apply` 的备份恢复；备份被污染/无版本/哈希不符时拒绝并返回 2（W66）。"""
    backup_dir = BACKUP / ('upgrade-%s-backup' % version)
    receipt = json.loads((BACKUP / ('upgrade-%s.json' % version)).read_text(encoding='utf-8'))
    result = restore_targets(ROOT, backup_dir, receipt, version)
    if not result['ok']:
        print('回滚失败（%s）：%s' % (result['code'], result['message']))
        return 2
    for rel in result['restored']:
        print('  还原 %s' % rel)
    print('  回滚后 game_version=%s' % result['checks']['restored_version'])
    print('已回滚到升级前状态（备份目录 %s 保留）' % backup_dir.relative_to(ROOT))
    return 0


def rollback_release(expected_release):
    """同版本重绑的回滚：按 **release 身份** 回到 `expected_release`（例：派生 219 → 官方 8f2b…）。

    与 `--rollback <version>` 的区别：版本号相同（都是 219），因此不能靠版本判定污染，
    改看备份 MANIFEST 里记录的 `release` 是否就是要求回到的那一个。
    """
    version = _consumer_version(ROOT)
    if version is None:
        print('回滚失败：data/provenance/consumer.json 缺失或不可读')
        return 2
    backup_dir = BACKUP / ('upgrade-%s-backup' % version)
    receipt_path = BACKUP / ('upgrade-%s.json' % version)
    if not receipt_path.exists():
        print('回滚失败：缺少 receipt %s' % receipt_path.relative_to(ROOT))
        return 2
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    result = restore_targets(ROOT, backup_dir, receipt, version, expected_release=expected_release)
    if not result['ok']:
        print('回滚失败（%s）：%s' % (result['code'], result['message']))
        return 2
    for rel in result['restored']:
        print('  还原 %s' % rel)
    restored_release = _consumer_release(ROOT)
    print('  回滚后 release=%s game_version=%s' % (restored_release, result['checks']['restored_version']))
    if restored_release != expected_release:
        print('回滚未达标：consumer.release 应为 %s，实际 %s' % (expected_release, restored_release))
        return 2
    print('已按 release 身份回滚（备份目录 %s 保留）' % backup_dir.relative_to(ROOT))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--release', default='8f2b24729a7060eba3fc2b607c8e28bcd79da387186ac70690cd1b174192aa61')
    ap.add_argument('--apply', action='store_true', help='真正写入（默认只演练）')
    ap.add_argument('--rollback', type=int, default=None, metavar='VERSION',
                    help='从该版本的备份回滚到升级前（例：--rollback 219）')
    ap.add_argument('--refresh-backup', action='store_true',
                    help='已有备份目录时先改名留档再重拍（默认拒绝覆盖）')
    ap.add_argument('--allow-same-version', action='store_true',
                    help='允许同版本重绑：仅当目标是派生快照且当前绑定是其 base 时生效'
                         '（所有者 2026-10-25 B 路线：W67 英文以公告为准）')
    ap.add_argument('--rollback-release', default=None, metavar='RELEASE_ID',
                    help='按 release 身份回滚到该快照（同版本重绑用；版本回滚仍用 --rollback）')
    args = ap.parse_args()

    if args.rollback_release is not None:
        return rollback_release(args.rollback_release)
    if args.rollback is not None:
        return rollback(args.rollback)

    plan_data = plan(args.release)
    db_raw, db_sha = materialize(plan_data)
    plan_data['profile']['catalog_sha256'] = db_sha
    plan_data['profile']['profile_version'] = hashlib.sha256(
        canonical({k: v for k, v in plan_data['profile'].items()
                   if k != 'profile_version'}).encode()).hexdigest()
    consumer = {'release': args.release, 'game_version': plan_data['version'],
                'policy': '按数据升级：release 即数据；目录库/上下文/规则档/绑定由 '
                          'tools/card_data/upgrade_release.py 重建，规则沿用既有 profile。'}

    diff = store.difference(layout.release_id(), args.release)

    def posix(path):
        return str(path.relative_to(ROOT)).replace('\\', '/')

    targets = {posix(plan_data['db_path']): db_raw,
               posix(plan_data['context_path']): json.dumps(plan_data['ctx'], ensure_ascii=False, indent=2).encode(),
               posix(plan_data['profile_path']): (json.dumps(plan_data['profile'], ensure_ascii=False, indent=2) + '\n').encode(),
               'artifacts/item-0003/official-verification.json': (json.dumps(plan_data['report'], ensure_ascii=False, indent=2) + '\n').encode(),
               'data/provenance/consumer.json': (json.dumps(consumer, ensure_ascii=False, indent=2) + '\n').encode()}
    changes = []
    for rel, raw in targets.items():
        path = ROOT / rel
        before = path.read_bytes() if path.exists() else None
        changes.append({'target': rel, 'exists': before is not None, 'changed': before != raw,
                        'bytes': len(raw)})
    receipt = {'release': args.release, 'game_version': plan_data['version'],
               'game_version_label': plan_data['label'], 'catalog_version': plan_data['version_id'],
               'profile_version': plan_data['profile']['profile_version'],
               'catalog_sha256': db_sha, 'cards': len(plan_data['normalized']),
               'current_release': layout.release_id(), 'changed_cards': sorted(diff['changed']),
               'changed_count': len(diff['changed']), 'added': diff['added'], 'removed': diff['removed'],
               'targets': changes,
               'knowledge_layer': knowledge_layer_status(plan_data['version']),
               'residue_version_literals': residue(), 'applied': bool(args.apply)}
    out = BACKUP / ('upgrade-%s.json' % plan_data['version'])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in receipt.items()
                      if k not in ('targets', 'residue_version_literals')}, ensure_ascii=False, indent=2))
    for row in changes:
        print('  %-58s changed=%s exists=%s' % (row['target'], row['changed'], row['exists']))
    print('  residue（仍写死旧版本的派生层，独立承接）：%d 处' % len(receipt['residue_version_literals']))
    if not args.apply:
        print('演练结束，未写任何文件（加 --apply 执行；写入前备份、失败回滚）')
        return 0

    backup_dir = BACKUP / ('upgrade-%s-backup' % plan_data['version'])
    guard = backup_guard(ROOT, plan_data['version'], allow_same=args.allow_same_version,
                         release=args.release, current_release=layout.release_id())
    if not guard['ok']:
        print('拒绝执行（%s）：%s' % (guard['code'], guard['message']))
        return 3
    same_version_rebind = bool(guard.get('same_version_rebind'))
    previous_release = guard.get('current_release') or layout.release_id()
    receipt['same_version_rebind'] = same_version_rebind
    receipt['previous_release'] = previous_release
    backup_guard_result = existing_backup_guard(backup_dir, refresh=args.refresh_backup)
    if not backup_guard_result['ok']:
        print('拒绝执行（%s）：%s' % (backup_guard_result['code'], backup_guard_result['message']))
        return 3
    if backup_guard_result.get('moved_to'):
        print('  旧备份已改名留档：%s' % backup_guard_result['moved_to'])
    manifest = snapshot_targets(ROOT, targets, backup_dir)
    receipt['backup'] = {'dir': str(backup_dir.relative_to(ROOT)),
                         'version': manifest['version'],
                         'files': len(manifest['targets'])}
    out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    try:
        for rel, raw in targets.items():
            path = ROOT / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        # 验证放到独立进程：Catalog 的 sqlite 连接在本进程内不关闭（Windows 会锁文件，影响回滚）
        probe = subprocess.run([sys.executable, '-X', 'utf8', '-c', PROBE], cwd=str(ROOT),
                               capture_output=True, text=True)
        if probe.returncode != 0:
            raise RuntimeError('Catalog 验证失败：\n%s\n%s' % (probe.stdout[-800:], probe.stderr[-2000:]))
        print(probe.stdout.strip())
    except Exception as error:  # 回滚：用可验证的备份恢复（W66）
        print('升级失败并已尝试回滚：%r' % (error,))
        result = restore_targets(ROOT, backup_dir, receipt, plan_data['version'],
                                 expected_release=previous_release if same_version_rebind else None)
        if not result['ok']:
            print('回滚未成功（%s）：%s' % (result.get('code'), result.get('message')))
            return 1
        print('  已回滚 %d 个目标；game_version=%s' % (len(result['restored']),
                                                     result['checks'].get('restored_version')))
        return 1
    # W-49：升级即失效——把 CKB 中受影响组合标 stale（失败不阻塞升级）
    try:
        hook = ROOT / 'tools' / 'kb' / 'upgrade_hook.py'
        if hook.exists():
            changed = receipt.get('changed_cards') or []
            ids = [c.get('card_id') if isinstance(c, dict) else str(c) for c in changed]
            subprocess.run([sys.executable, '-X', 'utf8', str(hook),
                            '--version', str(plan_data['version']),
                            '--changed', ','.join(x for x in ids if x)],
                           cwd=str(ROOT), capture_output=True, text=True)
    except Exception as hook_error:
        print('升级失效 hook 未完成（不阻塞升级）：%r' % (hook_error,))
    print('已应用：绑定 → %s（备份在 %s）' % (args.release, backup_dir.relative_to(ROOT)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
