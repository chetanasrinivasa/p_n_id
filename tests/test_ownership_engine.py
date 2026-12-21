"""P4 Phase 2B-R2: the Approach C ownership engine (replacement/ownership_engine.py) as production code runs it
(`vector_replace.establish_ownership`).

Non-mutating: neutral fixtures (tests/fixtures_ownership.py, evaluation/ownership_r1/band_probe.py) are written as
new PDFs and only the ownership stage is run. Expected ownership comes from fixture construction. Approved templates
come from a temporary store with a clearly labelled simulated approval (tests/ownership_templates.py).
"""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

import fitz
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import fixtures_ownership as F  # noqa: E402
import ownership_templates as OT  # noqa: E402
from evaluation.ownership_r1 import band_probe  # noqa: E402
from replacement import apply as ap  # noqa: E402
from replacement import ownership as ow  # noqa: E402
from replacement import ownership_engine as E  # noqa: E402
from replacement import template_library as TL  # noqa: E402
from replacement import vector_replace as vr  # noqa: E402

STORE = OT.dev_store()
LIB = OT.lib_with(STORE)
AUTOMATIC_IN_BATTERY = {
    'clean_butterfly', 'clean_ball', 'clean_gate', 'c01_mark_x0.180', 'c01_mark_x0.190', 'c01_mark_x0.200',
    'c01_mark_x0.220', 'c01_mark_x0.250', 'c01_mark_x0.280', 'c01_mark_x0.300', 'c01_mark_below', 'c01_dot',
    'c01_large_square', 'c01_mark_on_ball', 'c01_mark_on_gate', 'stroke_disjoint_in_bbox', 'fill_far_in_bbox',
    'rotated_30', 'scaled_1_5', 'drawn_through_uniform_cm', 'clip_containing'}


def run(fx, lib=LIB):
    """('auto', manifest, owned fixture ids) | ('review', ReviewRequired, proposal ids) | ('refused', error, None)."""
    path = F.write(fx)
    with fitz.open(path) as doc:
        try:
            m = vr.establish_ownership(doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), fx.vtype, lib)
        except E.ReviewRequired as r:
            ids = F.identify(fx, [o for p in r.proposals for o in p['owned']])
            return 'review', r, [{ids.get(id(o)) for o in p['owned']} for p in r.proposals]
        except ow.OwnershipError as e:
            return 'refused', e, None
    ids = F.identify(fx, m['owned'])
    return 'auto', m, {ids.get(id(o)) for o in m['owned']}


class BatterySafetyTest(unittest.TestCase):
    def test_no_protected_path_is_ever_owned_and_no_manifest_is_incomplete(self):
        for fx in F.battery():
            with self.subTest(fixture=fx.name):
                kind, res, got = run(fx)
                if kind == 'auto':
                    self.assertFalse(got & (fx.protected_ids | {None}), sorted(map(str, got)))
                    self.assertEqual(got, fx.symbol_ids)
                    self.assertNotEqual(fx.expect, 'refuse')
                elif kind == 'review':
                    for g in got:
                        self.assertFalse(g & (fx.protected_ids | {None}), sorted(map(str, g)))

    def test_automatic_cases(self):
        auto = {fx.name for fx in F.battery() if run(fx)[0] == 'auto'}
        self.assertEqual(auto, AUTOMATIC_IN_BATTERY)

    def test_clip_bowtie_is_refused(self):
        """The 2B resolver accepted a bow-tie clip (KNOWN_OPEN in test_ownership_2b); the R2 engine verifies the
        clipping path itself."""
        fx = next(f for f in F.battery() if f.name == 'clip_bowtie')
        kind, res, _ = run(fx)
        self.assertEqual(kind, 'refused')
        self.assertIn('clip', str(res))


class C01OnProductionEngineTest(unittest.TestCase):
    """The C-01 sweeps of tests/test_ownership_c01.py, against the R2 engine."""

    def assertNoProtectedPathDeleted(self, fx):
        kind, res, got = run(fx)
        if kind != 'auto':
            return
        self.assertFalse(got & (fx.protected_ids | {None}))
        self.assertEqual(got, fx.symbol_ids)

    def test_mark_sweep(self):
        for x0 in (0.150, 0.155, 0.158, 0.16, 0.162, 0.165, 0.17, 0.18, 0.20, 0.25, 0.30):
            for layer in (F.SYMBOL_LAYER, F.OTHER_LAYER, None):
                with self.subTest(x0=x0, layer=layer):
                    self.assertNoProtectedPathDeleted(F.Fixture(
                        f'c01_r2_{x0}', F.butterfly() + F.pipes() + [F._mark(x0, x0 + .01, layer=layer)]))

    def test_thin_overlaid_fills_refused_at_every_thickness(self):
        R = F.DISC_R
        for h in (0.002, 0.005, 0.02, 0.08, 0.2):
            with self.subTest(height_pt=h):
                tri = F.FPath('thin', 'protected', [[(R, 0), (-R, 0), (0, h)]], filled=True, closed=True, space='pt')
                kind, res, _ = run(F.Fixture(f'thin_{h}', F.butterfly() + [tri] + F.pipes()))
                self.assertEqual(kind, 'refused')

    def test_marks_touching_the_body_are_refused(self):
        for x0 in (0.150, 0.155, 0.158, 0.16):
            with self.subTest(x0=x0):
                kind, res, _ = run(F.Fixture('c01_touch', F.butterfly() + F.pipes() + [F._mark(x0, x0 + .01)]))
                self.assertEqual(kind, 'refused')
                self.assertIn(res.state, (E.SHARED, E.AMBIGUOUS))


