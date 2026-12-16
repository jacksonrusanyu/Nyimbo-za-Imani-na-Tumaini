"""Builds index.html from YOUR Word file (lyrics + arrangement) and the original book's chords.

    python build_web.py                      (uses ../Nyimbo_za_Tumaini_na_Imani.docx)
    python build_web.py "D:/path/other.docx"  (any other Word file with the same styles)

Needs only Python 3 (no extra packages).
 - Lyrics, order of verses/choruses, labels, notes: taken exactly from the Word file.
 - Guitar chords: taken from songs_lyrics_data.json (extracted from the printed book) and placed on your lines
   by matching the words. Lines that do not exist in the book get no chords.
Writes: index.html (the web app) and songs_web.json (the data it contains), and prints a short report.
"""
import json, os, re, sys, zipfile, unicodedata, difflib
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
DOCX = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'Nyimbo_za_Tumaini_na_Imani.docx')
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'

# ---------------------------------------------------------------- read the Word file
def read_docx(path):
    z = zipfile.ZipFile(path)
    doc = ET.fromstring(z.read('word/document.xml'))
    fmt = {}                                   # numId -> (start, lvlText, numFmt) for level 0
    if 'word/numbering.xml' in z.namelist():
        num = ET.fromstring(z.read('word/numbering.xml'))
        absn = {}
        for a in num.findall(W + 'abstractNum'):
            lv = a.find(W + 'lvl')
            if lv is None: continue
            st = lv.find(W + 'start'); tx = lv.find(W + 'lvlText'); nf = lv.find(W + 'numFmt')
            absn[a.get(W + 'abstractNumId')] = (int(st.get(W + 'val')) if st is not None else 1,
                                                tx.get(W + 'val') if tx is not None else '%1.',
                                                nf.get(W + 'val') if nf is not None else 'decimal')
        for n in num.findall(W + 'num'):
            a = absn.get(n.find(W + 'abstractNumId').get(W + 'val'))
            if a: fmt[n.get(W + 'numId')] = a
    count = {}
    paras = []
    for p in doc.find(W + 'body'):
        if p.tag != W + 'p': continue
        ppr = p.find(W + 'pPr'); style = None; numlabel = None
        if ppr is not None:
            s = ppr.find(W + 'pStyle'); style = s.get(W + 'val') if s is not None else None
            npr = ppr.find(W + 'numPr')
            if npr is not None and npr.find(W + 'numId') is not None:
                nid = npr.find(W + 'numId').get(W + 'val')
                if nid in fmt and fmt[nid][2] == 'decimal':          # Word continues a list's numbering across the file
                    count[nid] = count.get(nid, fmt[nid][0] - 1) + 1
                    numlabel = str(count[nid])
        out = []
        for el in p.iter():
            if el.tag == W + 't': out.append(el.text or '')
            elif el.tag == W + 'tab': out.append('\t')
            elif el.tag in (W + 'br', W + 'cr'): out.append('\n')
        paras.append({'style': style, 'num': numlabel, 'text': ''.join(out)})
    return paras

# ---------------------------------------------------------------- turn paragraphs into songs
KIND = {'Verse': 'v', 'Chorus': 'c', 'ListParagraph': 'c', 'ChorusLabel': 'l', 'SongNote': 'n', None: 'v'}
def to_songs(paras):
    songs = []; cur = None
    for p in paras:
        t = p['text'].replace('\u00a0', ' ')
        if p['style'] == 'SongTitle':
            m = re.match(r'^\s*(\d+)\s*\.?\s*(.+?)\s*$', t)
            if not m: continue
            cur = {'n': int(m.group(1)), 't': m.group(2), 'st': None, 'b': []}; songs.append(cur); continue
        if cur is None: continue                                   # front matter / contents
        if p['style'] == 'SongSubtitle':
            if t.strip(): cur['st'] = t.strip()
            continue
        lines = [l.rstrip() for l in t.split('\n')]
        while lines and not lines[-1].strip(): lines.pop()
        while lines and not lines[0].strip(): lines.pop(0)
        if not lines: continue
        kind = KIND.get(p['style'], 'v')
        num = p['num']
        ind = len(lines[0]) - len(lines[0].lstrip('\t'))
        lines[0] = lines[0].lstrip('\t ')
        m = re.match(r'^(\d{1,2})\.[\t ]*(?=\S)', lines[0])
        if m and not num and kind in ('v', 'c', 'l'):
            num = m.group(1); lines[0] = lines[0][m.end():]; ind = 0
        lines = [lines[0]] + [l.lstrip('\t') for l in lines[1:]]
        if kind == 'l' and (len(t.strip()) > 30 or '\n' in t.strip()): kind = 'v'   # long "label" text is lyrics
        if kind == 'v' and not num and len(lines) == 1 and re.match(r'^(Kiitikio|Refrain|Chorus)\b[^\n]{0,20}:\s*$', lines[0], re.I):
            kind = 'l'
        blk = {'k': kind, 'ln': lines}
        if num: blk['num'] = num
        if ind and kind != 'n': blk['ind'] = min(ind, 3)
        if kind == 'c' and re.search(r'(\u2026|\.\.\.)\s*$', lines[-1]): blk['rep'] = 1   # few words + ... = repeat the chorus
        cur['b'].append(blk)
    return songs

