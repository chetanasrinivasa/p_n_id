"""Non-mutating ownership probe over the neutral adversarial battery (P4 Phase 2A/2B, C-01).

    PYTHONDONTWRITEBYTECODE=1 python -m evaluation.ownership_probe --out <dir> --label before|after

For every fixture of tests/fixtures_ownership.battery() it writes the synthetic PDF into <dir>/pdf/, parses it,
runs the ownership stage that precedes any edit (`replacement.vector_replace.establish_ownership`: page
structure checks, `ownership.resolve`, graphics-state checks) and compares the PROPOSED DELETION MANIFEST with the
expected ownership defined by the fixture's construction. No document is edited and no correction is applied.

Verdicts:
  CORRECT                  deletion manifest == the symbol paths (and the fixture allows that)
  SAFE REFUSAL             no manifest proposed
  OVER-REFUSAL             refused where an exact manifest was expected (safe, but a supported case is lost)
  DEFECT-PROTECTED         a protected or pipe path is in the deletion manifest  (C-01 class)
  DEFECT-INCOMPLETE        some symbol paths are missing from the manifest
  DEFECT-ACCEPTED          a manifest was proposed where refusal is required
  REVIEW                   (R2) no automatic manifest; only engineer review could authorize one
Writes <dir>/ownership_probe_<label>.json and .md. The fixtures are neutral (no customer geometry).

P4 Phase 2B-R2: --engine production (default) runs `establish_ownership` (Approach C) against the approved templates
in TENOVA_OWNERSHIP_STORE, or, without it, the synthetic developer templates (tests/ownership_templates.py, simulated
approval in a temporary store); a ReviewRequired outcome is reported as REVIEW. --engine legacy2b runs the superseded
2B resolver (`establish_ownership_legacy_2b`) for comparison with earlier records.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import fixtures_ownership as F  # noqa: E402
from replacement import contentstream as cs  # noqa: E402
from replacement import vector_replace as vr  # noqa: E402
from replacement.errors import ReplacementError  # noqa: E402

LIB = SimpleNamespace(config={'drawing': {'exclude_layers': []}})
ENGINE = {'establish': vr.establish_ownership}


def plan(doc, page, frame, vtype):
    """The ownership stage as the editor runs it. Returns (manifest or None, refusal message or None)."""
    try:
        return ENGINE['establish'](doc, page, frame, vtype, LIB), None
    except ReplacementError as e:
        return None, ('REVIEW: ' if getattr(e, 'state', None) == 'Review' else '') + str(e)


def run_fixture(fx, pdf_dir):
    path = F.write(fx, pdf_dir)
    with fitz.open(path) as doc:
        page = doc[0]
        objs = cs.page_paths(doc, page)
        ids = F.identify(fx, objs)
        frame = vr.frame_from_candidate(F.frame_args(fx))
        manifest, refusal = plan(doc, page, frame, fx.vtype)
    rec = {'fixture': fx.name, 'mode': fx.meta.get('mode'), 'vtype': fx.vtype, 'expect': fx.expect,
           'expected_deletion': sorted(fx.symbol_ids), 'protected': sorted(fx.protected_ids),
           'parsed_paths': len(objs), 'clip_objects': sum(bool(o.clip) for o in objs),
           'unidentified_painted_paths': sum(v is None for o, v in zip(objs, [ids[id(o)] for o in objs])
                                             if not o.clip)}
    if manifest is None:
        review = refusal.startswith('REVIEW: ')
        rec.update(decision='review required' if review else 'refused', refusal=refusal, deletion_manifest=None,
                   verdict=('REVIEW' if review else 'OVER-REFUSAL' if fx.expect == 'exact' else 'SAFE REFUSAL'))
        return rec
    mids = F.identify(fx, manifest['owned'])          # by exact geometry; the stage parses the page itself
    owned = [mids[id(o)] for o in manifest['owned']]
    roles = manifest.get('roles', {})
    ids = mids
    rec.update(decision='manifest proposed', refusal=None,
               deletion_manifest=sorted(str(x) for x in owned),
               manifest_roles={str(ids.get(id(o))): roles.get(id(o)) for o in manifest['owned']},
               body_radius_pt=manifest.get('body_radius_pt'), coverage=manifest.get('coverage'))
    got = set(owned)
    if got & fx.protected_ids or None in got:
        rec['verdict'] = 'DEFECT-PROTECTED'
        rec['protected_in_manifest'] = sorted(str(x) for x in got & (fx.protected_ids | {None}))
    elif got != fx.symbol_ids:
        rec['verdict'] = 'DEFECT-INCOMPLETE'
    elif fx.expect == 'refuse':
        rec['verdict'] = 'DEFECT-ACCEPTED'
    else:
        rec['verdict'] = 'CORRECT'
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--label', required=True)
    ap.add_argument('--engine', choices=('production', 'legacy2b'), default='production')
    a = ap.parse_args(argv)
    if a.engine == 'legacy2b':
        ENGINE['establish'] = vr.establish_ownership_legacy_2b
    else:
        import os
        from replacement import template_library as TL
        if os.environ.get('TENOVA_OWNERSHIP_STORE'):
            LIB.template_store = TL.TemplateStore()
        else:
            import ownership_templates as OT
            LIB.template_store = OT.dev_store()
    out = Path(a.out)
    (out / 'pdf').mkdir(parents=True, exist_ok=True)
    recs = [run_fixture(fx, out / 'pdf') for fx in F.battery()]
    (out / f'ownership_probe_{a.label}.json').write_text(json.dumps(recs, indent=1))
    lines = [f'| fixture | failure mode | expect | decision | deletion manifest | verdict |', '|---|---|---|---|---|---|']
    for r in recs:
        dm = ', '.join(r['deletion_manifest']) if r['deletion_manifest'] is not None else '—'
        lines.append(f"| `{r['fixture']}` | {r['mode']} | {r['expect']} | {r['decision']} | {dm} | **{r['verdict']}** |")
    (out / f'ownership_probe_{a.label}.md').write_text('\n'.join(lines) + '\n')
    c = Counter(r['verdict'] for r in recs)
    print(json.dumps({'fixtures': len(recs), 'verdicts': dict(c),
                      'unidentified_painted_paths': sum(r['unidentified_painted_paths'] for r in recs)}))
    for r in recs:
        if r['verdict'].startswith('DEFECT') or r['verdict'] == 'OVER-REFUSAL':
            print(f"{r['verdict']:18} {r['fixture']:34} {r.get('protected_in_manifest') or ''} "
                  f"{(r.get('refusal') or '')[:110]}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
