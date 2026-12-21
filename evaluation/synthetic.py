"""Synthetic robustness dataset built from the legend reference symbols.

Each legend symbol's geometry (as extracted by recognition.library) is placed
on complete synthetic drawing regions under controlled transformations:
rotation, scale, mirroring, anisotropic squeeze, stroke width, with
pipes connected to the ports and clutter (crossing pipes, neighbouring valves,
stroked-text fragments, instrument bubbles). Negatives (legend check / plug,
reducers, flange pairs, actuated bodies, bubbles on lines) are mixed in.

Results are SYNTHETIC: they measure invariance of the method to the listed
transformations, not accuracy on real drawings. The generator reuses the same
legend geometry the classifier was built from, so shape variation that real
CAD blocks show (e.g. compact variants with different internal proportions)
is not represented except through the aspect transform.

Usage:  python -m evaluation.synthetic [--out evaluation/results] [--pdf-dir DIR] [--seed 7]
"""
from __future__ import annotations

import argparse
import itertools
import json
import tempfile
import time
from pathlib import Path

import fitz
import numpy as np

from recognition import library as libmod, pipeline
from recognition.candidates import Frame

VALVES = ('butterfly', 'ball', 'globe', 'gate')
CELL = 150.0
COLS, ROWS = 10, 7
PAGE = fitz.Rect(0, 0, COLS * CELL + 60, ROWS * CELL + 60)


def _symbol_geometry(sym):
    """Canonical segments/fills of a legend symbol without its legend pipe stubs."""
    S = sym.segments
    x0, x1 = S[:, 0], S[:, 2]
    stub = (np.sign(x0) == np.sign(x1)) & (np.minimum(abs(x0), abs(x1)) >= .49) & (np.maximum(abs(x0), abs(x1)) > .55)
    return S[~stub], list(sym.fills)


def _frame(center, angle_deg, width, height, mirror=None):
    a = np.radians(angle_deg)
    u = np.array([np.cos(a), np.sin(a)])
    n = np.array([-u[1], u[0]])
    if mirror == 'across':   # mirror about the pipe axis
        n = -n
    return Frame(np.asarray(center, float), u, n, width, height, np.zeros((2, 4)))


class Canvas:
    def __init__(self, page, width):
        self.page, self.width = page, width

    def seg(self, a, b, width=None):
        self.page.draw_line(fitz.Point(*a), fitz.Point(*b), color=(0, 0, 0), width=width or self.width)

    def fill(self, pts):
        self.page.draw_polyline([fitz.Point(*p) for p in pts], color=None, fill=(0, 0, 0), closePath=True)

    def circle(self, c, r, width=None):
        self.page.draw_circle(fitz.Point(*c), r, color=(0, 0, 0), width=width or self.width)


def _place(cv, segs, fills, fr):
    for s in segs:
        a, b = fr.to_page(np.array([s[:2], s[2:]]))
        cv.seg(a, b)
    for f in fills:
        cv.fill(fr.to_page(f))


def _pipes(cv, fr, length):
    p0, p1 = fr.ports()
    cv.seg(p0, p0 - fr.u * length)
    cv.seg(p1, p1 + fr.u * length)


