"""P2F synthetic robustness benchmark (SYNTHETIC data: measures invariance to controlled factors, not accuracy on
real drawings).

Builds full synthetic drawing regions (symbols connected to pipes, with clutter, text, layers and neighbours) from
the legend reference geometry, writes a ground-truth manifest, runs any recognizer through the common interface
(recognition/interface.py) and scores detection and classification separately.

    python -m evaluation.benchmark                               # vector recognizer, writes evaluation/results/p2f/
    python -m evaluation.benchmark --dataset-only --render-dpi 150   # dataset + page PNGs for a raster recognizer
    python -m evaluation.benchmark --predictions their_predictions.json --dataset DIR   # score an external recognizer

Ground-truth manifest (format "tenova-valve-benchmark/1"): pdf, pdf_sha256, coordinate note, objects[] with
id, suite, page, center, bbox, port_spacing, class, expected ("valve" | "not_valve" | "not_manual_valve"),
factors{rotation, scale, mirror, aspect_h, stroke, primitive, fill, annotation, layer, clutter, ...}.
"""
from __future__ import annotations

import argparse
import itertools
import json
import time
from collections import defaultdict
from pathlib import Path

import fitz
import numpy as np

from evaluation.synthetic import VALVES, _frame, _negative, _symbol_geometry
from recognition import library as libmod
from recognition.interface import PredictionFile, VectorRecognizer, sha256

FORMAT = 'tenova-valve-benchmark/1'
CELL = 150.0
COLS, ROWS = 10, 7
PAGE = fitz.Rect(0, 0, COLS * CELL + 60, ROWS * CELL + 60)
OUT = Path('evaluation/results/p2f')
BENCH_NOTE = ('SYNTHETIC benchmark generated from the legend reference symbols. It measures invariance of a '
              'recognizer to controlled factors; it is not an accuracy estimate for real drawings.')


# ----------------------------------------------------------------------------- drawing primitives

class Pen:
    """Draws segments/fills with a chosen primitive encoding, stroke width and optional layer."""

    def __init__(self, page, width=.5, primitive='lines', oc=0):
        self.page, self.width, self.primitive, self.oc = page, width, primitive, oc

    def segs(self, pairs, width=None):
        w = width or self.width
        pairs = [(np.asarray(a, float), np.asarray(b, float)) for a, b in pairs]
        if self.primitive == 'compound':   # every segment in ONE path object
            sh = self.page.new_shape()
            for a, b in pairs:
                sh.draw_line(fitz.Point(*a), fitz.Point(*b))
            sh.finish(color=(0, 0, 0), width=w, oc=self.oc)
            sh.commit()
            return
        for a, b in pairs:
            if self.primitive == 'split':      # each stroke as three collinear pieces
                pts = [a + (b - a) * t for t in (0, .3, .65, 1)]
                for p, q in zip(pts[:-1], pts[1:]):
                    self._line(p, q, w)
            elif self.primitive == 'duplicated':   # every stroke drawn twice (common in CAD exports)
                self._line(a, b, w)
                self._line(a, b, w)
            elif self.primitive == 'reversed':
                self._line(b, a, w)
            else:
                self._line(a, b, w)

    def _line(self, a, b, w):
        self.page.draw_line(fitz.Point(*a), fitz.Point(*b), color=(0, 0, 0), width=w, oc=self.oc)

    def fill(self, pts):
        self.page.draw_polyline([fitz.Point(*p) for p in pts], color=None, fill=(0, 0, 0), closePath=True,
                                oc=self.oc)

    def circle(self, c, r, fill=False, width=None):
        self.page.draw_circle(fitz.Point(*c), r, color=(0, 0, 0), fill=(0, 0, 0) if fill else None,
                              width=width or self.width, oc=self.oc)


def place(pen, geo, fr):
    segs, fills = geo
    pen.segs([fr.to_page(np.array([s[:2], s[2:]])) for s in segs])
    for f in fills:
        pen.fill(fr.to_page(f))


def pipes(pen, fr, length, sides=(0, 1)):
    p0, p1 = fr.ports()
    out = []
    if 0 in sides:
        out.append((p0, p0 - fr.u * length))
    if 1 in sides:
        out.append((p1, p1 + fr.u * length))
    pen.segs(out)


