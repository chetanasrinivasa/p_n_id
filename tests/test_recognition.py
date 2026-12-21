"""P2A generalized recognition tests.

Library self-consistency, document capability diagnostics, transformation
invariance on synthetic legend symbols, real-drawing regression against the
baseline and the annotated ground-truth regions, OCR provenance, rendered
re-recognition of the correction, and the workbench integration.

Run: python -m unittest discover -s tests
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import fitz
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import engine  # noqa: E402
import workbench as wb  # noqa: E402
from evaluation import evaluate_real, synthetic  # noqa: E402
from recognition import documents, library, ocr, pipeline, rendered  # noqa: E402
from recognition.pipeline import classify_frame  # noqa: E402
from recognition.primitives import from_arrays  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
SPEC = ROOT / 'demo_customer_spec.pdf'
LEGEND = ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
HAVE_INPUTS = DRAWING.exists() and LEGEND.exists() and SPEC.exists() and shutil.which('tesseract')
needs_inputs = unittest.skipUnless(HAVE_INPUTS, 'PSO-3005, PSO-0100 legend, demo spec and tesseract required')

# These tests exercise the correction workflow itself, so they enable live correction explicitly for this module
# (the application default is read-only demonstration mode, demo_mode.py; covered by test_demo_mode).
from unittest import mock as _mock  # noqa: E402
_LIVE = _mock.patch.dict('os.environ', {'TENOVA_LIVE_CORRECTION': 'enabled'})


def setUpModule():
    _LIVE.start()


def tearDownModule():
    _LIVE.stop()


_DETECT = {}


def detect_real():
    if 'r' not in _DETECT:
        _DETECT['r'] = pipeline.detect(str(DRAWING), with_template=True)
    return _DETECT['r']


def near(cands, xy, tol=4.0):
    return [c for c in cands if np.hypot(c['center'][0] - xy[0], c['center'][1] - xy[1]) <= tol]


class LayerAttributionTest(unittest.TestCase):
    """Review section 2: recognition takes layer membership from the content-stream interpreter."""

    def test_attribution_rules(self):
        import fitz
        from recognition.primitives import _attribute, _key
        r = fitz.Rect(10, 10, 20, 30)
        lookup = {_key(10, 10, 20, 30): {'99FORMATO'}, _key(0, 0, 5, 5): {'A', 'B'}}
        self.assertEqual(_attribute(lookup, r, ''), ('99FORMATO', 'corrected by interpreter'))
        self.assertEqual(_attribute(lookup, r, '99FORMATO'), ('99FORMATO', 'agrees'))
        self.assertEqual(_attribute(lookup, fitz.Rect(1, 1, 2, 2), 'X'), ('X', 'unmatched (get_drawings layer kept)'))
        self.assertEqual(_attribute(lookup, fitz.Rect(0, 0, 5, 5), 'B'), ('B', 'ambiguous (get_drawings layer kept)'))
        self.assertEqual(_attribute(lookup, fitz.Rect(0, 0, 5, 5), ''), ('', 'ambiguous (no layer)'))

    @needs_inputs
    def test_real_drawing_uses_interpreter_layers(self):
        res = detect_real()
        att = res['stats']['layer_attribution']['page1']
        self.assertEqual(att['source'], 'content-stream interpreter')
        self.assertGreater(att['corrected by interpreter'], 8000)        # sheet frame/text reported with no layer
        self.assertLess(att.get('unmatched (get_drawings layer kept)', 0), 0.01 * att['agrees'])
        excluded = set(library.load().config['drawing']['exclude_layers'])
        for c in res['candidates']:
            self.assertFalse(excluded & set(c['source_layers']), c['id'])


@needs_inputs
class LibraryTest(unittest.TestCase):
    def test_each_legend_reference_classifies_as_itself(self):
        lib = library.load()
        expected = {'butterfly': 'classified', 'ball': 'classified', 'globe': 'classified', 'gate': 'classified',
                    'check': 'rejected_lookalike', 'plug': 'unknown'}
        with fitz.open(LEGEND) as doc:
            from recognition.primitives import extract
            prims = extract(doc[0], set(lib.config['legend']['exclude_layers']))
        for sym in lib.symbols:
            dec = classify_frame(prims, sym.frame, lib)['decision']
            self.assertEqual(dec['status'], expected[sym.type], (sym.type, dec))
            if expected[sym.type] != 'unknown':
                self.assertEqual(dec['best'], sym.type)

    def test_library_entries_carry_required_metadata(self):
        for sym in library.load().symbols:
            s = sym.summary()
            for k in ('legend_region', 'normalized', 'ports_canonical', 'orientations', 'features'):
                self.assertTrue(s[k], (sym.type, k))
            self.assertAlmostEqual(s['normalized']['ratio'], sym.frame.width / sym.frame.height, places=2)


@needs_inputs
class CapabilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_layered_drawing_supported(self):
        cap = documents.detect_capability(DRAWING)
        self.assertEqual(cap.kind, documents.LAYERED)
        self.assertIn('I15P FITTINGS', cap.layers)

    def test_raster_pdf_refused_with_diagnostic(self):
        png = fitz.open(DRAWING)[0].get_pixmap(matrix=fitz.Matrix(.5, .5)).tobytes('png')
        doc = fitz.open()
        page = doc.new_page(width=1200, height=850)
        page.insert_image(page.rect, stream=png)
        p = self.dir / 'scan.pdf'
        doc.save(p)
        with self.assertRaises(documents.UnsupportedDocument) as cm:
            pipeline.detect(str(p))
        self.assertEqual(cm.exception.capability.kind, documents.RASTER)
        self.assertIn('raster', str(cm.exception).lower())

    def test_demo_output_refused(self):
        rep = engine.inspect(DRAWING, SPEC)
        out = self.dir / 'corr.pdf'
        engine.apply(DRAWING, SPEC, rep, out, confirm=True)
        with self.assertRaises(documents.UnsupportedDocument) as cm:
            pipeline.detect(str(out))
        self.assertEqual(cm.exception.capability.kind, documents.DEMO_OUTPUT)

    def test_flattened_vector_supported(self):
        doc = fitz.open()
        doc.new_page().draw_line((10, 10), (100, 10))
        p = self.dir / 'flat.pdf'
        doc.save(p)
        self.assertEqual(documents.detect_capability(p).kind, documents.FLATTENED)


@needs_inputs
class InvarianceTest(unittest.TestCase):
    """The same legend symbol under rotation, scale and mirroring gets the same class."""

    def test_rotation_scale_mirror(self):
        lib = library.load()
        for cls in ('butterfly', 'ball', 'globe', 'gate'):
            sym = lib.by_type[cls]
            segs, fills = synthetic._symbol_geometry(sym)
            for angle in (0, 90, 37, 135):
                for s in (.6, 2.0):
                    for mirror in (None, 'across'):
                        fr = synthetic._frame((300, 300), angle, sym.frame.width * s, sym.frame.height * s, mirror)
                        page_segs = [np.concatenate(fr.to_page(np.array([g[:2], g[2:]]))) for g in segs]
                        p0, p1 = fr.ports()   # connected pipes
                        page_segs += [np.r_[p0, p0 - fr.u * 30], np.r_[p1, p1 + fr.u * 30]]
                        prims = from_arrays(page_segs, [fr.to_page(f) for f in fills])
                        from recognition import candidates
                        frames = candidates.generate(prims)
                        self.assertTrue(frames, (cls, angle, s, mirror))
                        best = min(frames, key=lambda f: np.hypot(*(f.center - fr.center)))
                        dec = classify_frame(prims, best, lib)['decision']
                        self.assertEqual((dec['status'], dec['best']), ('classified', cls), (cls, angle, s, mirror))


@needs_inputs
class SyntheticDatasetTest(unittest.TestCase):
    """Synthetic robustness set: invariance evidence only, never presented as real accuracy."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.summary, cls.rows, _ = synthetic.run(cls.tmp.name, cls.tmp.name, seed=7)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_never_wrong_class_and_no_false_positives(self):
        self.assertEqual(self.summary['positives']['classified_wrong'], 0)
        self.assertEqual(self.summary['positives']['missed'], 0)
        self.assertEqual(self.summary['false_positives']['valve_class_at_no_gt'], 0)
        for k, v in self.summary['negatives'].items():
            self.assertEqual(v['classified_as_valve'], 0, k)

    def test_legend_proportions_fully_classified(self):
        b = self.summary['by_aspect']['legend']
        self.assertEqual(b['classified_correct'], b['n'])


