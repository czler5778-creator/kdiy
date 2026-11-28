"""UE5 pak 索引可读性判定与资产定位（ITEM-0030 行为级路线；**只读客户端**）。

本脚本回答 task-24 的问题：**不依赖外部工具，能不能自己解开 `kards-Windows.pak` 的索引？**
答案是"不能"，并把**字节级证据**落成可复跑的回执；同时把"不靠索引也能拿到的官方事实"
（pak 内文件清单、卡牌行为字段名）整理出来。

## 判定链（每一环都有字节级证据）

1. `FPakInfo` 页脚：magic 唯一在 `size-204`，version=11，
   `index_offset=7935461937`、`index_size=514288`；**观测页脚 204 字节**（尾部 160 字节全 0），
   而 stock v11 布局是 222 字节 → 字段偏移不可照搬（详见 ue_pak_probe.py 的自证表）。
2. 索引区 `[index_offset, +index_size)`：**熵 8.000 bit/byte**、可打印率 ~0.37、
   无任何路径名；`sha1(存储字节) = 03430844…` **≠** 页脚 `IndexHash = bc3364f9…`。
   UE 的 `IndexHash` 是**明文索引**的哈希（写入前算哈希、之后才加密），因此这条差异本身
   就是"存储字节被变换过"的证据。
3. `index_size % 16 == 0`（514288 = 16×32143），符合 AES 分组长度；
   紧邻其后的 1,840,337 字节（到页脚为止）同样熵≈8 → 整个索引区（path-hash index +
   full-directory index）都被变换。
4. stdlib 解压（zlib／raw-deflate／lzma／bz2）**全部失败**；客户端安装目录**没有 Oodle DLL**，
   且 FPakInfo 的压缩方法名区全为 0（未注册任何压缩方法）→ 排除"注册过的压缩方式"。
   （EXE 里有 Oodle 符号串，可能在别处使用；但本 pak 未注册方法名。）
5. 页脚 `index_offset` **前 64 字节是明文 JSON**（某 `.uplugin` 的尾部）→ 偏移解析正确，
   且说明 pak 的**文件数据是明文未压缩**的（7.39GB 也印证）。
6. 唯一能自证的解：**AES-256-ECB**。本脚本自带纯 Python AES-256（FIPS-197 自检通过），
   并用 **IndexHash 当预言机**：`sha1(AES-256-ECB-decrypt(索引区)) == IndexHash`？
   对 EXE 里唯一的 2 个 64 位十六进制串候选 → **都不匹配**。

## 不靠索引也能拿到的官方事实（本脚本一并落盘）

· 客户端根目录的 `Manifest_UFSFiles_Win64.txt`（**明文**）列出 pak 内 36,476 个文件路径，
  含 11 个 `DT_*.uasset` 与 6 个 `ST_*.uasset`（卡牌相关的 `kards/Content/Data/
  DT_GamePlayTagsCards.uasset` 在其中）；
· pak 数据区（明文）可搜到卡牌行为字段名与卡号：`operationCost`、`costToAdd`、
  `heavyArmorValue`、`ActionChangeOperationCost`、`ActionPassiveEffect`、`salvageMultipleUnits`、
  `101st_airborne`、`175th_infantry_regiment`、`Kredits`。

## 用法

    python -X utf8 tools/sim/ue_pak_extract.py evidence <pak> [--exe <exe>] [--manifest <txt>]
    python -X utf8 tools/sim/ue_pak_extract.py try-key <pak> --key-hex <64hex>
    python -X utf8 tools/sim/ue_pak_extract.py scan-exe <exe>
    python -X utf8 tools/sim/ue_pak_extract.py manifest <Manifest_UFSFiles_Win64.txt>
    python -X utf8 tools/sim/ue_pak_extract.py aes-selftest
"""
import argparse
import collections
import hashlib
import json
import math
import pathlib
import re
import struct
import sys
import time
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ue_pak_probe import probe  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / 'artifacts/sim/kards-api'
EVIDENCE_JSON = OUT_DIR / 'ue-pak-evidence.json'
EVIDENCE_MD = OUT_DIR / 'UE-PAK-REPORT.md'

