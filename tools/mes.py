"""Bayonetta (PC) .mes message files.

u32 font offset, u32 count, i32, then count * {u32 index, u32 offset-4, u32 size}, then u16 codes.
font block: u32 metrics, u32 WTB offset, u32 glyphs, glyphs * {u32 id, f32 u0 v0 u1 v1},
metrics: u32 glyphs, u32 72, u32 36, then glyphs * {u32 0, u32 id, f32 w, f32 h, ...}
codes < 0x1000 use the font built into the game, 0x1000+n is glyph n of this file.
"""
import struct
ARGS = {0x8f00: 1, 0x8f01: 2, 0x8010: 1, 0x8071: 1}
PUNCT = {0x152: '?', 0x166: '!'}

def parse(b):
    fo, n, a = struct.unpack_from('<IIi', b); out = []
    for i in range(n):
        ix, o, s = struct.unpack_from('<III', b, 12 + 12 * i); out.append((ix, struct.unpack_from('<%dH' % (s // 2), b, o + 4), s & 1))
    return a, out, b[fo:]

def items(m):
    """split codes into ('c', code) characters and ('x', (op, args...)) controls"""
    i = 0
    while i < len(m):
        c = m[i]
        if c >= 0x8000:
            k = ARGS.get(c, 0); yield 'x', tuple(m[i:i + 1 + k]); i += 1 + k
        else: yield 'c', c; i += 1

def font(f):
    mt, tx, n = struct.unpack_from('<III', f); uv = [struct.unpack_from('<Iffff', f, 12 + 20 * i) for i in range(n)]
    return mt, tx, n, uv
