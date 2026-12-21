"""Run the independent Codex Phase 2B adversarial battery (50 cases) against an ownership engine. P4 Phase 2B-R1.

The independent script (CODEX_P4_PHASE2B_VERIFICATION.md, scripts/tenova_p42_adversarial.py) is executed as
written: its case construction, expected symbol identities and protected identities are not modified. Only two
things are substituted, both outside the cases: the source tree it imports from (`ROOT`) and the output directory
(`OUT`), so that Codex's own records are never overwritten. With --engine other than `resolver`, the module function
`vector_replace.establish_ownership` that the script calls is replaced by a feasibility prototype before the script
runs; the script's verdict logic is unchanged.

Non-mutating: the script builds new neutral PDFs from bytes, opens them read-only and stops at ownership.

    python -m evaluation.ownership_r1.codex_cases --script S --code-root DIR --out DIR [--engine resolver|A|C]

R2 additions: --engine legacy2b (patches in vector_replace.establish_ownership_legacy_2b, the superseded resolver)
and --engine production (the unpatched R2 entry point; requires TENOVA_OWNERSHIP_STORE). 'resolver' leaves the code
root's own establish_ownership in place: the 2B resolver at R1 code roots, the Approach C engine at R2 code roots.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

LINE = re.compile(r"^ROOT=Path\('[^']*'\);OUT=ROOT\.parent$", re.M)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--script', required=True)
    ap.add_argument('--code-root', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--engine', default='resolver')
    ap.add_argument('--reference', default='codex')
    ap.add_argument('--reference-pdf', default=None)
    ap.add_argument('--tol-scale', type=float, default=1.0)
    a = ap.parse_args(argv)
    if os.environ.get('TENOVA_LIVE_CORRECTION'):
        raise SystemExit('refusing to run with TENOVA_LIVE_CORRECTION set')
    src = Path(a.script).read_text()
    if len(LINE.findall(src)) != 1:
        raise SystemExit('unexpected script layout: ROOT/OUT line not found exactly once')
    code_root, out = Path(a.code_root).resolve(), Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    patched = LINE.sub(lambda m: f'ROOT=Path({str(code_root)!r});OUT=Path({str(out)!r})', src)
    sys.path[:0] = [str(code_root), str(code_root / 'tools')]
    tol = None
    if a.engine == 'legacy2b':     # R2 code roots: the superseded Phase 2B resolver (reproduces C-01 / B2-01..03)
        from replacement import vector_replace as vr
        vr.establish_ownership = vr.establish_ownership_legacy_2b
    elif a.engine == 'production':   # R2 code roots: vector_replace.establish_ownership as shipped (Approach C)
        if not os.environ.get('TENOVA_OWNERSHIP_STORE'):
            raise SystemExit('--engine production needs TENOVA_OWNERSHIP_STORE (an explicit approved-template store)')
    elif a.engine != 'resolver':
        from replacement import vector_replace as vr
        here = Path(__file__).resolve().parent
        sys.path.append(str(here.parents[1]))   # after the exported code: replacement/* comes from code_root
        from evaluation.ownership_r1 import engines
        engines.configure(a.reference, **({'clean_pdf': a.reference_pdf} if a.reference_pdf else {}))
        tol = engines.set_tolerance(a.tol_scale)
        vr.establish_ownership = engines.ENGINES[a.engine]
    (out / 'run_meta.json').write_text(json.dumps({
        'script': str(Path(a.script).resolve()), 'script_sha256': hashlib.sha256(src.encode()).hexdigest(),
        'code_root': str(code_root), 'engine': a.engine, 'reference': a.reference,
        'tolerance': (tol if a.engine != 'resolver' else None),
        'substitution': 'ROOT and OUT only (case construction and expectations unchanged)'}, indent=1))
    g = {'__name__': '__main__', '__file__': str(Path(a.script).resolve())}
    exec(compile(patched, a.script, 'exec'), g)


if __name__ == '__main__':
    main()
