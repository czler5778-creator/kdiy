# -*- coding: utf-8 -*-
"""备份恢复演练（ITEM-0097-BACKUP-RESTORE-DRILL）。

不碰主库：把归档的升级备份复制到系统临时目录，验证
  ①副本与归档字节一致（sha256）；
  ②sqlite 完整性 ok、能读出卡表与版本元数据；
  ③该库与 `data/cards/official-cb01496e...`（219 基线，现行 superseded 主库）字节一致 →
     证明归档备份确实能恢复成"已知可用的那一版"，而不是一个读不出来的空壳；
  ④全程计时，记录耗时。

产物：artifacts/audit/backup-restore-drill-423.json
"""
import hashlib
import json
import pathlib
import shutil
import sqlite3
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / 'artifacts' / 'archive' / 'db' / 'upgrade_backup'
LIVE_BASELINE = ROOT / 'data' / 'cards' / (
    'official-cb01496e277fc30b80b1a52c36c3cd30abcc298670d7d99464f478f50bd27c82.sqlite3')
OUT = ROOT / 'artifacts' / 'audit' / 'backup-restore-drill-423.json'


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def drill_one(archive_file, temp_root):
    started = time.time()
    target = temp_root / archive_file.name
    shutil.copy2(archive_file, target)
    copy_sha = sha(target)
    parent = archive_file.parent.name if archive_file.parent.name.startswith('upgrade-') else ''
    record = {
        'archive': archive_file.relative_to(ROOT).as_posix(),
        'batch': parent or '(无批次目录，早期归档)',
        'archive_sha256': sha(archive_file),
        'restored_sha256': copy_sha,
        'restore_equal': copy_sha == sha(archive_file),
        'restore_seconds': round(time.time() - started, 3),
    }
    con = sqlite3.connect(str(target))
    try:
        record['integrity'] = con.execute('PRAGMA integrity_check').fetchone()[0]
        record['cards'] = con.execute('SELECT count(*) FROM cards').fetchone()[0]
        row = con.execute('SELECT version, metadata_json FROM versions').fetchone()
        record['version'] = row[0] if row else None
        record['metadata'] = json.loads(row[1]) if row and row[1] else None
    finally:
        con.close()
    record['matches_live_baseline'] = copy_sha == sha(LIVE_BASELINE) if LIVE_BASELINE.exists() else None
    record['readable_by_toolchain'] = record['integrity'] == 'ok' and record['cards'] == 1646
    return record


def main():
    files = sorted(ARCHIVE.rglob('*.sqlite3'))
    temp_root = pathlib.Path(tempfile.mkdtemp(prefix='kards-restore-drill-'))
    try:
        records = [drill_one(path, temp_root) for path in files]
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)
    payload = {
        'schema': 1, 'task': 'backup-restore-drill', 'round': 423,
        'items': records,
        'summary': {
            'archived_backups': len(records),
            'all_restore_equal': all(row['restore_equal'] for row in records),
            'all_readable': all(row['readable_by_toolchain'] for row in records),
            'all_match_live_baseline': all(row['matches_live_baseline'] for row in records),
            'total_restore_seconds': round(sum(row['restore_seconds'] for row in records), 3),
        },
        'limits': [
            '只验证"归档备份可复制且字节一致、sqlite 可读、与 219 基线条目一致"；未走完整 upgrade --apply 流程（会写主库）',
            '恢复演练在系统临时目录完成，不覆盖当前主库，也不产生新的备份',
            '"能恢复"指文件级可恢复；老库能否被未来版本工具链读取，需要真的做一次升级才可证明',
        ],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(payload['summary'], ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
