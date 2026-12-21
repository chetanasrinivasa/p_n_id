"""Complete actual-input baseline dump for one source tree (P4 Phase 2.0, IV-01). Read-only.

Usage (run with the interpreter of the main checkout; ROOT is a source tree, preferably a `git archive` export):

    env -u TENOVA_LIVE_CORRECTION PYTHONDONTWRITEBYTECODE=1 python evaluation/baseline_dump.py <ROOT> <out.json>

Write <out.json> OUTSIDE the repository: it contains results derived from customer documents.

What is recorded: complete engine-returned objects, typed by evaluation/typed_json.py, with no rounding and no
projection.
  recognition        workbench generalized recognition of PSO-3005: every candidate with its frame, ports,
                     unrounded geometry, OCR readings, confidences and crop evidence, and stats including layer
                     attribution
  legend             recognition of the project legend PSO-0100 (every candidate), plus the loaded symbol library
                     (config, frames, reference segments, fills, masks)
  psm                the complete PSM model (classes, fluid memberships, application ranges with source rows,
                     issues, index issues), the fluid->class mapping and completeness
  association        the complete pipeline context: graph, traces, port contacts, line tags and association states
  validation         complete analyze() results for synthetic revisions A and B with the actual PSM, and for
                     revision A without a PSM: findings, applicability, scope evidence, facts and PSM checks
  render             SHA-256 of the pipeline view, the original view, the view of every single layer in isolation
                     (0.5x), and a 5x crop of the default focus valve
  ui                 AppTest values: every inventory cell, metrics, search and filter row counts, focus, read-only
                     notice, buttons and downloads of the drawing page; metrics, every table cell and every
                     Markdown text of the validation page; the benchmark page banner
  assets             SHA-256 of every input document and synthetic specification, and the full content of the
                     configuration files
  code               SHA-256 of every Python file of the engine and the UI (expected to differ between trees whose
                     code differs; each difference must be attributed to a known commit)

Normalisation, applied after encoding and listed in the output under meta.normalisations: the absolute source
root is replaced by "<ROOT>" in every string. No other value is changed. Fields not compared are listed in
evaluation/baseline_compare.py (EXCLUSIONS) with their reasons.
"""
import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path


def _guard_live_flag():
    """Refuse, in this process, any attempt to set the live-correction flag to its enabling value."""
    os.environ.pop('TENOVA_LIVE_CORRECTION', None)
    base = os._Environ.__setitem__

    def guarded(self, key, value):
        if key == 'TENOVA_LIVE_CORRECTION' and value == 'enabled':
            raise RuntimeError('baseline_dump: enabling live correction is forbidden')
        return base(self, key, value)
    os._Environ.__setitem__ = guarded


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def normalise(x, root):
    """Replace the source-tree root by '<ROOT>' in every string, keys included. Fails closed (B2-04) if '<ROOT>'
    already occurs in the data, since the substitution could then merge distinct values."""
    if isinstance(x, str):
        if '<ROOT>' in x:
            raise ValueError('baseline_dump: literal <ROOT> in the data; root normalisation would be ambiguous')
        return x.replace(root, '<ROOT>')
    if isinstance(x, list):
        return [normalise(v, root) for v in x]
    if isinstance(x, dict):
        return {normalise(k, root): normalise(v, root) for k, v in x.items()}
    return x