def body_fill(pen, cls, fr):
    """Solid-body variant (the "normally closed" convention used on some P&IDs): the two body triangles filled.
    Not drawn for the butterfly (no triangles) and never as a filled centre disc, which in this legend is the
    feature that distinguishes globe from ball (filling it would create a different legend symbol)."""
    for tri in ([[-.5, -.5], [-.5, .5], [0, 0]], [[.5, -.5], [.5, .5], [0, 0]]):
        pen.fill(fr.to_page(np.array(tri)))


class _CanvasAdapter:
    """evaluation.synthetic._negative expects .seg/.fill/.circle."""

    def __init__(self, pen):
        self.pen = pen

    def seg(self, a, b, width=None):
        self.pen.segs([(a, b)], width)

    def fill(self, pts):
        self.pen.fill(pts)

    def circle(self, c, r, width=None):
        self.pen.circle(c, r, width=width)


def poly(pen, fr, pts, closed=True):
    P = fr.to_page(np.array(pts, float))
    pairs = list(zip(P[:-1], P[1:])) + ([(P[-1], P[0])] if closed else [])
    pen.segs(pairs)


EXTRA_NEGATIVES = {
    'orifice': lambda pen, fr: pen.segs([fr.to_page(np.array(s)) for s in ([[-.1, -.6], [-.1, .6]],
                                                                          [[.1, -.6], [.1, .6]])]),
    'inline_box': lambda pen, fr: poly(pen, fr, [[-.5, -.4], [.5, -.4], [.5, .4], [-.5, .4]]),
    'box_with_x': lambda pen, fr: (poly(pen, fr, [[-.5, -.5], [.5, -.5], [.5, .5], [-.5, .5]]),
                                   pen.segs([fr.to_page(np.array(s)) for s in ([[-.5, -.5], [.5, .5]],
                                                                               [[-.5, .5], [.5, -.5]])])),
    'diamond': lambda pen, fr: poly(pen, fr, [[-.5, 0], [0, -.5], [.5, 0], [0, .5]]),
    'flow_arrow': lambda pen, fr: pen.fill(fr.to_page(np.array([[-.4, -.3], [.4, 0], [-.4, .3]]))),
    'spectacle': lambda pen, fr: (pen.circle(fr.to_page(np.array([[0, -.45]]))[0], .25 * fr.width),
                                  pen.circle(fr.to_page(np.array([[0, .45]]))[0], .25 * fr.width, fill=True),
                                  pen.segs([fr.to_page(np.array([[0, -.2], [0, .2]]))])),
}
UNKNOWN = {
    'hexagon': [[np.cos(a) * .5, np.sin(a) * .5] for a in np.linspace(0, 2 * np.pi, 7)[:-1]],
    'star': [[np.cos(a) * (.5 if k % 2 == 0 else .22), np.sin(a) * (.5 if k % 2 == 0 else .22)]
             for k, a in enumerate(np.linspace(0, 2 * np.pi, 11)[:-1])],
    'zigzag': [[-.5, 0], [-.3, -.4], [-.1, .4], [.1, -.4], [.3, .4], [.5, 0]],
    'trapezoid': [[-.5, -.5], [.5, -.25], [.5, .25], [-.5, .5]],
    'pentagon_open': [[np.cos(a) * .5, np.sin(a) * .5] for a in np.linspace(.3, 2 * np.pi - .3, 6)],
}
ACTUATORS = ('box', 'motor_circle', 'diaphragm')


def actuator(pen, fr, head):
    top = fr.to_page(np.array([[0, -.1], [0, -1.5]]))
    pen.segs([top])
    if head == 'box':
        poly(pen, fr, [[-.35, -1.5], [.35, -1.5], [.35, -2.2], [-.35, -2.2]])
    elif head == 'motor_circle':
        pen.circle(fr.to_page(np.array([[0, -1.9]]))[0], .4 * fr.height)
    elif head == 'diaphragm':
        a = np.linspace(0, np.pi, 9)
        poly(pen, fr, [[.4 * np.cos(t), -1.5 - .4 * np.sin(t)] for t in a], closed=True)


# ----------------------------------------------------------------------------- dataset

