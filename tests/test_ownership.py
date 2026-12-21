"""P3A C-01: symbol ownership, refusal of unsafe structure, and verification that does not trust the editor.

Synthetic fixtures place the legend butterfly (PSO-0100 geometry) on a blank page in a layer, then add
adversarial geometry: unrelated strokes and fills inside the symbol envelope, strokes along or touching its
linework, duplicates, crossing geometry, and PDF constructs the interpreter cannot vouch for. For every case
the replacement must either preserve the unrelated geometry or refuse without writing a document.

Two tests use the real drawing (local inputs only, never committed): the independent review's C-01 fixture
(an extra same-layer stroke inside valve 4300's envelope) and an editor deliberately reverted to the P2D
envelope selection, which the verification must now reject.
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
from recognition import library, pipeline  # noqa: E402
from replacement import apply as rapply, contentstream as cs, ownership, vector_replace as vr  # noqa: E402
from replacement.vector_replace import ReplacementError, edit_document, frame_from_candidate  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
LEGEND = ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
SPEC = ROOT / 'demo_customer_spec.pdf'
HAVE_LEGEND = LEGEND.exists()
HAVE_INPUTS = DRAWING.exists() and LEGEND.exists() and SPEC.exists() and shutil.which('tesseract')
needs_legend = unittest.skipUnless(HAVE_LEGEND, 'legend PSO-0100 required for the synthetic symbol geometry')
needs_inputs = unittest.skipUnless(HAVE_INPUTS, 'PSO-3005, PSO-0100, demo spec and tesseract required')

CENTER = (900.0, 600.0)
_LIB = {}

# R2-T1: since Phase 2B-R2 every ownership decision needs an approved template. This module's tests get a
# test-only, in-memory store for their run (tests/approved_fixture_store.py). Test setup only; no assertion changed.
_FIXTURE_STORE = AFS.EnginePatch()


def setUpModule():
    _FIXTURE_STORE.start()


def tearDownModule():
    _FIXTURE_STORE.stop()


def lib():
    if 'l' not in _LIB:
        _LIB['l'] = library.load()
    return _LIB['l']


def legend_frame(vtype='butterfly'):
    sym = lib().by_type[vtype]
    fr = frame_from_candidate({'center': list(CENTER), 'angle_deg': 0.0,
                               'scale': {'port_spacing': sym.frame.width, 'end_length': sym.frame.height}})
    return sym, fr


def build(extra=(), vtype='butterfly', dashes=None, raw_prefix=b'', raw_suffix=b'', post=None):
    """Synthetic one-page layered drawing: legend `vtype` symbol in layer 'I15P FITTINGS' with pipes at the ports.
    extra: list of (kind, canonical points, filled) drawn in the SAME layer and stream after the symbol.
    Returns (path to saved PDF, frame)."""
    sym, fr = legend_frame(vtype)
    with fitz.open(LEGEND) as leg:
        lobjs, llayers = cs.page_paths(leg, leg[0]), cs.oc_layers(leg, leg[0])
    src = ownership.resolve(lobjs, llayers, sym.frame, vtype, tuple(lib().config['legend']['exclude_layers']))['owned']
    doc = fitz.open()
    page = doc.new_page(width=1900, height=1200)
    ocg = doc.add_ocg('I15P FITTINGS')
    sh = page.new_shape()
    for o in src:
        for sp in o.subpaths:
            sh.draw_polyline([fitz.Point(*fr.to_page(sym.frame.to_canonical(q))) for q in sp])
        sh.finish(color=(0, 0, 0), fill=(0, 0, 0) if o.filled else None, width=.48, oc=ocg, closePath=False,
                  dashes=None if o.filled else dashes)
    for kind, pts, filled in extra:
        sh.draw_polyline([fitz.Point(*fr.to_page(np.array(q, float))) for q in pts])
        sh.finish(color=(0, 0, 0), fill=(0, 0, 0) if filled else None, width=.48, oc=ocg, closePath=filled)
    p0, p1 = fr.ports()
    sh.draw_line((p0[0] - 60, p0[1]), tuple(p0))
    sh.draw_line(tuple(p1), (p1[0] + 60, p1[1]))
    sh.finish(color=(0, 0, 0), width=.48)
    sh.commit()
    if raw_prefix or raw_suffix:
        x = page.get_contents()[0]
        doc.update_stream(x, raw_prefix + doc.xref_stream(x) + raw_suffix)
    if post:
        post(doc, page)
    f = tempfile.NamedTemporaryFile(suffix='.pdf', delete=False)
    f.close()
    doc.save(f.name)
    return Path(f.name), fr


def detect(path, vtype='butterfly'):
    res = pipeline.detect(str(path), lib(), ocr=False)
    hit = [c for c in res['candidates'] if np.hypot(c['center'][0] - CENTER[0], c['center'][1] - CENTER[1]) < 1]
    assert len(hit) == 1 and (hit[0]['type'], hit[0]['recognition_status']) == (vtype, 'classified'), hit
    return res, hit[0]


def edit(path, vtype='butterfly', target='ball'):
    res, c = detect(path, vtype)
    doc = fitz.open(path)
    rec = edit_document(doc, 0, c, target, lib(), res['candidates'])
    return doc, rec


def resolve_only(extra, vtype='butterfly'):
    """Ownership of the fixture symbol at its known frame, independent of whether recognition still classifies
    it (several adversarial marks also change the recognised type, which by itself prevents a correction)."""
    path, fr = build(extra, vtype)
    with fitz.open(path) as doc:
        objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
    return ownership.resolve(objs, layers, fr, vtype, tuple(lib().config['drawing']['exclude_layers']))


def count_paths(doc, fr, canonical):
    pts = fr.to_page(np.array(canonical, float))
    return sum(len(o.points()) == len(pts) and np.allclose(o.points(), pts, atol=.01)
               for o in cs.page_paths(doc, doc[0]))


def signatures(doc):
    page = doc[0]
    layers = cs.oc_layers(doc, page)
    return [vr._signature(o, layers) for o in cs.page_paths(doc, page)]


def apply_synthetic(path):
    """Full apply_vector + saved-document verification on a synthetic fixture. The valve-tag OCR (no tag text
    in the fixture) is the only thing stubbed: it reads the same number before and after."""
    res, c = detect(path)
    tmp = Path(tempfile.mkdtemp())
    spec = tmp / 'spec.txt'
    spec.write_text('synthetic')
    report = {'source_sha256': engine.digest(path), 'rule': {'valve_number': '9001', 'spec_sha256': engine.digest(spec)},
              'finding': {'provisional_result': 'MISMATCH', 'expected': 'ball', 'actual': 'butterfly',
                          'candidate_id': 'v'}, 'candidates': [{**c, 'id': 'v'}]}
    out = tmp / 'out.pdf'
    with mock.patch.object(rapply, 'read_tag', return_value={'parsed': '9001'}):
        try:
            return rapply.apply_vector(path, spec, report, out, confirm=True), out
        except ReplacementError as e:
            return e, out


@needs_legend
class LegendTemplateTest(unittest.TestCase):
    def test_every_supported_legend_symbol_is_fully_owned_by_its_template(self):
        with fitz.open(LEGEND) as leg:
            objs, layers = cs.page_paths(leg, leg[0]), cs.oc_layers(leg, leg[0])
        for t in ('butterfly', 'ball', 'globe', 'gate'):
            m = ownership.resolve(objs, layers, lib().by_type[t].frame, t,
                                  tuple(lib().config['legend']['exclude_layers']))
            self.assertTrue(all(v >= .85 for v in m['coverage'].values()), (t, m['coverage']))
            self.assertFalse(m['preserved_in_envelope'], t)

    def test_unknown_type_has_no_template(self):
        with self.assertRaises(ownership.OwnershipError):
            ownership.resolve([], {}, legend_frame()[1], 'plug')


@needs_legend
class SyntheticOwnershipTest(unittest.TestCase):
    def test_clean_symbol_removes_exactly_its_paths(self):
        path, _ = build()
        doc, rec = edit(path)
        self.assertEqual(rec['ownership']['owned'], 9)
        self.assertEqual(len(rec['removed']), 9)
        self.assertEqual(rec['ownership']['unrelated_paths_in_envelope_preserved'], [])

    def test_codex_stroke_inside_envelope_is_preserved(self):
        marker = [(.12, .47), (.31, .47)]   # the independent review's C-01 fixture coordinates
        path, fr = build([('S', marker, False)])
        doc, rec = edit(path)
        self.assertEqual(len(rec['removed']), 9)
        self.assertEqual(len(rec['ownership']['unrelated_paths_in_envelope_preserved']), 1)
        self.assertEqual(count_paths(fitz.open(path), fr, marker), 1)
        self.assertEqual(count_paths(doc, fr, marker), 1)

    def test_strokes_near_each_boundary_preserved_when_disjoint(self):
        extra = [('S', [(-.40, .49), (-.25, .49)], False),     # near the top edge
                 ('S', [(.20, -.49), (.35, -.49)], False),     # near the bottom edge
                 ('S', [(-.44, -.2), (-.44, .2)], False),      # 1 pt inside the left end stroke
                 ('S', [(.44, -.3), (.44, -.1)], False)]       # 1 pt inside the right end stroke
        m = resolve_only(extra)
        self.assertEqual(len(m['owned']), 9)
        self.assertEqual(len(m['preserved_in_envelope']), 4)

    def test_stroke_along_end_stroke_is_ambiguous(self):
        with self.assertRaises(ownership.OwnershipError) as cm:
            resolve_only([('S', [(.5, -.3), (.5, .1)], False)])   # overlays part of the right end stroke
        self.assertIn('same symbol linework', str(cm.exception))

    def test_tick_touching_end_stroke_is_ambiguous(self):
        with self.assertRaises(ownership.OwnershipError) as cm:
            resolve_only([('S', [(-.5, .3), (-.38, .3)], False)])
        self.assertIn('touches the butterfly symbol', str(cm.exception))

    def test_stroke_touching_stem_end_is_ambiguous(self):
        with self.assertRaises(ownership.OwnershipError):
            resolve_only([('S', [(.25, .40), (.40, .40)], False)])

    def test_multiple_unrelated_paths_inside_envelope_preserved_end_to_end(self):
        extra = [('S', [(.05, .45), (.20, .45)], False), ('S', [(-.40, .30), (-.30, .40)], False),
                 ('S', [(.25, -.42), (.38, -.42), (.38, -.35)], False)]
        path, fr = build(extra)
        doc, rec = edit(path)
        self.assertEqual(len(rec['ownership']['unrelated_paths_in_envelope_preserved']), 3)
        self.assertEqual(len(rec['removed']), 9)
        for pts in extra:
            self.assertEqual(count_paths(doc, fr, pts[1]), 1)

    def test_extra_filled_shape_disjoint_is_preserved(self):
        m = resolve_only([('f', [(.25, -.40), (.40, -.40), (.33, -.30)], True)])
        self.assertEqual(len(m['preserved_in_envelope']), 1)
        self.assertTrue(m['preserved_in_envelope'][0].filled)

    def test_extra_filled_shape_on_body_is_ambiguous(self):
        with self.assertRaises(ownership.OwnershipError) as cm:
            resolve_only([('f', [(-.05, -.05), (.05, -.05), (.05, .05), (-.05, .05)], True)])
        self.assertIn('on top of other body fills', str(cm.exception))

    def test_extra_filled_shape_touching_body_is_ambiguous(self):
        with self.assertRaises(ownership.OwnershipError):
            resolve_only([('f', [(.15, -.05), (.30, -.05), (.30, .05), (.15, .05)], True)])

    def test_intersecting_unrelated_stroke_is_ambiguous(self):
        with self.assertRaises(ownership.OwnershipError):
            resolve_only([('S', [(-.3, .3), (.3, -.3)], False)])   # crosses the stem and the disc

    def test_foreign_path_crossing_body_from_outside_is_refused(self):
        with self.assertRaises(ownership.OwnershipError) as cm:
            resolve_only([('S', [(0, -1.5), (0, 1.5)], False)])
        self.assertIn('cross the symbol body', str(cm.exception))

    def test_second_stem_is_ambiguous(self):
        with self.assertRaises(ownership.OwnershipError) as cm:
            resolve_only([('S', [(-.3, .35), (.3, -.35)], False)])
        self.assertIn('stem', str(cm.exception))

    def test_ball_and_gate_templates_on_synthetic_symbols(self):
        self.assertEqual(resolve_only([], 'ball')['ring_radius_pt'] > 0, True)
        self.assertEqual(resolve_only([], 'gate')['body_radius_pt'], 0.0)
        with self.assertRaises(ownership.OwnershipError):   # a ring inside a gate is not a gate's ink
            resolve_only([('S', [(.15 * np.cos(t), .2 * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 25)],
                           False)], 'gate')


@needs_legend
class UnsupportedStructureTest(unittest.TestCase):
    def refused(self, msg, **kw):
        path, _ = build(**kw)
        with self.assertRaises(ownership.OwnershipError) as cm:
            edit(path)
        self.assertIn(msg, str(cm.exception))

    def test_inline_image_on_page(self):
        self.refused('inline image', raw_suffix=b'\nq 1 0 0 1 10 10 cm BI /W 1 /H 1 /CS /G /BPC 8 ID \x80 EI Q\n')

    def test_form_xobject_on_page(self):
        def post(doc, page):
            other = fitz.open()
            other.new_page(width=50, height=50).draw_line((0, 0), (50, 50))
            page.show_pdf_page(fitz.Rect(10, 10, 60, 60), other, 0)
        self.refused('Form XObject', post=post)

    def test_dashed_symbol(self):
        self.refused('dash pattern', dashes='[2 1] 0')

    def test_non_rectangular_clip(self):
        self.refused('clipping path', raw_prefix=b'q 0 0 m 1900 0 l 0 1200 l h W n\n', raw_suffix=b'\nQ\n')

    def test_path_across_stream_boundary(self):
        def post(doc, page):
            x = doc.get_new_xref()
            doc.update_object(x, '<<>>')
            doc.update_stream(x, b'10 10 m 20 20 l')
            y = doc.get_new_xref()
            doc.update_object(y, '<<>>')
            doc.update_stream(y, b' S')
            c = page.get_contents()
            doc.xref_set_key(page.xref, 'Contents', '[' + ' '.join(f'{v} 0 R' for v in [*c, x, y]) + ']')
        self.refused('content-stream boundary', post=post)

    def test_unbalanced_save_restore(self):
        self.refused('unbalanced q/Q', raw_suffix=b'\nq\n')

    def test_unclosed_marked_content(self):
        self.refused('unclosed marked-content', raw_suffix=b'\n/Span BMC\n')

    @staticmethod
    def with_extgstate(obj, indirect_dict=False):
        def post(doc, page):
            g = doc.get_new_xref()
            doc.update_object(g, obj)
            r = int(doc.xref_get_key(page.xref, 'Resources')[1].split()[0])
            if indirect_dict:
                d = doc.get_new_xref()
                doc.update_object(d, f'<</GS0 {g} 0 R>>')
                doc.xref_set_key(r, 'ExtGState', f'{d} 0 R')
            else:
                doc.xref_set_key(r, 'ExtGState', f'<</GS0 {g} 0 R>>')
        return post

    def test_unsafe_extgstate(self):
        for obj, msg in (('<</CA 0.5>>', 'transparent'), ('<</ca 0.3>>', 'transparent'),
                         ('<</SMask 9 0 R>>', 'soft mask'), ('<</BM/Multiply>>', 'blend mode')):
            with self.subTest(obj=obj):
                self.refused(msg, raw_prefix=b'/GS0 gs\n', post=self.with_extgstate(obj))
        self.refused('not resolved', raw_prefix=b'/GSX gs\n', post=self.with_extgstate('<</CA 1>>'))

    def test_safe_extgstate_through_indirect_dictionary_is_accepted(self):
        path, _ = build(raw_prefix=b'/GS0 gs\n', post=self.with_extgstate('<</CA 1/ca 1/BM/Normal>>', True))
        doc, rec = edit(path)
        self.assertEqual(rec['layer'], 'I15P FITTINGS')

    def test_pattern_colour_and_non_uniform_transform(self):
        """Graphics state the replacement cannot reproduce (checked on the owned paths of a clean fixture)."""
        path, fr = build()
        with fitz.open(path) as doc:
            page = doc[0]
            objs, layers = cs.page_paths(doc, page), cs.oc_layers(doc, page)
            owned = ownership.resolve(objs, layers, fr, 'butterfly',
                                      tuple(lib().config['drawing']['exclude_layers']))['owned']
            args = (doc, page, owned, fr, cs.oc_xrefs(doc, page), set(doc.get_ocgs()))
            self.assertEqual(ownership.check_owned_state(*args), [])
            owned[0].state['CS'] = 'Pattern'
            self.assertIn('pattern or special colour space', ownership.check_owned_state(*args))
            owned[0].state['CS'] = None
            owned[0].ctm = np.diag([1.0, 2.0, 1.0]) @ owned[0].ctm
            self.assertTrue(any('non-uniform' in p for p in ownership.check_owned_state(*args)))

    def test_nested_optional_content(self):
        def post(doc, page):
            outer = doc.add_ocg('OUTER')
            res = doc.xref_get_key(page.xref, 'Resources')
            txt = doc.xref_object(int(res[1].split()[0])) if res[0] == 'xref' else res[1]
            txt = txt.replace('/Properties<<', f'/Properties<</ocOUT {outer} 0 R', 1)
            if res[0] == 'xref':
                doc.update_object(int(res[1].split()[0]), txt)
            else:
                doc.xref_set_key(page.xref, 'Resources', txt)
            x = page.get_contents()[0]
            doc.update_stream(x, b'/OC /ocOUT BDC\n' + doc.xref_stream(x) + b'\nEMC\n')
        self.refused('nested optional-content', post=post)


@needs_legend
class OptionalContentIdentityTest(unittest.TestCase):
    """Review section 7: direct-dictionary OC, OCMDs, duplicated OCG names and indirect /Properties."""

    @staticmethod
    def resources(doc, page):
        res = doc.xref_get_key(page.xref, 'Resources')
        return int(res[1].split()[0])

    def test_direct_dictionary_oc_is_refused(self):
        def post(doc, page):
            ocg = cs.oc_xrefs(doc, page)['MC0']
            x = page.get_contents()[0]
            doc.update_stream(x, doc.xref_stream(x).replace(b'/OC /MC0 BDC',
                                                            f'/OC <</Type/OCMD/OCGs {ocg} 0 R>> BDC'.encode()))
        path, _ = build(post=post)
        with self.assertRaises(ownership.OwnershipError):
            edit(path)

    def test_ocmd_property_is_refused(self):
        def post(doc, page):
            ocg = cs.oc_xrefs(doc, page)['MC0']
            m = doc.get_new_xref()
            doc.update_object(m, f'<</Type/OCMD/OCGs [{ocg} 0 R]/P/AnyOn>>')
            r = self.resources(doc, page)
            doc.update_object(r, doc.xref_object(r).replace('/MC0 5 0 R', f'/MC0 {m} 0 R'))
        path, _ = build(post=post)
        with self.assertRaises(ownership.OwnershipError) as cm:
            edit(path)
        self.assertIn('does not resolve to an optional-content group', str(cm.exception))

    def test_indirect_properties_resolve_like_direct(self):
        def post(doc, page):
            r = self.resources(doc, page)
            props = doc.xref_get_key(page.xref, 'Resources/Properties')[1]
            x = doc.get_new_xref()
            doc.update_object(x, props)
            doc.xref_set_key(r, 'Properties', f'{x} 0 R')
        path, fr = build(post=post)
        with fitz.open(path) as doc:
            self.assertEqual(doc.xref_get_key(doc[0].xref, 'Resources/Properties')[0], 'xref')
            self.assertEqual(cs.oc_layers(doc, doc[0]), {'MC0': 'I15P FITTINGS'})
        doc, rec = edit(path)
        self.assertEqual(rec['layer'], 'I15P FITTINGS')

    def test_duplicate_layer_name_is_a_different_layer(self):
        """A second OCG with the same name is a different layer: an overlapping stroke in it is not owned (the
        symbol would span two OCGs) and the replacement is refused; a disjoint one is preserved."""
        def post_with(points):
            def post(doc, page):
                dup = doc.add_ocg('I15P FITTINGS')
                sh = page.new_shape()
                sh.draw_polyline([fitz.Point(*FRAME_TO_PAGE(q)) for q in points])
                sh.finish(color=(0, 0, 0), width=.48, oc=dup)
                sh.commit()
            return post
        global FRAME_TO_PAGE
        _, fr = legend_frame('butterfly')
        FRAME_TO_PAGE = lambda q: fr.to_page(np.array(q, float))
        on_end = [(0, .1), (0, .9)]                       # coincides with the left end stroke
        path, _ = build(post=post_with(on_end))
        with fitz.open(path) as doc:
            names = [v['name'] for v in doc.get_ocgs().values()]
            self.assertEqual(names.count('I15P FITTINGS'), 2)
        # (recognition also turns this symbol 'unknown', which alone blocks a correction; the ownership stage is
        # checked directly at the known frame)
        with fitz.open(path) as doc, self.assertRaises(ownership.OwnershipError):
            vr.establish_ownership(doc, doc[0], fr, 'butterfly', lib())
        path, _ = build(post=post_with([(.12, .47), (.31, .47)]))
        want = fr.to_page(np.array([(.12, .47), (.31, .47)], float))

        def markers(d):   # paths with the marker's bounding box, in a layer other than the symbol's
            return [o for o in cs.page_paths(d, d[0]) if o.oc != 'MC0' and o.bbox() is not None
                    and np.allclose(o.bbox(), (*want.min(0), *want.max(0)), atol=.01)]
        with fitz.open(path) as d:
            self.assertEqual(len(markers(d)), 1)
        doc, rec = edit(path)
        self.assertEqual(len(markers(doc)), 1)
        self.assertEqual(len(rec['ownership']['unrelated_paths_in_envelope_preserved']), 1)


@needs_legend
class SyntheticVerificationTest(unittest.TestCase):
    """End-to-end on synthetic fixtures: saved-document verification, statuses and preservation."""

    def test_preserved_marker_passes_full_verification(self):
        path, fr = build([('S', [(.12, .47), (.31, .47)], False)])
        ch, out = apply_synthetic(path)
        self.assertIsInstance(ch, dict, getattr(ch, 'verification', ch))
        ver = ch['verification']
        self.assertTrue(ver['passed'])
        self.assertEqual(ver['tally']['fail'], 0)
        names = {c['check']: c for c in ver['checks']}
        self.assertEqual(names['Unrelated paths in and around the symbol envelope preserved']['status'], 'PASS')
        self.assertIn('1 unrelated in the envelope', names['Unrelated paths in and around the symbol envelope '
                                                          'preserved']['detail'])
        self.assertTrue(out.exists())

    def test_editor_reverted_to_envelope_selection_is_rejected_by_verification(self):
        """The editor's deletion set is not the verification authority: a P2D-style editor that also deletes
        the unrelated stroke is caught, and nothing is written. Only the editor's ownership step is patched;
        replacement/apply.py derives its own manifest from the original file."""
        path, fr = build([('S', [(.12, .47), (.31, .47)], False)])
        real = vr.establish_ownership

        def greedy(doc, page, frame, vtype, lib_):
            m = real(doc, page, frame, vtype, lib_)
            return {**m, 'owned': m['owned'] + m['preserved_in_envelope'], 'preserved_in_envelope': []}
        with mock.patch.object(vr, 'establish_ownership', side_effect=greedy):
            ch, out = apply_synthetic(path)
        self.assertIsInstance(ch, ReplacementError)
        failed = {c['check'] for c in ch.verification['checks'] if c['status'] == 'FAIL'}
        self.assertIn('Removed paths are exactly the ownership manifest re-derived from the original document',
                      failed)
        self.assertIn('Unrelated paths in and around the symbol envelope preserved', failed)
        self.assertFalse(out.exists())
        self.assertFalse(list(out.parent.glob('*.pending.pdf')))


class AcceptancePolicyTest(unittest.TestCase):
    def test_inconclusive_is_never_counted_as_passed(self):
        checks = [rapply._check('a', True), rapply._inconclusive('raster', 'control failed')]
        self.assertTrue(rapply.accepted(checks))
        self.assertEqual(rapply.tally(checks), {'pass': 1, 'fail': 0, 'inconclusive': 1, 'total': 2, 'mandatory': 1})
        self.assertFalse(checks[1]['passed'])

    def test_inconclusive_mandatory_check_rejects(self):
        self.assertFalse(rapply.accepted([rapply._check('a', True),
                                          rapply._inconclusive('m', 'x', mandatory=True)]))

    def test_any_fail_rejects_even_non_mandatory(self):
        self.assertFalse(rapply.accepted([rapply._check('a', True), rapply._check('b', False, mandatory=False)]))

    def test_no_checks_is_not_acceptance(self):
        self.assertFalse(rapply.accepted([]))


@needs_inputs
class RealDrawingOwnershipTest(unittest.TestCase):
    def test_all_cleanly_separable_symbols_resolve_and_shared_edge_is_refused(self):
        res = pipeline.detect(str(DRAWING), lib(), ocr=False)
        with fitz.open(DRAWING) as doc:
            objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
        ex = tuple(lib().config['drawing']['exclude_layers'])
        ok, refused = 0, []
        for c in res['candidates']:
            if c['recognition_status'] != 'classified':
                continue
            try:
                ownership.resolve(objs, layers, frame_from_candidate(c), c['type'], ex)
                ok += 1
            except ownership.OwnershipError:
                refused.append(tuple(round(v) for v in c['center']))
        self.assertEqual(ok, 32)
        # an adjacent fitting shares the right end-stroke line of this ball: ownership is ambiguous
        self.assertIn((1321, 815), refused)


@needs_inputs
class CodexC01Test(unittest.TestCase):
    """The independent review's Appendix A fixture on a local temporary copy of the real drawing."""

    def test_unrelated_stroke_in_4300_envelope_survives_verified_replacement(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            cand = next(c for c in engine.recognize(DRAWING) if c['valve_number'] == '4300')
            fr = frame_from_candidate(cand)
            marker = fr.to_page(np.array([[.12, .47], [.31, .47]]))
            with fitz.open(DRAWING) as doc:
                page = doc[0]
                objs = cs.page_paths(doc, page)
                ref = min((o for o in objs if o.stroked and not o.filled and o.oc == 'oc5'),
                          key=lambda o: np.hypot(*(o.points().mean(0) - fr.center)))
                m = page.transformation_matrix
                pm = np.array([[m.a, m.b, 0], [m.c, m.d, 0], [m.e, m.f, 1]])
                user = np.column_stack([marker, np.ones(2)]) @ np.linalg.inv(ref.ctm @ pm)
                stroke = ('\n%.8f %.8f m %.8f %.8f l S\n' % tuple(user[:, :2].ravel())).encode()
                x = page.get_contents()[ref.stream]
                data = doc.xref_stream(x)
                doc.update_stream(x, data[:ref.start] + stroke + data[ref.start:])
                doc.save(tmp / 'input.pdf')
            rep = engine.inspect(tmp / 'input.pdf', SPEC)
            ch = rapply.apply_vector(tmp / 'input.pdf', SPEC, rep, tmp / 'output.pdf', confirm=True)
            self.assertEqual(len(ch['edit']['removed']), 9)          # P2D removed 10
            self.assertTrue(ch['verification']['passed'])
            self.assertEqual(ch['verification']['tally']['fail'], 0)

            def count(p):
                with fitz.open(p) as d:
                    return sum(len(o.points()) == 2 and np.allclose(o.points(), marker, atol=.001)
                               for o in cs.page_paths(d, d[0]))
            self.assertEqual(count(tmp / 'input.pdf'), 1)
            self.assertEqual(count(tmp / 'output.pdf'), 1)            # P2D: 0, with "21/21 passed"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
