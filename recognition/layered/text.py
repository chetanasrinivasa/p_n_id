"""Embedded text of an Autodesk export: strings, reading direction, valve labels and one-to-one number association.

The exporter writes, for each SHX string, a Square annotation with the string and its box, followed by one or more small
boxes at the END of the string. The end box gives the reading direction; the drawn glyph strokes follow the same order as
the annotations, which ties every stroke to its string and gives the string's layer and true ink box.
Nothing is read by OCR here. ocr_check() is a separate, independent read of the same drawn label.
"""
from __future__ import annotations

import re
from collections import Counter

import fitz
import numpy as np

from association.linenumber import parse_valve_label
from recognition import ocr
from replacement.annotations import page_annots

TITLE = 'AutoCAD SHX Text'
NUMBER = re.compile(r'^\d{4}$')
CODE = re.compile(r'^(?:\d+(?:-\d+/\d+)?|\d+/\d+|XX)(?:"|\'\'|”)[A-Z]{2}[0-9X]{4}-?(?:\d{4})?$')
DIR = {'E': np.array([1., 0]), 'W': np.array([-1., 0]), 'N': np.array([0, -1.]), 'S': np.array([0, 1.])}
ROTATE = {'E': 0, 'N': 90, 'W': 180, 'S': 270}      # rotation that makes the string read left to right


def _area(r):
    return max(r[2] - r[0], .5) * max(r[3] - r[1], .5)


def _centre(r):
    return np.array([(r[0] + r[2]) / 2, (r[1] + r[3]) / 2])


def strings(doc, page):
    """One item per drawn string: {'text', 'rect', 'end'}."""
    H, raw = page.rect.height, []
    for a in page_annots(page):
        if (a.info.get('title') or '') != TITLE:
            continue
        v = [float(x) for x in re.findall(r'[-\d.]+', doc.xref_get_key(a.xref, 'Rect')[1])]
        raw.append((a.info.get('content') or '', (min(v[0], v[2]), H - max(v[1], v[3]), max(v[0], v[2]),
                                                  H - min(v[1], v[3]))))
    out, i = [], 0
    while i < len(raw):
        t, r = raw[i]
        box, end, j = list(r), None, i + 1
        while j < len(raw) and raw[j][0] == t and _area(raw[j][1]) < .5 * _area(r):
            q = raw[j][1]
            if q[0] > box[2] + 10 or q[2] < box[0] - 10 or q[1] > box[3] + 10 or q[3] < box[1] - 10:
                break
            end = q
            box = [min(box[0], q[0]), min(box[1], q[1]), max(box[2], q[2]), max(box[3], q[3])]
            j += 1
        out.append({'text': t.strip(), 'rect': tuple(box) if j - i > 2 else r, 'main': r, 'end': end})
        i = j
    return out


def _align(sheet, items, roles=('text', 'frame'), none_cost=.9, margin=2.0):
    """Monotone alignment (Viterbi) of glyph strokes to strings: string index never decreases along the stream."""
    paths = [p for p in sheet.by_role(roles) if max(p.box[2] - p.box[0], p.box[3] - p.box[1]) <= 40]
    for it in items:
        it['strokes'] = []
    if not items or not paths:
        return
    C = np.array([_centre(p.box) for p in paths])
    R = np.array([it['rect'] for it in items])
    n = len(items)
    wide = (R[:, 2] - R[:, 0]) >= (R[:, 3] - R[:, 1])
    f, back, used = np.zeros(n), np.zeros((len(paths), n), np.int16), np.zeros((len(paths), n), bool)
    for t, (x, y) in enumerate(C):
        inside = ((x >= R[:, 0] - margin) & (x <= R[:, 2] + margin + 2) &
                  (y >= R[:, 1] - margin) & (y <= R[:, 3] + margin))
        px = np.abs(x - (R[:, 0] + R[:, 2]) / 2) / np.maximum(R[:, 2] - R[:, 0], 1)
        py = np.abs(y - (R[:, 1] + R[:, 3]) / 2) / np.maximum(R[:, 3] - R[:, 1], 1)
        cost = np.where(inside, .6 * np.where(wide, py, px), 1e6)
        best = np.minimum.accumulate(f)
        arg = np.maximum.accumulate(np.where(f <= best, np.arange(n), 0))
        used[t], back[t] = best + cost < best + none_cost, arg
        f = np.minimum(best + cost, best + none_cost)
    s = int(np.argmin(f))
    for t in range(len(paths) - 1, -1, -1):
        if used[t, s]:
            items[s]['strokes'].insert(0, paths[t])
        s = back[t, s]