# ── AES-256-ECB（纯 Python；stdlib 没有 AES，本仓库也不允许为此装包）──────────
SBOX = bytes.fromhex(
    "637c777bf26b6fc53001672bfed7ab76ca82c97dfa5947f0add4a2af9ca472c0"
    "b7fd9326363ff7cc34a5e5f171d8311504c723c31896059a071280e2eb27b275"
    "09832c1a1b6e5aa0523bd6b329e32f8453d100ed20fcb15b6acbbe394a4c58cf"
    "d0efaafb434d338545f9027f503c9fa851a3408f929d38f5bcb6da2110fff3d2"
    "cd0c13ec5f974417c4a77e3d645d197360814fdc222a908846eeb814de5e0bdb"
    "e0323a0a4906245cc2d3ac629195e479e7c8376d8dd54ea96c56f4ea657aae08"
    "ba78252e1ca6b4c6e8dd741f4bbd8b8a703eb5664803f60e613557b986c11d9e"
    "e1f8981169d98e949b1e87e9ce5528df8ca1890dbfe6426841992d0fb054bb16")
_INV = bytearray(256)
for _i, _v in enumerate(SBOX):
    _INV[_v] = _i
INV_SBOX = bytes(_INV)
RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)
FIPS_KEY = bytes.fromhex('000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f')
FIPS_CT = bytes.fromhex('8ea2b7ca516745bfeafc49904b496089')
FIPS_PT = '00112233445566778899aabbccddeeff'


def _xtime(value):
    return ((value << 1) ^ 0x1B) & 0xFF if value & 0x80 else (value << 1) & 0xFF


def _mul(a, b):
    product = 0
    for _ in range(8):
        if b & 1:
            product ^= a
        a = _xtime(a)
        b >>= 1
    return product & 0xFF