@needs_inputs
class RealDrawingTest(unittest.TestCase):
    """Only one representative P&ID exists; these are regression and region checks, not accuracy claims."""

    @classmethod
    def setUpClass(cls):
        cls.res = detect_real()
        cls.cands = cls.res['candidates']
        cls.base = engine.recognize(DRAWING)

    def test_six_baseline_butterflies_reproduced(self):
        self.assertEqual(len(self.base), 6)
        for b in self.base:
            g = near(self.cands, b['center'], 1.0)
            self.assertEqual(len(g), 1, b)
            g = g[0]
            self.assertEqual((g['type'], g['recognition_status']), ('butterfly', 'classified'))
            self.assertEqual(g['bbox'], b['bbox'])
            self.assertEqual(g['valve_number'], b['valve_number'])

    def test_4300_identified(self):
        g = [c for c in self.cands if c['valve_number'] == '4300']
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]['type'], 'butterfly')
        self.assertIn('I15P FITTINGS', g[0]['source_layers'])

    def test_output_contract(self):
        keys = set(self.base[0]) | {'ports', 'source_layers', 'candidate_generators', 'match_score', 'ocr',
                                    'features', 'scale', 'angle_deg'}
        for c in self.cands:
            self.assertTrue(keys <= set(c), keys - set(c))
            self.assertEqual(len(c['ports']), 2)
            self.assertEqual(c['association_status'], 'requires_engineer_confirmation')

    def test_negatives_not_classified_as_valves(self):
        for xy in ((411.5, 535.2), (653.5, 535.2), (1111.3, 535.2), (915.5, 1289.0), (915.5, 1444.5)):
            for c in near(self.cands, xy):
                self.assertNotEqual(c['recognition_status'], 'classified', (xy, c['type']))

    def test_annotated_regions(self):
        import json
        gt = json.loads(evaluate_real.GT_PATH.read_text())
        for region in gt['regions']:
            rows, fps = evaluate_real.score_region(region, self.cands, 'generalized', gt['match_tolerance_pt'])
            m = evaluate_real.metrics(rows, fps, ('butterfly', 'ball'))
            for c in ('butterfly', 'ball'):
                self.assertEqual(m[c]['recall'], 1.0, (region['name'], c, m['missed_or_uncertain']))
                self.assertEqual(m[c]['precision'], 1.0, (region['name'], c))
            self.assertEqual(m['negatives']['classified_as_valve'], 0)
            self.assertEqual(m['id_extraction']['id_wrong'], 0)   # IDs are unread rather than wrong

    def test_ocr_raw_preserved_and_never_corrected(self):
        for c in self.cands:
            o = c['ocr']
            if o is None:
                continue
            if o['status'] in ('read', 'read_fallback_crop'):
                self.assertTrue(o['attempts'])
                self.assertIn(c['valve_number'], next(a['raw'] for a in o['attempts'] if a['parsed']))
            if o['status'] == 'ocr_conflict':
                self.assertIsNone(c['valve_number'])
        unread = near(self.cands, (1037.0, 1183.0))[0]   # tag 4077 renders as '407]': not corrected
        self.assertIsNone(unread['valve_number'])
        self.assertIn('407]', unread['raw_ocr'])

    def test_ocr_parser_is_strict(self):
        self.assertEqual(ocr._parse('24 AF5316-\n4300,', [])[0], '4300')
        self.assertIsNone(ocr._parse('20 AF5311-\n407]', [])[0])
        self.assertIsNone(ocr._parse('1-1/2"AB1881-\n4086 oo.', [])[0])


