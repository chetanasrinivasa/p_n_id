"""P4 Phase 2B-R2 verification report: outcome counts of the production ownership engine, per suite, component type
and template variant. Read-only; neutral fixtures are written to a temporary directory; customer inputs are only read.

    env -u TENOVA_LIVE_CORRECTION PYTHONDONTWRITEBYTECODE=1 python -m evaluation.ownership_r2.report --out DIR [--no-drawing]

Outcome classes (synthetic suites, where expected ownership is known by construction):
  AUTOMATIC CORRECT      automatic manifest == the symbol paths
  UNSAFE ACCEPTANCE      automatic manifest containing a protected/unidentified path, or missing a symbol path
  FALSE REJECTION        no automatic manifest where an exact one was expected (refused)
  REVIEW REQUIRED        no automatic manifest; engineer review proposed (counted separately; also not automatic)
  CONSERVATIVE REFUSAL   refused where refusal is acceptable
Real drawing (no independent ownership ground truth): AUTOMATIC (with agreement against the superseded resolver's
owned set, which is NOT ground truth), REVIEW REQUIRED, REFUSED; enrolment-source instances are flagged (circular).
Templates come from temporary stores approved by a SIMULATED approver (evaluation/ownership_r2/stores.py).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

import fitz  # noqa: E402

import fixtures_ownership as F  # noqa: E402
import ownership_templates as OT  # noqa: E402
from evaluation.ownership_r1 import band_probe  # noqa: E402
from evaluation.ownership_r2 import stores  # noqa: E402
from replacement import ownership as ow  # noqa: E402
from replacement import ownership_engine as E  # noqa: E402
from replacement import vector_replace as vr  # noqa: E402

CODEX_SCRIPT = ROOT / 'tests' / 'independent' / 'codex_p4_phase2b' / 'tenova_p42_adversarial.py'
CLASSES = ('AUTOMATIC CORRECT', 'UNSAFE ACCEPTANCE', 'FALSE REJECTION', 'REVIEW REQUIRED', 'CONSERVATIVE REFUSAL')


def classify_fixture(fx, lib, path=None):
    path = path or F.write(fx)
    with fitz.open(path) as doc:
        try:
            m = vr.establish_ownership(doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), fx.vtype, lib)
        except E.ReviewRequired as r:
            return 'REVIEW REQUIRED', r.proposals[0]['template']['template_id'], str(r)[:300]
        except ow.OwnershipError as e:
            return ('FALSE REJECTION' if fx.expect == 'exact' else 'CONSERVATIVE REFUSAL'), None, \
                f'{e.state}: {str(e)[:300]}'
    ids = F.identify(fx, m['owned'])
    got = {ids.get(id(o)) for o in m['owned']}
    ok = got == fx.symbol_ids and not (got & (fx.protected_ids | {None}))
    return ('AUTOMATIC CORRECT' if ok else 'UNSAFE ACCEPTANCE'), m['template']['template_id'], \
        '' if ok else f'owned {sorted(map(str, got))}'


def r2_adversarial():
    """R2 additional cases: encodings, transformations, adjacency, C-01 sweeps across layers."""
    out = []
    b = F.butterfly
    for rep in (1, 8, 32):
        out.append(F.Fixture(f'r2_repeat_{rep}', b()[:3] + [F.FPath('disc', 'symbol', [band_probe.repeated_circle(
            F.DISC_R, rep=rep)], filled=True, closed=True, space='pt')] + F.pipes()))
    x = b()
    x[0] = F.FPath('end_left', 'symbol', [[(-.5, -.5), (-.5, -.1), (-.5, -.1), (-.5, .2), (-.5, .5)]])
    out.append(F.Fixture('r2_collinear_zero_length', x + F.pipes()))
    import numpy as np
    x = b()
    x[3] = F.FPath('disc', 'symbol', [np.roll(np.array(F.circle(F.DISC_R)), 11, axis=0).tolist()], filled=True,
                   closed=True, space='pt')
    out.append(F.Fixture('r2_rotated_start_vertex', x + F.pipes()))
    x = b()
    x[3] = F.FPath('disc', 'symbol', [F.circle(F.DISC_R)[::-1]], filled=True, closed=True, space='pt')
    out.append(F.Fixture('r2_reversed_disc', x + F.pipes()))
    out.append(F.Fixture('r2_rotation_173', b() + F.pipes(), angle_deg=173))
    out.append(F.Fixture('r2_cm_scale_2', [F.FPath(p.id, p.role, p.subpaths, p.filled, p.closed, p.layer, p.space,
                                                   ctm=(2, 0, 0, 2, 0, 0)) for p in b()] + F.pipes()))
    out.append(F.Fixture('r2_mirrored', b(stem=((-.25, .45), (.25, -.45))) + F.pipes()))
    nb = [F.FPath('nb_' + p.id, 'protected', [[(u + 1.6, v) for u, v in sp] if p.space == 'c' else
                                              [(u + 1.6 * F.W, v) for u, v in sp] for sp in p.subpaths],
                  p.filled, p.closed, p.layer, p.space) for p in b()]
    out.append(F.Fixture('r2_adjacent_valve', b() + nb + [F.FPath('pipe_link', 'pipe', [[(.5, 0), (1.1, 0)]],
                                                                  layer=F.PIPE_LAYER), F.pipes()[0]]))
    for x0 in (0.150, 0.155, 0.158, 0.16, 0.162, 0.165, 0.17, 0.18, 0.20, 0.25, 0.30):
        for layer in (F.SYMBOL_LAYER, F.OTHER_LAYER, None):
            out.append(F.Fixture(f'r2_c01_{x0}_{layer}', b() + F.pipes() + [F._mark(x0, x0 + .01, layer=layer)],
                                 expect='exact_or_refuse'))
    for h in (0.002, 0.005, 0.02, 0.08, 0.2):
        out.append(F.Fixture(f'r2_thin_overlaid_{h}pt', b() + [F.FPath('thin', 'protected', [[(F.DISC_R, 0),
                             (-F.DISC_R, 0), (0, h)]], filled=True, closed=True, space='pt')] + F.pipes(),
                             expect='exact_or_refuse'))
    for vt, sym in (('ball', F.ball), ('gate', F.bowtie)):
        out.append(F.Fixture(f'r2_{vt}_rotation_61', sym() + F.pipes(), vtype=vt, angle_deg=61))
        out.append(F.Fixture(f'r2_{vt}_mark_touching', sym() + F.pipes() + [F._mark(.30, .32, -.05, .05)], vtype=vt,
                             expect='exact_or_refuse'))
    return out


def synthetic_suite(name, fixtures, lib):
    rows = []
    for fx in fixtures:
        t0 = time.perf_counter()
        cls, tpl, detail = classify_fixture(fx, lib)
        rows.append({'suite': name, 'case': fx.name, 'type': fx.vtype, 'expect': fx.expect, 'outcome': cls,
                     'template': tpl, 'detail': detail, 'seconds': round(time.perf_counter() - t0, 3)})
    return rows


def codex_suite(out, label, engine, store=None):
    env = {k: v for k, v in os.environ.items() if k != 'TENOVA_LIVE_CORRECTION'}
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    if store:
        env['TENOVA_OWNERSHIP_STORE'] = str(store)
    d = out / f'codex_{label}'
    subprocess.run([sys.executable, '-m', 'evaluation.ownership_r1.codex_cases', '--script', str(CODEX_SCRIPT),
                    '--code-root', str(ROOT), '--out', str(d), '--engine', engine], cwd=ROOT, env=env, check=True,
                   capture_output=True, timeout=1800)
    recs = json.loads((d / 'independent_adversarial.json').read_text())
    m = {'CORRECT MANIFEST': 'AUTOMATIC CORRECT', 'UNSAFE OWNERSHIP': 'UNSAFE ACCEPTANCE',
         'UNSAFE TEMPLATE ACCEPTANCE': 'UNSAFE ACCEPTANCE', 'INCOMPLETE MANIFEST': 'UNSAFE ACCEPTANCE'}
    rows = []
    for r in recs:
        refusal = r.get('refusal') or ''
        if r['verdict'] in m:
            cls = m[r['verdict']]
        elif refusal.startswith('engineer review') or refusal.startswith('competing explanation'):
            cls = 'REVIEW REQUIRED'
        elif r['case'] in ('valid_split_streams',):
            cls = 'FALSE REJECTION'        # Codex: a valid symbol split over two content streams
        else:
            cls = 'CONSERVATIVE REFUSAL'
        rows.append({'suite': f'codex50/{label}', 'case': r['case'], 'type': 'butterfly', 'outcome': cls,
                     'template': None, 'detail': (refusal or r['verdict'])[:300]})
    return rows, d


def drawing_suite(label, store, lib, enrol_sources=()):
    from recognition import pipeline
    D = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
    res = pipeline.detect(str(D), lib, ocr=False)
    L = SimpleNamespace(config=lib.config, template_store=store)
    rows = []
    with fitz.open(D) as doc:
        for c in res['candidates']:
            if c['recognition_status'] != 'classified' or c['type'] not in ('ball', 'butterfly', 'globe', 'gate'):
                continue
            fr = vr.frame_from_candidate(c)
            t0 = time.perf_counter()
            try:
                legacy = sorted([o.stream, o.start, o.end] for o in
                                vr.establish_ownership_legacy_2b(doc, doc[0], fr, c['type'], L)['owned'])
            except ow.OwnershipError:
                legacy = None
            try:
                m = vr.establish_ownership(doc, doc[0], fr, c['type'], L)
                got = sorted([o.stream, o.start, o.end] for o in m['owned'])
                cls, tpl = 'AUTOMATIC', m['template']['template_id']
                detail = 'owned set identical to the superseded resolver' if got == legacy else \
                    ('superseded resolver refused' if legacy is None else 'owned set DIFFERS from the superseded resolver')
            except E.ReviewRequired as r:
                cls, tpl, detail = 'REVIEW REQUIRED', r.proposals[0]['template']['template_id'], str(r)[:300]
            except ow.OwnershipError as e:
                cls, tpl, detail = 'REFUSED', None, f'{e.state}: {str(e)[:300]}'
            rows.append({'suite': f'drawing/{label}', 'case': c['id'], 'type': c['type'], 'outcome': cls,
                         'template': tpl, 'detail': detail, 'enrolment_source': c['id'] in enrol_sources,
                         'seconds': round(time.perf_counter() - t0, 3)})
    return rows


def legend_suite(store, lib):
    L = SimpleNamespace(config={'drawing': {'exclude_layers': lib.config['legend']['exclude_layers']}},
                        template_store=store)
    rows = []
    with fitz.open(lib.legend_path) as doc:
        for t in ('butterfly', 'ball', 'globe', 'gate'):
            try:
                m = vr.establish_ownership(doc, doc[0], lib.by_type[t].frame, t, L)
                cls, tpl, detail = 'AUTOMATIC', m['template']['template_id'], 'legend symbol against its own template'
            except E.ReviewRequired as r:
                cls, tpl, detail = 'REVIEW REQUIRED', None, str(r)[:300]
            except ow.OwnershipError as e:
                cls, tpl, detail = 'REFUSED', None, f'{e.state}: {str(e)[:300]}'
            rows.append({'suite': 'legend/self', 'case': f'legend:{t}', 'type': t, 'outcome': cls, 'template': tpl,
                         'detail': detail})
    return rows


def tables(rows):
    by = defaultdict(Counter)
    for r in rows:
        by[(r['suite'], 'ALL', '')][r['outcome']] += 1
        by[(r['suite'], r['type'], '')][r['outcome']] += 1
        if r.get('template'):
            by[(r['suite'], r['type'], r['template'])][r['outcome']] += 1
    return {' | '.join(k): dict(v) for k, v in sorted(by.items())}


def markdown(rows, meta):
    cols = sorted({r['outcome'] for r in rows}, key=lambda c: (CLASSES + ('AUTOMATIC', 'REFUSED')).index(c)
                  if c in CLASSES + ('AUTOMATIC', 'REFUSED') else 99)
    out = [f"# P4 Phase 2B-R2 ownership verification report\n", f"Generated {meta['generated']} from commit "
           f"`{meta['commit']}` (working tree {'clean' if meta['clean'] else 'MODIFIED'}).\n",
           'Templates: temporary stores approved by a SIMULATED approver. Real-drawing rows have no independent '
           'ownership ground truth.\n', '| suite | type | template | ' + ' | '.join(cols) + ' |',
           '|---|---|---|' + '---|' * len(cols)]
    for k, v in tables(rows).items():
        s, t, tpl = k.split(' | ')
        out.append(f'| {s} | {t} | {tpl} | ' + ' | '.join(str(v.get(c, '')) for c in cols) + ' |')
    out.append('\n## Cases not automatically accepted or unsafe\n')
    out.append('| suite | case | type | outcome | detail |')
    out.append('|---|---|---|---|---|')
    for r in rows:
        if r['outcome'] not in ('AUTOMATIC CORRECT', 'CONSERVATIVE REFUSAL', 'AUTOMATIC'):
            out.append(f"| {r['suite']} | {r['case']} | {r['type']} | {r['outcome']} | "
                       f"{r['detail'][:160].replace('|', '/')} |")
    return '\n'.join(out) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--no-drawing', action='store_true')
    a = ap.parse_args(argv)
    if os.environ.get('TENOVA_LIVE_CORRECTION'):
        raise SystemExit('refusing to run with TENOVA_LIVE_CORRECTION set')
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix='tenova_r2_report_'))
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    clean = not subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip()
    meta = {'generated': time.strftime('%Y-%m-%d %H:%M:%S'), 'commit': commit or 'unknown (not a git checkout)',
            'clean': clean, 'engine': E.ENGINE}
    dev = OT.lib_with(OT.dev_store())
    rows = []
    rows += synthetic_suite('dev_battery', F.battery(), dev)
    rows += synthetic_suite('r1_band_probe', band_probe.fixtures(), dev)
    rows += synthetic_suite('r2_adversarial', r2_adversarial(), dev)
    legacy_rows, d = codex_suite(tmp, 'legacy2b', 'legacy2b')
    for r in legacy_rows:
        r['suite'] = 'codex50/LEGACY-2B-resolver (superseded; reference only)'
    rows += legacy_rows
    clean_pdf = d / 'independent_fixtures' / 'clean.pdf'
    for label in ('dev', 'codex', 'legend'):
        if label == 'legend' and a.no_drawing:
            continue
        st_root = tmp / f'store_{label}'
        {'dev': lambda: stores.dev(st_root), 'codex': lambda: stores.codex(clean_pdf, st_root),
         'legend': lambda: stores.legend(st_root)}[label]()
        rows += codex_suite(tmp, f'production_{label}', 'production', st_root)[0]
    if not a.no_drawing and (ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf').exists():
        from recognition import library
        lib = library.load()
        lst, _ = stores.legend(tmp / 'd_legend')
        est, log = stores.enrolled(tmp / 'd_enrolled')
        meta['enrolment'] = log
        rows += legend_suite(lst, lib)
        rows += drawing_suite('legend_templates', lst, lib)
        rows += drawing_suite('legend_plus_enrolled', est, lib, {s for s, _ in stores.ENROL})
    (out / 'ownership_r2_report.json').write_text(json.dumps({'meta': meta, 'tables': tables(rows), 'rows': rows},
                                                             indent=1, default=str))
    (out / 'ownership_r2_report.md').write_text(markdown(rows, meta))
    tot = Counter((r['suite'], r['outcome']) for r in rows)
    for (s, o), n in sorted(tot.items()):
        print(f'{s:58} {o:22} {n}')
    unsafe = [r for r in rows if r['outcome'] == 'UNSAFE ACCEPTANCE' and 'LEGACY' not in r['suite']]
    print('UNSAFE ACCEPTANCES (production engine):', len(unsafe))
    return 1 if unsafe else 0


if __name__ == '__main__':
    sys.exit(main())