def suites(rng):
    """Benchmark items: (suite, class, factors). Classes: valve types, 'negative:<kind>', 'unknown:<shape>',
    'actuated:<body>'."""
    base = dict(rotation=0, scale=1.0, mirror=None, aspect_h=1.0, aspect_w=1.0, stroke=.5, primitive='lines',
                fill='outline', annotation=None, layer=None, clutter=None, density=None)
    items = []

    def add(suite, cls, **kw):
        items.append((suite, cls, {**base, **kw}))
    for cls, r in itertools.product(VALVES, range(0, 360, 5)):
        add('rotation_5deg', cls, rotation=r)
    for cls in VALVES:
        for r in rng.uniform(0, 360, 20):
            add('random_angle', cls, rotation=round(float(r), 2))
    for cls, s, r in itertools.product(VALVES, (.4, .6, .8, 1.0, 1.5, 2.0, 3.0, 4.0), (0, 37)):
        add('scale', cls, scale=s, rotation=r)
    for cls, m, r in itertools.product(VALVES, (None, 'across', 'along'), (0, 90, 210)):
        add('mirror', cls, mirror=m, rotation=r)
    for cls, (ah, aw), r in itertools.product(VALVES, ((.6, 1), (.75, 1), (1.25, 1), (1, .8), (1, 1.25), (.75, .75)),
                                              (0, 60)):
        add('non_uniform_scale', cls, aspect_h=ah, aspect_w=aw, rotation=r)
    for cls, w, r in itertools.product(VALVES, (.1, .25, .5, 1.0, 2.0), (0, 45)):
        add('stroke_width', cls, stroke=w, rotation=r)
    for cls, p, r in itertools.product(VALVES, ('split', 'compound', 'duplicated', 'reversed'), (0, 30)):
        add('primitives', cls, primitive=p, rotation=r)
    for cls, r in itertools.product(('ball', 'globe', 'gate'), (0, 90, 150, 300)):
        add('fills', cls, fill='solid_body', rotation=r)   # out-of-legend variant: ambiguous is a safe outcome
    for cls, a, r in itertools.product(VALVES, ('tag_text', 'pdf_annotation', 'leader_arrow'), (0, 90)):
        add('annotations', cls, annotation=a, rotation=r)
    for spacing, r in itertools.product((1.25, 1.6, 2.2), (0, 90, 45)):
        add('density', 'row', density=spacing, rotation=r)
    for cls, c, r in itertools.product(VALVES, ('pipe_through_body', 'text_over_body', 'hatch'), (0, 45)):
        add('overlap', cls, clutter=c, rotation=r)
    for kind, r in itertools.product(('check', 'plug', 'reducer', 'flange_pair', 'bubble_on_line', *EXTRA_NEGATIVES),
                                     (0, 45, 90)):
        add('lookalikes', f'negative:{kind}', rotation=r)
    for cls, r in itertools.product(VALVES, (0, 90)):
        add('lookalikes', f'negative:unconnected_{cls}', rotation=r)   # table/legend symbol: no pipe
    for shape, r in itertools.product(UNKNOWN, (0, 30, 90)):
        add('unknown_symbols', f'unknown:{shape}', rotation=r)
    for cls, lay in itertools.product(VALVES, ('0', 'VALVES', 'I15P FITTINGS', 'P-VALV-MANUAL', 'Layer 7')):
        add('layer_names', cls, layer=lay, rotation=(0, 90)[len(lay) % 2])
    for cls, head, r in itertools.product(VALVES, ACTUATORS, (0, 90)):
        add('actuation', f'actuated:{cls}', annotation=head, rotation=r)
    return items


def expected_of(cls):
    if cls.startswith('negative:') or cls.startswith('unknown:'):
        return 'not_valve'
    if cls.startswith('actuated:'):
        return 'not_manual_valve'
    return 'valve'