def expand_key(key):
    nk = len(key) // 4
    rounds = nk + 6
    words = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    for i in range(nk, 4 * (rounds + 1)):
        temp = list(words[i - 1])
        if i % nk == 0:
            temp = temp[1:] + temp[:1]
            temp = [SBOX[b] for b in temp]
            temp[0] ^= RCON[i // nk - 1]
        elif nk > 6 and i % nk == 4:
            temp = [SBOX[b] for b in temp]
        words.append([words[i - nk][j] ^ temp[j] for j in range(4)])
    return words, rounds


def decrypt_block(block, words, rounds):
    state = [[block[r + 4 * c] for c in range(4)] for r in range(4)]

    def add_round_key(rnd):
        for c in range(4):
            key = words[4 * rnd + c]
            for r in range(4):
                state[r][c] ^= key[r]

    add_round_key(rounds)
    for rnd in range(rounds - 1, 0, -1):
        for r in range(1, 4):
            state[r] = state[r][-r:] + state[r][:-r]
        for r in range(4):
            for c in range(4):
                state[r][c] = INV_SBOX[state[r][c]]
        add_round_key(rnd)
        for c in range(4):
            column = [state[r][c] for r in range(4)]
            state[0][c] = (_mul(column[0], 14) ^ _mul(column[1], 11)
                           ^ _mul(column[2], 13) ^ _mul(column[3], 9))
            state[1][c] = (_mul(column[0], 9) ^ _mul(column[1], 14)
                           ^ _mul(column[2], 11) ^ _mul(column[3], 13))
            state[2][c] = (_mul(column[0], 13) ^ _mul(column[1], 9)
                           ^ _mul(column[2], 14) ^ _mul(column[3], 11))
            state[3][c] = (_mul(column[0], 11) ^ _mul(column[1], 13)
                           ^ _mul(column[2], 9) ^ _mul(column[3], 14))
    for r in range(1, 4):
        state[r] = state[r][-r:] + state[r][:-r]
    for r in range(4):
        for c in range(4):
            state[r][c] = INV_SBOX[state[r][c]]
    add_round_key(0)
    return bytes(state[r][c] for c in range(4) for r in range(4))


def aes256_ecb_decrypt(data, key):
    """AES-256-ECB 解密（数据长度必须是 16 的倍数；UE 的 FAES 就是 ECB+手工分组）。"""
    if len(data) % 16:
        raise ValueError('数据长度不是 16 的倍数：%d' % len(data))
    words, rounds = expand_key(key)
    return b''.join(decrypt_block(data[i:i + 16], words, rounds)
                    for i in range(0, len(data), 16))


def aes_selftest():
    """FIPS-197 AES-256 向量自检（不通过就不允许用本脚本来判定密钥）。"""
    out = aes256_ecb_decrypt(FIPS_CT, FIPS_KEY)
    return {'vector': 'FIPS-197 AES-256 ECB',
            'ciphertext': FIPS_CT.hex(), 'expected_plaintext': FIPS_PT,
            'got_plaintext': out.hex(), 'pass': out.hex() == FIPS_PT}


# ── 基础工具 ────────────────────────────────────────────────────────────────
def read_at(path, offset, length):
    with pathlib.Path(path).open('rb') as handle:
        handle.seek(offset)
        return handle.read(length)


def entropy(data):
    if not data:
        return 0.0
    counts = collections.Counter(data)
    total = len(data)
    return -sum((n / total) * math.log2(n / total) for n in counts.values())


def printable_ratio(data):
    return sum(1 for b in data if 32 <= b < 127) / len(data) if data else 0.0


def try_stdlib_decompress(blob):
    out = {}
    for name, fn in (('zlib', lambda b: zlib.decompress(b)),
                     ('raw-deflate', lambda b: zlib.decompress(b, -15)),
                     ('lzma', lambda b: __import__('lzma').decompress(b)),
                     ('bz2', lambda b: __import__('bz2').decompress(b))):
        try:
            fn(blob)
            out[name] = 'OK'
        except Exception as error:
            out[name] = type(error).__name__
    return out


def duplicate_blocks(blob, size=16):
    blocks = collections.Counter(blob[i:i + size] for i in range(0, len(blob) - size + 1, size))
    dups = sum(1 for value in blocks.values() if value > 1)
    return {'blocks': len(blocks), 'duplicate_blocks': dups,
            'max_repeat': max(blocks.values()) if blocks else 0}


def scan_markers(pak, patterns, limit=5):
    """全 pak 顺序扫描若干字节模式（只读；约 30s / 7.4GB）。
    每个模式最多记录 `limit` 处（避免回执膨胀）；`SCAN_LIMIT` 与之一致。"""
    size = pathlib.Path(pak).stat().st_size
    found = {name: [] for name in patterns}
    chunk = 64 * 1024 * 1024
    with pathlib.Path(pak).open('rb') as handle:
        offset = 0
        while offset < size:
            buf = handle.read(chunk)
            if not buf:
                break
            for name, pattern in patterns.items():
                if len(found[name]) >= limit:
                    continue
                start = 0
                while len(found[name]) < limit:
                    index = buf.find(pattern, start)
                    if index < 0:
                        break
                    found[name].append(offset + index)
                    start = index + 1
            offset += len(buf)
    return found


EXE_STRINGS = (b'Oodle', b'oo2core', b'OodleLZ', b'Kraken', b'Mermaid', b'LZNA', b'Zlib',
               b'ZSTD', b'EncryptionKey')
SCAN_LIMIT = 5
PAK_MARKERS = {
    'uasset_magic': b'\xc1\x83\x2a\x9e',
    'DT_GamePlayTagsCards': b'DT_GamePlayTagsCards',
    'operationCost': b'operationCost',
    'OperationCost': b'OperationCost',
    'Kredits': b'Kredits',
    '101st_airborne': b'101st_airborne',
    '175th_infantry_regiment': b'175th_infantry_regiment',
    'DataTable': b'DataTable',
    'AssetRegistry': b'AssetRegistry',
}


def scan_exe(exe):
    data = pathlib.Path(exe).read_bytes()
    counts = {name.decode(): len(re.findall(re.escape(name), data)) for name in EXE_STRINGS}
    hex_ascii = [m.group(0).decode() for m in
                 re.finditer(rb'(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])', data)]
    return {'exe': str(exe), 'bytes': len(data), 'string_hits': counts,
            'ascii_64hex_candidates': hex_ascii}


def parse_manifest(path):
    """解析客户端根目录的明文 UFS 清单（pak 内文件路径）。"""
    lines = pathlib.Path(path).read_text(encoding='utf-8', errors='replace').splitlines()
    entries = [line.split('\t')[0] for line in lines if line.strip()]
    datatables = sorted(e for e in entries if re.search(r'/DT_[^/]*\.uasset$', e))
    stringtables = sorted(e for e in entries if re.search(r'/ST_[^/]*\.uasset$', e))
    data_assets = sorted(e for e in entries if '/Content/Data/' in e and e.endswith('.uasset'))
    return {'manifest': str(path), 'entries': len(entries),
            'datatables': datatables, 'stringtables': stringtables,
            'content_data_uassets': len(data_assets),
            'content_data_uassets_sample': data_assets[:20]}


def printable_strings(blob, minimum=4):
    return [s.decode('utf-8', 'replace') for s in re.findall(rb'[ -~]{%d,}' % minimum, blob)]


def marker_context(pak, markers, span=256, limit=8):
    """在命中点附近抽出可读串（证明"明文里有这些字段名/卡号"，而不只是偏移）。"""
    out = {}
    for name, offsets in markers.items():
        if not offsets:
            continue
        offset = offsets[0]
        blob = read_at(pak, max(0, offset - span), span * 2)
        out[name] = {'first_offset': offset, 'strings': printable_strings(blob)[:limit]}
    return out


def build_evidence(pak, exe=None, manifest=None, full_scan=True):
    started = time.time()
    footer = probe(pak)
    chosen = footer['chosen']
    size = footer['file_size']
    index_offset, index_size = chosen['index_offset'], chosen['index_size']
    index_end = index_offset + index_size
    footer_at = chosen['magic_offset']
    index_blob = read_at(pak, index_offset, index_size)
    gap_size = footer_at - index_end
    gap_blob = read_at(pak, index_end, gap_size)
    before = read_at(pak, max(0, index_offset - 96), 96)
    evidence = {
        'item': 'ITEM-0030', 'task': 'task-24',
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'scope': ('UE5 pak 索引可读性判定与资产定位的**字节级证据**；'
                  '**不代表 ITEM-0030 完成**，最终判定由 Lead 入账'),
        'readonly': '只读客户端：本脚本不改动 KARDS 目录下任何文件',
        'aes_selftest': aes_selftest(),
        'pak': {'file': footer['file'], 'file_size': size, 'file_size_gb': footer['file_size_gb'],
                'footer': {'magic_offset': chosen['magic_offset'],
                           'magic_at_size_minus': chosen['magic_at_size_minus'],
                           'version': chosen['version'],
                           'observed_footer_bytes': chosen['observed_footer_bytes'],
                           'index_offset': index_offset, 'index_size': index_size,
                           'index_hash_footer': chosen['index_hash_footer'],
                           'layouts': chosen['layouts']},
                'checks': footer['checks']},
        'index_region': {
            'offset': index_offset, 'size': index_size,
            'sha1_stored': hashlib.sha1(index_blob).hexdigest(),
            'footer_index_hash': chosen['index_hash_footer'],
            'hash_match': hashlib.sha1(index_blob).hexdigest() == chosen['index_hash_footer'],
            'entropy_bits_per_byte': round(entropy(index_blob), 4),
            'printable_ratio': round(printable_ratio(index_blob), 4),
            'size_mod_16': index_size % 16,
            'duplicate_16B_blocks': duplicate_blocks(index_blob),
            'stdlib_decompress': try_stdlib_decompress(index_blob),
            'first16_hex': index_blob[:16].hex(' '),
        },
        'gap_region': {
            'offset': index_end, 'size': gap_size,
            'entropy_bits_per_byte': round(entropy(gap_blob), 4),
            'note': 'index_end..footer；同样熵≈8 → 索引区（含 full-directory index）整体被变换',
        },
        'bytes_before_index': {
            'ascii': ''.join(chr(b) if 32 <= b < 127 else '.' for b in before),
            'note': 'index_offset 前 64 字节是明文 JSON（.uplugin 尾部）→ 偏移解析正确，'
                    '且 pak 文件数据未加密/未压缩',
        },
    }
    if exe and pathlib.Path(exe).exists():
        evidence['client_binaries'] = scan_exe(exe)
    if manifest and pathlib.Path(manifest).exists():
        evidence['manifest'] = parse_manifest(manifest)
    if full_scan:
        evidence['pak_markers'] = scan_markers(pak, PAK_MARKERS)
        evidence['pak_marker_context'] = marker_context(pak, evidence['pak_markers'])
    # 用 EXE 里的 64hex 候选跑一次 IndexHash 预言机
    oracle = []
    for hexkey in (evidence.get('client_binaries') or {}).get('ascii_64hex_candidates', []):
        try:
            key = bytes.fromhex(hexkey)
        except ValueError:
            continue
        plain = aes256_ecb_decrypt(index_blob, key)
        digest = hashlib.sha1(plain).hexdigest()
        oracle.append({'key_prefix': hexkey[:12] + '…',
                       'sha1_of_decrypted_index': digest,
                       'matches_index_hash': digest == chosen['index_hash_footer']})
    evidence['key_oracle'] = {
        'how': 'sha1(AES-256-ECB-decrypt(index_region)) == footer IndexHash',
        'candidates_tried': oracle,
        'any_match': any(row['matches_index_hash'] for row in oracle),
    }
    evidence['verdict'] = {
        'index_readable_without_external_tools': False,
        'blocked_at': ('索引区被加密（证据指向 UE 的 AES-256-ECB：页脚 IndexHash 是对**明文**'
                       '索引算的哈希，与实际存储字节的 sha1 不符）'),
        'evidence_chain': [
            'sha1(存储索引) != 页脚 IndexHash（03430844… vs bc3364f9…）',
            '索引区熵 8.000 bit/byte、可打印率 0.37、3MB 内无任何路径名',
            'index_size % 16 == 0（AES 分组长度）',
            'stdlib zlib/raw-deflate/lzma/bz2 全部失败',
            'FPakInfo 未注册任何压缩方法名（160 字节全 0）；客户端无 Oodle DLL',
            'index_offset 前 64 字节是明文 JSON → 偏移正确、pak 数据未加密',
            'EXE 内唯 2 个 64hex 候选经 AES+IndexHash 预言机验证均不匹配',
        ],
        'still_possible': [
            '页脚 index_offset/index_size 已被正确解析：一旦拿到密钥即可直接解密索引',
            '明文 Manifest_UFSFiles_Win64.txt 已给出 36,476 个 pak 内文件路径（含 DT_/ST_）',
            'pak 数据区明文，可用"雕刻"方式在无索引时按特征定位资产（本次未展开）',
        ],
        'needed_to_continue': [
            'AES-256 密钥（32 字节）：通常由**运行时内存扫描**工具从 kards-Win64-Shipping.exe '
            '进程内存取得（FModel 的 AES key finder／UE4SS／AESKeyFinder 一类），'
            '或用静态 key-finder 扫描 160MB 的 Shipping.exe',
            '若走运行时扫描：需要运行客户端 + 注入/读取进程内存 → **需 Lead 向所有者申请批准**'
            '（我不下载、不安装任何工具）',
            '替代：所有者若能提供该密钥（或社区已公开的 KARDS pak key），本脚本 try-key 可直接验证',
        ],
    }
    evidence['elapsed_s'] = round(time.time() - started, 1)
    return evidence


def render_markdown(evidence):
    lines = []
    add = lines.append
    add('# UE5 pak 路线报告（ITEM-0030 行为级；task-24）')
    add('')
    add('> 只读客户端目录；**不代表 ITEM-0030 完成**。判定与入账由 Lead 负责。')
    add('')
    add('生成时间：%s' % evidence['generated_at'])
    add('')
    add('## 结论（一句话）')
    add('')
    add('**索引不能自研解开**：%s。' % evidence['verdict']['blocked_at'])
    add('')
    add('## 1. 页脚（FPakInfo）解析')
    add('')
    footer = evidence['pak']['footer']
    add('· magic 唯一出现在 `size-%d`，`version=%d`，'
        '`index_offset=%d`、`index_size=%d`。'
        % (footer['magic_at_size_minus'], footer['version'], footer['index_offset'],
           footer['index_size']))
    add('· **观测页脚 %d 字节**（尾部 160 字节全 0）：stock v11 布局 222 字节'
        '（抵住文件尾=%s），观测布局 204 字节（抵住文件尾=%s）。'
        % (footer['observed_footer_bytes'],
           footer['layouts']['stock_v11(222)']['ends_at_eof'],
           footer['layouts']['observed_204']['ends_at_eof']))
    add('· 因尾部 160 字节全 0，`bEncryptedIndex`／`EncryptionKeyGuid`／`bIndexIsFrozen` '
        '**在任一布局下都读不出非零值**——不得据此声称"索引未加密"。')
    add('')
    add('## 2. 索引区字节级证据')
    add('')
    region = evidence['index_region']
    add('| 指标 | 值 |')
    add('| --- | --- |')
    add('| 索引区间 | `[%d, %d)`（%d 字节） |'
        % (region['offset'], region['offset'] + region['size'], region['size']))
    add('| sha1(存储字节) | `%s` |' % region['sha1_stored'])
    add('| 页脚 IndexHash | `%s` |' % region['footer_index_hash'])
    add('| 两者相等 | **%s** |' % region['hash_match'])
    add('| 熵 | %.4f bit/byte |' % region['entropy_bits_per_byte'])
    add('| 可打印字符率 | %.4f |' % region['printable_ratio'])
    add('| `index_size %% 16` | %d |' % region['size_mod_16'])
    add('| 前 16 字节 | `%s` |' % region['first16_hex'])
    add('| 16 字节重复块 | %d／%d |' % (region['duplicate_16B_blocks']['duplicate_blocks'],
                                        region['duplicate_16B_blocks']['blocks']))
    add('| stdlib 解压 | %s |' % json.dumps(region['stdlib_decompress'], ensure_ascii=False))
    add('')
    add('紧随其后的 %d 字节（到页脚）熵 %.4f → 索引区整体被变换。'
        % (evidence['gap_region']['size'], evidence['gap_region']['entropy_bits_per_byte']))
    add('')
    add('`index_offset` 前 64 字节是明文 JSON：`%s`'
        % evidence['bytes_before_index']['ascii'][-64:])
    add('')
    add('## 3. 密钥预言机（AES-256-ECB + IndexHash）')
    add('')
    add('自检：%s（%s）。' % (evidence['aes_selftest']['pass'], evidence['aes_selftest']['vector']))
    add('')
    add('判定式：`sha1(AES-256-ECB-decrypt(索引区)) == 页脚 IndexHash`。')
    add('')
    if evidence.get('key_oracle', {}).get('candidates_tried'):
        add('| EXE 内 64hex 候选 | sha1(解密结果) | 命中 |')
        add('| --- | --- | --- |')
        for row in evidence['key_oracle']['candidates_tried']:
            add('| `%s` | `%s` | %s |'
                % (row['key_prefix'], row['sha1_of_decrypted_index'][:20],
                   row['matches_index_hash']))
    else:
        add('（未提供 EXE，未跑候选。）')
    add('')
    add('## 4. 不需要索引也能拿到的官方事实')
    add('')
    manifest = evidence.get('manifest')
    if manifest:
        add('· 客户端内明文清单 `%s`：**%d** 个 pak 内文件；'
            '其中 `DT_*.uasset` **%d** 个、`ST_*.uasset` **%d** 个。'
            % (manifest['manifest'], manifest['entries'], len(manifest['datatables']),
               len(manifest['stringtables'])))
        add('')
        add('  DataTable：%s' % '、'.join('`%s`' % path.split('/')[-1]
                                          for path in manifest['datatables']))
        add('')
        add('  StringTable：%s' % '、'.join('`%s`' % path.split('/')[-1]
                                            for path in manifest['stringtables']))
        add('')
    markers = evidence.get('pak_markers')
    if markers:
        add('· pak 数据区（明文）命中（每个模式最多记 %d 处，`×%d` 表示已达上限）：%s'
            % (SCAN_LIMIT, SCAN_LIMIT,
               '、'.join('`%s`×%d' % (name, len(hits))
                         for name, hits in list(markers.items())[:9])))
        add('')
        context = evidence.get('pak_marker_context') or {}
        for name in ('operationCost', 'Kredits', 'DT_GamePlayTagsCards'):
            row = context.get(name)
            if not row:
                continue
            add('  · `%s` @%d 附近的可读串：%s'
                % (name, row['first_offset'],
                   '、'.join('`%s`' % text for text in row['strings'][:6])))
        add('')
        add('  → 说明客户端内确实有卡牌行为字段名（`operationCost`／`costToAdd`／'
            '`heavyArmorValue`／`ActionChangeOperationCost` 等）与卡号，'
            '但**没有索引就拿不到它们的偏移与边界**。')
        add('')
    binaries = evidence.get('client_binaries')
    if binaries:
        add('· `%s`（%d 字节）字符串命中：%s'
            % (binaries['exe'].split('\\')[-1], binaries['bytes'],
               json.dumps(binaries['string_hits'], ensure_ascii=False)))
        add('')
    add('## 5. 卡在哪一步、需要什么')
    add('')
    for row in evidence['verdict']['evidence_chain']:
        add('· %s' % row)
    add('')
    add('**继续所需**：')
    add('')
    for row in evidence['verdict']['needed_to_continue']:
        add('· %s' % row)
    add('')
    add('## 6. 复现')
    add('')
    add('```powershell')
    add('python -X utf8 tools/sim/ue_pak_probe.py "<pak>"                    # 页脚自证')
    add('python -X utf8 tools/sim/ue_pak_extract.py aes-selftest             # AES 自检')
    add('python -X utf8 tools/sim/ue_pak_extract.py evidence "<pak>" `')
    add('    --exe "<Shipping.exe>" --manifest "<Manifest_UFSFiles_Win64.txt>"')
    add('python -X utf8 tools/sim/ue_pak_extract.py try-key "<pak>" --key-hex <64hex>')
    add('python -X utf8 tools/sim/ue_pak_extract.py scan-exe "<Shipping.exe>"')
    add('python -X utf8 tools/sim/ue_pak_extract.py manifest "<Manifest_UFSFiles_Win64.txt>"')
    add('```')
    add('')
    return '\n'.join(lines) + '\n'


def command_evidence(args):
    evidence = build_evidence(args.pak, exe=args.exe, manifest=args.manifest,
                              full_scan=not args.no_scan)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_JSON.write_text(json.dumps(evidence, ensure_ascii=False, indent=2),
                             encoding='utf-8')
    EVIDENCE_MD.write_text(render_markdown(evidence), encoding='utf-8')
    print('索引可自研解开：%s' % evidence['verdict']['index_readable_without_external_tools'])
    print('卡在：%s' % evidence['verdict']['blocked_at'])
    print('AES 自检：%s' % evidence['aes_selftest']['pass'])
    print('索引区：sha1=%s… 页脚 Hash=%s… 相等=%s 熵=%.4f %%16=%d'
          % (evidence['index_region']['sha1_stored'][:8],
             evidence['index_region']['footer_index_hash'][:8],
             evidence['index_region']['hash_match'],
             evidence['index_region']['entropy_bits_per_byte'],
             evidence['index_region']['size_mod_16']))
    if evidence['manifest']:
        print('清单：%d 个文件；DT_=%d、ST_=%d'
              % (evidence['manifest']['entries'], len(evidence['manifest']['datatables']),
                 len(evidence['manifest']['stringtables'])))
    print('已写 %s 与 %s' % (EVIDENCE_JSON.relative_to(ROOT), EVIDENCE_MD.relative_to(ROOT)))
    return 0


def command_try_key(args):
    selftest = aes_selftest()
    if not selftest['pass']:
        print('AES 自检失败，拒绝用本脚本判定密钥')
        return 2
    footer = probe(args.pak)['chosen']
    key = bytes.fromhex(args.key_hex)
    if len(key) != 32:
        print('密钥必须是 32 字节（AES-256），当前 %d 字节' % len(key))
        return 2
    blob = read_at(args.pak, footer['index_offset'], footer['index_size'])
    started = time.time()
    plain = aes256_ecb_decrypt(blob, key)
    digest = hashlib.sha1(plain).hexdigest()
    ok = digest == footer['index_hash_footer']
    print('密钥：%s…（32 字节）' % args.key_hex[:12])
    print('sha1(解密索引) = %s' % digest)
    print('页脚 IndexHash  = %s' % footer['index_hash_footer'])
    print('命中：%s（%.1fs）' % (ok, time.time() - started))
    if ok:
        head = read_at(args.pak, footer['index_offset'], 4096)
        print('初解明文头部：', plain[:64])
    return 0 if ok else 1


def command_scan_exe(args):
    print(json.dumps(scan_exe(args.exe), ensure_ascii=False, indent=2))
    return 0


def command_manifest(args):
    print(json.dumps(parse_manifest(args.manifest), ensure_ascii=False, indent=2))
    return 0


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    p_ev = sub.add_parser('evidence')
    p_ev.add_argument('pak')
    p_ev.add_argument('--exe', default='')
    p_ev.add_argument('--manifest', default='')
    p_ev.add_argument('--no-scan', action='store_true')
    p_ev.set_defaults(func=command_evidence)
    p_key = sub.add_parser('try-key')
    p_key.add_argument('pak')
    p_key.add_argument('--key-hex', required=True)
    p_key.set_defaults(func=command_try_key)
    p_exe = sub.add_parser('scan-exe')
    p_exe.add_argument('exe')
    p_exe.set_defaults(func=command_scan_exe)
    p_man = sub.add_parser('manifest')
    p_man.add_argument('manifest')
    p_man.set_defaults(func=command_manifest)
    p_aes = sub.add_parser('aes-selftest')
    p_aes.set_defaults(func=lambda args: (print(json.dumps(aes_selftest(), ensure_ascii=False,
                                                           indent=2)), 0)[1])
    args = parser.parse_args()
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main())
