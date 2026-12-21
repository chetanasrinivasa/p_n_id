"""Approved-template stores for R2 internal verification (P4 Phase 2B-R2). Research/verification scaffolding.

Every store here is TEMPORARY and every approval is made by a clearly labelled SIMULATED approver. In production an
approval is an explicit act by a named engineer (tools/templates.py approve --approver NAME); nothing here writes the
production store (local_ownership/templates).

    python -m evaluation.ownership_r2.stores --kind dev|codex|legend|enrolled --out DIR [--codex-clean PDF]
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

from replacement import contentstream as cs  # noqa: E402
from replacement import ownership as ow  # noqa: E402
from replacement import template_library as TL  # noqa: E402
from replacement.vector_replace import frame_from_candidate  # noqa: E402

SIMULATED = 'simulated engineer approval (R2 internal verification only)'
# Drawing instances enrolled in R1 (P4_PHASE2B_R1_FEASIBILITY_RESULTS.md): one instance of each variant that the
# legend does not reproduce. The "engineer's" path selection is simulated by the legacy resolver's owned set for that
# instance, as in R1; the instance itself is reported separately because matching itself is circular.
ENROL = (('p1-g007', 'ball'), ('p1-g016', 'butterfly'), ('p1-g047', 'butterfly'), ('p1-g011', 'gate'))
CODEX_FRAME = {'center': (100., 100.), 'angle_deg': 0, 'scale': {'port_spacing': 20, 'end_length': 12}}


def _store(root=None):
    """Store at <root>/templates, the layout TENOVA_OWNERSHIP_STORE=<root> selects."""
    return TL.TemplateStore((Path(root) if root else Path(tempfile.mkdtemp(prefix='tenova_r2_store_'))) / 'templates')


def _approve_all(st, templates, note):
    out = []
    for t in templates:
        st.save(t)
        try:
            st.approve(t['template_id'], t['version'], SIMULATED, note)
            out.append((t['template_id'], 'approved', ''))
        except TL.TemplateError as e:
            st.reject(t['template_id'], t['version'], SIMULATED, f'does not validate: {e}')
            out.append((t['template_id'], 'rejected', str(e)))
    return out


def dev(root=None):
    import ownership_templates as OT
    return OT.dev_store(root=_store(root).root), [('*-dev', 'approved', '')]


def codex(clean_pdf, root=None):
    st = _store(root)
    with fitz.open(clean_pdf) as doc:
        objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
    sel = [o for o in objs if not o.clip and o.subpaths and layers.get(o.oc) == 'VALVES']
    prov = {'kind': 'synthetic', 'document': Path(clean_pdf).name, 'document_sha256': TL.sha256_file(clean_pdf),
            'construction': "Codex Phase 2B 'clean' case", 'created_by': 'evaluation/ownership_r2/stores.py'}
    t = TL.template_from_paths('butterfly-codexclean', 'butterfly', 'codex-clean', sel,
                               frame_from_candidate(CODEX_FRAME), prov)
    return st, _approve_all(st, [t], 'Codex clean fixture as the approved butterfly')


def legend(root=None):
    from recognition import library
    st = _store(root)
    return st, _approve_all(st, TL.templates_from_legend(library.load(), 'evaluation/ownership_r2/stores.py'),
                            'legend PSO-0100 regions')


def enrolled(root=None, drawing=None):
    """Legend templates plus drawing-instance templates (simulated engineer enrolment and approval)."""
    from recognition import library, pipeline
    lib = library.load()
    st, log = legend(root)
    drawing = Path(drawing or ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf')
    digest = TL.sha256_file(drawing)
    cands = {c['id']: c for c in pipeline.detect(str(drawing), lib, ocr=False)['candidates']}
    with fitz.open(drawing) as doc:
        objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
    temps = []
    for label, vt in ENROL:
        fr = frame_from_candidate(cands[label])
        sel = ow.resolve(objs, layers, fr, vt, tuple(lib.config['drawing']['exclude_layers']))['owned']
        prov = {'kind': 'drawing_instance', 'document': drawing.name, 'document_sha256': digest, 'instance': label,
                'selection': 'legacy resolver owned set standing in for an engineer selection (R1/R2 simulation)',
                'created_by': 'evaluation/ownership_r2/stores.py'}
        temps.append(TL.template_from_paths(f'{vt}-{label}', vt, f'drawing {label}', sel, fr, prov))
    return st, log + _approve_all(st, temps, 'drawing-instance enrolment (simulated)')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--kind', required=True, choices=('dev', 'codex', 'legend', 'enrolled'))
    ap.add_argument('--out', required=True)
    ap.add_argument('--codex-clean')
    a = ap.parse_args(argv)
    st, log = {'dev': lambda: dev(a.out), 'codex': lambda: codex(a.codex_clean, a.out), 'legend': lambda: legend(a.out),
               'enrolled': lambda: enrolled(a.out)}[a.kind]()
    for row in log:
        print(*row, sep='\t')
    print('store', st.root)


if __name__ == '__main__':
    main()
