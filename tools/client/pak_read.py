"""Minimal Unreal Engine .pak reader (version 8+/UE5) to list and extract entries.

Format references: FPakInfo trailer, FPakEntry (with compression blocks), and the
primary index introduced in UE4.26+/UE5. Only reading is implemented here.
"""
import argparse, json, pathlib, struct, sys, zlib

MAGIC = b'\xe1\x12\x6f\x5a'

class Pak:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.data = None
        self.f = None
        self.version = None
        self.index_offset = None
        self.index_size = None
        self.encrypted_index = False
        self.entries = {}

    def open(self):
        self.f = open(self.path, 'rb')
        size = self.path.stat().st_size
        # find the info trailer: magic + version + offsets; scan the last 512 bytes
        probe = min(1024, size)
        self.f.seek(size - probe)
        tail = self.f.read(probe)
        pos = tail.rfind(MAGIC)
        if pos < 0:
            raise SystemExit('pak magic not found')
        self.f.seek(size - probe + pos)
        magic = self.f.read(4)
        self.version = struct.unpack('<i', self.f.read(4))[0]
        self.index_offset = struct.unpack('<q', self.f.read(8))[0]
        self.index_size = struct.unpack('<q', self.f.read(8))[0]
        index_hash = self.f.read(20)
        if self.version >= 4:
            self.encrypted_index = struct.unpack('<b', self.f.read(1))[0] != 0
        if self.version >= 7:
            self.f.read(4)  # compression methods count
            count = struct.unpack('<i', self.f.read(4))[0]
            self.compression = [self.f.read(32).split(b'\0')[0].decode() for _ in range(count)]
        else:
            self.compression = []
        return self

    def _read_index(self):
        self.f.seek(self.index_offset)
        if self.encrypted_index:
            raise SystemExit('encrypted index not supported')
        raw = self.f.read(self.index_size)
        if len(raw) != self.index_size:
            raise SystemExit('short index read')
        # primary index
        magic, version = struct.unpack('<ii', raw[:8])
        if magic != 0x58464950:  # PINX
            raise SystemExit(f'unexpected index magic {magic:#x}')
        offset = 8
        mount = self._fstring(raw, offset); offset = mount[1]
        num = struct.unpack('<i', raw[offset:offset+4])[0]; offset += 4
        offset += 8  # path hash seed
        has_path_hash = struct.unpack('<b', raw[offset:offset+1])[0]; offset += 1
        if version >= 5:
            has_path_hash = struct.unpack('<i', raw[offset:offset+4])[0] != 0; offset += 4
        # path hash index (offset,size,hash) x3
        for _ in range(3):
            val, sz, h = struct.unpack('<qqq', raw[offset:offset+24]); offset += 24
        # full directory index
        dir_off, dir_size, dir_hash = struct.unpack('<qqq', raw[offset:offset+24]); offset += 24
        for _ in range(3):
            val, sz, h = struct.unpack('<qqq', raw[offset:offset+24]); offset += 24
        for _ in range(4):
            val, sz = struct.unpack('<qq', raw[offset:offset+16]); offset += 16
        if version < 5:
            has_path_hash = struct.unpack('<i', raw[offset:offset+4])[0] != 0; offset += 4
        # read the full directory index from the file
        self.f.seek(dir_off)
        di = self.f.read(dir_size)
        n = struct.unpack('<i', di[:4])[0]
        p = 4
        for _ in range(n):
            s = self._fstring(di, p); p = s[1]
            files = struct.unpack('<i', di[p:p+4])[0]; p += 4
            for _ in range(files):
                fs = self._fstring(di, p); p = fs[1]
                entry = self._entry(di, p); p = entry[1]
                self.entries[fs[0]] = entry[0]
        return len(self.entries)

    def _fstring(self, buf, offset):
        n = struct.unpack('<i', buf[offset:offset+4])[0]; offset += 4
        if n < 0:
            chars = -n
            s = buf[offset:offset+chars*2].decode('utf-16-le')
            return s.rstrip('\0'), offset + chars*2
        s = buf[offset:offset+n].decode('utf-8', 'replace')
        return s.rstrip('\0'), offset + n

    def _entry(self, buf, offset):
        start = offset
        o, size, usize = struct.unpack('<qqq', buf[offset:offset+24]); offset += 24
        if self.version >= 3:
            method = struct.unpack('<i', buf[offset:offset+4])[0]; offset += 4
        else:
            method = 0
        if self.version >= 3:
            offset += 20  # sha1
        if self.version >= 4:
            blocks = struct.unpack('<i', buf[offset:offset+4])[0]; offset += 4
            for _ in range(blocks):
                offset += 16  # start,end
        else:
            blocks = 0
        encrypted = False
        if self.version >= 4:
            encrypted = struct.unpack('<b', buf[offset:offset+1])[0] != 0; offset += 1
            offset += 4  # compression block size
        entry = dict(offset=o, size=size, uncompressed=usize, method=method, blocks=blocks, encrypted=encrypted)
        return entry, offset

    def read_entry(self, entry):
        if entry['encrypted']:
            raise SystemExit('encrypted entry not supported')
        self.f.seek(entry['offset'])
        hdr_size = 0
        o, size, usize = struct.unpack('<qqq', self.f.read(24))
        if self.version >= 3:
            struct.unpack('<i', self.f.read(4)); self.f.read(20)
        if self.version >= 4:
            blocks = struct.unpack('<i', self.f.read(4))[0]
            self.f.read(16 * blocks)
            self.f.read(1); self.f.read(4)
            hdr_size = 24 + 4 + 20 + 4 + 16 * blocks + 1 + 4
        else:
            hdr_size = 24 + 4 + 20
        self.f.seek(entry['offset'] + hdr_size)
        payload = self.f.read(entry['size'])
        if entry['method'] == 0:
            return payload
        if self.compression and self.compression[0] == 'Zlib':
            return zlib.decompress(payload)
        if entry['method'] == 1:
            return zlib.decompress(payload)
        raise SystemExit('unsupported compression method ' + str(entry['method']))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pak')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--filter', default='')
    ap.add_argument('--extract', default='')
    ap.add_argument('--out', default='')
    ap.add_argument('--limit', type=int, default=50)
    a = ap.parse_args()
    pk = Pak(a.pak).open()
    print(f"version={pk.version} index_offset={pk.index_offset} index_size={pk.index_size} encrypted_index={pk.encrypted_index} compression={pk.compression}", file=sys.stderr)
    n = pk._read_index()
    print(f"entries={n}", file=sys.stderr)
    if a.list:
        hits = [p for p in sorted(pk.entries) if a.filter.lower() in p.lower()]
        print(f"matched={len(hits)}", file=sys.stderr)
        for i, p in enumerate(hits[:a.limit]):
            e = pk.entries[p]
            print(f"{e['uncompressed']:>10} {e['size']:>10} {p}")
    if a.extract:
        e = pk.entries[a.extract]
        data = pk.read_entry(e)
        out = pathlib.Path(a.out or pathlib.Path(a.extract).name)
        out.write_bytes(data)
        print(f"wrote {out} ({len(data)} bytes)", file=sys.stderr)

if __name__ == '__main__':
    main()
