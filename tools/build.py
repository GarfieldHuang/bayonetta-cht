"""Bayonetta (PC) Traditional Chinese patch builder / installer.

  python tools/build.py --check   "<game dir>"   build in memory, verify, report problems
  python tools/build.py --install "<game dir>"   back up data13.cpk and install
  python tools/build.py --restore "<game dir>"   put the original back
"""
import argparse, collections, os, re, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import cpk, mes, text
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
CPK = os.path.join('data', 'data13.cpk'); BACKUP = CPK + '.zh_backup'
SIZE, BASE, H, CW, CH = 56, 59, 75, 60, 76
NOSTART = set('，。、！？：；）」』》…—,.!?:;)%'); NOEND = set('（「『《(')
HALF = {**{c: 38 for c in '，。、！？：；'}, **{c: 34 for c in '（）「」『』《》'}, ' ': 20, '"': 22, '□': 34, '’': 14, '–': 36, '+': 42, '∞': 58, '→': 59, '×': 44, '%': 48, '*': 30, '・': 30, '·': 24}
BUTTON = 70

def load_tr():
    t = {}; d = os.path.join(HERE, '..', 'translations')
    for f in sorted(os.listdir(d)):
        if f.endswith('.tsv'):
            for l in open(os.path.join(d, f), encoding='utf8'): k, v = l.rstrip('\n').split('\t'); t[k] = space(v)
    return t

def space(s):
    """thin rule: one space between CJK and latin/digits/buttons"""
    c = '[\u4e00-\u9fff]'; a = r"[A-Za-z0-9&]"
    s = re.sub('(%s)(%s)' % (c, a), r'\1 \2', s); s = re.sub('(%s)(%s)' % (a, c), r'\1 \2', s); return re.sub(' {2,}', ' ', s)

class Font:
    """glyph masks: distance of every pixel to the ink, kept at 1x as (fill, body) coverage"""
    def __init__(s, path):
        s.f = ImageFont.truetype(path, SIZE * 4)
        try: s.f.set_variation_by_axes([700])
        except Exception: pass
        s.c = {}
    def width(s, c): return HALF.get(c, 59)
    def get(s, c):
        if c not in s.c:
            w = s.width(c); im = Image.new('L', (w * 4, H * 4)); d = ImageDraw.Draw(im)
            if c == '□': d.rectangle((8, 80, w * 4 - 9, 236), outline=255, width=10)
            elif c != ' ':
                a = s.f.getlength(c); b = d.textbbox((0, 0), c, s.f, anchor='ls')
                x = (w * 4 - a) / 2 if b[2] - b[0] > w * 4 - 16 or c not in HALF else (w * 4 - (b[2] - b[0])) / 2 - b[0]
                d.text((x, BASE * 4), c, 255, s.f, anchor='ls')
            body = im.filter(ImageFilter.MaxFilter(9)); r = lambda q: np.asarray(q.resize((w, H), Image.BOX), dtype=np.float32) / 255
            s.c[c] = (r(im), r(body))
        return s.c[c]

