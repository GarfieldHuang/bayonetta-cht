"""codes <-> readable text.  '|' is a line break, {..} a control code, everything else a character."""
import io, struct, hashlib
import mes
CH = {0x150: '#', 0x151: '&', 0x152: "'", 0x153: '(', 0x154: ')', 0x155: '*', 0x156: ',', 0x157: '-', 0x158: '.', 0x159: '/', 0x164: ':', 0x165: ';',
      0x166: '?', 0x181: '[', 0x183: ']', 0x185: '_', 0x1a5: '¡', 0x1a6: '!', 0x1a7: '¿', 0x1d4: 'Ç', 0x1d8: 'Ñ', 0x1e2: 'ç', 0x1e6: 'ñ', 0x51: ' ', 0x1f2: ' '}
CH.update({0x15a + i: str(i) for i in range(10)})
CH.update({0x167 + i: chr(65 + i) for i in range(26)}); CH.update({0x187 + i: chr(97 + i) for i in range(26)})
for a, s in ((0x1a8, 'ÁÉÍÓÚÝÀÈÌÒÙÂÊÎÔÛÄËÏÖÜŸáéíóúýàèìòùâêîôûäëïöüÿ'),): CH.update({a + i: c for i, c in enumerate(s)})
CODE = {c: i for i, c in reversed(list(CH.items())) if c != ' '}
SPLIT = (0x8002, 0x8f00, 0x8f01, 0x8f02)

def kinds(fb):
    """what the glyphs stored in an original western file are, judged from their ink"""
    from PIL import Image
    mt, tx, n, uv = mes.font(fb); w = fb[tx:]; T = []
    nt, po, ps = struct.unpack_from('<3I', w, 8); r = []
    for i in range(nt):
        o, s = struct.unpack_from('<I', w, po + 4 * i)[0], struct.unpack_from('<I', w, ps + 4 * i)[0]
        T.append(Image.open(io.BytesIO(w[o:o + s])).convert('RGBA'))
    for g, u0, v0, u1, v1 in uv:
        im = T[g >> 16]; q = im.crop((round(u0 * im.width), round(v0 * im.height), round(u1 * im.width), round(v1 * im.height))).split()[3]
        x = q.getbbox()
        if not x: r.append(' '); continue
        bw, bh = x[2] - x[0], x[3] - x[1]; px = q.load(); mid = px[(x[0] + x[2]) // 2, (x[1] + x[3]) // 2]
        cx = sum(px[i, (x[1] + x[3]) // 2] > 0 for i in range(x[0], x[2])) / bw
        if bh < 12 and bw > 40 and cx < .9: c = '…'
        elif bh < 12: c = '–'
        elif bh < 24 and bw < 12: c = '’'
        elif bw < 24 and bh < 26: c = '"'
        elif bw > 55: c = '→'
        elif not mid: c = '□'
        elif px[x[0], x[1]] > 0 : c = '□'
        elif bh > bw * .85: c = '+'
        else: c = '∞'
        r.append(c)
    return r

def segments(m, loc):
    """[(first code index, last code index, text)] for the pieces of one message"""
    out = []; cur = ''; st = i = 0
    def end(e):
        nonlocal cur
        if cur.strip(' |'): out.append((st, e, cur))
        cur = ''
    for k, x in mes.items(m):
        if k == 'c': cur += loc[x - 0x1000] if x >= 0x1000 else CH.get(x, '<%x>' % x); i += 1; continue
        if x[0] in SPLIT: end(i); i += len(x); st = i; continue
        cur += '|' if x[0] == 0x8000 else '{' + ' '.join('%x' % v for v in x) + '}'; i += len(x)
    end(i); return out

def core(t):
    """strip blanks and line breaks around the text: (prefix, text, suffix)"""
    a = len(t) - len(t.lstrip(' |')); b = len(t.rstrip(' |')); return t[:a], t[a:b], t[b:]

def key(t): return hashlib.md5(t.encode('utf8')).hexdigest()[:10]