def build(lib, pdf_path, seed=11):
    rng = np.random.default_rng(seed)
    geo = {s.type: _symbol_geometry(s) for s in lib.symbols}
    items = suites(rng)
    order = rng.permutation(len(items))
    doc = fitz.open()
    layers = {}
    gt = []
    per_page = COLS * ROWS
    for pi in range(0, len(items), per_page):
        page = doc.new_page(width=PAGE.width, height=PAGE.height)
        for slot, idx in enumerate(order[pi:pi + per_page]):
            suite, cls, fx = items[idx]
            oc = 0
            if fx['layer']:
                if fx['layer'] not in layers:
                    layers[fx['layer']] = doc.add_ocg(fx['layer'], on=True)
                oc = layers[fx['layer']]
            pen = Pen(page, fx['stroke'], fx['primitive'], oc)
            cx = 30 + (slot % COLS + .5) * CELL + rng.uniform(-6, 6)
            cy = 30 + (slot // COLS + .5) * CELL + rng.uniform(-6, 6)
            gt.extend(_scene(pen, page, lib, geo, suite, cls, fx, (cx, cy), len(doc) - 1, rng))
    doc.set_metadata({'title': 'SYNTHETIC benchmark drawing (P2F) - not a real drawing'})
    doc.save(pdf_path)
    for i, g in enumerate(gt):
        g['id'] = f'o{i:04d}'
    return gt


def _scene(pen, page, lib, geo, suite, cls, fx, center, page_no, rng):
    body = cls.split(':')[-1].replace('unconnected_', '')
    ref = lib.by_type.get(body, lib.by_type['ball'])
    W = ref.frame.width * fx['scale'] * fx['aspect_w']
    H = ref.frame.height * fx['scale'] * fx['aspect_h']
    angle = fx['rotation']
    fr = _frame(center, angle, W, H, 'across' if fx['mirror'] == 'across' else None)
    if fx['mirror'] == 'along':
        fr.u = -fr.u
    objs = []

    def gt(f, c):
        return {'suite': suite, 'page': page_no, 'center': [float(f.center[0]), float(f.center[1])],
                'bbox': [round(float(v), 2) for v in f.bbox()], 'port_spacing': float(f.width), 'class': c,
                'expected': expected_of(c), 'factors': {k: v for k, v in fx.items()}}
    if cls == 'row':   # density: four valves on one pipe at the given spacing (multiples of W)
        W = lib.by_type['ball'].frame.width
        kinds = list(rng.permutation(VALVES))
        step = fx['density'] * W
        frames = []
        for k, c in enumerate(kinds):
            f = _frame(np.asarray(center) + np.array([np.cos(np.radians(angle)), np.sin(np.radians(angle))])
                       * (k - 1.5) * step, angle, W, lib.by_type[c].frame.height)
            place(pen, geo[c], f)
            frames.append((f, c))
            objs.append(gt(f, c))
        for (a, _), (b, _) in zip(frames[:-1], frames[1:]):
            pen.segs([(a.ports()[1], b.ports()[0])])
        pipes(pen, frames[0][0], 25, (0,))
        pipes(pen, frames[-1][0], 25, (1,))
        return objs
    if cls.startswith('negative:'):
        kind = cls.split(':')[1]
        if kind.startswith('unconnected_'):
            place(pen, geo[body], fr)
            return [gt(fr, cls)]
        if kind in EXTRA_NEGATIVES:
            EXTRA_NEGATIVES[kind](pen, fr)
        else:
            _negative(_CanvasAdapter(pen), kind, fr, lib, geo)
        if kind != 'bubble_on_line':
            pipes(pen, fr, min(2.2 * W, CELL * .4))
        return [gt(fr, cls)]
    if cls.startswith('unknown:'):
        poly(pen, fr, UNKNOWN[cls.split(':')[1]], closed=cls != 'unknown:zigzag')
        pipes(pen, fr, min(2.2 * W, CELL * .4))
        return [gt(fr, cls)]
    place(pen, geo[body], fr)
    if fx['fill'] == 'solid_body':
        body_fill(pen, body, fr)
    pipes(pen, fr, min(2.2 * W, CELL * .4))
    if cls.startswith('actuated:'):
        actuator(pen, fr, fx['annotation'])
    a = fx['annotation']
    if a == 'tag_text':
        page.insert_text(fitz.Point(*fr.to_page(np.array([[-.6, -1.4]]))[0]), '2"AF5316-4300', fontsize=5)
    elif a == 'pdf_annotation':
        page.add_freetext_annot(fitz.Rect(*fr.bbox()) + (-4, -4, 4, 4), 'review note', fontsize=4)
    elif a == 'leader_arrow':
        tip = fr.to_page(np.array([[0, -.55]]))[0]
        far = fr.to_page(np.array([[.9, -2.6]]))[0]
        pen.segs([(far, tip)], .25)
        d = (tip - far) / np.linalg.norm(tip - far)
        nrm = np.array([-d[1], d[0]])
        pen.fill([tip, tip - d * 2.2 + nrm * .7, tip - d * 2.2 - nrm * .7])
    c = fx['clutter']
    if c == 'pipe_through_body':
        pen.segs([fr.to_page(np.array([[.15, -3.0], [.15, 3.0]]))])
    elif c == 'text_over_body':
        for i in range(4):
            x = fr.to_page(np.array([[-.45 + .3 * i, -.1]]))[0]
            pen.segs([(x, x + fr.n * .35 * H), (x, x + fr.u * .15 * W)], .3)
    elif c == 'hatch':
        for t in np.linspace(-2, 2, 9):
            p, q = fr.to_page(np.array([[t - 1, -1.2], [t + 1, 1.2]]))
            pen.segs([(p, q)], .15)
    return [gt(fr, cls)]


def render_pages(pdf, dpi, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    with fitz.open(pdf) as doc:
        for i, p in enumerate(doc):
            p.get_pixmap(dpi=dpi, alpha=False).save(out_dir / f'page_{i:02d}_{dpi}dpi.png')


# ----------------------------------------------------------------------------- scoring

OUTCOMES = ('correct', 'wrong', 'ambiguous', 'rejected', 'unknown', 'missed')


def match(gt, preds):
    """One-to-one: each ground-truth object takes the nearest unused detection on its page within 0.25 x port
    spacing (0.5 x for non-valves, whose 'centre' is less defined)."""
    dets = preds['detections']
    by_page = defaultdict(list)
    for i, d in enumerate(dets):
        by_page[d['page']].append(i)
    used, rows = set(), []
    for g in sorted(gt, key=lambda g: g['expected'] != 'valve'):   # valves first
        tol = (.25 if g['expected'] == 'valve' else .5) * g['port_spacing']
        best, bd = None, 1e9
        for i in by_page[g['page']]:
            if i in used:
                continue
            dd = np.hypot(dets[i]['center'][0] - g['center'][0], dets[i]['center'][1] - g['center'][1])
            if dd < bd:
                best, bd = i, dd
        d = dets[best] if best is not None and bd <= tol else None
        if d is not None:
            used.add(best)
        if d is None:
            out = 'missed'
        elif d['status'] == 'classified':
            out = 'correct' if g['expected'] == 'valve' and d['type'] == g['class'] else 'wrong'
        else:
            out = d['status']
        rows.append({**g, 'outcome': out, 'predicted': d['type'] if d else None,
                     'status': d['status'] if d else 'missed', 'score': d.get('score') if d else None})
    extra = [d for i, d in enumerate(dets) if i not in used and d['status'] in ('classified', 'ambiguous')]
    return rows, extra


def block(rows):
    n = len(rows)
    c = {k: sum(r['outcome'] == k for r in rows) for k in OUTCOMES}
    det = n - c['missed']
    return {'n': n, **c, 'detection_recall': _r(det, n), 'recall': _r(c['correct'], n),
            'accuracy_of_detected': _r(c['correct'], det),
            'accuracy_of_committed': _r(c['correct'], c['correct'] + c['wrong']),
            'ambiguity_rate': _r(c['ambiguous'], n), 'rejection_rate': _r(c['rejected'] + c['unknown'], n),
            'miss_rate': _r(c['missed'], n)}


def _r(a, b):
    return round(a / b, 4) if b else None


def score(gt, preds, seconds=None):
    rows, extra = match(gt, preds)
    pos = [r for r in rows if r['expected'] == 'valve']
    neg = [r for r in rows if r['expected'] == 'not_valve']
    act = [r for r in rows if r['expected'] == 'not_manual_valve']
    committed_valve = (sum(r['outcome'] in ('correct', 'wrong') for r in pos)
                       + sum(r['status'] == 'classified' for r in neg + act)
                       + sum(d['status'] == 'classified' for d in extra))
    correct = sum(r['outcome'] == 'correct' for r in pos)
    out = {'note': BENCH_NOTE, 'recognizer': preds['recognizer'], 'objects': len(gt),
           'positives': block(pos),
           'precision': _r(correct, committed_valve),
           'precision_definition': 'correct classifications / all classified predictions (positives, '
                                   'lookalikes, unknown and actuated symbols, and detections with no ground truth)',
           'false_positives': {'lookalike_or_unknown_classified': sum(r['status'] == 'classified' for r in neg),
                               'actuated_classified_as_manual': sum(r['status'] == 'classified' for r in act),
                               'classified_or_ambiguous_without_ground_truth': len(extra),
                               'examples': [{k: d[k] for k in ('page', 'center', 'type', 'status')} for d in extra[:8]]},
           'negatives': {k: {'n': len(v), 'classified_as_valve': sum(r['status'] == 'classified' for r in v),
                             'ambiguous': sum(r['status'] == 'ambiguous' for r in v),
                             'not_accepted': sum(r['status'] in ('rejected', 'unknown', 'missed') for r in v),
                             'outcomes': sorted({f"{r['status']}:{r['predicted']}" for r in v})}
                         for k, v in _group(neg + act, lambda r: r['class']).items()},
           'by_suite': {k: block(v) for k, v in _group(pos, lambda r: r['suite']).items()},
           'by_class': {k: block(v) for k, v in _group(pos, lambda r: r['class']).items()}}
    fac = {'scale': 'scale', 'mirror': 'mirror', 'non_uniform_scale': ('aspect_h', 'aspect_w'),
           'stroke_width': 'stroke', 'primitives': 'primitive', 'annotations': 'annotation', 'overlap': 'clutter',
           'layer_names': 'layer', 'density': 'density'}
    out['by_factor'] = {}
    for suite, key in fac.items():
        rs = [r for r in pos if r['suite'] == suite]
        kf = (lambda r: str(tuple(r['factors'][k] for k in key))) if isinstance(key, tuple) else \
            (lambda r: str(r['factors'][key]))
        out['by_factor'][suite] = {k: block(v) for k, v in _group(rs, kf).items()}
    rot = [r for r in pos if r['suite'] == 'rotation_5deg']
    out['by_orientation_5deg'] = {cls: {str(r['factors']['rotation']): r['outcome'] for r in rot if r['class'] == cls}
                                  for cls in VALVES}
    out['rotation_summary'] = {k: block(v) for k, v in _group(rot, lambda r: _sector(r['factors']['rotation'])).items()}
    if seconds is not None:
        out['time'] = {'recognize_s': round(seconds, 2), 'ms_per_object': round(1000 * seconds / len(gt), 2)}
    out['positive_failures'] = [{'id': r['id'], 'suite': r['suite'], 'class': r['class'], 'outcome': r['outcome'],
                                 'predicted': r['predicted'],
                                 'factors': {k: v for k, v in r['factors'].items() if v not in (None, 1.0, 'lines',
                                                                                                 'outline')}}
                                for r in pos if r['outcome'] != 'correct']
    return out, rows


def _sector(a):
    a = a % 180
    return 'axis-aligned (0/90)' if a % 90 == 0 else 'diagonal (45/135)' if a % 45 == 0 else 'other angles'


def _group(rows, key):
    g = defaultdict(list)
    for r in rows:
        g[key(r)].append(r)
    return dict(sorted(g.items()))


# ----------------------------------------------------------------------------- heatmap (no plotting dependency)

COLOURS = {'correct': (.18, .55, .27), 'ambiguous': (.95, .7, .2), 'wrong': (.8, .15, .15),
           'rejected': (.6, .6, .65), 'unknown': (.6, .6, .65), 'missed': (.1, .1, .1)}


def heatmap(summary, path):
    """Outcome per class (rows) and rotation in 5 deg steps (columns), plus scale and stroke sweeps."""
    doc = fitz.open()
    page = doc.new_page(width=1060, height=470)
    cw, ch, x0 = 12, 22, 80
    page.insert_text((x0, 24), 'SYNTHETIC benchmark - outcome by class and rotation (5 deg steps), '
                     f"recognizer {summary['recognizer']['name']}", fontsize=10)
    for i, cls in enumerate(VALVES):
        y = 40 + i * ch
        page.insert_text((10, y + 15), cls, fontsize=9)
        for j, ang in enumerate(range(0, 360, 5)):
            o = summary['by_orientation_5deg'][cls].get(str(ang), 'missed')
            page.draw_rect(fitz.Rect(x0 + j * cw, y, x0 + (j + 1) * cw - 1, y + ch - 2), color=None,
                           fill=COLOURS[o])
    for j in range(0, 72, 6):
        page.insert_text((x0 + j * cw, 40 + 4 * ch + 12), f'{j * 5}', fontsize=7)

    def sweep(title, data, y):
        page.insert_text((10, y), title, fontsize=9)
        for k, (lab, b) in enumerate(data.items()):
            xx = x0 + k * 95
            r = b['recall'] or 0   # green = correct share; dark grey = missed/rejected; red only if any wrong
            fill = COLOURS['wrong'] if b['wrong'] else tuple(.25 + (c - .25) * r for c in COLOURS['correct'])
            page.draw_rect(fitz.Rect(xx, y + 6, xx + 90, y + 30), color=None, fill=fill)
            page.insert_text((xx + 3, y + 17), lab[:14], fontsize=7, color=(1, 1, 1))
            page.insert_text((xx + 3, y + 27), f"{b['correct']}/{b['n']} ok, {b['ambiguous']} amb, {b['missed']} miss",
                             fontsize=6, color=(1, 1, 1))
    page.insert_text((10, 165), 'Sweeps: tile colour = share correct (green) vs not detected (grey); red only if any '
                     'symbol was classified as the wrong type', fontsize=8)
    sweep('Scale (recall)', summary['by_factor']['scale'], 180)
    sweep('Stroke width (recall)', summary['by_factor']['stroke_width'], 230)
    sweep('Non-uniform scale (aspect_h, aspect_w)', summary['by_factor']['non_uniform_scale'], 280)
    sweep('Primitive encoding', summary['by_factor']['primitives'], 330)
    sweep('Density (spacing x port spacing)', summary['by_factor']['density'], 380)
    for k, (lab, col) in enumerate(COLOURS.items()):
        page.draw_rect(fitz.Rect(x0 + k * 110, 440, x0 + k * 110 + 12, 452), color=None, fill=col)
        page.insert_text((x0 + k * 110 + 16, 450), lab, fontsize=8)
    page.get_pixmap(dpi=110, alpha=False).save(path)
    doc.close()


# ----------------------------------------------------------------------------- main

def run(out=OUT, seed=11, recognizer=None, dataset=None, render_dpi=None, dataset_only=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    lib = libmod.load()
    if dataset:
        manifest = json.loads((Path(dataset) / 'benchmark_manifest.json').read_text())
        pdf = Path(dataset) / manifest['pdf']
    else:
        pdf = out / f'benchmark_s{seed}.pdf'
        gt = build(lib, pdf, seed)
        manifest = {'format': FORMAT, 'note': BENCH_NOTE, 'seed': seed, 'pdf': pdf.name, 'pdf_sha256': sha256(pdf),
                    'coordinates': 'PDF points, PyMuPDF page space (origin top-left, y down); pt = px * 72 / dpi',
                    'library_version': lib.config['version'], 'objects': gt}
        (out / 'benchmark_manifest.json').write_text(json.dumps(manifest, indent=1, default=float))
    if render_dpi:
        render_pages(pdf, render_dpi, out / 'pages')
    if dataset_only:
        return manifest, None
    if manifest['pdf_sha256'] != sha256(pdf):
        raise ValueError('Benchmark PDF does not match its manifest')
    rec = recognizer or VectorRecognizer(lib)
    t = time.perf_counter()
    preds = rec.recognize(pdf)
    secs = time.perf_counter() - t
    summary, rows = score(manifest['objects'], preds, secs)
    summary['dataset'] = {k: manifest[k] for k in ('format', 'seed', 'pdf', 'pdf_sha256', 'library_version')}
    name = preds['recognizer']['name']
    (out / f'predictions_{name}.json').write_text(json.dumps(preds, indent=1, default=float))
    (out / f'benchmark_results_{name}.json').write_text(json.dumps(summary, indent=1, default=float))
    heatmap(summary, out / f'heatmap_{name}.png')
    return summary, rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(OUT))
    ap.add_argument('--seed', type=int, default=11)
    ap.add_argument('--dataset', help='directory with benchmark_manifest.json and its PDF (default: generate)')
    ap.add_argument('--predictions', help='score an external prediction file (tenova-valve-predictions/1)')
    ap.add_argument('--render-dpi', type=int)
    ap.add_argument('--dataset-only', action='store_true')
    a = ap.parse_args()
    s, _ = run(a.out, a.seed, PredictionFile(a.predictions) if a.predictions else None, a.dataset, a.render_dpi,
               a.dataset_only)
    if s and 'positives' in s:
        print(json.dumps({k: s[k] for k in ('objects', 'positives', 'precision', 'false_positives', 'by_suite',
                                            'negatives', 'rotation_summary', 'time')}, indent=1, default=str))