def main(root, out):
    t0 = time.perf_counter()
    _guard_live_flag()
    os.chdir(root)
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import typed_json as tj

    D = root / 'inputs/214THP1-DOINA-PSO-3005-001-02.pdf'
    LEG = root / 'inputs/214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
    PSMF = root / 'inputs/214THP1-SPINM-PSM-1000-001-7P00.docx'
    SPEC = root / 'demo_customer_spec.pdf'
    REV = {r: root / f'specs/synthetic/SYN-VSS-001_rev{r}.pdf' for r in 'AB'}
    asset_files = sorted({*root.glob('inputs/*'), *root.glob('specs/synthetic/*'), SPEC})
    asset_files = [p for p in asset_files if p.is_file() and not p.name.startswith('.~lock')]
    out_d = {'meta': {'source_root': str(root), 'created': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                      'normalisations': ['absolute source root replaced by <ROOT> in every string']}}
    out_d['assets'] = {'inputs_before': {str(p.relative_to(root)): sha(p) for p in asset_files}, 'config': {}}
    for rel in ('recognition/symbol_library.json', 'association/config.json', 'specs/synthetic/REGISTRY.json'):
        p = root / rel
        out_d['assets']['config'][rel] = {'sha256': sha(p), 'content': json.loads(p.read_text())}
    p = root / '.streamlit/config.toml'
    out_d['assets']['config']['.streamlit/config.toml'] = {'sha256': sha(p), 'content': p.read_text()}
    out_d['code'] = {str(p.relative_to(root)): sha(p)
                     for d in ('', 'recognition', 'association', 'validation', 'replacement', 'pages')
                     for p in sorted((root / d).glob('*.py'))}

    import workbench as wb
    from recognition import library, pipeline as rpipe
    from validation import run as vrun

    # -- recognition (actual drawing) and legend
    det = wb._detect_generalized(str(D))
    c = det['candidates']
    out_d['recognition'] = det
    out_d['recognition_counts'] = {
        'raw_candidates': len(c), 'status': dict(Counter(x['recognition_status'] for x in c)),
        'classified_types': dict(Counter(x['type'] for x in c if x['recognition_status'] == 'classified'))}
    out_d['legend'] = {'recognition': rpipe.detect(str(LEG), ocr=False), 'library': library.load()}

    # -- PSM
    psm, psm_key = vrun.load_psm(str(PSMF))
    out_d['psm'] = {'model': psm, 'key': psm_key, 'completeness': psm.completeness,
                    'fluid_to_classes': {f: psm.classes_for(f) for f in sorted(psm.fluids())}}

    # -- association
    pipe = wb.pipeline_context(str(D), c)
    out_d['association'] = pipe

    # -- validation
    out_d['validation'] = {}
    for rev in 'AB':
        out_d['validation'][f'{rev}_with_psm'] = vrun.analyze(str(D), str(REV[rev]), str(PSMF),
                                                              detections=det, pipeline_result=pipe)
    out_d['validation']['A_without_psm'] = vrun.analyze(str(D), str(REV['A']), None,
                                                        detections=det, pipeline_result=pipe)

    # -- rendering (display only)
    focus = next(x for x in c if x['valve_number'] == '4300')
    layers = list(wb.drawing_layers(str(D)))

    def h(b):
        return hashlib.sha256(b).hexdigest()
    out_d['render'] = {
        'layers': layers,
        'pipeline_4300_0.5x': h(wb.render_pipeline(str(D), pipe, None, 0.5, focus['id'])),
        'original_0.5x': h(wb.render_png(str(D), 0, (), None, 0.5)),
        'single_layer_0.5x': {n: h(wb.render_png(str(D), 0, (), None, 0.5,
                                                 hide_layers=tuple(m for m in layers if m != n))) for n in layers},
        'crop_4300_5x': h(wb.render_png(str(D), 0, (), tuple(wb.region(focus, 40, 28)), 5.0)),
    }

    # -- UI values through AppTest (no browser; UI-Q01 is not covered here)
    from streamlit.testing.v1 import AppTest
    ui = {}
    at = AppTest.from_file(str(root / 'app.py'), default_timeout=900)
    at.run()
    at.file_uploader(key='up_drawing').set_value((D.name, D.read_bytes(), 'application/pdf'))
    at.file_uploader(key='up_spec').set_value(('spec.pdf', SPEC.read_bytes(), 'application/pdf'))
    at.radio(key='detector_choice').set_value('generalized')
    at.run()
    next(b for b in at.button if b.label.startswith('Run recognition')).click()
    at.run()
    ui['drawing'] = {
        'exceptions': [str(e.value) for e in at.exception],
        'metrics': {m.label: m.value for m in at.metric},
        'focus': at.selectbox(key='focus_id').value,
        'focus_options': list(at.selectbox(key='focus_id').options),
        'tables': [x.value.to_dict(orient='split') for x in at.dataframe],
        'readonly_warning': any('READ-ONLY' in w.value for w in at.warning),
        'buttons': [b.label for b in at.button],
        'downloads': [b.label for b in at.get('download_button')]}
    for label, key, value in (('search_4300', 'inv_search', '4300'), ('search_cleared', 'inv_search', ''),
                              ('uncertain_only', 'inv_uncertainty', 'Uncertain only'),
                              ('all_again', 'inv_uncertainty', 'All')):
        (at.text_input if key == 'inv_search' else at.radio)(key=key).set_value(value)
        at.run()
        ui['drawing'][f'rows_{label}'] = len(at.selectbox(key='focus_id').options)
    at.session_state['workdir'].cleanup()

    ev = AppTest.from_file(str(root / 'pages/1_Engineering_validation.py'), default_timeout=900)
    ev.run()
    for key, p, mime in (('ev_up_drawing', D, 'application/pdf'), ('ev_up_spec', REV['A'], 'application/pdf'),
                         ('ev_up_psm', PSMF, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')):
        ev.file_uploader(key=key).set_value((p.name, p.read_bytes(), mime))
    ev.run()
    next(b for b in ev.button if b.label == 'Run validation').click()
    ev.run()
    ui['validation'] = {
        'exceptions': [str(e.value) for e in ev.exception],
        'metrics': {m.label: m.value for m in ev.metric},
        'tables': [x.value.to_dict(orient='split') for x in ev.dataframe],
        'markdown': [x.value for x in ev.markdown],
        'buttons': [b.label for b in ev.button],
        'downloads': [b.label for b in ev.get('download_button')]}
    ev.session_state['ev_workdir'].cleanup()

    bp = AppTest.from_file(str(root / 'pages/2_Recognition_benchmark.py'), default_timeout=300)
    bp.run()
    ui['benchmark'] = {'exceptions': [str(e.value) for e in bp.exception],
                       'readonly_banner': any('READ-ONLY DEMONSTRATION MODE' in x.value for x in bp.markdown),
                       'metrics': {m.label: m.value for m in bp.metric}}
    out_d['ui'] = ui

    import demo_mode
    out_d['readonly'] = {'live_correction_enabled': demo_mode.live_correction_enabled(),
                         'env_value': os.environ.get('TENOVA_LIVE_CORRECTION')}
    out_d['assets']['inputs_after'] = {str(p.relative_to(root)): sha(p) for p in asset_files}
    out_d['assets']['inputs_unchanged'] = out_d['assets']['inputs_before'] == out_d['assets']['inputs_after']
    out_d['meta']['runtime_s'] = round(time.perf_counter() - t0, 1)

    enc = normalise(tj.encode(out_d), str(root))
    Path(out).write_text(json.dumps(enc, indent=1, allow_nan=False))
    print(json.dumps({'inputs_unchanged': out_d['assets']['inputs_unchanged'],
                      'live_correction_enabled': out_d['readonly']['live_correction_enabled'],
                      'runtime_s': out_d['meta']['runtime_s']}), 'written', out)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
