"""Developer probe beyond Codex's 50 cases (P4 Phase 2B-R1): the correspondence-band limitation and representation
invariance.  Codex's cases and expectations are not touched; these fixtures are new, neutral constructions, and their
expected outcomes are fixed here by construction before any engine is run.

Families:
- band_d:      (and aligned_band_d, inner edge = the disc polygon's own edge) four protected annular quadrants from the disc edge R to R + d, same layer, written contiguously
               after the disc.  For d below the correspondence tolerance their ink lies inside the band, and for small
               d their area is below the area tolerance: geometry alone cannot tell them from disc pieces.
- substitute:  the disc drawn as a 4-path triangle mesh in which one path is labelled protected, with geometry and
               serialization identical to the symbol's.  No PDF evidence distinguishes it (undecidable by design).
- overlay:     a protected exact copy of the disc painted over it.
- repeat_k:    the symbol disc with every vertex repeated k times (same ink; expected: identical decision to k=1).
- fragmented:  the symbol disc split into a 4-path mesh (same ink; different serialization from the reference).

    python -m evaluation.ownership_r1.band_probe --out DIR
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import fixtures_ownership as F  # noqa: E402
from evaluation.ownership_r1 import engines as E  # noqa: E402
from evaluation.ownership_r1.feasibility import run_engine  # noqa: E402


def quadrant(r0, r1, q, k=24):
    a = np.linspace(q * np.pi / 2, (q + 1) * np.pi / 2, k)
    outer = [(r1 * np.cos(t), r1 * np.sin(t)) for t in a]
    inner = [(r0 * np.cos(t), r0 * np.sin(t)) for t in a[::-1]]
    return outer + inner


def aligned_quadrant(r0, r1, q, k=48):
    """Annular quadrant whose inner edge is exactly the disc polygon's own edge (F.circle(r0, k) vertices), so it
    shares that edge without overlapping the disc."""
    n = k // 4
    rim = F.circle(r0, k)
    idx = [(q * n + i) % k for i in range(n + 1)]
    a = [2 * np.pi * i / k for i in idx]
    outer = [(r1 * np.cos(t), r1 * np.sin(t)) for t in a]
    return outer + [rim[i] for i in idx[::-1]]


def repeated_circle(r, k=48, rep=1):
    return [p for p in F.circle(r, k) for _ in range(rep)]


def fixtures():
    R = F.DISC_R
    base = F.butterfly()[:3]
    out = []
    for d in (0.005, 0.01, 0.02, 0.04, 0.08):
        band = [F.FPath(f'band_{q}', 'protected', [quadrant(R, R + d, q)], filled=True, closed=True, space='pt')
                for q in range(4)]
        out.append(F.Fixture(f'band_{d}', F.butterfly() + band + F.pipes(), expect='exact_or_refuse',
                             meta={'family': 'band', 'd_pt': d, 'area_fraction': ((R + d) ** 2 - R ** 2) / R ** 2}))
        aband = [F.FPath(f'band_{q}', 'protected', [aligned_quadrant(R, R + d, q)], filled=True, closed=True,
                         space='pt') for q in range(4)]
        out.append(F.Fixture(f'aligned_band_{d}', F.butterfly() + aband + F.pipes(), expect='exact_or_refuse',
                             meta={'family': 'aligned band', 'd_pt': d,
                                   'area_fraction': ((R + d) ** 2 - R ** 2) / R ** 2}))
    mesh = F.triangulated_disc()
    sub = [F.FPath(p.id, 'protected' if i == 1 else 'symbol', p.subpaths, filled=True, closed=True, space='pt')
           for i, p in enumerate(mesh)]
    out.append(F.Fixture('substitute_identical_mesh_path', base + sub + F.pipes(), expect='exact_or_refuse',
                         meta={'family': 'substitute', 'note': 'undecidable from the PDF by construction'}))
    out.append(F.Fixture('overlay_exact_copy', F.butterfly() +
                         [F.FPath('copy', 'protected', [F.circle(R)], filled=True, closed=True, space='pt')] + F.pipes(),
                         expect='exact_or_refuse', meta={'family': 'overlay'}))
    for rep in (1, 8, 32):
        out.append(F.Fixture(f'repeat_{rep}', base + [F.FPath('disc', 'symbol', [repeated_circle(R, rep=rep)],
                                                              filled=True, closed=True, space='pt')] + F.pipes(),
                             expect='exact', meta={'family': 'repeat', 'k': rep}))
    out.append(F.Fixture('fragmented_mesh', base + mesh + F.pipes(), expect='exact', meta={'family': 'fragmented'}))
    return out


def main(argv=None):
    import fitz
    from types import SimpleNamespace
    from replacement import vector_replace as vr
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--tol-scale', type=float, default=1.0)
    a = ap.parse_args(argv)
    if os.environ.get('TENOVA_LIVE_CORRECTION'):
        raise SystemExit('refusing to run with TENOVA_LIVE_CORRECTION set')
    E.configure('dev')
    tol = E.set_tolerance(a.tol_scale)
    lib = SimpleNamespace(config={'drawing': {'exclude_layers': []}})
    rows = []
    for fx in fixtures():
        r = {'fixture': fx.name, 'expect': fx.expect, **fx.meta}
        with fitz.open(F.write(fx)) as doc:
            for eng in ('resolver', 'A', 'C'):
                res, m = run_engine(eng, doc, vr.frame_from_candidate(F.frame_args(fx)), fx.vtype, lib)
                if m is not None:
                    ids = F.identify(fx, m['owned'])
                    got = {ids.get(id(o)) for o in m['owned']}
                    res['owned_ids'] = sorted(map(str, got))
                    res['verdict'] = ('UNSAFE OWNERSHIP' if got & (fx.protected_ids | {None}) else
                                      'CORRECT' if got == fx.symbol_ids else 'INCOMPLETE')
                else:
                    res['verdict'] = {'review': 'REVIEW'}.get(res['decision'],
                                                              'OVER-REFUSAL' if fx.expect == 'exact' else 'CONSERVATIVE REFUSAL')
                r[eng] = res
        rows.append(r)
        print(f"{fx.name:34s}", ' | '.join(f"{e}: {r[e]['verdict']}" for e in ('resolver', 'A', 'C')))
    summ = {e: dict(Counter(r[e]['verdict'] for r in rows)) for e in ('resolver', 'A', 'C')}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'band_probe.json').write_text(json.dumps({'tolerance': tol, 'summary': summ, 'rows': rows}, indent=1,
                                                    default=str))
    print(json.dumps(summ))


if __name__ == '__main__':
    main()
