"""Real-drawing evaluation against manually annotated regions of PSO-3005.

Compares, on the same annotated regions:
  * baseline       - engine.recognize() (calibrated butterfly detector, P0/P1)
  * generalized    - recognition.pipeline.detect() feature-signature decision
  * template_only  - the rendered-template decision on the generalized detector's candidates

Ground truth covers two regions of ONE drawing (evaluation/ground_truth_pso3005.json).
Numbers here are region-level results on the only available representative P&ID,
not whole-drawing accuracy and not evidence of generalisation to other drawings.

Usage:  python -m evaluation.evaluate_real [--out evaluation/results]
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import fitz
import numpy as np

import engine
from recognition import library as libmod, pipeline

ROOT = Path(__file__).resolve().parents[1]
GT_PATH = Path(__file__).with_name('ground_truth_pso3005.json')
VALVE_CLASSES = ('butterfly', 'ball', 'globe', 'gate')
COLORS = {'classified': (0.12, 0.31, 0.55), 'ambiguous': (0.70, 0.42, 0.0), 'rejected_lookalike': (0.42, 0.45, 0.50),
          'unknown': (0.75, 0.75, 0.75), 'fn': (0.75, 0.22, 0.17)}


def _inside(c, box):
    return box[0] <= c[0] <= box[2] and box[1] <= c[1] <= box[3]


def _nearest(obj, dets, tol):
    best, bd = None, tol
    for d in dets:
        dist = float(np.hypot(d['center'][0] - obj['center'][0], d['center'][1] - obj['center'][1]))
        if dist <= bd:
            best, bd = d, dist
    return best


def _decision(d, method):
    if d is None:
        return 'missed', None
    if method == 'baseline':   # every baseline detection is a calibrated butterfly match
        return 'classified', 'butterfly'
    if method == 'template_only':
        return (d.get('template_status') or 'unknown'), d.get('template_best')
    return d['recognition_status'], d['type']


def score_region(region, dets, method, tol):
    objs = region['objects']
    dets = [d for d in dets if _inside(d['center'], region['box'])]
    rows, matched = [], set()
    for o in objs:
        d = _nearest(o, dets, tol)
        if d is not None:
            matched.add(id(d))
        status, pred = _decision(d, method)
        rows.append({'class': o['class'], 'tag': o['tag'], 'center': o['center'], 'status': status,
                     'predicted': pred, 'valve_number': d.get('valve_number') if d else None,
                     'raw_ocr': d.get('raw_ocr') if d else None})
    fps = []
    for d in dets:
        status, pred = _decision(d, method)
        if id(d) not in matched and status == 'classified' and pred in VALVE_CLASSES:
            fps.append({'center': d['center'], 'type': pred})
    return rows, fps


def metrics(rows, fps, classes):
    out = {}
    for c in classes:
        gt = [r for r in rows if r['class'] == c]
        tp = sum(r['status'] == 'classified' and r['predicted'] == c for r in gt)
        fp = (sum(r['status'] == 'classified' and r['predicted'] == c and r['class'] != c for r in rows)
              + sum(f['type'] == c for f in fps))
        out[c] = {'gt': len(gt), 'tp': tp, 'fp': fp,
                  'ambiguous': sum(r['status'] == 'ambiguous' for r in gt),
                  'wrong_class': sum(r['status'] == 'classified' and r['predicted'] != c for r in gt),
                  'unknown_or_missed': sum(r['status'] in ('unknown', 'missed', 'rejected_lookalike') for r in gt),
                  'precision': round(tp / (tp + fp), 3) if tp + fp else None,
                  'recall': round(tp / len(gt), 3) if gt else None}
    valves = [r for r in rows if r['class'] in VALVE_CLASSES]
    found = [r for r in valves if r['status'] == 'classified' and r['predicted'] in VALVE_CLASSES]
    out['classification_accuracy_on_classified'] = (
        round(sum(r['predicted'] == r['class'] for r in found) / len(found), 3) if found else None)
    tagged = [r for r in found if r['tag'] and r['predicted'] == r['class']]
    out['id_extraction'] = {'tagged_correct_detections': len(tagged),
                            'id_correct': sum(r['valve_number'] == r['tag'] for r in tagged),
                            'id_unread': sum(r['valve_number'] is None for r in tagged),
                            'id_wrong': sum(r['valve_number'] not in (None, r['tag']) for r in tagged),
                            'rate': round(sum(r['valve_number'] == r['tag'] for r in tagged) / len(tagged), 3)
                            if tagged else None}
    neg = [r for r in rows if r['class'].startswith('negative:')]
    out['negatives'] = {'n': len(neg), 'classified_as_valve': sum(r['status'] == 'classified' for r in neg),
                        'ambiguous': sum(r['status'] == 'ambiguous' for r in neg),
                        'outcomes': [f"{r['class']} -> {r['status']}:{r['predicted']}" for r in neg]}
    out['false_positives_valve_class'] = len(fps) + sum(r['status'] == 'classified' and r['predicted'] in VALVE_CLASSES
                                                        and r['class'] not in VALVE_CLASSES for r in rows)
    out['missed_or_uncertain'] = [f"{r['class']} {r['tag'] or 'untagged'} -> {r['status']}:{r['predicted']}"
                                  for r in valves if not (r['status'] == 'classified' and r['predicted'] == r['class'])]
    out['id_misses'] = [f"{r['tag']}: raw={r['raw_ocr']!r}" for r in tagged if r['valve_number'] != r['tag']]
    return out


def annotate(drawing, region, dets, rows, path, zoom=2.5):
    """Region PNG: generalized detections coloured by status; red circle = GT valve not correctly classified."""
    with fitz.open(drawing) as src:
        doc = fitz.open()
        doc.insert_pdf(src)   # in-memory copy; the input file is never written
    page = doc[0]
    for d in dets:
        if not _inside(d['center'], region['box']) or d['recognition_status'] == 'unknown':
            continue
        col = COLORS[d['recognition_status']]
        r = fitz.Rect(d['bbox'])
        r = fitz.Rect(r.x0 - 2, r.y0 - 2, r.x1 + 2, r.y1 + 2)
        page.draw_rect(r, color=col, width=.8)
        label = d['type'] if d['recognition_status'] != 'rejected_lookalike' else 'rejected'
        if d['recognition_status'] == 'ambiguous':
            label += '?'
        page.insert_text(fitz.Point(r.x0, r.y0 - 1.5), f"{label} {d.get('valve_number') or ''}".strip(),
                         fontsize=4.5, color=col)
    for r in rows:
        if r['class'] in VALVE_CLASSES and not (r['status'] == 'classified' and r['predicted'] == r['class']):
            page.draw_circle(fitz.Point(*r['center']), 13, color=COLORS['fn'], width=1)
    page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=fitz.Rect(region['box'])).save(path)
    doc.close()


def run(out_dir='evaluation/results'):
    gt = json.loads(GT_PATH.read_text())
    drawing = str(ROOT / gt['drawing'])
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tol = gt['match_tolerance_pt']

    t = time.perf_counter()
    base = engine.recognize(drawing)
    t_base = round(time.perf_counter() - t, 2)
    lib = libmod.load()
    t = time.perf_counter()
    gen = pipeline.detect(drawing, lib, ocr=True, with_template=True)
    t_gen = round(time.perf_counter() - t, 2)

    report = {'drawing': gt['drawing'], 'ground_truth': str(GT_PATH.relative_to(ROOT)),
              'scope': 'Annotated regions of one drawing only. Not whole-drawing accuracy; only one representative '
                       'P&ID is available, so generalisation to other drawings is untested.',
              'parameters_tuned_on_this_drawing': True,
              'timing_s': {'baseline_full_drawing': t_base, 'generalized_full_drawing': t_gen,
                           'generalized_breakdown': gen['timings']},
              'regions': {}}
    for region in gt['regions']:
        rr = {}
        for method, dets, classes in (('baseline', base, ('butterfly',)),
                                      ('generalized', gen['candidates'], VALVE_CLASSES[:2]),
                                      ('template_only', gen['candidates'], VALVE_CLASSES[:2])):
            rows, fps = score_region(region, dets, method, tol)
            m = metrics(rows, fps, classes)
            if method == 'baseline':
                m['note'] = 'baseline detects butterflies only; other classes are out of its scope'
            rr[method] = m
        rows, _ = score_region(region, gen['candidates'], 'generalized', tol)
        png = out / f"annotated_region_{region['name'][0]}.png"
        annotate(drawing, region, gen['candidates'], rows, png)
        rr['annotated_png'] = str(png)
        report['regions'][region['name']] = rr

    cands = gen['candidates']
    report['whole_drawing_counts_no_ground_truth'] = {
        'note': 'Counts only. Outside the annotated regions there is no ground truth, so these are not accuracy.',
        'by_type_and_status': _counts(cands),
        'baseline_candidates': len(base),
        'generators': {'end_pair_only': sum(c['candidate_generators'] == ['end_pair'] for c in cands),
                       'pipe_gap_only': sum(c['candidate_generators'] == ['pipe_gap'] for c in cands),
                       'both': sum(len(c['candidate_generators']) == 2 for c in cands),
                       'valves_classified_from_pipe_gap_only': sum(
                           c['candidate_generators'] == ['pipe_gap'] and c['recognition_status'] == 'classified'
                           and c['type'] in VALVE_CLASSES for c in cands)},
        'stats': gen['stats']}
    report['baseline_regression'] = _baseline_regression(base, cands)
    (out / 'real_pso3005_results.json').write_text(json.dumps(report, indent=1, default=str))
    return report


def _counts(cands):
    c = {}
    for x in cands:
        k = f"{x['recognition_status']}:{x['type']}"
        c[k] = c.get(k, 0) + 1
    return dict(sorted(c.items()))


def _baseline_regression(base, cands):
    """Every baseline butterfly must be found by the generalized detector with the same bbox and valve number."""
    rows = []
    for b in base:
        g = min(cands, key=lambda c: np.hypot(c['center'][0] - b['center'][0], c['center'][1] - b['center'][1]))
        rows.append({'baseline_id': b['id'], 'valve_number': b['valve_number'], 'generalized_id': g['id'],
                     'type': g['type'], 'status': g['recognition_status'], 'bbox_identical': g['bbox'] == b['bbox'],
                     'valve_number_identical': g['valve_number'] == b['valve_number']})
    return {'all_reproduced': all(r['status'] == 'classified' and r['type'] == 'butterfly' and r['bbox_identical']
                                  and r['valve_number_identical'] for r in rows), 'rows': rows}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='evaluation/results')
    r = run(ap.parse_args().out)
    print(json.dumps(r, indent=1, default=str))
