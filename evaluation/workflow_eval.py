"""P2E evidence: full integrated workflow on PSO-3005 with synthetic spec rev A.
Approve 4300 and 4307, resolve conflict 4305 -> gate, reject 1179; apply 4300 (sequential step), then 4307 + 4305
(one batch transaction); revalidate; write the corrected PDF, change report and before/after crops.
Writes evaluation/results/p2e/ (customer-derived: local only, not committed). Run: python -m evaluation.workflow_eval
"""
import json
import time
from pathlib import Path

import fitz

import review as rv

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
PSM = ROOT / 'inputs' / '214THP1-SPINM-PSM-1000-001-7P00.docx'
SPEC = ROOT / 'specs' / 'synthetic' / 'SYN-VSS-001_revA.pdf'
OUT = ROOT / 'evaluation' / 'results' / 'p2e'


def crops(before, after, centers, path):
    tiles = []
    for src in (before, after):
        with fitz.open(src) as d:
            row = [d[0].get_pixmap(matrix=fitz.Matrix(5, 5), clip=fitz.Rect(x - 40, y - 28, x + 40, y + 28))
                   for x, y in centers]
        tiles.append(row)
    w, h = tiles[0][0].width, tiles[0][0].height
    out = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, w * len(centers), h * 2), False)
    out.set_rect(out.irect, (255, 255, 255))
    for r, row in enumerate(tiles):
        for c, pm in enumerate(row):
            pm.set_origin(c * w, r * h)
            out.copy(pm, pm.irect)
    out.save(path)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    s, t = {}, {}
    rv.set_inputs(s, (DRAWING.name, DRAWING.read_bytes()), (SPEC.name, SPEC.read_bytes()), (PSM.name, PSM.read_bytes()))
    t0 = time.perf_counter()
    assert rv.analyze(s), s.get('ev_error')
    t['analysis_s'] = round(time.perf_counter() - t0, 1)
    v = {f['valve_number']: f['finding_id'] for f in s['ev_analysis']['findings'] if f['valve_number']}
    rv.decide(s, v['4300'], 'approve', 'Demo engineer')
    rv.decide(s, v['4307'], 'approve', 'Demo engineer')
    rv.decide(s, v['4305'], 'approve', 'Demo engineer', 'conflict resolved by engineer', resolved_type='gate')
    rv.decide(s, v['1179'], 'reject', 'Demo engineer', 'duty not shown on P&ID')
    t0 = time.perf_counter()
    r1 = rv.apply_corrections(s, [v['4300']], confirm=True, reviewer='Demo engineer')
    t['sequential_step_s'] = round(time.perf_counter() - t0, 1)
    t0 = time.perf_counter()
    r2 = rv.apply_corrections(s, [v['4307'], v['4305']], confirm=True, reviewer='Demo engineer')
    t['batch_2_s'] = round(time.perf_counter() - t0, 1)
    t0 = time.perf_counter()
    rev = rv.revalidate(s)
    t['revalidation_s'] = round(time.perf_counter() - t0, 1)
    (OUT / 'corrected_vector_DEMO_ONLY.pdf').write_bytes(rv.corrected_pdf_bytes(s))
    rep = rv.change_report(s)
    rep['timings'] = t
    (OUT / 'change_report_DEMO_ONLY.json').write_text(json.dumps(rep, indent=1, default=str))
    centers = [rv.finding(s, x['finding_id'])['facts']['center'] for x in rep['corrections']]
    crops(DRAWING, OUT / 'corrected_vector_DEMO_ONLY.pdf', centers, OUT / 'before_after.png')
    print(json.dumps({'statuses': [r1['status'], r2['status']], 'timings': t, 'revalidation_passed': rev['passed'],
                      'before': rev['summary_before'], 'after': rev['summary_after'],
                      'changed_rows': [r for r in rev['rows'] if r['corrected'] or r['before'] != r['after']]},
                     indent=1, default=str))
    s['ev_workdir'].cleanup()


if __name__ == '__main__':
    main()
