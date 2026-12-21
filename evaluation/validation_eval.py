"""P2C evaluation: validate PSO-3005 against synthetic spec rev A and rev B with the actual PSM.
Writes evaluation/results/validation_results.json (customer-derived: local only). Run: python -m evaluation.validation_eval
"""
import json
from pathlib import Path

from recognition import pipeline
from association import associate
from validation import run, rules

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
PSM = ROOT / 'inputs' / '214THP1-SPINM-PSM-1000-001-7P00.docx'
SPECS = {'A': ROOT / 'specs/synthetic/SYN-VSS-001_revA.pdf', 'B': ROOT / 'specs/synthetic/SYN-VSS-001_revB.pdf'}


def main():
    det = pipeline.detect(str(DRAWING))
    pipe = associate.public(associate.analyze(str(DRAWING), det['candidates']))
    out = {'diff': rules.diff(rules.extract(SPECS['A']), rules.extract(SPECS['B']))}
    for rev, spec in SPECS.items():
        res = run.analyze(DRAWING, spec, PSM, detections=det, pipeline_result=pipe)
        out[rev] = {'summary': res['summary'], 'timings': res['timings'], 'psm_issues': res['psm_issues'],
                    'psm_lines': {k: v['status'] for k, v in res['psm_lines'].items()},
                    'findings': [{'valve': f['valve_number'], 'symbol': f['symbol_type'], 'status': f['status'],
                                  'required': f.get('required_type') or f.get('required_types'),
                                  'rules': f.get('governing_rules'), 'explanation': f['explanation'],
                                  'psm': (f.get('psm') or {}).get('status'), 'code': f['code_consistency']['status']}
                                 for f in res['findings']]}
    p = ROOT / 'evaluation' / 'results' / 'validation_results.json'
    p.write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: out[k]['summary'] for k in SPECS}, indent=1), json.dumps(out['diff']))


if __name__ == '__main__':
    main()
