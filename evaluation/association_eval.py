"""P2B evaluation on PSO-3005: pipeline network, line-tag extraction and valve association.

Writes (customer-derived, kept local, not committed):
  evaluation/results/association_results.json
  evaluation/results/p2b/*.png  (annotated overlays)
Ground truth: evaluation/ground_truth_association_pso3005.json (AI visual annotation, not SME-verified).
Run: python -m evaluation.association_eval
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from association import associate, overlay
from recognition import pipeline

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
GT = Path(__file__).with_name('ground_truth_association_pso3005.json')
OUT = Path(__file__).with_name('results')
REGIONS = {'qcw_header': (250, 470, 1150, 650), 'qcr_pumps': (250, 1150, 1440, 1530),
           'vent_relief': (1000, 30, 1700, 460), 'pg_inlets': (60, 640, 560, 1100)}


def score(valves, gt):
    rows, by_num = [], {}
    for v in valves:
        num = (v.get('valve_label') or {}).get('valve_number')
        if num:
            by_num.setdefault(num, []).append(v)
    for num, exp in gt['expected'].items():
        got = by_num.get(num, [])
        if len(got) != 1:
            rows.append({'valve': num, 'outcome': 'not_found' if not got else 'duplicate_label', 'expected': exp})
            continue
        v = got[0]
        line = v['line_tag']['normalized'] if v['line_tag'] else None
        if exp['line'] is None and 'acceptable_states' in exp:
            ok = v['state'] in exp['acceptable_states']
            outcome = 'correct_uncertain' if ok else ('wrong' if line else 'missed')
        elif exp['line'] is None:
            outcome = 'correct_unresolved' if line is None else 'wrong'
        else:
            outcome = ('correct' if line == exp['line'] else 'wrong') if line else 'missed'
        rows.append({'valve': num, 'state': v['state'], 'predicted': line, 'expected': exp['line'], 'outcome': outcome,
                     'reasons': v['reasons']})
    agg = {}
    for r in rows:
        agg[r['outcome']] = agg.get(r['outcome'], 0) + 1
    sup = [r for r in rows if r.get('state') == 'algorithmically_supported']
    prov = [r for r in rows if r.get('state') == 'provisional']
    return rows, {'outcomes': agg, 'annotated_valves': len(rows),
                  'supported': len(sup), 'supported_correct': sum(r['outcome'] == 'correct' for r in sup),
                  'provisional': len(prov), 'provisional_correct': sum(r['outcome'] == 'correct' for r in prov),
                  'wrong_line_assigned': sum(r['outcome'] == 'wrong' for r in rows)}


def main():
    sha = hashlib.sha256(DRAWING.read_bytes()).hexdigest()
    t0 = time.perf_counter()
    det = pipeline.detect(str(DRAWING), ocr=False)
    t1 = time.perf_counter()
    res = associate.analyze(str(DRAWING), det['candidates'], ocr_check=True)
    pub = associate.public(res)
    gt = json.loads(GT.read_text())
    rows, agg = score(pub['valves'], gt)
    tags = pub['line_tags']
    cmp = [t.get('ocr_agrees_with_embedded_text') or {} for t in tags]
    ocr = {'checked': len(tags), 'exact': sum(bool(c.get('exact')) for c in cmp),
           'similarity_ge_0.9': sum(c.get('similarity', 0) >= 0.9 for c in cmp),
           'min_similarity': min((c.get('similarity', 0) for c in cmp), default=None),
           'note': 'OCR is an independent cross-check only; values come from the embedded drawing text'}
    out = {'drawing': DRAWING.name, 'sha256': sha, 'config_version': pub['config_version'],
           'network': pub['summary'], 'state_counts': pub['state_counts'],
           'line_tags': {'extracted': len(tags), 'valid_format': sum(t['parsed']['valid_format'] for t in tags),
                         'attached': sum(t['attachment_status'] == 'attached' for t in tags),
                         'ambiguous': sum(t['attachment_status'] == 'ambiguous' for t in tags),
                         'unassociated': sum(t['attachment_status'] == 'unassociated' for t in tags),
                         'ocr_cross_check': ocr},
           'evaluation': agg, 'rows': rows,
           'timings': {'p2a_detection_s': round(t1 - t0, 2), **pub['timings']},
           'tags': [{k: t[k] for k in ('id', 'raw_text', 'normalized', 'attachment_status', 'attachment')}
                    | {'raw_ocr': (t.get('raw_ocr') or {}).get('raw'), 'ocr_agrees': t.get('ocr_agrees_with_embedded_text'),
                       'issues': t['parsed']['issues']} for t in tags],
           'valves': [{k: v[k] for k in ('valve_id', 'type', 'center', 'state', 'reasons')}
                      | {'label': v['valve_label'], 'line': v['line_tag'] and v['line_tag']['normalized'],
                         'size': v['evidence'].get('size')} for v in pub['valves']]}
    OUT.mkdir(exist_ok=True)
    (OUT / 'association_results.json').write_text(json.dumps(out, indent=1, default=str))
    img = OUT / 'p2b'
    img.mkdir(exist_ok=True)
    for name, clip in REGIONS.items():
        (img / f'{name}.png').write_bytes(overlay.render(str(DRAWING), pub, clip=clip, scale=1.6))
    v4300 = next((v for v in pub['valves'] if (v['valve_label'] or {}).get('valve_number') == '4300'), None)
    if v4300:
        (img / 'valve_4300_path.png').write_bytes(overlay.render(str(DRAWING), pub, clip=REGIONS['qcw_header'],
                                                                 scale=1.6, highlight_valve=v4300['valve_id']))
    (img / 'pipes_only_layers.png').write_bytes(overlay.render(
        str(DRAWING), pub, clip=REGIONS['qcw_header'], scale=1.6, show_tags=False,
        hide_layers=('I01INSTRUMENTOS', 'I13PNEUMATIC SIGNAL', 'I11CONNSOFTWARE', 'ITTEXT')))
    print(json.dumps({k: out[k] for k in ('network', 'state_counts', 'line_tags', 'evaluation', 'timings')}, indent=1))
    assert hashlib.sha256(DRAWING.read_bytes()).hexdigest() == sha, 'input changed'


if __name__ == '__main__':
    main()
