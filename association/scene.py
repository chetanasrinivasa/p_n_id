"""Drawing -> Scene: pipe geometry, leaders, connectors, equipment and text, read from the PDF itself.

Geometry comes from the content-stream interpreter (replacement.contentstream), whose layer attribution
is correct for these exports (PyMuPDF get_drawings() misattributes marked content that spans q/Q).
Text comes from the drawing's embedded text: the "AutoCAD SHX Text" annotations that Autodesk exports
carry the string and its box for every SHX text item, plus ordinary page text. OCR is used only as an
independent cross-check of line tags (ocr_line_tag); it never replaces or corrects the embedded text.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import fitz
import numpy as np

from replacement import contentstream as cs
from replacement.annotations import page_annots
from recognition.ocr import tag_regions

from .linenumber import parse_valve_label
from .network import Scene

CONFIG = Path(__file__).with_name('config.json')
VALVE_TYPES = ('butterfly', 'ball', 'globe', 'gate')


def load_config(path=None):
    return json.loads(Path(path or CONFIG).read_text())


def _segments(obj):
    for sp in obj.subpaths:
        for a, b in zip(sp[:-1], sp[1:]):
            yield (float(a[0]), float(a[1])), (float(b[0]), float(b[1]))


def page_texts(page):
    """Embedded text items with boxes. SHX annotations are de-duplicated: the exporter also emits a
    small fragment box per item; the largest box per string and location is kept."""
    items = []
    for a in page_annots(page):
        t = (a.info.get('content') or '').strip()
        if t:
            r = a.rect
            items.append({'text': t, 'rect': (r.x0, r.y0, r.x1, r.y1), 'source': 'pdf_shx_text_annotation'})
    keep = []
    for it in sorted(items, key=lambda i: -(i['rect'][2] - i['rect'][0]) * (i['rect'][3] - i['rect'][1])):
        r = it['rect']
        area = (r[2] - r[0]) * (r[3] - r[1])
        if any(k['text'] == it['text'] and area <= 0.1 * (k['rect'][2] - k['rect'][0]) * (k['rect'][3] - k['rect'][1])
               and r[0] >= k['rect'][0] - 6 and r[2] <= k['rect'][2] + 6
               and r[1] >= k['rect'][1] - 6 and r[3] <= k['rect'][3] + 6 for k in keep):
            continue   # exporter fragment box of a string already kept
        keep.append(it)
    for w in page.get_text('words'):
        keep.append({'text': w[4], 'rect': tuple(w[:4]), 'source': 'pdf_text'})
    for it in keep:
        x0, y0, x1, y1 = it['rect']
        it['vertical'] = (y1 - y0) > 1.5 * (x1 - x0) and len(it['text']) > 2
    return keep


def valve_label(texts, center, orientation):
    """Valve label pieces from embedded text in the same regions the P2A OCR reads."""
    rects, _ = tag_regions(center, orientation)
    if not rects:
        return parse_valve_label([])
    x0 = min(r.x0 for r in rects) - 2
    y0 = min(r.y0 for r in rects) - 2
    x1 = max(r.x1 for r in rects) + 2
    y1 = max(r.y1 for r in rects) + 2
    parts = []
    for t in texts:
        cx, cy = (t['rect'][0] + t['rect'][2]) / 2, (t['rect'][1] + t['rect'][3]) / 2
        if x0 <= cx <= x1 and y0 <= cy <= y1:
            parts.append(t)
    parts.sort(key=lambda t: (t['rect'][1], t['rect'][0]) if orientation == 'horizontal'
               else (t['rect'][0], -t['rect'][3]))
    out = parse_valve_label([t['text'] for t in parts])
    out['source'] = 'pdf_shx_text_annotation'
    return out


def chain_polylines(lines, tol=0.6):
    """Join polylines that share endpoints (leaders are often exported as separate pieces)."""
    lines = [list(l) for l in lines if len(l) >= 2]
    changed = True
    while changed:
        changed = False
        for i in range(len(lines)):
            for j in range(i + 1, len(lines)):
                a, b = lines[i], lines[j]
                close = lambda p, q: abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol
                if close(a[-1], b[0]):
                    merged = a + b[1:]
                elif close(a[-1], b[-1]):
                    merged = a + b[::-1][1:]
                elif close(a[0], b[-1]):
                    merged = b + a[1:]
                elif close(a[0], b[0]):
                    merged = b[::-1] + a[1:]
                else:
                    continue
                lines[i] = merged
                del lines[j]
                changed = True
                break
            if changed:
                break
    return lines


def build_scene(path, detections, cfg=None, page_no=0):
    """Scene for one page. `detections` are P2A generalized-detector candidates (pipeline.detect)."""
    cfg = cfg or load_config()
    L = cfg['layers']
    with fitz.open(path) as doc:
        page = doc[page_no]
        names = cs.oc_layers(doc, page)
        objs = [o for o in cs.page_paths(doc, page) if not o.clip]
        texts = page_texts(page)
    pipes, leaders, connectors, equipment, instruments, arrows = [], [], [], [], [], []
    for o in objs:
        layer = names.get(o.oc, '')
        if o.filled and layer in L.get('flow_arrows', ()):
            x0, y0, x1, y1 = o.bbox()
            if max(x1 - x0, y1 - y0) <= 20:
                arrows += [[(float(p[0]), float(p[1])) for p in sp] for sp in o.subpaths if len(sp) >= 3]
            continue
        if o.stroked and layer in L['process'] + L['process_conditional']:
            for a, b in _segments(o):
                pipes.append({'p0': a, 'p1': b, 'layer': layer, 'conditional': layer in L['process_conditional']})
        elif layer in L['leaders'] and o.stroked:
            leaders += [[(float(p[0]), float(p[1])) for p in sp] for sp in o.subpaths if len(sp) >= 2]
        elif layer in L['off_page_connectors']:
            for sp in o.subpaths:
                if len(sp) >= 3:
                    connectors.append({'polygon': [(float(p[0]), float(p[1])) for p in sp]})
        elif layer in L['equipment']:
            equipment += [(*a, *b) for a, b in _segments(o)]
        elif layer in L['instruments']:
            instruments += [(*a, *b) for a, b in _segments(o)]
    leaders = chain_polylines(leaders)
    for c in connectors:
        xs, ys = zip(*c['polygon'])
        c['bbox'] = (min(xs), min(ys), max(xs), max(ys))
        c['texts'] = [t['text'] for t in texts if c['bbox'][0] <= (t['rect'][0] + t['rect'][2]) / 2 <= c['bbox'][2]
                      and c['bbox'][1] <= (t['rect'][1] + t['rect'][3]) / 2 <= c['bbox'][3]]
    valves = []
    for d in detections:
        if d.get('page', 0) != page_no or d['recognition_status'] not in ('classified', 'ambiguous'):
            continue
        if d['type'] not in VALVE_TYPES or len(d.get('ports') or []) != 2:
            continue
        valves.append({'id': d['id'], 'type': d['type'], 'status': d['recognition_status'],
                       'center': tuple(d['center']), 'orientation': d['orientation'],
                       'ports': [(p['x'], p['y']) for p in d['ports']],
                       'ports_connected': [p['connected'] for p in d['ports']],
                       'valve_number_ocr': d.get('valve_number'),
                       'label': valve_label(texts, d['center'], d['orientation'])})
    return Scene(pipes, texts, leaders, connectors, np.array(equipment, float).reshape(-1, 4),
                 np.array(instruments, float).reshape(-1, 4), valves, arrows)


_ENV = {**os.environ, 'OMP_THREAD_LIMIT': '1'}


def ocr_line_tag(page, rect, vertical, zoom=6):
    """Independent OCR read of a line-tag box (raw text only, kept separate; never used to correct)."""
    # the SHX annotation box is narrower than the drawn string: extend at the text's end
    r = fitz.Rect(rect) + ((-2, -14, 2, 2) if vertical else (-2, -2, 14, 2))
    rot = 90 if vertical else 0
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom).prerotate(rot), clip=r & page.rect, alpha=False)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'tag.png'
            pix.save(f)
            raw = subprocess.run(['tesseract', str(f), 'stdout', '--psm', '7'], capture_output=True, text=True,
                                 check=True, timeout=12, env=_ENV).stdout.strip()
        return {'method': 'tesseract psm7', 'raw': raw, 'status': 'read' if raw else 'empty'}
    except (FileNotFoundError, subprocess.SubprocessError) as e:
        return {'method': 'tesseract psm7', 'raw': None, 'status': f'ocr_unavailable: {type(e).__name__}'}


def ocr_compare(embedded, raw_ocr):
    """Agreement of OCR with the embedded text, for reporting only: exact after unifying spaces, dashes and
    quote glyphs, plus a similarity ratio. The OCR text is never used to change a value."""
    import difflib
    if not raw_ocr:
        return None
    norm = lambda s: (re.sub(r'\s+', '', s).replace("''", '"').replace('”', '"').replace('“', '"').replace('°', '"')
                      .replace('—', '-').replace('–', '-').replace('--', '-').upper())
    a, b = norm(embedded), norm(raw_ocr)
    return {'exact': a == b, 'similarity': round(difflib.SequenceMatcher(None, a, b).ratio(), 3)}
