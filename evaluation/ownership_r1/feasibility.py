"""Feasibility measurements of ownership architectures on non-synthetic and developer inputs (P4 Phase 2B-R1).
Read only: parses the drawing and legend, writes new synthetic fixture PDFs to a temporary directory, never edits.

- drawing: the 36 classified ball/butterfly/globe/gate candidates of PSO-3005, against the legend references;
- legend: the four legend symbols against their own references (sanity check of the reference extraction);
- developer battery: tests/fixtures_ownership.battery() against references built from the developer constructions.

Engines: 'resolver' (current production ownership.resolve, 1ab9f71), 'A' (reference correspondence), 'C' (hybrid).

    python -m evaluation.ownership_r1.feasibility --out DIR
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import fitz  # noqa: E402

from evaluation.ownership_r1 import engines as E  # noqa: E402
from recognition import library, pipeline  # noqa: E402
from replacement import contentstream as cs, ownership as ow  # noqa: E402
from replacement import vector_replace as vr  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'


def run_engine(engine, doc, frame, vtype, lib):
    t0 = time.perf_counter()
    try:
        if engine == 'resolver':
            m = vr.establish_ownership(doc, doc[0], frame, vtype, lib)
        else:
            m = E.establish(doc, doc[0], frame, vtype, lib, structural=(engine == 'C'))
        return {'decision': 'established', 'owned': sorted([o.stream, o.start, o.end] for o in m['owned']),
                'body_radius_pt': m.get('body_radius_pt'), 'structural': m.get('structural'), 'pose': (m.get('disc') or {}).get('pose'),
                'seconds': round(time.perf_counter() - t0, 3)}, m
    except ow.OwnershipError as e:
        state = getattr(e, 'state', None)
        return {'decision': 'review' if state == E.REVIEW else 'refused', 'state': state, 'reason': str(e)[:1200],
                'seconds': round(time.perf_counter() - t0, 3)}, None


def drawing(lib, engines, refs='legend', enrol=()):
    """refs='legend': legend references only.  refs='enrolled': legend references plus one template enrolled from
    each listed drawing instance (simulated engineer enrolment; the enrolled instances are flagged)."""
    res = pipeline.detect(str(DRAWING), lib, ocr=False)
    if refs == 'enrolled':
        by_id = {c['id']: c for c in res['candidates']}
        with fitz.open(DRAWING) as doc:
            objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
        E.configure('enrolled', objs=objs, layers=layers,
                    enrol=[(i, by_id[i]['type'], vr.frame_from_candidate(by_id[i])) for i in enrol])
    else:
        E.configure('legend')
    rows = []
    with fitz.open(DRAWING) as doc:
        for c in res['candidates']:
            if c['recognition_status'] != 'classified' or c['type'] not in ow.TEMPLATES:
                continue
            r = {'candidate': c['id'], 'type': c['type'], 'template_source': c['id'] in enrol}
            for eng in engines:
                r[eng], _ = run_engine(eng, doc, vr.frame_from_candidate(c), c['type'], lib)
            rows.append(r)
    return rows


def legend(lib, engines):
    E.configure('legend')
    rows = []
    lsub = SimpleNamespace(config={'drawing': {'exclude_layers': lib.config['legend']['exclude_layers']}})
    with fitz.open(ROOT / lib.config['legend']['file']) as doc:
        for t in ('butterfly', 'ball', 'globe', 'gate'):
            r = {'candidate': f'legend:{t}', 'type': t}
            for eng in engines:
                r[eng], _ = run_engine(eng, doc, lib.by_type[t].frame, t, lsub)
            rows.append(r)
    return rows


def developer(engines):
    import fixtures_ownership as F
    E.configure('dev')
    lib = SimpleNamespace(config={'drawing': {'exclude_layers': []}})
    rows = []
    for fx in F.battery():
        r = {'fixture': fx.name, 'expect': fx.expect, 'mode': fx.meta.get('mode')}
        path = F.write(fx)
        with fitz.open(path) as doc:
            for eng in engines:
                out, m = run_engine(eng, doc, vr.frame_from_candidate(F.frame_args(fx)), fx.vtype, lib)
                if m is not None:
                    ids = F.identify(fx, m['owned'])
                    got = {ids.get(id(o)) for o in m['owned']}
                    out['owned_ids'] = sorted(map(str, got))
                    bad = got & (fx.protected_ids | {None})
                    out['verdict'] = ('UNSAFE OWNERSHIP' if bad else 'CORRECT' if got == fx.symbol_ids
                                      else 'INCOMPLETE')
                else:
                    out['verdict'] = ('OVER-REFUSAL' if fx.expect == 'exact' else 'CONSERVATIVE REFUSAL') \
                        if out['decision'] == 'refused' else ('REVIEW (expect exact)' if fx.expect == 'exact' else 'REVIEW')
                r[eng] = out
        rows.append(r)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--engines', default='resolver,A,C')
    ap.add_argument('--tol-scale', type=float, default=1.0)
    ap.add_argument('--skip-legend-only', action='store_true', help='omit the legend-reference drawing pass')
    ap.add_argument('--enrol', default='', help='comma-separated drawing candidate ids to enrol as templates '
                                                '(simulated engineer enrolment); adds a drawing_enrolled section')
    a = ap.parse_args(argv)
    if os.environ.get('TENOVA_LIVE_CORRECTION'):
        raise SystemExit('refusing to run with TENOVA_LIVE_CORRECTION set')
    engines = a.engines.split(',')
    lib = library.load()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tol = E.set_tolerance(a.tol_scale)
    res = {'tolerance': tol, 'drawing': [] if a.skip_legend_only else drawing(lib, engines), 'legend': legend(lib, engines), 'developer': developer(engines)}
    enrol = [x for x in a.enrol.split(',') if x]
    if enrol:
        res['drawing_enrolled'] = drawing(lib, engines, 'enrolled', enrol)
        res['enrolled_templates'] = enrol
    summ = {}
    for eng in engines:
        if enrol:
            de = [r for r in res['drawing_enrolled'] if not r['template_source']]
            summ.setdefault('drawing_enrolled_excluding_sources', {})[eng] = dict(Counter(r[eng]['decision'] for r in de))
        d = Counter(r[eng]['decision'] for r in res['drawing'])
        g = Counter(r[eng]['decision'] for r in res['legend'])
        v = Counter(r[eng]['verdict'] for r in res['developer'])
        secs = [r[eng]['seconds'] for part in ('drawing', 'developer') for r in res[part]] or [0]
        summ[eng] = {'drawing': dict(d), 'legend': dict(g), 'developer': dict(v),
                     'seconds_median': round(sorted(secs)[len(secs) // 2], 3), 'seconds_max': max(secs)}
    agree = {}
    for eng in engines:
        if eng == 'resolver':
            continue
        both = [r for r in res['drawing'] if r[eng]['decision'] == 'established' and r['resolver']['decision'] == 'established']
        agree[eng] = {'established_by_both': len(both),
                      'same_owned_spans_as_resolver': sum(r[eng]['owned'] == r['resolver']['owned'] for r in both)}
    summ['agreement_with_resolver_on_drawing'] = agree
    (out / 'feasibility.json').write_text(json.dumps({'summary': summ, **res}, indent=1, default=str))
    print(json.dumps(summ, indent=1))


if __name__ == '__main__':
    main()
