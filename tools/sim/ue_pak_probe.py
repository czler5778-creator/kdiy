"""UE pak 页脚（FPakInfo）只读探针 —— **修正版**（ITEM-0030／task-24）。

## 为什么重写第一版

第一版只做了两件事：读尾部 512 字节 → `rfind` 取**最后一个** magic，然后按**朴素 v11 布局**
解析：

    Magic(4) Version(4) IndexOffset(8) IndexSize(8) IndexHash(20)
    bEncryptedIndex(1) EncryptionKeyGuid(16) CompressionMethods[5][32](160) bIndexIsFrozen(1)
    → 页脚共 222 字节

实测本 pak 的页脚**只有 204 字节**（`magic + 4 + 8 + 8 + 20 = 44`，其后 **160 字节全为 0**）。
204 = 44 + 160，与朴素 222 相差 **18** —— 正好是 `bEncryptedIndex(1) + EncryptionKeyGuid(16)
+ bIndexIsFrozen(1)`。于是第一版读到的 `bEncryptedIndex`/GUID 都是**错位**读数（落在方法名
全零区里），不能当作"索引未加密"的证据。

## 本脚本的判定方式（字段自证，不靠猜）

1. 尾部窗口内**枚举所有** magic 候选（16 进制同一值也报小端偏移）；
2. 对每个候选做三种校验：
   · `version` 落在 1..20；
   · `0 < index_offset`、`0 < index_size`、`index_offset + index_size <= filesize`；
   · **页脚必须正好抵住文件尾**：`magic_offset + footer_size(version) == filesize`
     （这是最强的自证；stock v11 = 222 字节）；
3. 打印"观测页脚长度"（`filesize - magic_offset`）与各布局的差值，并**明确标注哪些字段
   无法区分**（本 pak 里 160 字节全 0，`bEncryptedIndex`/GUID/`bIndexIsFrozen` 的值在
   任何一种布局下都读不出非零值——不得据此声称"未加密"）。

结论以 `index_hash` 与实际索引区 sha1 是否相等、以及索引区熵值来判定（见
`tools/sim/ue_pak_extract.py evidence`）。

用法：
    python -X utf8 tools/sim/ue_pak_probe.py "E:\\...\\kards-Windows.pak"
    python -X utf8 tools/sim/ue_pak_probe.py <pak> --window 8192 --json <out.json>
"""
import argparse
import json
import pathlib
import struct

MAGIC = 0x5A6F12E1
MAGIC_BYTES = struct.pack('<I', MAGIC)

# stock 布局的固定部分：magic..hash = 44 字节
FIXED_PREFIX = 4 + 4 + 8 + 8 + 20
# 布局候选：(名称, 额外字节, 说明)
LAYOUTS = (
    ('stock_v11(222)', 1 + 16 + 5 * 32 + 1,
     'Magic/Version/IndexOffset/IndexSize/Hash/bEncryptedIndex/Guid/5×32方法名/bIndexIsFrozen'),
    ('observed_204', 5 * 32,
     'Magic/Version/IndexOffset/IndexSize/Hash/5×32方法名（无 enc/Guid/frozen）'),
    ('no_methods_61', 1 + 16,
     'Magic/Version/IndexOffset/IndexSize/Hash/bEncryptedIndex/Guid'),
)


def footer_size(extra):
    return FIXED_PREFIX + extra


def read_at(path, offset, length):
    with pathlib.Path(path).open('rb') as handle:
        handle.seek(offset)
        return handle.read(length)


def find_magic_candidates(tail, tail_abs_offset):
    """尾部窗口内所有 magic 出现位置（绝对偏移）。"""
    out = []
    start = 0
    while True:
        index = tail.find(MAGIC_BYTES, start)
        if index < 0:
            return out
        out.append(tail_abs_offset + index)
        start = index + 1


