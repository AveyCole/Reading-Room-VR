"""Convert a local Genre/Author/Title collection to Reading Room data.

Run convert with a source folder and a fresh working directory, then pack
with that working directory and the destination. See tools/library/README.md.

  texts.bin    each book's text, zlib: one byte a character in the game's own 8-bit set (see CHARSET), paragraphs
               end in \\n, \\f marks a section break
  covers.bin   each cover 160x240 RGB565, zlib

Text books only for now: PDFs, CBZ and KFX are left out, and so are books that come out of Calibre as little more than
pictures (comics, manga, art books). DRM-locked books are skipped, not unlocked.
"""
import hashlib, json, os, re, struct, subprocess, sys, tempfile, unicodedata, zlib
from concurrent.futures import ThreadPoolExecutor, as_completed

CALIBRE = os.environ.get("CALIBRE_DIR", r"C:\Program Files\Calibre2")
FONTS = os.path.join(CALIBRE, r"app\resources\fonts\liberation")
FORMATS = ['epub', 'azw3', 'mobi', 'azw', 'prc']          # the order to prefer when a book comes in several
COVER_W, COVER_H = 160, 240

# ---------------------------------------------------------------- the game's 8-bit character set
# 32..126 ASCII, 128..135 typographic marks, 161..255 Latin-1; 10 = paragraph end, 12 = section break
EXTRA = {'\u2018': 128, '\u2019': 129, '\u201c': 130, '\u201d': 131, '\u2013': 132, '\u2014': 133, '\u2026': 134, '\u2022': 135,
         '\u201a': 128, '\u201b': 128, '\u2032': 129, '\u201e': 130, '\u201f': 130, '\u2033': 131, '\u2015': 133, '\u2212': 45,
         '\u2010': 45, '\u2011': 45, '\u2012': 132, '\u00a0': 32, '\u2009': 32, '\u200a': 32, '\u2002': 32, '\u2003': 32,
         '\u2007': 32, '\u202f': 32, '\u00ad': None, '\u200b': None, '\u200c': None, '\u200d': None, '\ufeff': None,
         '\u2027': 183, '\u2219': 183, '\u25cf': 135, '\u25aa': 135, '\u2043': 45, '\ufb01': 'fi', '\ufb02': 'fl', '\ufb00': 'ff',
         '\ufb03': 'ffi', '\ufb04': 'ffl', '\u0152': 'OE', '\u0153': 'oe', '\u2122': 'TM', '\u2032': 39}
GLYPHS = list(range(32, 127)) + list(range(128, 136)) + list(range(161, 256))
UNI_OF = {c: chr(c) for c in GLYPHS}
UNI_OF.update({128: '\u2018', 129: '\u2019', 130: '\u201c', 131: '\u201d', 132: '\u2013', 133: '\u2014', 134: '\u2026', 135: '\u2022'})

_cache = {}
def enc_char(ch):
    if ch in _cache: return _cache[ch]
    o = ord(ch)
    if ch in EXTRA:
        v = EXTRA[ch]
        r = b'' if v is None else bytes([v]) if isinstance(v, int) else v.encode('latin-1')
    elif 32 <= o <= 126 or 161 <= o <= 255: r = bytes([o])
    elif o in (9,): r = b' '
    else:
        d = unicodedata.normalize('NFKD', ch)
        r = b''.join(enc_char(x) for x in d if x != ch and unicodedata.category(x)[0] != 'M') if d != ch else b''
        if not r and unicodedata.category(ch)[0] in 'LNS': r = b'?'
    _cache[ch] = r
    return r

def encode(s):
    return b''.join(enc_char(c) for c in s)

def encode_text(raw):
    """Calibre's plain text -> paragraphs (blank-line separated) and section breaks (runs of blank lines)."""
    raw = raw.replace('\r', '')
    out = []
    # keep track of how many blank lines came between paragraphs
    parts = re.split(r'(\n[ \t]*\n(?:[ \t]*\n)*)', raw.strip('\n'))
    for i, p in enumerate(parts):
        if i % 2:   # a gap
            if p.count('\n') >= 4 and out and out[-1] != b'\f': out.append(b'\f')
            continue
        t = ' '.join(p.split())
        if not t: continue
        out.append(encode(t).strip() + b'\n')
    while out and out[-1] == b'\f': out.pop()
    return b''.join(out)