def _negative(cv, kind, fr, lib, geo):
    """Draw a negative / lookalike in frame fr. Returns nothing; GT class is 'negative:<kind>'."""
    if kind in ('check', 'plug'):
        _place(cv, *geo[kind], fr)
    elif kind == 'reducer':   # unequal end strokes joined by tapered sides
        a, b = .5, .28
        pts = fr.to_page(np.array([[-.5, -a], [.5, -b], [.5, b], [-.5, a], [-.5, -a]]))
        for p, q in zip(pts[:-1], pts[1:]):
            cv.seg(p, q)
    elif kind == 'flange_pair':   # two equal parallel bars with the pipe running through
        for x in (-.5, .5):
            p, q = fr.to_page(np.array([[x, -.5], [x, .5]]))
            cv.seg(p, q)
        p, q = fr.to_page(np.array([[-.5, 0], [.5, 0]]))
        cv.seg(p, q)
    elif kind == 'actuated':   # butterfly body with stem and actuator box
        _place(cv, *geo['globe'], fr)
        p, q = fr.to_page(np.array([[0, 0], [0, -1.6]]))
        cv.seg(p, q)
        box = fr.to_page(np.array([[-.35, -1.6], [.35, -1.6], [.35, -2.3], [-.35, -2.3], [-.35, -1.6]]))
        for p, q in zip(box[:-1], box[1:]):
            cv.seg(p, q)
    elif kind == 'bubble_on_line':   # instrument bubble sitting on a pipe
        cv.circle(fr.center, .55 * fr.width)
        p, q = fr.to_page(np.array([[-.55, 0], [.55, 0]]))
        cv.seg(p, q)


def _clutter(cv, fr, rng, kind):
    if kind == 'crossing_pipe':   # perpendicular pipe passing 0.25-0.5 W beyond a port end
        off = rng.choice([-1, 1]) * rng.uniform(.75, 1.0)
        p, q = fr.to_page(np.array([[off, -3.0], [off, 3.0]]))
        cv.seg(p, q)
    elif kind == 'pipe_through_body':   # stress case: unrelated line drawn across the symbol body
        off = rng.uniform(-.3, .3)
        p, q = fr.to_page(np.array([[off, -3.0], [off, 3.0]]))
        cv.seg(p, q)
    elif kind == 'text_strokes':   # stroked-text fragments under the symbol, as CAD exports them
        base = fr.to_page(np.array([[-.7, 1.1]]))[0]
        for i in range(5):
            x = base + fr.u * i * .3 * fr.width
            cv.seg(x, x + fr.n * .45 * fr.height, width=cv.width * .6)
            cv.seg(x, x + fr.u * .2 * fr.width, width=cv.width * .6)
    elif kind == 'neighbour_valve':
        pass   # handled by the scene builder (second valve sharing the pipe)
    elif kind == 'bubble_nearby':
        c = fr.to_page(np.array([[0, -2.6]]))[0]
        cv.circle(c, .6 * fr.width)
        cv.seg(c + fr.n * .6 * fr.width, fr.to_page(np.array([[0, -.75]]))[0])


def conditions():
    rot = [0, 90, 180, 270, 30, 45, 135]
    scale = [0.6, 1.0, 1.5, 2.0]
    mirror = [None, 'across', 'along']
    aspect = ['legend', 'squeezed']
    stroke = [0.25, 0.7]
    clutter = [None, 'crossing_pipe', 'text_strokes', 'neighbour_valve', 'bubble_nearby', 'pipe_through_body']
    return rot, scale, mirror, aspect, stroke, clutter


