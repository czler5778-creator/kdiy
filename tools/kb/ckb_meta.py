# -*- coding: utf-8 -*-
"""CKB 来源元数据（ITEM-0097-CKB-SINGLE-SOURCE）。

问题：CKB（`artifacts/kb/ckb-v1.sqlite3`）自存一份卡表，不记录它来自哪个官方 release/catalog，
只能事后靠 `data_unity` 比对"数量/差集"。本工具把来源写进 CKB 侧车文件：

  · `catalog_version` / `catalog_sha256`（来自现役层根的 `data/rules/kards-v<版本>.json`）
  · `game_version` / `release`
  · `ckb_sha256`（CKB 库字节哈希）+ 各表计数
  · `inputs`：构建输入文件的相对路径与哈希（library、语义、rulings 等，存在的才记）

路径一律由 `tools/provenance/layout.py` 派生（有现役激活指针时指向该 generation），
不再写死 v219 —— 否则 staging 里重建的 CKB 会绑定到上一版的 profile。

`data_unity.py` 会核对：元数据存在、catalog 一致、CKB 字节哈希一致、计数一致、**CKB 的 library 卡 id 与官方主库逐 id 相同**。
`build_ckb.py` 重建 CKB 后会自动调用本模块重写元数据（保持不陈旧）。

跑：
  python -X utf8 tools/kb/ckb_meta.py --write   # 写 artifacts/kb/ckb-meta.json
  python -X utf8 tools/kb/ckb_meta.py           # 只打印
"""
import argparse
import hashlib
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'provenance'))
import layout as _layout  # noqa: E402

DB = _layout.ckb_path()
META = _layout.ckb_meta_path()
PROFILE = _layout.profile_path()


def _rel(path):
    return pathlib.Path(path).relative_to(_layout.ROOT).as_posix()


INPUTS = [
    _rel(_layout.library_path()),
    _rel(_layout.semantics_dir()),
    'data/rules/rulings-unified.json',
    'data/rules/ckb-ruling-bindings.json',
    'tools/sim/weather_cards.py',
]
TABLES = ('cards', 'clauses', 'features', 'combos', 'card_roles', 'card_ruling',
          'counter_edges', 'owner_rulings', 'owner_reports')


def sha(path):
    path = pathlib.Path(path)
    if path.is_dir():
        rows = []
        for sub in sorted(path.rglob('*')):
            if sub.is_file():
                rows.append((sub.relative_to(ROOT).as_posix(), sha(sub)))
        return hashlib.sha256(json.dumps(rows, sort_keys=True).encode('utf-8')).hexdigest()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_meta():
    profile = json.loads(PROFILE.read_text(encoding='utf-8'))
    con = sqlite3.connect(str(DB))
    counts, kinds = {}, {}
    try:
        for table in TABLES:
            try:
                counts[table] = con.execute('SELECT count(*) FROM %s' % table).fetchone()[0]
            except sqlite3.Error:
                counts[table] = None
        for source_kind, count in con.execute(
                'SELECT source_kind, count(*) FROM cards GROUP BY source_kind'):
            kinds[source_kind] = count
    finally:
        con.close()
    inputs = {}
    for rel in INPUTS:
        path = ROOT / rel
        if path.exists():
            inputs[rel] = sha(path)
    return {
        'schema': 1, 'task': 'ckb-meta', 'round': 423,
        'kind': 'ckb-source-binding',
        'catalog_version': profile.get('catalog_version'),
        'catalog_sha256': profile.get('catalog_sha256'),
        'game_version': profile.get('game_version'),
        'release': profile.get('verified_at') or profile.get('game_version_label'),
        'ckb': DB.relative_to(ROOT).as_posix(),
        'ckb_sha256': sha(DB),
        'counts': counts,
        'cards_by_source_kind': kinds,
        'inputs': inputs,
        'limits': ['只记录来源与计数，不证明 CKB 内容语义正确（由 CKB 自身测试与 ITEM-0091 两把尺负责）',
                   'inputs 只覆盖构建链上已知文件，新增输入需同步更新本工具'],
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    meta = build_meta()
    if args.write:
        META.parent.mkdir(parents=True, exist_ok=True)
        META.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'written': args.write, 'catalog_version': meta['catalog_version'],
                      'ckb_sha256': meta['ckb_sha256'][:16],
                      'counts': meta['counts'], 'kinds': meta['cards_by_source_kind']},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