# ---------------------------------------------------------------- finding the books
def has_drm(path):
    ext = path.rsplit('.', 1)[-1].lower()
    try:
        if ext in ('azw3', 'mobi', 'azw', 'prc'):
            with open(path, 'rb') as f:
                d = f.read(82)
                off = struct.unpack('>I', d[78:82])[0]
                f.seek(off); r = f.read(14)
                return struct.unpack('>H', r[12:14])[0] != 0
        if ext == 'epub':
            import zipfile
            z = zipfile.ZipFile(path)
            if 'META-INF/rights.xml' in z.namelist(): return True
            if 'META-INF/encryption.xml' in z.namelist():
                x = z.read('META-INF/encryption.xml').decode('utf-8', 'ignore')
                return 'http://ns.adobe.com/pdf/enc#RC' in x or ('EncryptedData' in x and 'font' not in x.lower())
    except Exception:
        return True
    return False

def find_books(root):
    books = {}
    for dirpath, _, files in os.walk(root):
        rel = os.path.relpath(dirpath, root).split(os.sep)
        if len(rel) < 2: continue
        genre, author = rel[0], rel[1]
        for f in files:
            stem, _, ext = f.rpartition('.')
            ext = ext.lower()
            if ext not in FORMATS: continue
            key = (genre, author, re.sub(r'\s*\[[0-9a-f]{6,}\]$', '', stem).strip().lower())
            books.setdefault(key, []).append(os.path.join(dirpath, f))
    out = []
    for (genre, author, _), paths in sorted(books.items()):
        paths.sort(key=lambda p: (FORMATS.index(p.rsplit('.', 1)[-1].lower()), len(p)))
        ok = [p for p in paths if not has_drm(p)]
        out.append({'genre': genre, 'folderAuthor': author, 'path': ok[0] if ok else paths[0], 'drm': not ok})
    return out

# ---------------------------------------------------------------- converting one
def book_id(path): return hashlib.sha1(os.path.normcase(path).encode('utf-8')).hexdigest()[:16]

