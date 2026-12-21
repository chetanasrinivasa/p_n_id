"""Vector-replacement evaluation over every classified butterfly / ball on the drawing.

For each symbol: replace butterfly -> ball or ball -> butterfly on an in-memory
copy, save to a temporary file and run the full independent verification
(replacement.apply.verify). Refusals (ReplacementError before saving) are
reported with their reason; nothing falls back to an overlay.

Single representative drawing: this measures robustness of the editing method
across the symbol instances of PSO-3005, not across drawings.

Usage:  python -m evaluation.replacement_eval [--out evaluation/results] [--limit N]
"""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

import fitz

import engine
from recognition import library as reclib, pipeline
from recognition.ocr import read_tag
from replacement.apply import verify
from replacement.vector_replace import ReplacementError, edit_document

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
SWAP = {'butterfly': 'ball', 'ball': 'butterfly'}


def run(out_dir='evaluation/results', limit=None):
    lib = reclib.load()
    sha = engine.digest(DRAWING)
    before = pipeline.detect(str(DRAWING), lib, ocr=False)
    targets = [c for c in before['candidates'] if c['recognition_status'] == 'classified' and c['type'] in SWAP]
    targets = targets[:limit] if limit else targets
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for c in targets:
            t0 = time.perf_counter()
            row = {'center': [round(v, 2) for v in c['center']], 'orientation': c['orientation'], 'from': c['type'],
                   'to': SWAP[c['type']], 'ratio': c['scale']['ratio']}
            with fitz.open(DRAWING) as d:
                tag = read_tag(d[0], c['center'], c['orientation'])
            row['valve_number'] = tag.get('parsed')
            doc = fitz.open(stream=DRAWING.read_bytes(), filetype='pdf')
            try:
                rec = edit_document(doc, 0, c, SWAP[c['type']], lib, before['candidates'])
                doc.set_metadata({**doc.metadata, 'title': 'DEMO ONLY - evaluation', 'keywords': 'vector-replacement'})
                out = Path(tmp) / 'out.pdf'
                doc.save(out, garbage=0)
            except ReplacementError as e:
                row.update(outcome='refused', reason=str(e))
                rows.append(row)
                continue
            finally:
                doc.close()
            ver = verify(DRAWING, out, sha, rec, c, before, tag, c['type'], SWAP[c['type']], lib)
            # the stamp is not drawn here, so 'Marked DEMO ONLY' cannot pass; it is not part of this evaluation
            failed = [ch['check'] for ch in ver['checks'] if not ch['passed'] and not ch['check'].startswith('Marked')]
            if tag.get('parsed') is None:   # untagged / unread valves: tag check not applicable
                failed = [f for f in failed if not f.startswith('Valve tag')]
            row.update(outcome='verified' if not failed else 'failed_verification', failed=failed,
                       source=rec['replacement_source']['kind'],
                       source_center=rec['replacement_source'].get('center'),
                       removed=len(rec['removed']), inserted=rec['inserted_count'], layer=rec['layer'],
                       seconds=round(time.perf_counter() - t0, 1))
            out.unlink()
            rows.append(row)
    summary = {'drawing': str(DRAWING.relative_to(ROOT)), 'symbols': len(rows),
               'verified': sum(r['outcome'] == 'verified' for r in rows),
               'refused': sum(r['outcome'] == 'refused' for r in rows),
               'failed_verification': sum(r['outcome'] == 'failed_verification' for r in rows),
               'note': 'One drawing; refusals are deliberate (no overlay fallback). The DEMO stamp check is excluded '
                       'because the evaluation does not stamp; the tag check is skipped for untagged valves.',
               'rows': rows}
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / 'replacement_results.json').write_text(json.dumps(summary, indent=1, default=str))
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='evaluation/results')
    ap.add_argument('--limit', type=int)
    a = ap.parse_args()
    s = run(a.out, a.limit)
    print(json.dumps({k: v for k, v in s.items() if k != 'rows'}, indent=1))
    for r in s['rows']:
        print(r['outcome'], r['from'], '->', r['to'], r['center'], r['orientation'], r['valve_number'],
              r.get('source'), r.get('source_center'), r.get('reason') or r.get('failed'))
