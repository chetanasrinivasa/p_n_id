"""Ownership template library command line (P4 Phase 2B-R2). Local files only; never edits a PDF.

    python tools/templates.py list
    python tools/templates.py show TEMPLATE_ID [--version N]
    python tools/templates.py validate TEMPLATE_ID [--version N]
    python tools/templates.py extract-legend [--created-by NAME]          # pending templates from the legend
    python tools/templates.py enrol DRAWING.pdf --type T --id ID --variant V --frame CX CY ANGLE W H \
            --spans S:START:END [S:START:END ...] [--page 0] [--created-by NAME]   # pending drawing-instance template
    python tools/templates.py approve TEMPLATE_ID --version N --approver "Full Name" [--note TEXT]
    python tools/templates.py reject|revoke TEMPLATE_ID --version N --by "Full Name" [--note TEXT]
    python tools/templates.py calibrate TEMPLATE_ID --version N --confirmed-by "Full Name" \
            --instance DRAWING.pdf CX CY ANGLE W H S:START:END[,S:START:END...] [--instance ...]

Store: local_ownership/templates (git-ignored; refused by the pre-commit guard), or $TENOVA_OWNERSHIP_STORE/templates.
Approval is always an explicit step by a named person; extraction, enrolment and calibration create PENDING versions.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _frame(vals):
    from replacement.vector_replace import frame_from_candidate
    cx, cy, ang, w, h = map(float, vals)
    return frame_from_candidate({'center': (cx, cy), 'angle_deg': ang, 'scale': {'port_spacing': w, 'end_length': h}})


def _spans(items):
    return [tuple(int(v) for v in s.split(':')) for s in items]


def main(argv=None):
    if os.environ.get('TENOVA_LIVE_CORRECTION'):
        raise SystemExit('refusing to run with TENOVA_LIVE_CORRECTION set')
    from replacement import template_library as TL
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list')
    for c in ('show', 'validate'):
        p = sub.add_parser(c)
        p.add_argument('template_id')
        p.add_argument('--version', type=int)
    p = sub.add_parser('extract-legend')
    p.add_argument('--created-by', default=None)
    p = sub.add_parser('enrol')
    p.add_argument('drawing')
    p.add_argument('--type', required=True, choices=TL.KNOWN_TYPES)
    p.add_argument('--id', required=True)
    p.add_argument('--variant', required=True)
    p.add_argument('--frame', nargs=5, required=True, metavar=('CX', 'CY', 'ANGLE', 'W', 'H'))
    p.add_argument('--spans', nargs='+', required=True)
    p.add_argument('--page', type=int, default=0)
    p.add_argument('--no-mirror', action='store_true')
    p.add_argument('--created-by', default=None)
    p = sub.add_parser('approve')
    p.add_argument('template_id')
    p.add_argument('--version', type=int, required=True)
    p.add_argument('--approver', required=True)
    p.add_argument('--note', default='')
    for c in ('reject', 'revoke'):
        p = sub.add_parser(c)
        p.add_argument('template_id')
        p.add_argument('--version', type=int, required=True)
        p.add_argument('--by', required=True)
        p.add_argument('--note', default='')
    p = sub.add_parser('calibrate')
    p.add_argument('template_id')
    p.add_argument('--version', type=int, required=True)
    p.add_argument('--confirmed-by', required=True)
    p.add_argument('--instance', nargs=7, action='append', required=True,
                   metavar=('PDF', 'CX', 'CY', 'ANGLE', 'W', 'H', 'SPANS'))
    a = ap.parse_args(argv)
    st = TL.TemplateStore()
    try:
        if a.cmd == 'list':
            for t in st.all():
                print(f"{t['template_id']:28} v{t['version']:<3} {t['component_type']:10} {t['variant'][:24]:24} "
                      f"{t['approval']['status']:9} {'VALID-APPROVED' if TL.is_approved(t) else ''} "
                      f"{t['provenance'].get('kind')}")
            print(f'store: {st.root}')
        elif a.cmd in ('show', 'validate'):
            t = st.get(a.template_id, a.version)
            if a.cmd == 'show':
                print(json.dumps({k: v for k, v in t.items() if k != 'paths'}, indent=1))
            probs = TL.validate(t)
            print('valid' if not probs else 'INVALID:\n  ' + '\n  '.join(probs))
            return 1 if probs else 0
        elif a.cmd == 'extract-legend':
            from recognition import library
            for t in TL.templates_from_legend(library.load(), a.created_by):
                try:
                    st.save(t)
                    print('pending', t['template_id'], f"v{t['version']}", TL.validate(t) or 'valid')
                except TL.TemplateError as e:
                    print('skipped', t['template_id'], e)
        elif a.cmd == 'enrol':
            import fitz
            from replacement import contentstream as cs
            want = set(_spans(a.spans))
            with fitz.open(a.drawing) as doc:
                objs = [o for o in cs.page_paths(doc, doc[a.page]) if (o.stream, o.start, o.end) in want]
            if len(objs) != len(want):
                raise TL.TemplateError('not every span names a path of the page')
            prov = {'kind': 'drawing_instance', 'document': Path(a.drawing).name,
                    'document_sha256': TL.sha256_file(a.drawing), 'page': a.page, 'created_by': a.created_by,
                    'selection': 'engineer-selected path spans'}
            t = TL.template_from_paths(a.id, a.type, a.variant, objs, _frame(a.frame), prov, not a.no_mirror)
            st.save(t)
            print('pending', a.id, 'v1', TL.validate(t) or 'valid', '- approval is a separate step')
        elif a.cmd == 'approve':
            st.approve(a.template_id, a.version, a.approver, a.note)
            print('approved', a.template_id, f'v{a.version}', 'by', a.approver)
        elif a.cmd in ('reject', 'revoke'):
            getattr(st, a.cmd)(a.template_id, a.version, a.by, a.note)
            print(a.cmd + 'd' if a.cmd == 'revoke' else 'rejected', a.template_id, f'v{a.version}')
        elif a.cmd == 'calibrate':
            import fitz
            from replacement import contentstream as cs
            from replacement import ownership_engine as E
            t = st.get(a.template_id, a.version)
            ms = []
            for pdf, cx, cy, ang, w, h, spans in a.instance:
                with fitz.open(pdf) as doc:
                    objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
                sp = _spans(spans.split(','))
                dev = E.measure_instance(objs, layers, _frame((cx, cy, ang, w, h)), t, sp)
                ms.append({'instance': {'document': Path(pdf).name, 'document_sha256': TL.sha256_file(pdf),
                                        'frame': [cx, cy, ang, w, h], 'spans': [list(s) for s in sp]},
                           'max_deviation': dev})
                print(f'instance {Path(pdf).name} {spans[:40]}: max deviation {dev:.5f} W')
            n = TL.calibrate(t, ms, a.confirmed_by)
            st.save(n)
            print('pending', n['template_id'], f"v{n['version']}", 'eps_line', n['tolerance']['eps_line'])
    except TL.TemplateError as e:
        print('refused:', e, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
