"""版本派生的路径与绑定：**唯一来源**，禁止各处写死 `kards-v218.json` / `218`。

两套口径，按有没有「现役激活指针」切换：

  · 有 `data/provenance/active.json`：它指向 `artifacts/releases/generations/<id>/`
    这个不可变 generation（各层按仓库相对路径存放）。所有层路径先按它解析 ⇒
    切换版本 = 原子替换这一个文件；旧 generation 与旧物理层原样保留，可回滚。
  · 没有指针：退回仓库根（历史行为；v219 及以前的物理文件本身就是现役层）。

指针存在但 generation 不完整/未标 complete/版本绑定不一致时**报错而不是静默退回旧版**：
"读不到现役版本"必须显式失败，不能悄悄给出另一版的数据。

只依赖标准库，避免循环导入。
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / 'data/provenance'
POINTER_NAME = 'active.json'
POINTER_SCHEMA = 'kdiy.active_release/1'
GENERATION_SCHEMA = 'kdiy.generation/1'
GENERATIONS_REL = 'artifacts/releases/generations'


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


# ------------------------------------------------------------------ 现役激活指针
def pointer_path(root=None):
    return (Path(root) if root is not None else DEFAULT) / POINTER_NAME


def live_pointer(root=None):
    """Read the on-disk pointer; service supervision uses this to detect a switch."""
    path = pointer_path(root)
    if not path.is_file():
        return None
    try:
        value = read_json(path)
    except (OSError, ValueError) as error:
        raise ValueError('现役激活指针无法解析（%s）：%s' % (path, error))
    if not isinstance(value, dict) or value.get('schema') != POINTER_SCHEMA:
        raise ValueError('现役激活指针 schema 不符：%s' % path)
    for key in ('generation', 'game_version', 'release', 'bundle_sha256'):
        if not value.get(key):
            raise ValueError('现役激活指针缺字段 %s：%s' % (key, path))
    return value


_snapshot_lock = threading.Lock()
_snapshot_key = None
_snapshot_value = None


def _resolve_snapshot():
    """Read one pointer exactly once and bind all layer paths to that version set."""
    value = live_pointer()
    if value is None:
        return {'pointer': None, 'generation': None, 'root': ROOT}
    name = str(value['generation'])
    if Path(name).name != name or name in ('.', '..'):
        raise ValueError('现役指针的 generation 名称不是单层目录：%s' % name)
    directory = ROOT / GENERATIONS_REL / name
    manifest = directory / 'generation.json'
    if not manifest.is_file():
        raise ValueError('现役指针指向的 generation 不完整（缺 generation.json）：%s' % directory)
    try:
        meta = read_json(manifest)
    except (OSError, ValueError) as error:
        raise ValueError('generation.json 无法解析（%s）：%s' % (manifest, error))
    if meta.get('schema') != GENERATION_SCHEMA or meta.get('status') != 'complete':
        raise ValueError('generation 未标记 complete，拒绝按现役读取：%s' % directory)
    if meta.get('generation') != directory.name:
        raise ValueError('generation 目录名与自身声明不一致：%s' % directory)
    if meta.get('game_version') != value['game_version'] or meta.get('release') != value['release']:
        raise ValueError('现役指针与 generation 的版本绑定不一致（混版）：%s' % directory)
    if meta.get('bundle_sha256') != value['bundle_sha256']:
        raise ValueError('现役指针与 generation 的版本包哈希不一致：%s' % directory)
    return {'pointer': value, 'generation': directory, 'root': directory}


def snapshot():
    """Keep one validated version set for this process, including all concurrent requests."""
    global _snapshot_key, _snapshot_value
    key = (ROOT, DEFAULT)
    with _snapshot_lock:
        if _snapshot_key != key or _snapshot_value is None:
            value = _resolve_snapshot()
            _snapshot_key, _snapshot_value = key, value
        return _snapshot_value


def pointer(root=None):
    """Return the process-bound pointer; an explicit root is a live lookup."""
    return snapshot()['pointer'] if root is None else live_pointer(root)


def generation_dir(root=None):
    if root is None:
        return snapshot()['generation']
    value = live_pointer(root)
    if value is None:
        return None
    return Path(root) / GENERATIONS_REL / str(value['generation'])


def active_generation():
    """The generation selected when this process first read its active data."""
    return snapshot()['generation']


def layer_root():
    """Where the active card/rules/mechanics/semantics/CKB layers live."""
    return snapshot()['root']


# ------------------------------------------------------------------ 绑定与版本
def consumer():
    return read_json(layer_root() / 'data' / 'provenance' / 'consumer.json')


def release_id():
    return consumer()['release']


def game_version():
    return consumer()['game_version']


def release_path(ident=None):
    return layer_root() / 'data' / 'provenance' / 'releases' / ((ident or release_id()) + '.json')


def releases_dir():
    return layer_root() / 'data' / 'provenance' / 'releases'


def profile_path(version=None):
    """`data/rules/kards-v<version>.json`：现役层根下的规则/推荐档。"""
    value = game_version() if version is None else version
    return layer_root() / 'data' / 'rules' / ('kards-v%s.json' % value)


def profile(version=None):
    return read_json(profile_path(version))


def verification_report():
    return read_json(layer_root() / 'artifacts' / 'item-0003' / 'official-verification.json')


def database_path():
    """当前绑定的官方目录 DB（由层根内 `official-verification.json` 指向）。"""
    return layer_root() / verification_report()['database']


def database_version_id():
    return verification_report()['version']


def context_path():
    return layer_root() / 'data' / 'cards' / 'official-context.json'


def rulings_path():
    return layer_root() / 'data' / 'rules' / 'rulings-unified.json'


def bundle_path():
    return layer_root() / 'data' / 'provenance' / 'current-bundle.json'


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ------------------------------------------------ 机制知识层的版本派生路径
# 与目录核心同一口径：换数据（release）后，机制档/语义档按版本命名，旧的版本档保持不动。
def mechanics_dir(version=None):
    return layer_root() / 'data' / 'mechanics'


def library_path(version=None):
    value = game_version() if version is None else version
    return mechanics_dir() / ('library-v%s.json' % value)


def library_db_path(version=None):
    value = game_version() if version is None else version
    return mechanics_dir() / ('library-v%s.sqlite3' % value)


def library_index_path(version=None):
    value = game_version() if version is None else version
    if value == 218:
        return mechanics_dir() / '机制索引.md'  # 218 的历史档名（已入 L4 记录）保持不变
    return mechanics_dir() / ('机制索引-v%s.md' % value)


def semantics_dir(version=None):
    value = game_version() if version is None else version
    return mechanics_dir() / ('card-semantics-v%s' % value)


# ------------------------------------------------ CKB（证据/组合/角色库）
def ckb_dir():
    return layer_root() / 'artifacts' / 'kb'


def ckb_path():
    return ckb_dir() / 'ckb-v1.sqlite3'


def ckb_meta_path():
    return ckb_dir() / 'ckb-meta.json'


def ckb_coverage_path():
    return ckb_dir() / 'ckb-coverage-v1.json'


def summary():
    """给回执/诊断用的一行式现状。"""
    value = pointer()
    return {'release': release_id(), 'game_version': game_version(),
            'profile': str(profile_path().relative_to(ROOT)),
            'database': str(database_path().relative_to(ROOT)),
            'database_version': database_version_id(),
            'generation': None if value is None else value['generation'],
            'active_source': 'legacy-physical' if value is None else 'generation'}