def parse_candidate(path, magic_offset, filesize):
    """按 stock 布局在 magic_offset 处逐字段解析，并给出各布局的自证结果。"""
    raw = read_at(path, magic_offset, footer_size(5 * 32 + 18))
    version = struct.unpack_from('<i', raw, 4)[0]
    index_offset, index_size = struct.unpack_from('<qq', raw, 8)
    index_hash = raw[24:44].hex()
    observed_footer = filesize - magic_offset
    layouts = {}
    for name, extra, note in LAYOUTS:
        expected = footer_size(extra)
        layouts[name] = {'footer_size': expected, 'note': note,
                         'ends_at_eof': magic_offset + expected == filesize,
                         'delta_vs_observed': expected - observed_footer}
    # 各字段按 stock 偏移读；本 pak 的尾部 160 字节全 0，故 enc/guid/frozen 一律读 0，不可当结论
    stock = {
        'bEncryptedIndex_raw': raw[44] if len(raw) > 44 else None,
        'guid_raw': raw[45:61].hex() if len(raw) > 61 else None,
        'method_names': [raw[61 + i * 32:61 + (i + 1) * 32].split(b'\x00', 1)[0]
                         .decode('ascii', 'replace') for i in range(5)],
        'bIndexIsFrozen_raw': raw[221] if len(raw) > 221 else None,
    }
    at_eof = next((name for name, row in layouts.items() if row['ends_at_eof']), None)
    return {
        'magic_offset': magic_offset, 'magic_at_size_minus': filesize - magic_offset,
        'version': version, 'index_offset': index_offset, 'index_size': index_size,
        'index_end': index_offset + index_size,
        'index_within_file': 0 < index_offset and 0 < index_size
        and index_offset + index_size <= filesize,
        'index_hash_footer': index_hash,
        'observed_footer_bytes': observed_footer,
        'layouts': layouts,
        'layout_ends_at_eof': at_eof,
        'stock_field_reads': stock,
        'stock_field_reads_are_conclusive': False,
        'why_inconclusive': ('尾部 160 字节全为 0：在任一布局下 bEncryptedIndex／GUID／'
                             'bIndexIsFrozen 都读不出非零值，不能据字段值判断是否加密'),
        'version_sane': 1 <= version <= 20,
    }


def probe(path, window=8192):
    path = pathlib.Path(path)
    filesize = path.stat().st_size
    tail_len = min(window, filesize)
    tail = read_at(path, filesize - tail_len, tail_len)
    candidates = find_magic_candidates(tail, filesize - tail_len)
    parsed = [parse_candidate(path, offset, filesize) for offset in candidates]
    return {
        'file': str(path), 'file_size': filesize,
        'file_size_gb': round(filesize / 1024 ** 3, 3),
        'window_bytes': tail_len,
        'magic_byte_pattern': MAGIC_BYTES.hex(),
        'magic_candidates': candidates,
        'magic_candidate_count': len(candidates),
        'parsed': parsed,
        'chosen': parsed[-1] if parsed else None,
        'checks': {
            'magic_unique_in_window': len(candidates) == 1,
            'version_is_11': bool(parsed) and parsed[-1]['version'] == 11,
            'index_within_file': bool(parsed) and parsed[-1]['index_within_file'],
            'stock_v11_ends_at_eof': bool(parsed)
            and parsed[-1]['layouts']['stock_v11(222)']['ends_at_eof'],
            'observed_layout_ends_at_eof': bool(parsed)
            and parsed[-1]['layouts']['observed_204']['ends_at_eof'],
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('pak')
    parser.add_argument('--window', type=int, default=8192)
    parser.add_argument('--json', default='')
    args = parser.parse_args()
    result = probe(args.pak, args.window)
    print('文件：%s（%d 字节，%.3f GiB）'
          % (result['file'], result['file_size'], result['file_size_gb']))
    print('magic 候选（尾部 %d 字节内）：%s' % (result['window_bytes'],
                                              result['magic_candidates']))
    for row in result['parsed']:
        print()
        print('候选 magic @ %d（size-%d）：version=%s index_offset=%s index_size=%s'
              % (row['magic_offset'], row['magic_at_size_minus'], row['version'],
                 row['index_offset'], row['index_size']))
        print('  索引区间 [%d, %d)，落在文件内=%s'
              % (row['index_offset'], row['index_end'], row['index_within_file']))
        print('  页脚观测长度 = %d 字节；布局自证：' % row['observed_footer_bytes'])
        for name, lay in row['layouts'].items():
            print('    %-16s 期望 %3d 字节，抵住文件尾=%s（与观测差 %+d）'
                  % (name, lay['footer_size'], lay['ends_at_eof'], lay['delta_vs_observed']))
        print('  按 stock 偏移读到的字段值：enc=%s guid=%s method_names=%s frozen=%s'
              % (row['stock_field_reads']['bEncryptedIndex_raw'],
                 row['stock_field_reads']['guid_raw'],
                 row['stock_field_reads']['method_names'],
                 row['stock_field_reads']['bIndexIsFrozen_raw']))
        print('  ⚠ 这些字段值**不可作结论**：%s' % row['why_inconclusive'])
    print()
    print('自检：', json.dumps(result['checks'], ensure_ascii=False))
    print()
    print('→ 下一步用 tools/sim/ue_pak_extract.py evidence 判定"索引能不能自研解开"'
          '（sha1 对比 IndexHash + 熵 + 解压尝试）。')
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                           encoding='utf-8')
        print('已写', args.json)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