def convert_one(b, work):
    bid = book_id(b['path'])
    meta_path = os.path.join(work, bid + '.json')
    if os.path.exists(meta_path): return json.load(open(meta_path, encoding='utf-8'))
    m = dict(b, id=bid)
    if b['drm']:
        m['skip'] = 'drm'
    else:
        with tempfile.TemporaryDirectory() as td:
            cov, txt = os.path.join(td, 'c.jpg'), os.path.join(td, 'o.txt')
            r = subprocess.run([os.path.join(CALIBRE, 'ebook-meta.exe'), b['path'], '--get-cover', cov],
                               capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
            for line in r.stdout.splitlines():
                k, _, v = line.partition(':')
                k = k.strip()
                if k == 'Title': m['title'] = v.strip()
                elif k == 'Author(s)': m['author'] = re.sub(r'\s*\[.*?\]', '', v.strip())
            r = subprocess.run([os.path.join(CALIBRE, 'ebook-convert.exe'), b['path'], txt, '--txt-output-encoding=utf-8',
                                '--newline=unix', '--txt-output-formatting=plain'],
                               capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900)
            if not os.path.exists(txt):
                m['skip'] = 'convert failed: ' + (r.stdout + r.stderr).strip().splitlines()[-1][:200] if (r.stdout + r.stderr).strip() else 'convert failed'
            else:
                text = encode_text(open(txt, encoding='utf-8', errors='replace').read())
                size = os.path.getsize(b['path'])
                m['chars'] = len(text)
                if len(text) < 3000 or (len(text) < 40000 and size > 4_000_000):
                    m['skip'] = 'mostly pictures'
                else:
                    open(os.path.join(work, bid + '.txt.z'), 'wb').write(zlib.compress(text, 9))
                if os.path.exists(cov):
                    try:
                        from PIL import Image
                        im = Image.open(cov).convert('RGB')
                        sm = im.resize((1, 1), Image.BOX).getpixel((0, 0))
                        m['colour'] = '%02x%02x%02x' % sm
                        im = im.resize((COVER_W, COVER_H), Image.LANCZOS)
                        px = bytearray()
                        for (r_, g_, b_) in (im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata()):
                            v = ((r_ >> 3) << 11) | ((g_ >> 2) << 5) | (b_ >> 3)
                            px += struct.pack('<H', v)
                        open(os.path.join(work, bid + '.cov.z'), 'wb').write(zlib.compress(bytes(px), 9))
                    except Exception as e:
                        m['coverError'] = str(e)
    m.setdefault('title', os.path.basename(b['path']).rsplit('.', 1)[0])
    m.setdefault('author', b['folderAuthor'])
    json.dump(m, open(meta_path, 'w', encoding='utf-8'), ensure_ascii=False)
    return m

def cmd_convert(root, work):
    os.makedirs(work, exist_ok=True)
    books = find_books(root)
    print(len(books), 'books,', sum(b['drm'] for b in books), 'locked', flush=True)
    errors = 0
    done = 0
    with ThreadPoolExecutor(10) as ex:
        futs = {ex.submit(convert_one, b, work): b for b in books}
        for f in as_completed(futs):
            done += 1
            try:
                m = f.result()
                if done % 25 == 0 or m.get('skip'): print(done, '/', len(books), m.get('skip', 'ok'), '-', m['title'][:60], flush=True)
            except Exception as e:
                errors += 1
                print(done, '/', len(books), 'ERROR', futs[f]['path'], e, flush=True)
    if errors: raise SystemExit('Conversion failed for one or more books')
    print('== converted', flush=True)

# ---------------------------------------------------------------- packing
PALETTE = ['6b2e2a', '2f4a3a', '233a5c', '5c4326', '3e2f4f', '7a5a2a', '2c2c30', '5e2438', '3d5560', '8a6d4a']

def name_order(a):
    # 'Dodson, Bert' -> 'Bert Dodson' (each of several authors)
    parts = [p.strip() for p in re.split(r'\s*&\s*', a)]
    return ' & '.join((p.split(', ', 1)[1] + ' ' + p.split(', ', 1)[0]) if p.count(', ') == 1 else p for p in parts)

def short(s, n):
    b = encode(s)
    return b[:n]

def cmd_pack(work, out):
    os.makedirs(out, exist_ok=True)
    metas = [json.load(open(os.path.join(work, f), encoding='utf-8')) for f in os.listdir(work) if f.endswith('.json')]
    for m in metas: m['author'] = name_order(m['author'])
    keep = [m for m in metas if not m.get('skip') and os.path.exists(os.path.join(work, m['id'] + '.txt.z'))]
    # one book a title and author (the same book filed under two genres: keep the first)
    seen, books = set(), []
    for m in sorted(keep, key=lambda m: (m['genre'].lower(), m['author'].lower(), m['title'].lower())):
        k = (m['title'].lower().strip(), m['author'].lower().strip())
        if k in seen: continue
        seen.add(k); books.append(m)
    genres = sorted({m['genre'] for m in books}, key=str.lower)
    gi = {g: i for i, g in enumerate(genres)}
    cat = bytearray(b'GFLB') + struct.pack('<III', 1, len(genres), len(books))
    for g in genres:
        e = short(g, 255); cat += bytes([len(e)]) + e
    with open(os.path.join(out, 'texts.bin'), 'wb') as ft, open(os.path.join(out, 'covers.bin'), 'wb') as fc:
        for m in books:
            tz = open(os.path.join(work, m['id'] + '.txt.z'), 'rb').read()
            toff = ft.tell(); ft.write(tz)
            cp = os.path.join(work, m['id'] + '.cov.z')
            if os.path.exists(cp):
                cz = open(cp, 'rb').read(); coff = fc.tell(); fc.write(cz); clen = len(cz)
            else: coff, clen = 0xffffffff, 0
            colour = int(m.get('colour') or PALETTE[int(m['id'][:4], 16) % len(PALETTE)], 16)
            t, a = short(m['title'], 255), short(m['author'], 255)
            cat += struct.pack('<H', gi[m['genre']]) + bytes([len(t)]) + t + bytes([len(a)]) + a
            cat += struct.pack('<IIIIII', m['chars'], toff, len(tz), coff, clen, colour)
            cat += bytes.fromhex(m['id'])[:8]
    open(os.path.join(out, 'catalog.bin'), 'wb').write(cat)
    skipped = {}
    for m in metas:
        if m.get('skip'): skipped.setdefault(m['skip'].split(':')[0], []).append(m['path'])
    with open(os.path.join(out, 'skipped.txt'), 'w', encoding='utf-8') as f:
        for k, v in sorted(skipped.items()):
            f.write('== %s (%d)\n' % (k, len(v)))
            for p in sorted(v): f.write('   ' + p + '\n')
    print(len(books), 'books in', len(genres), 'genres;', {k: len(v) for k, v in skipped.items()}, 'skipped')
    for g in genres: print('  %-28s %d' % (g, sum(1 for m in books if m['genre'] == g)))

# ---------------------------------------------------------------- the fonts
def cmd_font(out):
    from PIL import Image, ImageFont
    specs = [('BODY_S', 'LiberationSerif-Regular.ttf', 18), ('BODY_M', 'LiberationSerif-Regular.ttf', 22),
             ('BODY_L', 'LiberationSerif-Regular.ttf', 27), ('TITLE', 'LiberationSerif-Bold.ttf', 20),
             ('SMALL', 'LiberationSans-Regular.ttf', 14), ('BIG', 'LiberationSerif-Bold.ttf', 34)]
    lines = ['// generated by tools/library/build_library.py font, from Calibre\'s Liberation fonts (SIL OFL 1.1)',
             '// glyphs: the game\'s 8-bit set (ASCII, 128..135 = \u2018 \u2019 \u201c \u201d \u2013 \u2014 \u2026 \u2022, Latin-1)',
             '#pragma once', '#include <stdint.h>',
             'typedef struct { int16_t adv16, x, y; uint8_t w, h; uint32_t off; } BkGlyph;   // adv in 1/16 px; x, y from the pen on the baseline',
             'typedef struct { int size, ascent, line; const BkGlyph *g; const uint8_t *px; } BkFont;   // g[256]', '']
    names = []
    for name, file, size in specs:
        f = ImageFont.truetype(os.path.join(FONTS, file), size)
        asc, desc = f.getmetrics()
        glyphs, data = [], bytearray()
        for c in range(256):
            ch = UNI_OF.get(c) if c in GLYPHS else None
            if ch is None: glyphs.append((0, 0, 0, 0, 0, 0)); continue
            adv = int(round(f.getlength(ch) * 16))
            bb = f.getbbox(ch, anchor='ls')
            if bb[2] <= bb[0] or bb[3] <= bb[1]: glyphs.append((adv, 0, 0, 0, 0, 0)); continue
            w, h = bb[2] - bb[0], bb[3] - bb[1]
            im = Image.new('L', (w, h), 0)
            from PIL import ImageDraw
            ImageDraw.Draw(im).text((-bb[0], -bb[1]), ch, font=f, fill=255, anchor='ls')
            glyphs.append((adv, bb[0], bb[1], w, h, len(data)))
            data += im.tobytes()
        lines.append('static const uint8_t %s_PX[%d] = {' % (name, len(data)))
        for i in range(0, len(data), 40): lines.append('\t' + ','.join(str(x) for x in data[i:i + 40]) + ',')
        lines.append('};')
        lines.append('static const BkGlyph %s_G[256] = {' % name)
        for i in range(0, 256, 4): lines.append('\t' + ' '.join('{%d,%d,%d,%d,%d,%d},' % g for g in glyphs[i:i + 4]))
        lines.append('};')
        lines.append('static const BkFont %s = { %d, %d, %d, %s_G, %s_PX };' % (name, size, asc, int(round((asc + desc) * 1.18)), name, name))
        names.append(name)
    open(out, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
    print('wrote', out, os.path.getsize(out), 'bytes')

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'convert': cmd_convert(sys.argv[2], sys.argv[3])
    elif cmd == 'pack': cmd_pack(sys.argv[2], sys.argv[3])
    elif cmd == 'font': cmd_font(sys.argv[2])
