"""P2D evidence: before/after images, layer visibility, recognition before/after, refused cases, sequential edits.

Writes to evaluation/results/p2d/. Revised PDFs are written to a temporary directory only; the input drawing is
read-only throughout (its SHA-256 is checked at the end).

Usage:  python -m evaluation.p2d_evidence
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageDraw

import engine
from recognition import library as reclib, pipeline
from replacement import contentstream as cs
from replacement.apply import apply_vector
from replacement.vector_replace import (INTERIOR, ReplacementError, _enters_interior, _layer, edit_document,
                                        frame_from_candidate)

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
SPEC = ROOT / 'demo_customer_spec.pdf'
OUT = ROOT / 'evaluation' / 'results' / 'p2d'
FITTINGS = 'I15P FITTINGS'


def near(cands, xy, tol=1.0):
    return next(c for c in cands if np.hypot(c['center'][0] - xy[0], c['center'][1] - xy[1]) < tol)


def crop(path_or_doc, center, half=24, zoom=6, layer_off=None):
    doc = fitz.open(path_or_doc) if not isinstance(path_or_doc, fitz.Document) else path_or_doc
    if layer_off:
        x = next(k for k, v in doc.get_ocgs().items() if v['name'] == layer_off)
        doc.set_layer(-1, off=[x])
        doc = fitz.open(stream=doc.tobytes(), filetype='pdf')
    r = fitz.Rect(center[0] - half, center[1] - half * .75, center[0] + half, center[1] + half * .75)
    pix = doc[0].get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=r, alpha=False)
    return Image.frombytes('RGB', (pix.width, pix.height), pix.samples)


def strip(images, labels, path):
    w = sum(i.width for i in images) + 12 * (len(images) - 1)
    h = max(i.height for i in images) + 26
    canvas = Image.new('RGB', (w, h), 'white')
    d = ImageDraw.Draw(canvas)
    x = 0
    for im, lab in zip(images, labels):
        canvas.paste(im, (x, 26))
        d.text((x + 4, 6), lab, fill=(20, 40, 75))
        x += im.width + 12
    canvas.save(path)


def summary_at(cands, xy):
    hits = [c for c in cands if np.hypot(c['center'][0] - xy[0], c['center'][1] - xy[1]) < 1]
    return [{k: c[k] for k in ('type', 'recognition_status', 'match_score', 'bbox', 'source_layers',
                               'candidate_generators')} | {'ports': c['ports']} for c in hits]


def counts(cands):
    return dict(sorted(pipeline.counts_by_type(cands).items()))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    lib = reclib.load()
    sha0 = engine.digest(DRAWING)
    before = pipeline.detect(str(DRAWING), lib, ocr=False)
    tmp = Path(tempfile.mkdtemp(prefix='p2d_'))
    evidence = {'drawing': str(DRAWING.relative_to(ROOT)), 'input_sha256': sha0}

    # 1. approved replacement of 4300 through the full apply path (as the workbench does)
    rep = engine.inspect(DRAWING, SPEC)
    out4300 = tmp / 'revised_4300.pdf'
    change = apply_vector(DRAWING, SPEC, rep, out4300, confirm=True)
    evidence['apply_4300'] = {k: change[k] for k in ('status', 'valve_number', 'from', 'to', 'output_sha256')} | {
        'edit': {k: change['edit'][k] for k in ('layer', 'oc_property', 'ocg_xref', 'content_stream_xref',
                                                'stream_copied_because_shared', 'inserted_count',
                                                'replacement_source', 'stroke_state', 'frame')} | {
            'removed_paths': len(change['edit']['removed'])},
        'checks': [{k: ch[k] for k in ('check', 'passed', 'detail') if k in ch} | (
            {'status': ch['status']} if 'status' in ch else {}) for ch in change['verification']['checks']]}

    # 2. independent vector recognition before / after
    after = pipeline.detect(str(out4300), lib, ocr=False)
    xy = (342.6, 535.18)
    diff = sorted(set((round(c['center'][0], 1), round(c['center'][1], 1), c['type'], c['recognition_status'])
                      for c in before['candidates']) ^
                  set((round(c['center'][0], 1), round(c['center'][1], 1), c['type'], c['recognition_status'])
                      for c in after['candidates']))
    evidence['recognition_before_after_4300'] = {
        'capability_after': after['capability']['kind'], 'at_4300_before': summary_at(before['candidates'], xy),
        'at_4300_after': summary_at(after['candidates'], xy), 'counts_before': counts(before['candidates']),
        'counts_after': counts(after['candidates']), 'all_differences': diff}

    # 3. layer visibility: fittings on / off, original and revised
    imgs = [crop(DRAWING, xy), crop(out4300, xy), crop(DRAWING, xy, layer_off=FITTINGS),
            crop(out4300, xy, layer_off=FITTINGS)]
    strip(imgs, ['original, fittings ON', 'revised, fittings ON', 'original, fittings OFF', 'revised, fittings OFF'],
          OUT / 'layer_visibility_4300.png')
    a = np.asarray(imgs[2]).astype(int)
    b = np.asarray(imgs[3]).astype(int)
    evidence['layer_visibility_4300'] = {'region_pixels_differing_with_fittings_off': int(np.any(a != b, 2).sum()),
                                         'region_pixels_differing_with_fittings_on': int(np.any(
                                             np.asarray(imgs[0]) != np.asarray(imgs[1]), 2).sum())}
    with fitz.open(out4300) as d:   # whole-sheet view with fittings off, to show the layer still toggles as one
        x = next(k for k, v in d.get_ocgs().items() if v['name'] == FITTINGS)
        d.set_layer(-1, off=[x])
        d2 = fitz.open(stream=d.tobytes(), filetype='pdf')
        d2[0].get_pixmap(matrix=fitz.Matrix(.6, .6), clip=fitz.Rect(250, 430, 900, 700)).save(
            OUT / 'layer_off_region_A_revised.png')
    with fitz.open(out4300) as d:
        d[0].get_pixmap(matrix=fitz.Matrix(.6, .6) * 1, clip=fitz.Rect(250, 430, 900, 700)).save(
            OUT / 'layer_on_region_A_revised.png')

    # 4. before/after images of representative replacements (legend source and project-block source)
    cases = [((342.6, 535.18), 'ball', '4300 butterfly->ball (legend)'),
             ((581.46, 562.6), 'butterfly', '4303 vertical ball->butterfly (legend)'),
             ((715.32, 613.78), 'ball', '4307 compact butterfly->ball (drawing block)'),
             ((375.12, 562.66), 'butterfly', '4301 vertical compact ball->butterfly (drawing block)'),
             ((1320.54, 815.14), 'butterfly', '4071 ball->butterfly next to equipment')]
    ims, labs = [], []
    for xy_c, t, label in cases:
        c = near(before['candidates'], xy_c)
        doc = fitz.open(stream=DRAWING.read_bytes(), filetype='pdf')
        rec = edit_document(doc, 0, c, t, lib, before['candidates'])
        ims += [crop(DRAWING, xy_c), crop(doc, xy_c)]
        labs += [label.split(' ')[0] + ' before', f"after ({rec['replacement_source']['kind']})"]
        strip(ims[-2:], [label + ' / before', 'after'], OUT / f"before_after_{label.split(' ')[0]}.png")

    # 5. refused cases with the intersecting geometry highlighted
    refused = []
    for xy_c in ((1196.88, 819.34), (1197.48, 884.68), (1319.94, 884.68)):
        c = near(before['candidates'], xy_c)
        doc = fitz.open(stream=DRAWING.read_bytes(), filetype='pdf')
        try:
            edit_document(doc, 0, c, 'butterfly', lib, before['candidates'])
            reason = 'NOT REFUSED'
        except ReplacementError as e:
            reason = str(e)
        hl = fitz.open(stream=DRAWING.read_bytes(), filetype='pdf')
        page = hl[0]
        objs = cs.page_paths(hl, page)
        layers = cs.oc_layers(hl, page)
        fr = frame_from_candidate(c)
        lim = .54
        inside_layers = {}
        for o in objs:
            if o.clip or not o.subpaths or _layer(o, layers) in lib.config['drawing']['exclude_layers']:
                continue
            inside = (np.abs(fr.to_canonical(o.points())) <= lim).all()
            crosses = not inside and _enters_interior(o, fr, INTERIOR)
            if inside or crosses:
                lay = _layer(o, layers)
                inside_layers.setdefault(lay, [0, 0])[0 if inside else 1] += 1
                colour = (.1, .3, .8) if inside and lay == FITTINGS else (.85, .1, .1)
                for sp in o.subpaths:
                    page.draw_polyline([fitz.Point(*p) for p in sp], color=colour, width=.6, overlay=True)
        name = f'refused_{round(xy_c[0])}_{round(xy_c[1])}.png'
        strip([crop(DRAWING, xy_c, half=30), crop(hl, xy_c, half=30)],
              ['as drawn', 'blue: I15P FITTINGS paths in envelope; red: other layers inside/crossing'], OUT / name)
        refused.append({'center': list(xy_c), 'tag': c.get('valve_number'), 'reason': reason,
                        'paths_by_layer_[inside_envelope, crossing_body]': inside_layers, 'image': name})
    evidence['refused_cases'] = refused

    # 6. sequential replacement in the same PDF: 4300 -> 4302 -> 4307 (compact), each verified on the previous copy
    rule = engine.read_spec(SPEC)
    seq, prev, outputs = [], DRAWING, []
    for i, (vn, xy_c) in enumerate((('4300', (342.6, 535.18)), ('4302', (549.42, 535.18)),
                                    ('4307', (715.32, 613.78)))):
        c = near(before['candidates'], xy_c)
        report = {'source_sha256': engine.digest(prev), 'rule': {**rule, 'valve_number': vn},
                  'finding': {'provisional_result': 'MISMATCH', 'actual': 'butterfly', 'expected': 'ball',
                              'candidate_id': 'seq'},
                  'candidates': [{**c, 'id': 'seq'}]}
        out = tmp / f'seq_{i + 1}.pdf'
        ch = apply_vector(prev, SPEC, report, out, confirm=True)
        failed = [x['check'] for x in ch['verification']['checks'] if not x['passed']]
        seq.append({'step': i + 1, 'valve': vn, 'input_sha256': report['source_sha256'][:16],
                    'output_sha256': ch['output_sha256'][:16], 'source': ch['edit']['replacement_source']['kind'],
                    'stamp_added': ch['edit']['stamp_added'], 'checks_passed': len(ch['verification']['checks']) -
                    len(failed), 'checks_failed': failed})
        outputs.append(out)
        prev = out
    final = pipeline.detect(str(prev), lib, ocr=False)
    with fitz.open(outputs[0]) as d1, fitz.open(prev) as d3:
        o1 = [o for o in cs.page_paths(d1, d1[0])]
        o3 = [o for o in cs.page_paths(d3, d3[0])]
    fr = frame_from_candidate(near(before['candidates'], (342.6, 535.18)))

    def in_env(objs):
        return [tuple((op, tuple(np.round(np.asarray(p, float).ravel(), 3))) for op, p in o.items)
                for o in objs if not o.clip and o.subpaths and (np.abs(fr.to_canonical(o.points())) <= .54).all()]
    evidence['sequential'] = {
        'steps': seq,
        'final_recognition': {vn: summary_at(final['candidates'], xy_c) for vn, xy_c in
                              (('4300', (342.6, 535.18)), ('4302', (549.42, 535.18)), ('4307', (715.32, 613.78)))},
        'step1_replacement_geometry_identical_in_final': in_env(o1) == in_env(o3),
        'final_counts': counts(final['candidates'])}
    strip([crop(prev, xy_c) for _, xy_c in (('4300', (342.6, 535.18)), ('4302', (549.42, 535.18)),
                                             ('4307', (715.32, 613.78)))], ['4300 after step 3', '4302 after step 3',
                                                                             '4307 after step 3'],
          OUT / 'sequential_final.png')

    evidence['input_unchanged_after_all_operations'] = engine.digest(DRAWING) == sha0
    (OUT / 'p2d_evidence.json').write_text(json.dumps(evidence, indent=1, default=str))
    return evidence


if __name__ == '__main__':
    e = main()
    print(json.dumps({k: e[k] for k in ('input_unchanged_after_all_operations', 'layer_visibility_4300',
                                        'refused_cases', 'sequential')}, indent=1, default=str))
    print(json.dumps(e['recognition_before_after_4300'], indent=1, default=str)[:3000])
    print([(c['check'], c['passed']) for c in e['apply_4300']['checks']])