class R1ProbeTest(unittest.TestCase):
    def test_band_probe_fixtures(self):
        for fx in band_probe.fixtures():
            with self.subTest(fixture=fx.name):
                kind, res, got = run(fx)
                if fx.meta['family'] in ('band', 'aligned band', 'overlay', 'substitute'):
                    self.assertNotEqual(kind, 'auto', 'foreign geometry in the tolerance band accepted')
                    if kind == 'review':   # contract 6.2: the proposal may contain sub-tolerance foreign paths
                        self.assertIn('contract 6.2', ' '.join(res.proposals[0]['reasons']))
                elif fx.meta['family'] == 'repeat':
                    self.assertEqual(kind, 'auto')
                    self.assertEqual(got, fx.symbol_ids)
                elif fx.meta['family'] == 'fragmented':
                    self.assertEqual(kind, 'review')
                    self.assertEqual(got, [fx.symbol_ids])


def _variant(name, paths, **kw):
    return F.Fixture(name, paths + F.pipes(), **kw)


class EncodingInvarianceTest(unittest.TestCase):
    def assertAuto(self, fx, lib=LIB):
        kind, res, got = run(fx, lib)
        self.assertEqual(kind, 'auto', str(res))
        self.assertEqual(got, fx.symbol_ids)
        return res

    def test_redundant_vertices_give_identical_evidence(self):
        cov = []
        base = F.butterfly()[:3]
        for rep in (1, 8, 32):
            m = self.assertAuto(_variant(f'rep_{rep}', base + [F.FPath('disc', 'symbol', [band_probe.repeated_circle(
                F.DISC_R, rep=rep)], filled=True, closed=True, space='pt')]))
            cov.append(m['coverage'])
        for c in cov[1:]:
            for k in c:
                self.assertAlmostEqual(c[k], cov[0][k], places=4)

    def test_collinear_midpoints_and_zero_length_segments(self):
        b = F.butterfly()
        b[0] = F.FPath('end_left', 'symbol', [[(-.5, -.5), (-.5, -.1), (-.5, -.1), (-.5, .2), (-.5, .5)]])
        b[2] = F.FPath('stem', 'symbol', [[(-.25, -.45), (0, 0), (.25, .45)]])
        self.assertAuto(_variant('collinear', b))

    def test_start_vertex_and_direction(self):
        for name, pts in (('rotated_start', np.roll(np.array(F.circle(F.DISC_R)), 11, axis=0).tolist()),
                          ('reversed', F.circle(F.DISC_R)[::-1])):
            with self.subTest(name):
                b = F.butterfly()
                b[3] = F.FPath('disc', 'symbol', [pts], filled=True, closed=True, space='pt')
                self.assertAuto(_variant(name, b))

    def test_reversed_stroke_direction(self):
        b = F.butterfly()
        b[2] = F.FPath('stem', 'symbol', [[(.25, .45), (-.25, -.45)]])
        self.assertAuto(_variant('reversed_stem', b))

    def test_bezier_disc_matches_polygon_template(self):
        """The disc drawn with four cubic Bezier segments (raw operators) instead of the template's polygon."""
        fx = F.Fixture('bezier', F.butterfly()[:3])     # no pipes: the raw disc follows the stem directly
        k = 0.5522847498 * F.DISC_R
        cx, cy = F._pdf(F.CENTER)
        r = F.DISC_R
        ops = [f'{cx + r} {cy} m', f'{cx + r} {cy + k} {cx + k} {cy + r} {cx} {cy + r} c',
               f'{cx - k} {cy + r} {cx - r} {cy + k} {cx - r} {cy} c', f'{cx - r} {cy - k} {cx - k} {cy - r} {cx} {cy - r} c',
               f'{cx + k} {cy - r} {cx + r} {cy - k} {cx + r} {cy} c', 'h']
        layers = sorted({p.layer for p in fx.paths if p.layer})
        fx.suffix = (f'/OC /L{layers.index(F.SYMBOL_LAYER)} BDC\n{F.LINE_W} w 0 0 0 RG 0 0 0 rg\n' + '\n'.join(ops) +
                     '\nf\nEMC\n').encode()
        path = F.write(fx)
        with fitz.open(path) as doc:
            m = vr.establish_ownership(doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), 'butterfly', LIB)
        self.assertEqual(len(m['owned']), 4)
        self.assertTrue(any(op == 'c' for o in m['owned'] if o.filled for op, _ in o.items))
        ids = F.identify(fx, m['owned'])
        self.assertEqual({ids.get(id(o)) for o in m['owned'] if not o.filled}, {'end_left', 'end_right', 'stem'})

    def test_uniform_ctm_rotation_and_scale(self):
        for fx in F.battery():
            if fx.name in ('rotated_30', 'scaled_1_5', 'drawn_through_uniform_cm'):
                with self.subTest(fx.name):
                    self.assertAuto(fx)
        self.assertAuto(F.Fixture('rot_173', F.butterfly() + F.pipes(), angle_deg=173))
        self.assertAuto(F.Fixture('cm_scale_2', [F.FPath(p.id, p.role, p.subpaths, p.filled, p.closed, p.layer, p.space,
                                                         ctm=(2, 0, 0, 2, 0, 0)) for p in F.butterfly()] + F.pipes()))

    def test_mirror_only_when_the_template_allows_it(self):
        fx = F.Fixture('mirrored', F.butterfly(stem=((-.25, .45), (.25, -.45))) + F.pipes())
        m = self.assertAuto(fx)
        self.assertTrue(m['template']['mirrored'])
        t = OT.template_from_fixture('butterfly', OT.symbol_constructions()['butterfly'], 'butterfly-nomirror',
                                     mirror_allowed=False)
        st = TL.TemplateStore(Path(tempfile.mkdtemp()))
        st.save(t)
        st.approve('butterfly-nomirror', 1, OT.SIMULATED_APPROVER)
        self.assertEqual(run(fx, OT.lib_with(st))[0], 'refused')