# ---------------------------------------------------------------- chords from the book
def letters(s):
    out, idx = [], []
    for i, ch in enumerate(s):
        for L in unicodedata.normalize('NFKD', ch.lower()):
            if 'a' <= L <= 'z': out.append(L); idx.append(i)
    return ''.join(out), idx

def book_lines(book_song):
    res = []
    for sec in book_song['sections']:
        chs = sec.get('chords') or [[] for _ in sec['lines']]
        for line, ch in zip(sec['lines'], chs):
            lt, _ = letters(line)
            anchors = []
            for c in ch or []:
                normal = c[2] or c[1]
                if normal: anchors.append((len(letters(line[:c[0]])[0]), normal))
            res.append((lt, anchors))
    return res

def place_chords(text, blines):
    """Find the book line(s) that best match this line and carry their chords over, letter by letter."""
    u, idx = letters(text)
    m = len(u)
    if m < 3 or not blines: return []
    best = None
    for i in range(len(blines)):
        win, anc = '', []
        for j in range(i, min(i + 3, len(blines))):
            off = len(win); win += blines[j][0]; anc += [(k + off, c) for k, c in blines[j][1]]
            if len(win) > 2.5 * m + 12: break
            sm = difflib.SequenceMatcher(None, u, win, autojunk=False)
            blocks = sm.get_matching_blocks()
            cov = sum(b.size for b in blocks) / m
            score = (round(cov, 3), sm.ratio())
            if best is None or score > best[0]: best = (score, blocks, list(anc))
    if not best or best[0][0] < 0.72: return []
    out = []
    for k, chord in best[2]:
        for a, b, size in best[1]:
            if size and b <= k < b + size or (size and k == b + size and a + size == m):
                ku = a + (k - b)
                pos = idx[ku] if ku < m else len(text)
                if not out or out[-1] != [pos, chord]: out.append([pos, chord])
                break
    out.sort(key=lambda x: x[0])
    return out

def main():
    paras = read_docx(DOCX)
    songs = to_songs(paras)
    book = {s['num']: s for s in json.load(open(os.path.join(HERE, 'songs_lyrics_data.json'), encoding='utf-8'))}
    total = withc = 0
    for s in songs:
        bs = book.get(s['n'])
        s['capo'] = bs.get('capo') if bs else None
        bl = book_lines(bs) if bs else []
        for blk in s['b']:
            if blk['k'] in ('n', 'l'): continue
            chs = [place_chords(l, bl) for l in blk['ln']]
            total += len(blk['ln']); withc += sum(1 for c in chs if c)
            if any(chs): blk['ch'] = chs
    # Music tracks shown under the song title:
    #   'beat' = music without words (sing along), 'sung' = the song already sung in Swahili.
    #   audio_sw.json: Swahili recordings kept in WEB/audio/ (made by _tools/add_swahili_mp3s.py)
    #   audio.json:    English instrumental tracks (streamed from the English songbook site) - used only
    #                  when there is no Swahili beat for that song.
    def jload(name):
        p = os.path.join(HERE, name)
        return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else []
    sw_tracks, en_beats = {}, {a['n']: a for a in jload('audio.json')}
    for a in jload('audio_sw.json'):
        sw_tracks.setdefault(a['n'], {})[a['kind']] = a['file']
    for s in songs:
        tr = []
        sw = sw_tracks.get(s['n'], {})
        if 'beat' in sw: tr.append({'k': 'beat', 'u': sw['beat']})
        elif s['n'] in en_beats:                     # English instrumental: local copy if made by _tools/add_english_beats.py
            loc = f"audio/{s['n']}-beat-en.mp3"
            tr.append({'k': 'beat', 'u': loc if os.path.exists(os.path.join(HERE, loc)) else en_beats[s['n']]['url']})
        if 'sung' in sw: tr.append({'k': 'sung', 'u': sw['sung']})
        if tr: s['tr'] = tr
    nums = [s['n'] for s in songs]
    dup = sorted(set(n for n in nums if nums.count(n) > 1))
    json.dump(songs, open(os.path.join(HERE, 'songs_web.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    data = json.dumps(songs, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    tpl = open(os.path.join(HERE, 'template.html'), encoding='utf-8').read()
    open(os.path.join(HERE, 'index.html'), 'w', encoding='utf-8').write(tpl.replace('/*__DATA__*/[]', data))
    print('index.html written:', len(songs), 'songs from', os.path.basename(DOCX))
    print('lyric lines with chords:', withc, 'of', total)
    print('songs with music:', sum(1 for s in songs if any(t['k'] == 'beat' for t in s.get('tr', []))),
          '| songs sung in Swahili:', sum(1 for s in songs if any(t['k'] == 'sung' for t in s.get('tr', []))))
    if dup: print('WARNING - song numbers used twice in the Word file:', dup)
    missing = [n for n in range(1, max(nums) + 1) if n not in nums]
    if missing: print('Note - numbers not found in the Word file:', missing)

if __name__ == '__main__':
    main()
