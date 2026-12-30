"""CRI CPK archive reader (TOC based) with CRILAYLA decompression."""
import struct

def _decrypt(b):
    m = 0x655f; out = bytearray(len(b))
    for i, c in enumerate(b):
        out[i] = c ^ (m & 255); m = (m * 0x4115) & 0xffffffff
    return bytes(out)

FMT = {0: '>B', 1: '>b', 2: '>H', 3: '>h', 4: '>I', 5: '>i', 6: '>Q', 7: '>q', 8: '>f', 9: '>d', 10: 'str', 11: 'data'}

def utf(b):
    """parse one @UTF table into a list of dicts"""
    if b[:4] != b'@UTF': b = _decrypt(b)
    assert b[:4] == b'@UTF', b[:16]
    _, ver, rows, strs, data, name, ncol, rlen, nrow = struct.unpack('>IHHIIIHHI', b[4:32])
    b = b[8:]
    def s(o):
        o += strs; return b[o:b.index(b'\0', o)].decode('utf8', 'replace')
    def val(t, p):
        f = FMT[t]
        if f == 'str': return s(struct.unpack_from('>I', b, p)[0]), p + 4
        if f == 'data':
            o, n = struct.unpack_from('>II', b, p); return b[data + o:data + o + n], p + 8
        return struct.unpack_from(f, b, p)[0], p + struct.calcsize(f)
    cols = []; p = 24
    for _ in range(ncol):
        fl = b[p]; nm = s(struct.unpack_from('>I', b, p + 1)[0]) if fl & 0x10 else ''; p += 5 if fl & 0x10 else 1
        d = None
        if fl & 0x20: d, p = val(fl & 15, p)
        cols.append((nm, fl, d))
    out = []
    for r in range(nrow):
        p = rows + r * rlen; row = {}
        for nm, fl, d in cols:
            if fl & 0x40: row[nm], p = val(fl & 15, p)
            else: row[nm] = d
        out.append(row)
    return out

def chunk(f, off):
    f.seek(off); h = f.read(16); n = struct.unpack('<Q', h[8:16])[0]; return h[:4], f.read(n)

def header(f):
    t, b = chunk(f, 0); assert t == b'CPK '; return utf(b)[0]

def entries(path):
    """[(name, absolute offset, stored size, real size, id)]"""
    with open(path, 'rb') as f:
        h = header(f); to = h.get('TocOffset'); co = h.get('ContentOffset') or 0
        if not to: return []
        t, b = chunk(f, to); assert t == b'TOC '
        base = min(to, co) if co else to
        return [((r['DirName'] + '/' if r.get('DirName') else '') + r['FileName'], base + r['FileOffset'], r['FileSize'], r['ExtractSize'], r.get('ID')) for r in utf(b)]

def layla(b):
    if b[:8] != b'CRILAYLA': return b
    un, hoff = struct.unpack('<II', b[8:16]); src = b[16:16 + hoff]
    out = bytearray(un); pos = un - 1; ip = hoff - 1; pool = 0; left = 0
    def bits(n):
        nonlocal ip, pool, left
        while left < n: pool = (pool << 8) | src[ip]; ip -= 1; left += 8
        left -= n; r = (pool >> left) & ((1 << n) - 1); pool &= (1 << left) - 1; return r
    while pos >= 0:
        if bits(1):
            q = pos + bits(13) + 3; n = 3; full = True
            for w in (2, 3, 5):
                x = bits(w); n += x
                if x != (1 << w) - 1: full = False; break
            if full:
                while True:
                    x = bits(8); n += x
                    if x != 255: break
            for _ in range(n):
                out[pos] = out[q]; pos -= 1; q -= 1
        else: out[pos] = bits(8); pos -= 1
    return b[16 + hoff:16 + hoff + 256] + bytes(out)

def read(path, e):
    with open(path, 'rb') as f: f.seek(e[1]); return layla(f.read(e[2]))

def replace(src, dst, files, align=2048):
    """copy an archive, append new versions of some files (stored) and point the TOC at them"""
    import shutil
    shutil.copyfile(src, dst)
    with open(dst, 'r+b') as f:
        h = header(f); to = h['TocOffset']; base = min(to, h['ContentOffset']); _, raw = chunk(f, to); enc = raw[:4] != b'@UTF'; b = bytearray(_decrypt(raw) if enc else raw)
        rows = struct.unpack_from('>H', b, 10)[0]; rlen, nrow = struct.unpack_from('>HI', b, 26); ncol = struct.unpack_from('>H', b, 24)[0]; rows += 8
        # column positions inside a row
        strs = struct.unpack_from('>I', b, 12)[0] + 8; p = 32; off = {}; x = 0
        size = {k: 8 if k in (6, 7, 9, 11) else 4 if k in (4, 5, 8, 10) else 2 if k in (2, 3) else 1 for k in range(12)}
        for _ in range(ncol):
            fl = b[p]; o = strs + struct.unpack_from('>I', b, p + 1)[0]; nm = bytes(b[o:b.index(b'\0', o)]).decode(); p += 5
            if fl & 0x20: p += size[fl & 15]
            if fl & 0x40: off[nm] = (x, fl & 15); x += size[fl & 15]
        assert x == rlen
        table = utf(bytes(b)); assert len(table) == nrow; left = dict(files)
        def put(r, nm, v): o, t = off[nm]; struct.pack_into(FMT[t], b, rows + r * rlen + o, v)
        for r, row in enumerate(table):
            n = (row['DirName'] + '/' if row.get('DirName') else '') + row['FileName']
            if n not in left: continue
            d = left.pop(n); f.seek(0, 2); e = f.tell(); f.write(bytes(-e % align)); e = f.tell(); f.write(d)
            put(r, 'FileOffset', e - base); put(r, 'FileSize', len(d)); put(r, 'ExtractSize', len(d))
        assert not left, list(left)[:3]
        f.seek(0, 2); f.write(bytes(-f.tell() % align)); f.seek(to + 16); f.write(_decrypt(bytes(b)) if enc else bytes(b))