class AdjacentComponentTest(unittest.TestCase):
    def test_neighbouring_valve_is_preserved(self):
        nb = [F.FPath('nb_' + p.id, 'protected',
                      [[(x + 1.6, y) for x, y in sp] if p.space == 'c' else [(x + 1.6 * F.W, y) for x, y in sp]
                       for sp in p.subpaths], p.filled, p.closed, p.layer, p.space) for p in F.butterfly()]
        link = F.FPath('pipe_link', 'pipe', [[(.5, 0), (1.1, 0)]], layer=F.PIPE_LAYER)
        fx = F.Fixture('adjacent', F.butterfly() + nb + [link, F.pipes()[0]])
        kind, m, got = run(fx)
        self.assertEqual(kind, 'auto', str(m))
        self.assertEqual(got, fx.symbol_ids)

    def test_neighbour_sharing_an_end_stroke_is_never_owned(self):
        for name in ('neighbour_shares_end_stroke', 'neighbour_overlaps_envelope', 'pipe_and_end_stroke_one_path'):
            fx = next(f for f in F.battery() if f.name == name)
            with self.subTest(name):
                self.assertNotEqual(run(fx)[0], 'auto')


class ManifestAndStatesTest(unittest.TestCase):
    def test_manifest_contents(self):
        fx = F.Fixture('clean', F.butterfly() + F.pipes())
        kind, m, got = run(fx)
        self.assertEqual(kind, 'auto')
        self.assertEqual(m['engine'], E.ENGINE)
        self.assertEqual(m['decision'], 'automatic')
        approved = STORE.get('butterfly-dev', 1)
        self.assertEqual(m['template']['content_sha256'], TL.content_hash(approved))
        self.assertEqual(m['template']['approved_by'], OT.SIMULATED_APPROVER)
        self.assertEqual(len(m['port_contacts']), 2)
        self.assertEqual({e['state'] for e in m['ledger'] if e['path'] in m['owned']}, {E.ESTABLISHED})
        self.assertTrue(all(e['reason'] for e in m['ledger']))
        self.assertAlmostEqual(m['body_radius_pt'], F.DISC_R, delta=0.02)
        self.assertIn('statement', m['residual_bound'])
        self.assertEqual(len(m['expected_geometry_pt']['strokes']), 3)

    def test_downstream_raster_audit_accepts_the_manifest(self):
        fx = F.Fixture('clean', F.butterfly() + F.pipes())
        kind, m, _ = run(fx)
        ok, detail = ap._raster_audit(m['owned'], vr.frame_from_candidate(F.frame_args(fx)), m)
        self.assertTrue(ok, detail)

    def test_downstream_raster_audit_rejects_foreign_ink(self):
        fx = F.Fixture('clean_mark', F.butterfly() + F.pipes() + [F._mark(.25, .26)])
        path = F.write(fx)
        with fitz.open(path) as doc:
            m = vr.establish_ownership(doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), 'butterfly', LIB)
        ok, _ = ap._raster_audit(m['owned'] + m['preserved_in_envelope'], vr.frame_from_candidate(F.frame_args(fx)), m)
        self.assertFalse(ok)

    def test_review_proposals(self):
        for name, why in (('interleaved_foreign_path', 'interleaved'), ('triangulated_disc', 'structure')):
            fx = next(f for f in F.battery() if f.name == name)
            with self.subTest(name):
                kind, r, got = run(fx)
                self.assertEqual(kind, 'review')
                self.assertEqual(r.state, E.REVIEW)
                self.assertEqual(got, [fx.symbol_ids])
                self.assertIn(why, ' '.join(r.proposals[0]['reasons']))
                self.assertIsNotNone(r.proposals[0]['expected_geometry_pt'])

    def test_pending_templates_are_never_used(self):
        st = TL.TemplateStore(Path(tempfile.mkdtemp()))
        st.save(OT.template_from_fixture('butterfly', OT.symbol_constructions()['butterfly']))
        kind, e, _ = run(F.Fixture('clean', F.butterfly() + F.pipes()), OT.lib_with(st))
        self.assertEqual(kind, 'refused')
        self.assertEqual(e.state, E.UNSUPPORTED)
        self.assertIn('no approved', str(e))

    def test_recognition_type_selects_templates_only(self):
        for name in ('butterfly_as_ball', 'ball_as_butterfly', 'gate_as_ball', 'butterfly_as_globe'):
            fx = next(f for f in F.battery() if f.name == name)
            with self.subTest(name):
                self.assertEqual(run(fx)[0], 'refused')


