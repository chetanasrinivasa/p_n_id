"""P2D layer-preserving vector replacement tests.

Content-stream parsing, exact selection of the symbol's paths, replacement in
the same layer with the original stroke state, shared-stream isolation, the
independent verification, refusal without overlay fallback, and the workbench
flow. The overlay (engine.apply) remains the regression reference and is
covered by tests/test_workbench.py.
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fitz
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import approved_fixture_store as AFS  # noqa: E402
import engine  # noqa: E402
import workbench as wb  # noqa: E402
from recognition import documents, library, pipeline  # noqa: E402
from replacement import apply as rapply, contentstream as cs  # noqa: E402
from replacement.vector_replace import ReplacementError, edit_document, frame_from_candidate  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
LEGEND = ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
SPEC = ROOT / 'demo_customer_spec.pdf'
HAVE_INPUTS = DRAWING.exists() and LEGEND.exists() and SPEC.exists() and shutil.which('tesseract')
needs_inputs = unittest.skipUnless(HAVE_INPUTS, 'PSO-3005, PSO-0100, demo spec and tesseract required')

_CACHE = {}


def applied_4300():
    """One real approval of valve 4300, shared by the checks below (it takes ~35 s)."""
    if 'r' not in _CACHE:
        tmp = tempfile.TemporaryDirectory()
        out = Path(tmp.name) / 'vector.pdf'
        rep = engine.inspect(DRAWING, SPEC)
        change = rapply.apply_vector(DRAWING, SPEC, rep, out, confirm=True)
        _CACHE['r'] = (tmp, out, rep, change)
    return _CACHE['r']

# These tests exercise the correction workflow itself, so they enable live correction explicitly for this module
# (the application default is read-only demonstration mode, demo_mode.py; covered by test_demo_mode).
from unittest import mock as _mock  # noqa: E402
_LIVE = _mock.patch.dict('os.environ', {'TENOVA_LIVE_CORRECTION': 'enabled'})
# R2-T1: since Phase 2B-R2 every ownership decision needs an approved template. This module's tests get a
# test-only, in-memory store for their run (tests/approved_fixture_store.py). Test setup only; no assertion changed.
_FIXTURE_STORE = AFS.EnginePatch()


def setUpModule():
    _LIVE.start()
    _FIXTURE_STORE.start()





class TokenizerTest(unittest.TestCase):
    def test_strings_hex_inline_image_and_offsets(self):
        data = b'q (a (nested) \\) str) Tj <00ff> Tj BI /W 1 /H 1 ID \x00\xffEI\nEI Q 1 0 0 1 5 5 cm 0 0 m 1 1 l S'
        toks = cs.tokenize(data)
        kinds = [t.kind for t in toks]
        self.assertIn('inline_image', kinds)
        self.assertEqual([t.value for t in toks if t.kind == 'op'], ['q', 'Tj', 'Tj', 'Q', 'cm', 'm', 'l', 'S'])
        for t in toks:
            self.assertEqual(data[t.start:t.end].strip(), data[t.start:t.end])

    def test_path_geometry_and_layer(self):
        data = b'/OC /oc1 BDC 2 w 1 0 0 1 10 20 cm 0 0 m 5 0 l S EMC 0 0 m 1 1 l S'
        objs, _ = cs.interpret(data, 0, np.array([[1, 0, 0], [0, -1, 0], [0, 100, 1]], float))
        self.assertEqual(len(objs), 2)
        self.assertEqual(objs[0].oc, 'oc1')
        self.assertIsNone(objs[1].oc)
        np.testing.assert_allclose(objs[0].points(), [[10, 80], [15, 80]])
        self.assertEqual(objs[0].state['w'], 2)


@needs_inputs
class ParserOnDrawingTest(unittest.TestCase):
    def test_matches_pymupdf_and_true_layer_visibility(self):
        with fitz.open(DRAWING) as doc:
            objs = [o for o in cs.page_paths(doc, doc[0]) if not o.clip]
            self.assertEqual(len(objs), len(doc[0].get_drawings()))
            layers = cs.oc_layers(doc, doc[0])
        self.assertEqual(layers['oc5'], 'I15P FITTINGS')

    def test_4300_is_nine_paths_in_fittings_layer(self):
        c = next(c for c in engine.recognize(DRAWING) if c['valve_number'] == '4300')
        doc = fitz.open(stream=DRAWING.read_bytes(), filetype='pdf')
        rec = edit_document(doc, 0, c, 'ball', library.load())
        self.assertEqual(len(rec['removed']), 9)
        self.assertEqual(rec['layer'], 'I15P FITTINGS')
        self.assertEqual(rec['inserted_count'], 3)
        self.assertEqual(rec['replacement_source']['kind'], 'legend')
        self.assertEqual(rec['selection_check'], {'with_selection': 'butterfly', 'without_selection': 'unknown'})
        self.assertFalse(rec['stream_copied_because_shared'])


@needs_inputs
class ApplyVectorTest(unittest.TestCase):
    def test_all_verification_checks_pass(self):
        _, out, rep, change = applied_4300()
        self.assertTrue(out.exists())
        failed = [c for c in change['verification']['checks'] if not c['passed']]
        self.assertFalse(failed, failed)
        names = ' '.join(c['check'] for c in change['verification']['checks'])
        for key in ('same layer', 'same optional-content group object', 'absent',
                    'identical and in the same drawing order', 'Pipeline segments and endpoints unchanged',
                    'Text unchanged', 'Layer visibility', 're-recognised from vectors', 'raster only',
                    'No other PDF object', 'Connection ports unchanged'):
            self.assertIn(key, names)
        self.assertEqual(engine.digest(DRAWING), rep['source_sha256'])

    def test_revised_pdf_reprocessed_independently(self):
        _, out, rep, _ = applied_4300()
        self.assertEqual(documents.detect_capability(out).kind, documents.LAYERED)
        res = pipeline.detect(str(out), ocr=False)
        at = [c for c in res['candidates'] if np.hypot(c['center'][0] - 342.6, c['center'][1] - 535.18) < 1]
        self.assertEqual([(c['type'], c['recognition_status']) for c in at], [('ball', 'classified')])
        self.assertIn('I15P FITTINGS', at[0]['source_layers'])
        with fitz.open(out) as doc:
            objs = cs.page_paths(doc, doc[0])
            layers = cs.oc_layers(doc, doc[0])
        fr = frame_from_candidate(at[0])
        inside = [o for o in objs if not o.clip and o.subpaths and (np.abs(fr.to_canonical(o.points())) <= .54).all()
                  and layers.get(o.oc) not in ('ITTEXT',)]
        self.assertEqual(len(inside), 3)
        self.assertFalse(any(o.filled for o in inside))   # butterfly disc gone, not hidden

    def test_sequential_replacement_keeps_earlier_one(self):
        _, out1, rep, _ = applied_4300()
        lib = library.load()
        c = next(c for c in pipeline.detect(str(DRAWING), lib, ocr=False)['candidates']
                 if np.hypot(c['center'][0] - 549.42, c['center'][1] - 535.18) < 1)
        report = {'source_sha256': engine.digest(out1), 'rule': {**rep['rule'], 'valve_number': '4302'},
                  'finding': {'provisional_result': 'MISMATCH', 'actual': 'butterfly', 'expected': 'ball',
                              'candidate_id': 's'}, 'candidates': [{**c, 'id': 's'}]}
        sha1 = engine.digest(out1)
        with tempfile.TemporaryDirectory() as tmp:
            out2 = Path(tmp) / 'v2.pdf'
            ch = rapply.apply_vector(out1, SPEC, report, out2, confirm=True)
            self.assertTrue(ch['verification']['passed'])
            self.assertFalse(ch['edit']['stamp_added'])
            res = pipeline.detect(str(out2), lib, ocr=False)['candidates']
            for xy in ((342.6, 535.18), (549.42, 535.18)):
                hit = [x for x in res if np.hypot(x['center'][0] - xy[0], x['center'][1] - xy[1]) < 1]
                self.assertEqual([(x['type'], x['recognition_status']) for x in hit], [('ball', 'classified')])
        self.assertEqual(engine.digest(out1), sha1)   # the earlier revised copy is an input here: unchanged

    def test_overlay_output_still_refused_for_vector_recognition(self):
        rep = engine.inspect(DRAWING, SPEC)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'overlay.pdf'
            engine.apply(DRAWING, SPEC, rep, out, confirm=True)
            self.assertEqual(documents.detect_capability(out).kind, documents.DEMO_OUTPUT)

    def test_failed_verification_writes_nothing_and_no_overlay(self):
        rep = engine.inspect(DRAWING, SPEC)
        fail = {'passed': False, 'checks': [{'check': 'forced', 'passed': False, 'detail': ''}],
                'approved_region': (0, 0, 1, 1)}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(rapply, 'verify', return_value=fail), \
                mock.patch.object(engine, 'draw_ball_overlay', side_effect=AssertionError('overlay used')):
            out = Path(tmp) / 'v.pdf'
            with self.assertRaises(ReplacementError):
                rapply.apply_vector(DRAWING, SPEC, rep, out, confirm=True)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_inseparable_symbol_is_refused(self):
        lib = library.load()
        res = pipeline.detect(str(DRAWING), lib, ocr=False)
        c = next(c for c in res['candidates'] if np.hypot(c['center'][0] - 1196.88, c['center'][1] - 819.34) < 1)
        doc = fitz.open(stream=DRAWING.read_bytes(), filetype='pdf')
        with self.assertRaises(ReplacementError) as cm:
            edit_document(doc, 0, c, 'butterfly', lib, res['candidates'])
        self.assertIn('cross the symbol body', str(cm.exception))

    def test_compact_variant_uses_drawing_block_not_stretched_legend(self):
        lib = library.load()
        res = pipeline.detect(str(DRAWING), lib, ocr=False)
        c = next(c for c in res['candidates'] if np.hypot(c['center'][0] - 715.32, c['center'][1] - 613.78) < 1)
        doc = fitz.open(stream=DRAWING.read_bytes(), filetype='pdf')
        rec = edit_document(doc, 0, c, 'ball', lib, res['candidates'])
        self.assertEqual(rec['replacement_source']['kind'], 'drawing_block')
        doc2 = fitz.open(stream=DRAWING.read_bytes(), filetype='pdf')
        with self.assertRaises(ReplacementError):   # without project blocks: refused, never stretched
            edit_document(doc2, 0, c, 'ball', lib, None)


@needs_inputs
class SharedStreamTest(unittest.TestCase):
    """A content stream shared by two pages is copied before editing; the other page is untouched."""

    def test_shared_stream_is_isolated(self):
        lib = library.load()
        with fitz.open(LEGEND) as leg:
            legend_paths = cs.page_paths(leg, leg[0])
        sym = lib.by_type['butterfly']
        src = [o for o in legend_paths if not o.clip and o.subpaths
               and (np.abs(sym.frame.to_canonical(o.points())) <= .54).all()]
        doc = fitz.open()
        p1 = doc.new_page(width=200, height=120)
        ocg = doc.add_ocg('I15P FITTINGS')
        fr = frame_from_candidate({'center': [100, 60], 'angle_deg': 0.0,
                                   'scale': {'port_spacing': sym.frame.width, 'end_length': sym.frame.height}})
        shape = p1.new_shape()
        for o in src:
            for sp in o.subpaths:
                pts = [fitz.Point(*fr.to_page(sym.frame.to_canonical(q))) for q in sp]
                shape.draw_polyline(pts)
                shape.finish(color=(0, 0, 0), fill=(0, 0, 0) if o.filled else None, width=.48, oc=ocg)
        shape.draw_line((40, 60), (fr.ports()[0][0], 60))
        shape.draw_line((fr.ports()[1][0], 60), (160, 60))
        shape.finish(color=(0, 0, 0), width=.48)
        shape.commit()
        p1x = p1.xref
        p2x = doc.new_page(width=200, height=120).xref
        doc.xref_set_key(p2x, 'Contents', doc.xref_get_key(p1x, 'Contents')[1])
        doc.xref_set_key(p2x, 'Resources', doc.xref_get_key(p1x, 'Resources')[1])
        data = doc.tobytes()
        doc = fitz.open(stream=data, filetype='pdf')
        before_p2 = [doc.xref_stream(x) for x in doc[1].get_contents()]
        res_cands = pipeline.detect(str(_write(data)), lib, ocr=False)['candidates']
        c = next(c for c in res_cands if c['page'] == 0 and c['type'] == 'butterfly')
        rec = edit_document(doc, 0, c, 'ball', lib)
        self.assertTrue(rec['stream_copied_because_shared'])
        self.assertEqual([doc.xref_stream(x) for x in doc[1].get_contents()], before_p2)
        self.assertNotEqual(doc[0].get_contents(), doc[1].get_contents())


def _write(data):
    f = tempfile.NamedTemporaryFile(suffix='.pdf', delete=False)
    f.write(data)
    f.close()
    return Path(f.name)


@needs_inputs
class WorkbenchVectorTest(unittest.TestCase):
    def setUp(self):
        self.state = {}
        wb.set_inputs(self.state, (DRAWING.name, DRAWING.read_bytes()), ('spec.pdf', SPEC.read_bytes()))

    def tearDown(self):
        wb._drop_workdir(self.state)

    def test_overlay_is_default_and_vector_is_selectable(self):
        wb.run_validation(self.state)
        self.assertEqual(self.state.get('correction_method', 'overlay'), 'overlay')
        self.assertTrue(wb.set_correction_method(self.state, 'vector'))
        wb.approve(self.state, True, 'test')
        self.assertTrue(self.state['integrity']['passed'], self.state['integrity'])
        self.assertEqual(self.state['change']['status'], 'APPLIED_VECTOR_REPLACEMENT')
        self.assertEqual(self.state['change_log']['correction_method'], 'vector')
        with self.assertRaises(wb.WorkflowError):
            wb.set_correction_method(self.state, 'overlay')

    def test_vector_refusal_surfaces_without_output(self):
        wb.run_validation(self.state)
        wb.set_correction_method(self.state, 'vector')
        with mock.patch('replacement.apply.edit_document', side_effect=ReplacementError('forced refusal')):
            with self.assertRaises(wb.WorkflowError) as cm:
                wb.approve(self.state, True)
        self.assertIn('no overlay fallback', str(cm.exception))
        self.assertFalse(wb.paths(self.state)[2].exists())
        self.assertNotIn('decision', self.state)


def tearDownModule():
    _FIXTURE_STORE.stop()
    _LIVE.stop()
    if 'r' in _CACHE:
        _CACHE['r'][0].cleanup()


if __name__ == '__main__':
    unittest.main()