def _direction(it):
    """Reading direction from glyph order (>= 3 strokes, clear trend) or the end box."""
    order = end = None
    if len(it['strokes']) >= 3 and len(it['text']) > 1:
        C = np.array([_centre(p.box) for p in it['strokes']])
        k = np.arange(len(C))
        cc = [np.corrcoef(k, C[:, a])[0, 1] if np.ptp(C[:, a]) > .5 else 0 for a in (0, 1)]
        a = int(abs(cc[1]) > abs(cc[0]))
        if abs(cc[a]) >= .8:
            order = (('E', 'W'), ('S', 'N'))[a][int(cc[a] < 0)]
    if it['end'] is not None:
        r = it['main']
        d = _centre(it['end']) - _centre(r)
        q = d / np.array([max(r[2] - r[0], 1), max(r[3] - r[1], 1)])
        a = int(abs(q[1]) > abs(q[0]))
        end = (('E', 'W'), ('S', 'N'))[a][int(d[a] < 0)]
    return order or end, ('glyph order' if order else 'end box' if end else None)


def read(pdf, sheet):
    """All embedded strings of the page with rect, ink box, direction, layer."""
    with fitz.open(pdf) as doc:
        items = strings(doc, doc[sheet.page_no])
    _align(sheet, items)
    for n, it in enumerate(items):
        it['id'] = n
        it['direction'], it['direction_source'] = _direction(it)
        it['layer'] = Counter(p.layer for p in it['strokes']).most_common(1)[0][0] if it['strokes'] else None
        B = np.array([p.box for p in it['strokes']])
        it['ink'] = (*B[:, :2].min(0), *B[:, 2:].max(0)) if len(B) else None
    return items


def inside(items, box, pad=0.):
    """Strings whose centre lies in the box, in reading order (top to bottom)."""
    out = []
    for it in items:
        c = _centre(it['ink'] or it['rect'])
        if box[0] - pad <= c[0] <= box[2] + pad and box[1] - pad <= c[1] <= box[3] + pad:
            out.append((c[1], c[0], it))
    return [x[2] for x in sorted(out, key=lambda x: x[:2])]


# --- valve labels -----------------------------------------------------------------------------------------------

def _down(d):
    return np.array([-d[1], d[0]])      # direction of the next text line (page y runs down)


def labels(items):
    """Labels made of a code line and the number line under it, in the label's own reading direction."""
    out, used = [], set()
    pos = lambda it: _centre(it['ink'] or it['rect'])
    for it in items:
        if not CODE.match(it['text']) or it['direction'] is None:
            continue
        d, best = DIR[it['direction']], None
        for o in items:
            if o['id'] in used or not NUMBER.match(o['text']) or o['direction'] != it['direction']:
                continue
            v = pos(o) - pos(it)
            along, down = float(v @ d), float(v @ _down(d))
            if 4 <= down <= 12 and abs(along) <= 12 and (best is None or abs(down - 8) + abs(along) < best[0]):
                best = (abs(down - 8) + abs(along), o)
        parts = [it] + ([best[1]] if best else [])
        used |= {p['id'] for p in parts}
        p = parse_valve_label([x['text'] for x in parts])
        R = np.array([x['ink'] or x['rect'] for x in parts])
        out.append({'number': p['valve_number'], 'code': p['valve_code'], 'size_in': p['size_in'],
                    'code_type': p['code_type'], 'direction': it['direction'], 'parts': parts,
                    'text': [x['text'] for x in parts], 'box': (*R[:, :2].min(0), *R[:, 2:].max(0))})
    return out


def _local(label, point):
    """Position of a symbol relative to its label, in the label's reading frame: (along, above)."""
    d = DIR[label['direction']]
    v = np.asarray(point, float) - _centre(label['box'])
    return np.array([v @ d, -(v @ _down(d))])