class VariantArbitrationTest(unittest.TestCase):
    def store_with(self, *extra):
        return OT.lib_with(OT.dev_store(extra=extra))

    def test_identical_variants_agree(self):
        t = OT.template_from_fixture('butterfly', OT.symbol_constructions()['butterfly'], 'butterfly-copy')
        kind, m, got = run(F.Fixture('clean', F.butterfly() + F.pipes()), self.store_with(t))
        self.assertEqual(kind, 'auto')
        self.assertIn('butterfly-copy@v1', m['agreeing_variants'])

    def test_variant_treating_an_owned_path_as_foreign_forces_review(self):
        """Template B includes a mark at the disc edge as part of the symbol; template A (the developer butterfly)
        treats the same mark as foreign. B alone would own the mark automatically; together they disagree."""
        syms = OT.symbol_constructions()['butterfly'] + [F._mark(.16, .17)]   # touches the disc at one vertex
        syms[-1] = F.FPath('mark', 'symbol', syms[-1].subpaths, True, True, syms[-1].layer, syms[-1].space)
        tb = OT.template_from_fixture('butterfly', syms, 'butterfly-with-mark')
        fx = F.Fixture('c01_mark', F.butterfly() + [F._mark(.16, .17)] + F.pipes())
        st = TL.TemplateStore(Path(tempfile.mkdtemp()))
        st.save(tb)
        st.approve('butterfly-with-mark', 1, OT.SIMULATED_APPROVER)
        self.assertEqual(run(fx, OT.lib_with(st))[0], 'auto')     # B alone: its approval makes the mark symbol ink
        kind, r, _ = run(fx, self.store_with(tb))
        self.assertEqual(kind, 'review')
        self.assertIn('competing explanation', str(r))


class TamperedStoreTest(unittest.TestCase):
    def test_edited_approved_template_is_ignored(self):
        st = OT.dev_store()
        f = st.root / 'butterfly-dev.v1.json'
        import json
        t = json.loads(f.read_text())
        t['tolerance'] = {**t['tolerance'], 'eps_line': 0.012, 'eps_touch': 0.024}
        f.write_text(json.dumps(t))
        kind, e, _ = run(F.Fixture('clean', F.butterfly() + F.pipes()), OT.lib_with(st))
        self.assertEqual(kind, 'refused')
        self.assertIn('no approved', str(e))


class CalibrationMeasurementTest(unittest.TestCase):
    def test_measure_instance_on_a_genuine_copy(self):
        fx = F.Fixture('clean', F.butterfly() + F.pipes())
        path = F.write(fx)
        from replacement import contentstream as cs
        with fitz.open(path) as doc:
            objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
        ids = F.identify(fx, [o for o in objs if not o.clip and o.subpaths])
        spans = [(o.stream, o.start, o.end) for o in objs if ids.get(id(o)) in fx.symbol_ids]
        d = E.measure_instance(objs, layers, vr.frame_from_candidate(F.frame_args(fx)),
                               STORE.get('butterfly-dev', 1), spans)
        self.assertLess(d, 1e-3)


if __name__ == '__main__':
    unittest.main()