@needs_inputs
class RenderedRecheckTest(unittest.TestCase):
    def test_original_and_corrected_rendering(self):
        rep = engine.inspect(DRAWING, SPEC)
        c = next(c for c in rep['candidates'] if c['valve_number'] == '4300')
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'corr.pdf'
            engine.apply(DRAWING, SPEC, rep, out, confirm=True)
            chk = wb.rendered_recheck(DRAWING, out, c, 'ball')
        self.assertTrue(chk['passed'], chk)
        self.assertEqual(chk['before']['type'], 'butterfly')
        self.assertEqual((chk['after']['type'], chk['after']['status']), ('ball', 'classified'))


@needs_inputs
class GeneralizedWorkbenchTest(unittest.TestCase):
    def setUp(self):
        self.state = {}
        wb._GEN_CACHE.clear()
        wb._GEN_CACHE[(engine.digest(DRAWING), library.load().config['version'])] = detect_real()
        wb.set_inputs(self.state, (DRAWING.name, DRAWING.read_bytes()), ('spec.pdf', SPEC.read_bytes()))

    def tearDown(self):
        wb._drop_workdir(self.state)

    def test_default_detector_is_baseline(self):
        wb.run_validation(self.state)
        self.assertEqual(self.state['report']['detector'], 'baseline')
        self.assertEqual(len(self.state['report']['candidates']), 6)

    def test_generalized_4300_flow_with_rendered_recheck(self):
        wb.set_detector(self.state, 'generalized')
        self.assertTrue(wb.run_validation(self.state), self.state.get('error'))
        f = self.state['report']['finding']
        self.assertEqual((f['provisional_result'], f['correction_geometry']), ('MISMATCH', 'calibrated'))
        self.assertEqual(wb.finding_state(self.state), 'open')
        wb.approve(self.state, True, 'test')
        integ = self.state['integrity']
        self.assertTrue(integ['passed'], integ)
        self.assertTrue(any('rendering as ball' in ch['check'] and ch['passed'] for ch in integ['checks']))
        self.assertEqual(self.state['change_log']['detector'], 'generalized')

    def test_detector_change_discards_results(self):
        wb.run_validation(self.state)
        self.assertTrue(wb.set_detector(self.state, 'generalized'))
        self.assertNotIn('report', self.state)

    def test_ambiguous_symbol_never_asserts_mismatch(self):
        rule = {'valve_number': '4300', 'required_type': 'ball'}
        c = {'id': 'x', 'valve_number': '4300', 'type': 'ball', 'recognition_status': 'ambiguous',
             'signature_matches': ['ball', 'gate'], 'bbox': [0, 0, 1, 1]}
        f = wb.validate_generalized([c], rule, [])
        self.assertEqual(f['provisional_result'], 'UNCERTAIN')
        self.assertNotIn('MISMATCH', str(f))

    def test_uncalibrated_variant_not_correctable(self):
        rule = {'valve_number': '4307', 'required_type': 'ball'}
        c = {'id': 'x', 'valve_number': '4307', 'type': 'butterfly', 'recognition_status': 'classified',
             'signature_matches': ['butterfly'], 'bbox': [0, 0, 1, 1]}
        f = wb.validate_generalized([c], rule, engine.recognize(DRAWING))
        self.assertEqual((f['provisional_result'], f['correction_geometry']), ('MISMATCH', 'not_calibrated'))
        self.assertFalse(wb._supported(f))

    def test_app_generalized_mode(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=240)
        at.run()
        at.file_uploader(key='up_drawing').set_value((DRAWING.name, DRAWING.read_bytes(), 'application/pdf'))
        at.file_uploader(key='up_spec').set_value(('spec.pdf', SPEC.read_bytes(), 'application/pdf'))
        at.run()
        try:
            at.radio(key='detector_choice').set_value('generalized').run()
            next(b for b in at.button if b.label.startswith('Run recognition')).click()
            at.run()
            self.assertFalse(at.exception, at.exception)
            self.assertEqual(at.session_state['report']['detector'], 'generalized')
            self.assertTrue(any('unclassified proposals hidden' in c.value for c in at.caption))
            self.assertEqual(at.selectbox(key='focus_id').value,
                             next(c['id'] for c in at.session_state['report']['candidates']
                                  if c['valve_number'] == '4300'))
        finally:
            if 'workdir' in at.session_state:
                at.session_state['workdir'].cleanup()

if __name__ == '__main__':
    unittest.main()