def associate(labs, symbols, radius=14.0, margin=5.0, reach=30.0):
    """One label to one symbol. symbols: [(id, centre)].

    The usual offset between a label and its symbol is measured on the drawing itself (median over mutual nearest pairs
    above the text), not configured. Pairs are then taken closest-first; a label or symbol with a rival within `margin`
    is returned with its rivals and must not be treated as certain."""
    if not labs or not symbols:
        return {}, None
    V = np.array([[_local(l, c) for _, c in symbols] for l in labs])            # (labels, symbols, 2)
    D = np.where(V[..., 1] > 0, np.hypot(V[..., 0], V[..., 1]), 1e3)            # symbol above its text
    mutual = [(i, int(D[i].argmin())) for i in range(len(labs))
              if D[i].min() <= reach and D[:, D[i].argmin()].argmin() == i]
    if not mutual:
        return {}, None
    nominal = np.median([V[i, j] for i, j in mutual], axis=0)
    M = np.hypot(*(V - nominal).transpose(2, 0, 1))
    T, out = M.copy(), {}
    while T.min() <= radius:
        i, j = np.unravel_index(T.argmin(), T.shape)
        rivals = [f'symbol {symbols[q][0]}' for q in range(len(symbols)) if q != j and M[i, q] - M[i, j] < margin]
        rivals += [f"label {labs[q]['text']}" for q in range(len(labs)) if q != i and M[q, j] - M[i, j] < margin]
        out[symbols[j][0]] = {'label': labs[i], 'offset_error': round(float(M[i, j]), 2), 'rivals': rivals}
        T[i, :] = T[:, j] = 1e3
    return out, [round(float(x), 2) for x in nominal]


def nearest(labs, symbols, reach=30.0, clear=1.5):
    """Fallback for fittings, whose labels have no fixed place: label and symbol must be each other's nearest, by the gap
    between their boxes, with the next choice at least `clear` times further. symbols: [(id, box)]."""
    if not labs or not symbols:
        return {}
    A, B = np.array([l['box'] for l in labs], float), np.array([b for _, b in symbols], float)
    gx = np.maximum(np.maximum(A[:, None, 0] - B[None, :, 2], B[None, :, 0] - A[:, None, 2]), 0)
    gy = np.maximum(np.maximum(A[:, None, 1] - B[None, :, 3], B[None, :, 1] - A[:, None, 3]), 0)
    D, out = np.hypot(gx, gy), {}
    for i in range(len(labs)):
        j = int(D[i].argmin())
        if D[i, j] > reach or int(D[:, j].argmin()) != i:
            continue
        lim = clear * max(D[i, j], 2.0)
        rivals = [f'symbol {symbols[q][0]}' for q in range(len(symbols)) if q != j and D[i, q] < lim]
        rivals += [f"label {labs[q]['text']}" for q in range(len(labs)) if q != i and D[q, j] < lim]
        out[symbols[j][0]] = {'label': labs[i], 'offset_error': round(float(D[i, j]), 2), 'rivals': rivals}
    return out


# --- independent check of the drawn label -----------------------------------------------------------------------

def _tesseract(png, psm):
    import subprocess
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / 'n.png'
        f.write_bytes(png)
        return subprocess.run(['tesseract', str(f), 'stdout', '--psm', psm, '-c', 'tessedit_char_whitelist=0123456789'],
                              capture_output=True, text=True, check=True, timeout=12, env=ocr._ENV).stdout.strip()


def ocr_check(pdf, labs, page_no=0, zoom=7, pad=2.0):
    """Read each label's NUMBER as drawn: the page is rendered at the number's own ink box, turned to its reading
    direction, and read with Tesseract restricted to digits. The embedded string is used for the position only, never as
    a hint for the value. Returns one {'read', 'raw'} per label; read is None unless exactly four digits were seen."""
    from concurrent.futures import ThreadPoolExecutor
    import subprocess
    jobs = []
    with fitz.open(pdf) as doc:
        page = doc[page_no]
        for l in labs:
            num = next((p for p in l['parts'] if NUMBER.match(p['text'])), None)
            if num is None:
                jobs.append(None)
                continue
            r = fitz.Rect(num['ink'] or num['rect']) + (-pad, -pad, pad, pad)
            m = fitz.Matrix(zoom, zoom).prerotate(ROTATE[num['direction'] or l['direction']])
            jobs.append(page.get_pixmap(matrix=m, clip=r, alpha=False, annots=False).tobytes('png'))
    try:
        with ThreadPoolExecutor(4) as ex:
            raw = list(ex.map(lambda b: None if b is None else _tesseract(b, '7'), jobs))
    except (FileNotFoundError, subprocess.SubprocessError):
        return [{'read': None, 'raw': None, 'status': 'ocr_unavailable'} for _ in labs]
    return [{'read': t if t and NUMBER.match(t) else None, 'raw': t,
             'status': 'no_number' if t is None else 'read' if NUMBER.match(t) else 'unread'} for t in raw]
