"""Ownership-stage equivalence between a previous `replacement/ownership.py` (from a Git revision) and the current one.

P4 Phase 2B: the editor and verifier tests in tests/test_ownership.py, test_replacement.py and test_workbench.py need
live correction and are not executed in this phase. This tool compares the stage they depend on, without editing:

- every classified ball/butterfly/globe/gate candidate of the drawing (read only);
- the four legend symbols (read only);
- the synthetic fixtures of tests/test_ownership.py that the correction-enabled tests build (new temporary PDFs).

For each case it records, for the previous and the current resolver, the refusal or the owned path spans, roles and
body radius, and reports every difference.

    python -m evaluation.ownership_equivalence --rev 3f55b12 --out DIR
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]


def load_previous(rev):
    src = subprocess.run(['git', '-C', str(ROOT), 'show', f'{rev}:replacement/ownership.py'], check=True,
                         capture_output=True).stdout
    d = Path(tempfile.mkdtemp(prefix='tenova_own_prev_'))
    f = d / 'ownership_prev.py'
    f.write_bytes(src)
    spec = importlib.util.spec_from_file_location('replacement._ownership_prev', f,
                                                  submodule_search_locations=None)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = 'replacement'
    spec.loader.exec_module(mod)
    return mod


def outcome(mod, objs, layers, frame, vtype, exclude, audit=False):
    try:
        m = mod.resolve(objs, layers, frame, vtype, exclude)
    except Exception as e:   # noqa: BLE001 - the previous module's own OwnershipError class
        return {'refused': f'{type(e).__name__}: {e}'}
    r = {'owned': sorted([o.stream, o.start, o.end] for o in m['owned']),
         'roles': sorted(m['roles'][id(o)] for o in m['owned']),
         'preserved': sorted([o.stream, o.start, o.end] for o in m['preserved_in_envelope']),
         'body_radius_pt': m['body_radius_pt']}
    if audit:   # the verifier's raster audit is a pure function of the manifest (no document is edited)
        from replacement import apply as rapply
        r['raster_audit_ok'], r['raster_audit'] = rapply._raster_audit(m['owned'], frame, m)
    return r


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--rev', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    if os.environ.get('TENOVA_LIVE_CORRECTION'):
        raise SystemExit('refusing to run with TENOVA_LIVE_CORRECTION set')
    import fitz
    import numpy as np
    import test_ownership as T
    from recognition import pipeline
    from replacement import contentstream as cs, ownership as cur
    from replacement.vector_replace import frame_from_candidate
    prev = load_previous(a.rev)
    cases = []

    def compare(name, objs, layers, frame, vtype, exclude):
        p, c = (outcome(prev, objs, layers, frame, vtype, exclude, True),
                outcome(cur, objs, layers, frame, vtype, exclude, True))
        same_owned = p.get('owned') == c.get('owned') and ('refused' in p) == ('refused' in c)
        cases.append({'case': name, 'vtype': vtype, 'previous': p, 'current': c, 'same_decision_and_owned_set': same_owned,
                      'body_radius_change_pt': None if 'owned' not in p or 'owned' not in c
                      else round(c['body_radius_pt'] - p['body_radius_pt'], 3)})

    lib = T.lib()
    ex = tuple(lib.config['drawing']['exclude_layers'])
    res = pipeline.detect(str(T.DRAWING), lib, ocr=False)
    with fitz.open(T.DRAWING) as doc:
        objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
    for c in res['candidates']:
        if c['recognition_status'] == 'classified' and c['type'] in cur.TEMPLATES:
            compare(f"drawing:{c['id']}", objs, layers, frame_from_candidate(c), c['type'], ex)
    with fitz.open(T.LEGEND) as leg:
        lobjs, llayers = cs.page_paths(leg, leg[0]), cs.oc_layers(leg, leg[0])
    for t in ('butterfly', 'ball', 'globe', 'gate'):
        compare(f'legend:{t}', lobjs, llayers, lib.by_type[t].frame, t, tuple(lib.config['legend']['exclude_layers']))

    marker = [(.12, .47), (.31, .47)]
    synthetic = {
        'clean butterfly (test_clean_symbol_removes_exactly_its_paths)': dict(),
        'Codex stroke marker (test_codex_stroke_inside_envelope_is_preserved)': dict(extra=[('S', marker, False)]),
        'three unrelated paths (test_multiple_unrelated_paths_inside_envelope_preserved_end_to_end)': dict(extra=[
            ('S', [(.05, .45), (.20, .45)], False), ('S', [(-.40, .30), (-.30, .40)], False),
            ('S', [(.25, -.42), (.38, -.42), (.38, -.35)], False)]),
        'safe ExtGState (test_safe_extgstate_through_indirect_dictionary_is_accepted)': dict(
            raw_prefix=b'/GS0 gs\n', post=T.UnsupportedStructureTest.with_extgstate('<</CA 1/ca 1/BM/Normal>>', True)),
        'clean ball': dict(vtype='ball'),
        'clean gate': dict(vtype='gate'),
        'clean globe': dict(vtype='globe'),
    }
    for name, kw in synthetic.items():
        vtype = kw.get('vtype', 'butterfly')
        path, fr = T.build(**kw)
        with fitz.open(path) as doc:
            o, l = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
        compare(f'synthetic:{name}', o, l, fr, vtype, ex)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    diff = [c for c in cases if not c['same_decision_and_owned_set']]
    summary = {'previous_revision': a.rev, 'cases': len(cases), 'same_decision_and_owned_set': len(cases) - len(diff),
               'differences': [c['case'] for c in diff],
               'raster_audit_current_failures': [c['case'] for c in cases
                                                 if 'owned' in c['current'] and not c['current']['raster_audit_ok']],
               'raster_audit_previous_failures': [c['case'] for c in cases
                                                  if 'owned' in c['previous'] and not c['previous']['raster_audit_ok']],
               'body_radius_change_pt': {'max_abs': max((abs(c['body_radius_change_pt']) for c in cases
                                                          if c['body_radius_change_pt'] is not None), default=0.0)}}
    (out / 'ownership_equivalence.json').write_text(json.dumps({'summary': summary, 'cases': cases}, indent=1,
                                                               default=lambda v: np.asarray(v).tolist()))
    print(json.dumps(summary, indent=1))
    return 1 if diff or summary['raster_audit_current_failures'] else 0


if __name__ == '__main__':
    sys.exit(main())