def dxt1(fill, body):
    """two fixed end points: green ink and white edge; index 3 is transparent"""
    h, w = fill.shape; e = np.where(body < .5, 3, np.where(fill > .67, 0, np.where(fill > .33, 2, 1))).astype(np.uint32)
    e = e.reshape(h // 4, 4, w // 4, 4).transpose(0, 2, 1, 3).reshape(-1, 16); bits = (e << (2 * np.arange(16, dtype=np.uint32))).sum(1, dtype=np.uint32)
    out = np.empty((len(bits), 2), np.uint32); out[:, 0] = 0xffff07e0; out[:, 1] = bits; return out.astype('<u4').tobytes()

SIZES = sorted({(w, h) for k in range(6, 12) for w, h in ((1 << k, 1 << k), (1 << k, 2 << k), (2 << k, 1 << k)) if w <= 2048 and h <= 4096 and (w, h) != (64, 64)}, key=lambda s: s[0] * s[1])
room = lambda s: (s[0] // CW) * (s[1] // CH)

def sheets(n):
    """one or two textures with the smallest total area that hold n glyphs"""
    one = [(s,) for s in SIZES if room(s) >= n][:1]; two = [(a, b) for a in SIZES for b in SIZES if room(a) >= room(b) and room(a) + room(b) >= n > room(a)]
    return min(one + two, key=lambda t: (sum(s[0] * s[1] for s in t), len(t)))

def texture(chars, font, size):
    W, HH = size; F = np.zeros((HH, W), np.float32); B = F.copy(); uv = []
    for i, c in enumerate(chars):
        x, y = i % (W // CW) * CW, i // (W // CW) * CH; f, b = font.get(c); w = f.shape[1]; F[y:y + H, x:x + w] = f; B[y:y + H, x:x + w] = b
        uv.append((x / W, y / HH, (x + w) / W, (y + H) / HH, w))
    data = b''; m = 0; f, b = F, B
    while True:
        h, w = max(4, f.shape[0]), max(4, f.shape[1]); pad = lambda q: np.pad(q, ((0, h - q.shape[0]), (0, w - q.shape[1])))
        data += dxt1(pad(f), pad(b)); m += 1
        if min(f.shape) == 1: break
        f, b = [q.reshape(q.shape[0] // 2, 2, q.shape[1] // 2, 2).mean((1, 3)) for q in (f, b)]
    hd = struct.pack('<4s7I44x', b'DDS ', 124, 0xa1007, HH, W, W * HH // 2, 0, m) + struct.pack('<II4s5I', 32, 4, b'DXT1', 0, 0, 0, 0, 0) + struct.pack('<5I', 0x401008, 0, 0, 0, 0)
    assert len(hd) == 128; return hd + data, uv

def pack(a, msgs, chars, font):
    """a complete .mes file; chars are the local glyphs 0x1000.."""
    n = len(msgs); pos = 12 + 12 * n; tab = b''; body = b''
    for ix, m in msgs: s = struct.pack('<%dH' % len(m), *m); tab += struct.pack('<III', ix, pos - 4 + len(body), len(s)); body += s
    v = (pos + len(body) + 4095) // 4096 * 4096; out = (struct.pack('<IIi', v, n, a) + tab + body).ljust(v, b'\0')
    imgs = []; uv = []
    for t, size in enumerate(sheets(len(chars))):
        part = chars[len(uv):len(uv) + room(size)]; dds, u = texture(part, font, size); uv += [((t << 16) | (len(uv) + i), q) for i, q in enumerate(u)]; imgs.append(dds)
    g = len(chars); assert len(uv) == g; mt = 12 + 20 * g
    f = struct.pack('<III', mt, 0, g) + b''.join(struct.pack('<Iffff', i, *u[:4]) for i, u in uv) + struct.pack('<IIII', g, 72, 36, 0) + b''.join(struct.pack('<IffI', i, u[4], H, 0) for i, u in uv)
    tx = (len(f) + 4095) // 4096 * 4096; f = f[:4] + struct.pack('<I', tx) + f[8:]
    # keep the images at the 16 KiB alignment nearly every original file has
    w = bytearray(0x1000); w[:32] = struct.pack('<4s7I', b'WTB', 0, len(imgs), 0x20, 0x40, 0x60, 0, 0)
    for t, d in enumerate(imgs):
        w += bytes(-(v + tx + len(w)) % 0x4000); struct.pack_into('<I', w, 0x20 + 4 * t, len(w)); struct.pack_into('<I', w, 0x40 + 4 * t, len(d)); w += d
    out += f.ljust(tx, b'\0') + bytes(w); return out + bytes(-(len(out) + 52) % 4096)

TOK = re.compile(r"\{([^}]*)\}|([A-Za-z0-9'&+\-/.,!?:;%()*#]+)|(.)", re.S)
class Enc:
    def __init__(s, cw, font): s.cw = cw; s.font = font; s.loc = [' ']; s.ix = {' ': 0x1000}
    def ch(s, c):
        if c in text.CODE and c not in s.ix: return text.CODE[c], s.cw[text.CODE[c]] + 1
        if c not in s.ix: s.ix[c] = 0x1000 + len(s.loc); s.loc.append(c)
        return s.ix[c], s.font.width(c)
    def tokens(s, t):
        r = []
        for m in TOK.finditer(t):
            if m[1] is not None: q = [int(x, 16) for x in m[1].split()]; r.append((q, BUTTON if 0x8050 <= q[0] <= 0x805f else 0, ''))
            else: q = [s.ch(c) for c in m[0]]; r.append(([a for a, b in q], sum(b for a, b in q), m[0]))
        return r

def wrap(toks, limit):
    lines = [[]]; w = 0; i = 0
    while i < len(toks):
        g = [toks[i]]; j = i + 1
        while j < len(toks) and ((toks[j][2] and toks[j][2][0] in NOSTART) or (g[-1][2] and g[-1][2][-1] in NOEND) or (not g[-1][1] and not g[-1][2]) or (not toks[j][1] and toks[j][0] == [0x803f])): g.append(toks[j]); j += 1
        gw = sum(x[1] for x in g)
        if w and w + gw > limit:
            while lines[-1] and lines[-1][-1][2] == ' ': w -= lines[-1].pop()[1]
            lines.append([]); w = 0
            if g[0][2] == ' ': g = g[1:]; gw = sum(x[1] for x in g)
        lines[-1] += g; w += gw; i = j
    return lines
lw = lambda l: sum(t[1] for t in l)

def balance(toks, limit):
    r = wrap(toks, limit)
    if len(r) > 1 and lw(r[-1]) < 180:
        for lim in range(int(limit) - 30, int(limit) // 2, -30):
            q = wrap(toks, lim)
            if len(q) > len(r): break
            if lw(q[-1]) > lw(r[-1]): r = q
            if lw(r[-1]) >= 180: break
    return r

def layout(t, enc, limit, rows):
    """keep the translator's line breaks when they fit, otherwise refill the text"""
    a = [q for p in t.split('|') for q in balance(enc.tokens(p), limit)]
    if len(a) > rows and '|' in t:
        j = re.sub(r'(?<=[A-Za-z0-9])\|(?=[A-Za-z0-9])', ' ', t).replace('|', ''); b = balance(enc.tokens(j), limit)
        if len(b) < len(a): a = b
    return a

def owidth(m, loc, cw, lw_):
    """line widths of an original message piece"""
    r = [0]
    for k, x in mes.items(m):
        if k == 'c': r[-1] += lw_[x - 0x1000] if x >= 0x1000 else cw[x] + 1
        elif x[0] == 0x8000: r.append(0)
        elif 0x8050 <= x[0] <= 0x805f: r[-1] += BUTTON
    return r

def convert(name, b, tr, cw, font, rep):
    a, ms, fb = mes.parse(b); mt, tx, n, uv = mes.font(fb); loc = text.kinds(fb); lwid = [struct.unpack_from('<f', fb, mt + 20 + 16 * i)[0] for i in range(n)]
    ev = os.path.basename(name).startswith('ev') or 'ev' in name.split('/')[-1]; enc = Enc(cw, font); out = []; done = 0
    pieces = [(ix, m, text.segments(m, loc)) for ix, m, _ in ms]
    fw = max([max(owidth(m[s:e], loc, cw, lwid)) for ix, m, sg in pieces for s, e, t in sg] or [0])
    rec = lambda q: [enc.ch(loc[c - 0x1000])[0] if 0x1000 <= c < 0x8000 else c for c in q]
    def raw(q):  # re-encode local glyph numbers, never touching control arguments
        r = []
        for k, x in mes.items(q): r += rec([x]) if k == 'c' else list(x)
        return r
    for ix, m, sg in pieces:
        o = []; p = 0
        for s, e, t in sg:
            pre, c, suf = text.core(t); z = tr.get(text.key(c)); o += raw(m[p:s]); p = e
            if z is None:
                if re.search('[A-Za-z]{2}', re.sub(r'\{[^}]*\}', '', c)): rep['untranslated'][name.split('/')[-1]] += 1
                o += raw(m[s:e]); continue
            own = owidth(m[s:e], loc, cw, lwid); rows = len([1 for x in c.split('|')])
            tries = [(1500, 2)] if ev else [(max(own), rows), (fw, rows), (fw * 1.08, rows)]
            for lim, rw in tries:
                L = layout(z, enc, lim, rw)
                if len(L) <= rw: break
            else: rep['too long'][name.split('/')[-1] + ':%d %d>%d ' % (ix, len(L), rw) + z] += 1
            o += [0x8000] * pre.count('|')
            for i, l in enumerate(L):
                if i: o.append(0x8000)
                for q in l: o += q[0]
            o += [0x8000] * suf.count('|'); done += 1
        o += raw(m[p:]); out.append((ix, o))
    return pack(a, out, enc.loc, font), done, len(enc.loc)

def verify(old, new, name):
    """same messages, same timing and same controls apart from line breaks; all glyph numbers valid"""
    a, x, _ = mes.parse(old); b, y, fb = mes.parse(new); n = mes.font(fb)[2]; assert a == b and len(x) == len(y), name
    f = lambda m: collections.Counter(q for k, q in mes.items(m) if k == 'x' and q[0] != 0x8000)
    for (i, m, _), (j, q, _) in zip(x, y):
        assert i == j and f(m) == f(q), (name, i, f(m) - f(q), f(q) - f(m)); assert all(c < 0x1000 + n for k, c in mes.items(q) if k == 'c'), (name, i)

def start(*a):
    global G
    G = (Font(a[0]),) + a[1:]

def work(a):
    k, e = a; font, tr, cw, src = G; rep = collections.defaultdict(collections.Counter); old = cpk.read(src, e)
    x, d, gl = convert(k, old, tr, cw, font, rep)
    if d: verify(old, x, k)
    return k, x if d else b'', d, gl, dict(rep)

def main():
    ap = argparse.ArgumentParser(); g = ap.add_mutually_exclusive_group(required=True)
    for o in ('check', 'install', 'restore'): g.add_argument('--' + o, metavar='GAME')
    ap.add_argument('--font'); ap.add_argument('--dump', help='also write the new files to this folder'); a = ap.parse_args(); game = a.check or a.install or a.restore
    live, bak = os.path.join(game, CPK), os.path.join(game, BACKUP)
    if a.restore:
        if not os.path.exists(bak): sys.exit('no backup found')
        os.replace(bak, live); return print('restored')
    src = bak if os.path.exists(bak) else live; t0 = time.time(); tr = load_tr()
    path = next((f for f in (a.font, 'C:/Windows/Fonts/NotoSerifTC-VF.ttf', 'C:/Windows/Fonts/msjhbd.ttc') if f and os.path.exists(f)), None) or sys.exit('no Chinese font found, use --font')
    es = {e[0]: e for e in cpk.entries(src)}
    fb = mes.parse(cpk.read(src, es['mess/jp/common.mes']))[2]; mt, _, n, _ = mes.font(fb); cw = [struct.unpack_from('<f', fb, mt + 20 + 16 * i)[0] for i in range(n)]
    rep = collections.defaultdict(collections.Counter); new = {}; seg = 0; big = (0, '')
    todo = sorted((k for k in es if k.startswith(('mess/us/', 'mess/en/'))), key=lambda k: -es[k][2])
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1), initializer=start, initargs=(path, tr, cw, src)) as ex:
        for k, x, d, gl, rp in ex.map(work, [(k, es[k]) for k in todo], chunksize=4):
            for r in rp: rep[r].update(rp[r])
            if d: new[k] = x; seg += d; big = max(big, (gl, k))
    print('files', len(new), 'pieces', seg, 'bytes', sum(map(len, new.values())), 'most glyphs', big, 'largest', max((len(v), k) for k, v in new.items()), '%.1fs' % (time.time() - t0))
    for r in rep: print(r, sum(rep[r].values())); [print('   ', x, c) for x, c in list(rep[r].items())[:80]]
    if a.dump:
        for k, v in new.items(): p = os.path.join(a.dump, k); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(v)
    if a.install:
        tmp = live + '.zhtmp'; cpk.replace(src, tmp, new)
        now = {e[0]: e for e in cpk.entries(tmp)}; assert now.keys() == es.keys()
        for k, e in es.items(): assert (cpk.read(tmp, now[k]) == new[k]) if k in new else now[k] == e, k
        if src == live: os.replace(live, bak)
        os.replace(tmp, live); print('installed', os.path.getsize(live), '%.1fs' % (time.time() - t0))

if __name__ == '__main__': main()