def build(lib, pdf_path, seed=7):
    """Write the synthetic PDF and return its ground truth."""
    rng = np.random.default_rng(seed)
    geo = {s.type: _symbol_geometry(s) for s in lib.symbols}
    rot, scale, mirror, aspect, stroke, clutter = conditions()
    items = []
    # positives: every valve x rotation x scale, with mirror/aspect/stroke/clutter cycled deterministically
    for k, (cls, r, s) in enumerate(itertools.product(VALVES, rot, scale)):
        items.append({'class': cls, 'rotation': r, 'scale': s, 'mirror': mirror[k % 3], 'aspect': aspect[(k // 3) % 2],
                      'stroke': stroke[k % 2], 'clutter': clutter[k % 6]})
    for k, (kind, r) in enumerate(itertools.product(
            ('check', 'plug', 'reducer', 'flange_pair', 'actuated', 'bubble_on_line'), (0, 90, 45))):
        items.append({'class': f'negative:{kind}', 'rotation': r, 'scale': (1.0, 1.5)[k % 2], 'mirror': None,
                      'aspect': 'legend', 'stroke': .5, 'clutter': None})
    order = rng.permutation(len(items))
    per_page = COLS * ROWS
    doc = fitz.open()
    gt = []
    for pi in range(0, len(items), per_page):
        page = doc.new_page(width=PAGE.width, height=PAGE.height)
        for slot, idx in enumerate(order[pi:pi + per_page]):
            it = dict(items[idx])
            cv = Canvas(page, it['stroke'])
            cx = 30 + (slot % COLS + .5) * CELL + rng.uniform(-8, 8)
            cy = 30 + (slot // COLS + .5) * CELL + rng.uniform(-8, 8)
            base = lib.by_type.get(it['class'].split(':')[-1], lib.by_type['ball'])
            W = base.frame.width * it['scale']
            # 'squeezed': anisotropic scaling to the compact-block ratio 2.0. Harder than the real compact blocks,
            # which keep circles round: here a ball's circle becomes an ellipse.
            H = base.frame.height * it['scale'] * (base.frame.ratio / 2.0 if it['aspect'] == 'squeezed' else 1)
            angle = it['rotation'] + rng.uniform(-.3, .3) * (it['rotation'] % 90 != 0)
            fr = _frame((cx, cy), angle, W, H, 'across' if it['mirror'] == 'across' else None)
            if it['mirror'] == 'along':   # mirror across the symbol's own normal: swap port ends
                fr.u = -fr.u
            if it['class'].startswith('negative:'):
                _negative(cv, it['class'].split(':')[1], fr, lib, geo)
            else:
                _place(cv, *geo[it['class']], fr)
            _pipes(cv, fr, length=min(2.2 * W, CELL * .42))
            if it['clutter'] == 'neighbour_valve':   # second ball valve on the same pipe, 1.6 W away
                nb = _frame(fr.center + fr.u * 1.6 * W, angle, W, H)
                _place(cv, *geo['ball'], nb)
                gt.append({'page': len(doc) - 1, 'center': [float(nb.center[0]), float(nb.center[1])],
                           'class': 'ball', 'rotation': it['rotation'], 'scale': it['scale'], 'mirror': None,
                           'aspect': it['aspect'], 'stroke': it['stroke'], 'clutter': 'neighbour_of_other',
                           'port_spacing': W})
            elif it['clutter']:
                _clutter(cv, fr, rng, it['clutter'])
            gt.append({'page': len(doc) - 1, 'center': [cx, cy], **it, 'port_spacing': W})
    doc.set_metadata({'title': 'SYNTHETIC test drawing (legend symbols, P2A robustness)'})
    doc.save(pdf_path)
    return gt


def evaluate(gt, result):
    """Match detections to synthetic ground truth (tolerance 0.25 x port spacing)."""
    dets = result['candidates']
    used, rows = set(), []
    for g in gt:
        best, bd = None, 1e9
        for i, d in enumerate(dets):
            if d['page'] != g['page'] or i in used:
                continue
            dist = np.hypot(d['center'][0] - g['center'][0], d['center'][1] - g['center'][1])
            if dist < bd:
                best, bd = i, dist
        hit = best is not None and bd <= .25 * g['port_spacing']
        if hit:
            used.add(best)
        d = dets[best] if hit else None
        rows.append({**g, 'detected': hit, 'status': d['recognition_status'] if d else 'missed',
                     'predicted': d['type'] if d else None, 'score': d['match_score'] if d else None,
                     'template_best': d['template_best'] if d else None,
                     'template_status': d['template_status'] if d else None})
    extra = [d for i, d in enumerate(dets) if i not in used and d['recognition_status'] in ('classified', 'ambiguous')]
    return rows, extra


def summarize(rows, extra):
    pos = [r for r in rows if not r['class'].startswith('negative:')]
    neg = [r for r in rows if r['class'].startswith('negative:')]

    def block(rs):
        n = len(rs)
        rs = list(rs)
        correct = sum(r['status'] == 'classified' and r['predicted'] == r['class'] for r in rs)
        wrong = sum(r['status'] == 'classified' and r['predicted'] != r['class'] for r in rs)
        amb = sum(r['status'] == 'ambiguous' for r in rs)
        det = int(sum(r['detected'] for r in rs))
        return {'n': n, 'candidate_found': det, 'classified_correct': correct, 'classified_wrong': wrong,
                'ambiguous': amb, 'unknown_or_rejected': det - correct - wrong - amb, 'missed': n - det,
                'correct_rate': round(correct / n, 3) if n else None}

    out = {'positives': block(pos), 'by_class': {c: block([r for r in pos if r['class'] == c]) for c in VALVES}}
    for key in ('rotation', 'scale', 'mirror', 'aspect', 'stroke', 'clutter'):
        vals = sorted({str(r[key]) for r in pos})
        out[f'by_{key}'] = {v: block([r for r in pos if str(r[key]) == v]) for v in vals}
    out['negatives'] = {
        k: {'n': len(rs), 'classified_as_valve': sum(r['status'] == 'classified' for r in rs),
            'ambiguous': sum(r['status'] == 'ambiguous' for r in rs),
            'rejected_or_unknown': sum(r['status'] in ('rejected_lookalike', 'unknown', 'missed') for r in rs),
            'outcomes': sorted({f"{r['status']}:{r['predicted']}" for r in rs})}
        for k, rs in itertools.groupby(sorted(neg, key=lambda r: r['class']), key=lambda r: r['class'])
        for rs in [list(rs)]}
    tmpl = [r for r in pos if r['template_status'] is not None]
    out['template_only'] = {
        'n_evaluated': len(tmpl),
        'classified_correct': sum(r['template_status'] == 'classified' and r['template_best'] == r['class'] for r in tmpl),
        'classified_wrong': sum(r['template_status'] == 'classified' and r['template_best'] != r['class'] for r in tmpl),
        'note': 'template decision on the same candidates (secondary evidence)'}
    out['false_positives'] = {'valve_class_at_no_gt': len(extra),
                              'examples': [{'page': d['page'], 'center': d['center'], 'type': d['type'],
                                            'status': d['recognition_status']} for d in extra[:10]]}
    failures = [r for r in pos if not (r['status'] == 'classified' and r['predicted'] == r['class'])]
    out['positive_failures'] = [{k: r[k] for k in ('class', 'rotation', 'scale', 'mirror', 'aspect', 'clutter',
                                                    'status', 'predicted', 'score')} for r in failures]
    return out


def run(out_dir='evaluation/results', pdf_dir=None, seed=7):
    lib = libmod.load()
    pdf_dir = Path(pdf_dir or tempfile.mkdtemp(prefix='p2a_synth_'))
    pdf = pdf_dir / f'synthetic_legend_s{seed}.pdf'
    gt = build(lib, pdf, seed)
    t = time.perf_counter()
    result = pipeline.detect(str(pdf), lib, ocr=False, with_template=True)
    elapsed = round(time.perf_counter() - t, 2)
    rows, extra = evaluate(gt, result)
    summary = {'dataset': 'SYNTHETIC - legend symbols under controlled transformations; not real-drawing accuracy',
               'seed': seed, 'pdf': str(pdf), 'pages': len(set(g['page'] for g in gt)), 'objects': len(gt),
               'capability': result['capability']['kind'], 'detect_seconds': elapsed,
               'stroke_width_note': 'stroke width changes only the rendering; the vector adapter reads centre-lines, '
                                    'so this factor is a no-op for the vector pipeline',
               **summarize(rows, extra)}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'synthetic_results.json').write_text(json.dumps(summary, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
    return summary, rows, pdf


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='evaluation/results')
    ap.add_argument('--pdf-dir')
    ap.add_argument('--seed', type=int, default=7)
    a = ap.parse_args()
    s, _, pdf = run(a.out, a.pdf_dir, a.seed)
    print(json.dumps({k: s[k] for k in ('objects', 'detect_seconds', 'positives', 'by_class', 'negatives',
                                        'template_only', 'false_positives')}, indent=1, default=str))
    print('PDF:', pdf)
