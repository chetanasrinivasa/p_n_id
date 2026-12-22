"""Phase 3: generalized uniform-scale target placement and its policy.

Synthetic classes: neutral, invented symbols; no customer document, no approval, no store, no edit.
PlannerOnDrawingTest: the project drawing (if present), in-memory documents only, with the test-only fixture
store used by the other replacement tests; nothing is saved, no live-correction flag is set.
"""
import copy
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

from replacement import contentstream as cs
from replacement import uniform_target as ut
from replacement import vector_replace as vr
from replacement import uniform_verify as uv
from replacement.errors import ReplacementError


def path(points, paint='S', closed=False, w=4.0, oc='oc5', scale=0.12):
    """A PathObject in page coordinates (polyline), line width w in user units of the given CTM scale."""
    pts = [np.asarray(p, float) for p in points]
    items = [('m', [pts[0]])] + [('l', [p]) for p in pts[1:]] + ([('h', [])] if closed else [])
    sub = np.array(pts + ([pts[0]] if closed else []))
    ctm = np.diag([scale, scale, 1.0])
    return cs.PathObject(0, 0, 0, paint, False, [sub], [], items, ctm, oc,
                         {'w': w, 'J': 0, 'j': 0, 'RG': None, 'CS': None})


def bowtie(center=(0., 0.), w=17.0, h=11.4, angle=0.0, paint='S'):
    """Neutral ball-like bowtie: the two end strokes are its vertical edges."""
    a = math.radians(angle)
    u, n = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    c = np.asarray(center, float)
    P = lambda x, y: c + x * u + y * n   # noqa: E731
    return [path([P(-w / 2, -h / 2), P(-w / 2, h / 2), P(w / 2, -h / 2), P(w / 2, h / 2)], paint=paint, closed=True)]


def pipes(center, w, angle=0.0, length=30.0, perp=0.0, gap=0.0):
    a = math.radians(angle)
    u, n = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    c = np.asarray(center, float)
    left = c - (w / 2 + gap) * u + perp * n
    right = c + (w / 2 + gap) * u + perp * n
    return [path([left - length * u, left], oc='pipe'), path([right, right + length * u], oc='pipe')]


LAYERS = {'oc5': 'VALVES', 'pipe': 'PIPES', 'txt': 'TEXT'}


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.policy = ut.load_policy()

    def test_configured_policy_is_explicit_and_provisional(self):
        p = self.policy
        self.assertIn('PROVISIONAL', p['status'])
        self.assertEqual(p['size_classes']['standard']['max_port_spacing_delta_pt'], 0.12)
        self.assertIsNone(p['size_classes']['compact']['max_port_spacing_delta_pt'])
        self.assertTrue(p['require_same_size_class'])
        self.assertTrue(p['require_pipe_at_both_ports'])

    def test_load_returns_a_copy(self):
        self.policy['size_classes']['compact']['max_port_spacing_delta_pt'] = 5
        self.assertIsNone(ut.load_policy()['size_classes']['compact']['max_port_spacing_delta_pt'])

    def test_invalid_policies_are_refused(self):
        bad = copy.deepcopy(self.policy)
        del bad['collision']
        with self.assertRaisesRegex(ReplacementError, 'missing'):
            ut.validate_policy(bad)
        bad = copy.deepcopy(self.policy)
        bad['size_classes']['compact']['end_length_over_port_spacing'] = [0.5, 0.66]
        with self.assertRaisesRegex(ReplacementError, 'overlap'):
            ut.validate_policy(bad)
        bad = copy.deepcopy(self.policy)
        bad['size_classes']['standard']['max_port_spacing_delta_pt'] = -1
        with self.assertRaisesRegex(ReplacementError, 'tolerance'):
            ut.validate_policy(bad)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'p.json'
            f.write_text(json.dumps({'policy_id': 'x'}))
            with self.assertRaises(ReplacementError):
                ut.load_policy(f)

    def test_size_classes_follow_the_measured_bands(self):
        u = 0.12
        for w, h, want in ((142, 95, 'standard'), (141, 94, 'standard'), (142, 94, 'standard'), (141, 95, 'standard'),
                           (142, 71, 'compact'), (141, 70, 'compact'), (142, 70, 'compact'), (141, 71, 'compact'),
                           (141, 85, None), (100, 95, None)):
            self.assertEqual(ut.size_class(h * u, w * u, self.policy), want, (w, h))

    def meas(self, w, h):
        return {'spacing': w * 0.12, 'height': h * 0.12}

    def test_scale_decisions(self):
        p = self.policy
        ok = ut.evaluate_scale(self.meas(142, 94), self.meas(141, 95), p)       # 4081 vs the legend ball
        self.assertTrue(ok['accepted'], ok)
        self.assertAlmostEqual(ok['scale'], 142 / 141)
        self.assertAlmostEqual(ok['port_spacing_delta_pt'], 0.12)
        self.assertEqual(ut.evaluate_scale(self.meas(141, 95), self.meas(141, 95), p)['scale'], 1.0)
        far = ut.evaluate_scale(self.meas(143.5, 95), self.meas(141, 95), p)
        self.assertFalse(far['accepted'])
        self.assertIn('port spacing differs', far['reason'])
        up = ut.evaluate_scale(self.meas(142, 71), self.meas(141, 95), p)        # compact source, standard template
        self.assertFalse(up['accepted'])
        self.assertIn('size class differs', up['reason'])
        down = ut.evaluate_scale(self.meas(141, 95), self.meas(142, 71), p)      # standard source, compact template
        self.assertFalse(down['accepted'])
        cc = ut.evaluate_scale(self.meas(142, 71), self.meas(141, 70), p)        # compact to compact: not approved
        self.assertFalse(cc['accepted'])
        self.assertIn("no approved scale tolerance for size class 'compact'", cc['reason'])
        odd = ut.evaluate_scale(self.meas(141, 85), self.meas(141, 95), p)
        self.assertFalse(odd['accepted'])
        self.assertIn('outside every configured size class', odd['reason'])

    def test_compact_mechanism_works_only_when_a_tolerance_is_configured(self):
        p = copy.deepcopy(self.policy)
        p['size_classes']['compact']['max_port_spacing_delta_pt'] = 0.12    # hypothetical approval, test only
        cc = ut.evaluate_scale(self.meas(142, 71), self.meas(141, 70), p)
        self.assertTrue(cc['accepted'], cc)
        self.assertFalse(ut.evaluate_scale(self.meas(142, 71), self.meas(141, 95), p)['accepted'])


class GeometryTest(unittest.TestCase):
    def test_similarity_is_uniform_exact_on_ports_and_never_mirrors(self):
        rng = np.random.default_rng(3)
        for angle in (0., 90., 37., 180., -63.):
            for s in (0.993, 1.0, 1.007, 1.8):
                a0, a1 = np.array([10., 20.]), np.array([27., 20.])
                b0 = rng.uniform(0, 500, 2)
                d = np.array([math.cos(math.radians(angle)), math.sin(math.radians(angle))])
                b1 = b0 + 17 * s * d
                T, scale, rot = ut.similarity([a0, a1], [b0, b1])
                np.testing.assert_allclose(ut.apply(T, a0), b0, atol=1e-10)
                np.testing.assert_allclose(ut.apply(T, a1), b1, atol=1e-10)
                sv = np.linalg.svd(T[:2, :2], compute_uv=False)
                self.assertAlmostEqual(sv[0], sv[1], places=12)
                self.assertGreater(np.linalg.det(T[:2, :2]), 0)
                self.assertAlmostEqual(scale, s, places=12)

    def test_end_strokes_measured_for_any_orientation(self):
        for angle in (0., 90., 37., 180.):
            m = ut.end_strokes(bowtie((100, 50), 17.04, 11.28, angle), (100, 50), ut.unit(angle), 17.0)
            self.assertAlmostEqual(m['spacing'], 17.04, places=9)
            self.assertAlmostEqual(m['height'], 11.28, places=9)
            u = ut.unit(angle)
            self.assertLess((m['ports'][1] - m['ports'][0]) @ u * 0, 1e-9)
            self.assertGreater((m['ports'][1] - m['ports'][0]) @ u, 0)

    def test_end_stroke_refusals(self):
        u = np.array([1., 0.])
        with self.assertRaisesRegex(ReplacementError, 'no end stroke'):
            ut.end_strokes([path([(-8.5, -5), (8.5, 5)])], (0, 0), u, 17)
        broken = [path([(-8.5, -5.7), (-8.5, -1)]), path([(-8.5, 1), (-8.5, 5.7)]), path([(8.5, -5.7), (8.5, 5.7)])]
        with self.assertRaisesRegex(ReplacementError, 'interrupted at the axis'):
            ut.end_strokes(broken, (0, 0), u, 17)
        gapped = [path([(-8.5, -5.7), (-8.5, 1)]), path([(-8.5, 1.5), (-8.5, 2.0)]), path([(8.5, -5.7), (8.5, 5.7)])]
        with self.assertRaisesRegex(ReplacementError, 'interrupted; connection port is ambiguous'):
            ut.end_strokes(gapped, (0, 0), u, 17)
        unequal = [path([(-8.5, -5.7), (-8.5, 5.7)]), path([(8.5, -10), (8.5, 10)])]
        with self.assertRaisesRegex(ReplacementError, 'different lengths'):
            ut.end_strokes(unequal, (0, 0), u, 17, equal_tol=0.06)
        pieces = [path([(-8.5, -5.7), (-8.5, 0)]), path([(-8.5, 0), (-8.5, 5.7)]), path([(8.5, -5.7), (8.5, 5.7)])]
        self.assertAlmostEqual(ut.end_strokes(pieces, (0, 0), u, 17)['lengths'][0], 11.4)

    def test_uniform_placement_keeps_template_proportions_while_ports_move(self):
        """The two-axis fit stretches when the source's end length differs; the uniform one never does."""
        tpl = bowtie((0, 0), 16.92, 11.40)
        tm = ut.end_strokes(tpl, (0, 0), [1, 0], 16.92)
        src = bowtie((300, 200), 17.04, 11.28, 90.)
        sm = ut.end_strokes(src, (300, 200), ut.unit(90), 17.04)
        T, s, rot = ut.similarity(tm['ports'], sm['ports'])
        placed = ut.transform_paths(tpl, T, lambda o: 0.12)
        pm = ut.end_strokes(placed, (300, 200), ut.unit(90), 17.04)
        for a, b in zip(pm['ports'], sm['ports']):
            self.assertLess(np.linalg.norm(a - b), 1e-9)
        self.assertAlmostEqual(pm['height'] / pm['spacing'], tm['height'] / tm['spacing'], places=12)
        self.assertAlmostEqual(pm['height'], 11.40 * 17.04 / 16.92, places=9)
        f = uv.fit([o.items for o in tpl], [p['items'] for p in placed])
        self.assertLess(f['anisotropy'], 1e-10)
        self.assertAlmostEqual(f['similarity_scale'], 17.04 / 16.92, places=10)


class ConnectionAndCollisionTest(unittest.TestCase):
    def setUp(self):
        self.policy = ut.load_policy()
        self.src = bowtie((100, 100), 17.04, 11.28)
        self.meas = ut.end_strokes(self.src, (100, 100), [1, 0], 17.04)

    def conns(self, objs):
        return ut.pipe_connections(objs, {id(o) for o in self.src}, self.meas, LAYERS, self.policy)

    def test_pipes_at_both_ports_required(self):
        objs = self.src + pipes((100, 100), 17.04)
        c = self.conns(objs)
        ut.check_connections(c, self.meas, self.policy)
        self.assertEqual([len(x) for x in c], [1, 1])
        with self.assertRaisesRegex(ReplacementError, 'no pipeline segment ends at port 2'):
            ut.check_connections(self.conns(self.src + pipes((100, 100), 17.04)[:1]), self.meas, self.policy)
        relaxed = dict(self.policy, require_pipe_at_both_ports=False)
        ut.check_connections(self.conns(self.src), self.meas, relaxed)

    def test_pipe_not_ending_on_the_end_stroke_is_refused(self):
        objs = self.src + pipes((100, 100), 17.04, gap=0.05)
        with self.assertRaisesRegex(ReplacementError, 'ends -0.050 pt from the end'):
            ut.check_connections(self.conns(objs), self.meas, self.policy)

    def test_two_pipes_at_one_port_is_ambiguous(self):
        objs = self.src + pipes((100, 100), 17.04) + [path([(91.48, 100), (60, 100)], oc='pipe')]
        with self.assertRaisesRegex(ReplacementError, 'ambiguous'):
            ut.check_connections(self.conns(objs), self.meas, self.policy)

    def test_closed_two_point_pipe_is_one_connection(self):
        left, right = pipes((100, 100), 17.04)
        closed = path([right.items[0][1][0], right.items[1][1][0]], oc='pipe', closed=True)   # m l h: one stroke
        c = self.conns(self.src + [left, closed])
        self.assertEqual(len(c[1]), 2)                  # the line and its closing segment both end at the port
        ut.check_connections(c, self.meas, self.policy)
        twin = path([right.items[0][1][0], right.items[1][1][0]], oc='pipe')   # a second path on the same line
        with self.assertRaisesRegex(ReplacementError, '2 pipeline segments end at port 2'):
            ut.check_connections(self.conns(self.src + [left, right, twin]), self.meas, self.policy)

    def test_parity_offset_pipe_is_accepted_and_target_end_must_contain_it(self):
        objs = self.src + pipes((100, 100), 17.04, perp=0.06)
        c = self.conns(objs)
        ut.check_connections(c, self.meas, self.policy)
        tpl = bowtie((0, 0), 16.92, 11.40)
        tm = ut.end_strokes(tpl, (0, 0), [1, 0], 16.92)
        T, _, _ = ut.similarity(tm['ports'], self.meas['ports'])
        placed = ut.transform_paths(tpl, T, lambda o: 0.12)
        al = ut.port_alignment(placed, self.meas, c, self.policy)
        ut.check_alignment(al, self.policy)
        self.assertLess(al['max_port_error_pt'], 1e-9)
        self.assertTrue(all(p['within_stroke'] for p in al['pipe_ends']))
        shifted = ut.transform_paths(tpl, T @ np.array([[1, 0, 0], [0, 1, 0], [0.02, 0, 1]]), lambda o: 0.12)
        with self.assertRaisesRegex(ReplacementError, 'miss the source ports'):
            ut.check_alignment(ut.port_alignment(shifted, self.meas, c, self.policy), self.policy)

    def placed(self, h=11.40):
        tpl = bowtie((0, 0), 16.92, h)
        tm = ut.end_strokes(tpl, (0, 0), [1, 0], 16.92)
        T, _, _ = ut.similarity(tm['ports'], self.meas['ports'])
        return ut.transform_paths(tpl, T, lambda o: 0.12)

    def test_pipe_contacts_at_ports_are_allowed_and_new_contacts_refused(self):
        pp = pipes((100, 100), 17.04)
        col = ut.collisions(self.placed(), 0.24, self.src, pp, [], LAYERS, self.policy)
        self.assertEqual(col['new_contacts'], [])
        self.assertEqual(len(col['allowed_contacts']), 2)
        ut.check_collisions(col)
        # a mark across the symbol just outside the original (end strokes 5.64 pt half-height) but inside a taller target
        mark = path([(88, 106.5), (112, 106.5)], oc='txt')
        col = ut.collisions(self.placed(13.0), 0.24, self.src, pp + [mark], [], LAYERS, self.policy)
        self.assertEqual(len(col['new_contacts']), 1)
        with self.assertRaisesRegex(ReplacementError, 'did not touch'):
            ut.check_collisions(col)
        col = ut.collisions(self.placed(), 0.24, self.src, pp + [mark], [], LAYERS, self.policy)
        self.assertEqual(col['new_contacts'], [])
        self.assertGreater(col['clearance_pt'], 0)

    def test_text_box_contacts(self):
        pp = pipes((100, 100), 17.04)
        box = ('word', (88., 106.3, 112., 110.))
        self.assertEqual(ut.collisions(self.placed(), 0.24, self.src, pp, [box], LAYERS, self.policy)['new_contacts'], [])
        col = ut.collisions(self.placed(13.5), 0.24, self.src, pp, [box], LAYERS, self.policy)
        self.assertEqual([c['kind'] for c in col['new_contacts']], ['word'])
        # a box the original symbol already overlapped is allowed only where it did
        old = ('annotation', (99., 99., 101., 101.))
        self.assertEqual(ut.collisions(self.placed(), 0.24, self.src, pp, [old], LAYERS, self.policy)['new_contacts'], [])
        # visible annotation boxes are collisions; boxes of annotations without an appearance are reported only
        for kind, refused in (('annotation', True), ('annotation_without_appearance', False)):
            col = ut.collisions(self.placed(13.5), 0.24, self.src, pp, [(kind, box[1])], LAYERS, self.policy)
            self.assertEqual(bool(col['new_contacts']), refused, kind)
            self.assertEqual(bool(col['report_only_overlaps']), not refused, kind)


class VerifyFitTest(unittest.TestCase):
    def test_fit_detects_anisotropy_and_reflection(self):
        tpl = bowtie((0, 0), 16.92, 11.40)
        stretched = [[(op, [np.array([p[0] * 1.007, p[1] * 0.99]) for p in pts]) for op, pts in o.items] for o in tpl]
        f = uv.fit([o.items for o in tpl], stretched)
        self.assertAlmostEqual(f['anisotropy'], 1.007 / 0.99 - 1, places=9)
        mirrored = [[(op, [np.array([p[0], -p[1]]) for p in pts]) for op, pts in o.items] for o in tpl]
        self.assertLess(uv.fit([o.items for o in tpl], mirrored)['determinant'], 0)


DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
LEGEND = ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
needs_drawing = unittest.skipUnless(DRAWING.exists() and LEGEND.exists(), 'project drawing and legend required')
_STATE = {}


def setUpModule():
    if DRAWING.exists() and LEGEND.exists():
        sys.path.insert(0, str(ROOT / 'tests'))
        import approved_fixture_store as AFS
        _STATE['patch'] = AFS.EnginePatch()
        _STATE['patch'].start()


def tearDownModule():
    if 'patch' in _STATE:
        _STATE['patch'].stop()


@needs_drawing
class PlannerOnDrawingTest(unittest.TestCase):
    """The generalized planner's decisions on real geometry (in-memory documents only)."""

    @classmethod
    def setUpClass(cls):
        import fitz
        from recognition import library, pipeline
        cls.fitz = fitz
        cls.lib = library.load()
        cls.cands = {c['id']: c for c in pipeline.detect(str(DRAWING), cls.lib, ocr=False)['candidates']}

    def edit(self, cid, target):
        with self.fitz.open(stream=DRAWING.read_bytes(), filetype='pdf') as doc:
            return vr.edit_document(doc, 0, self.cands[cid], target, self.lib, list(self.cands.values()))

    def plan(self, cid, target, drop=None):
        """The planner alone. The source paths come from the legacy resolver (ownership.resolve), used here only
        to hand the planner a source symbol; nothing is removed or edited. drop(objs, sel, layers) may remove
        page paths first."""
        from replacement import ownership as ow
        c = self.cands[cid]
        with self.fitz.open(DRAWING) as doc:
            objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
            boxes = vr.page_text_boxes(doc[0], ut.load_policy())
        fr = vr.frame_from_candidate(c)
        sel = ow.resolve(objs, layers, fr, c['type'], tuple(self.lib.config['drawing']['exclude_layers']))['owned']
        if drop:
            objs = drop(objs, sel, layers)
        return vr.plan_uniform(self.lib, target, fr, sel, objs, layers, list(self.cands.values()), c['center'], boxes)

    def test_standard_vertical_ball_to_butterfly_uses_one_uniform_scale(self):
        rec = self.edit('p1-g041', 'butterfly')          # 4303, 141 x 95 units, vertical
        u = rec['uniform_plan']
        self.assertEqual(rec['replacement_source']['kind'], 'legend')
        self.assertEqual(u['size_class'], 'standard')
        self.assertAlmostEqual(u['scale'], 1.0, places=9)
        self.assertAlmostEqual(abs(u['rotation_deg']) % 180, 90.0, places=6)
        self.assertLess(u['port_alignment']['max_port_error_pt'], 1e-6)
        self.assertEqual(len(u['port_alignment']['pipe_ends']), 2)
        self.assertEqual(u['collision']['new_contacts'], [])
        T = np.array(u['transform_row_vector'])[:2, :2]
        sv = np.linalg.svd(T, compute_uv=False)
        self.assertAlmostEqual(sv[0], sv[1], places=12)
        self.assertGreater(np.linalg.det(T), 0)

    def test_one_grid_unit_port_difference_scales_uniformly(self):
        paths, prov = self.plan('p1-g042', 'gate')       # 4304, 142 x 95 units, legend gate 141 x 94
        u = prov['uniform']
        self.assertEqual(prov['kind'], 'legend')
        self.assertAlmostEqual(u['scale'], 142 / 141, places=4)
        self.assertAlmostEqual(u['port_spacing_delta_pt'], 0.12, places=3)
        self.assertAlmostEqual(u['target_end_length_pt'], u['template']['end_length_pt'] * u['scale'], places=9)
        self.assertLess(u['port_alignment']['max_port_error_pt'], 1e-6)

    def test_compact_source_is_refused_not_enlarged(self):
        for target in ('butterfly', 'gate', 'globe'):
            with self.subTest(target=target), self.assertRaisesRegex(ReplacementError, 'size class differs'):
                self.plan('p1-g039', target)             # compact ball (70/71 x 141/142 units)

    def test_source_without_pipeline_at_its_ports_is_refused(self):
        def without_pipes(objs, sel, layers):
            fr = vr.frame_from_candidate(self.cands['p1-g041'])
            m = ut.end_strokes(sel, fr.center, fr.u, fr.width)
            conns = ut.pipe_connections(objs, {id(o) for o in sel}, m, layers, ut.load_policy())
            self.assertEqual([len(c) for c in conns], [1, 1])
            gone = {id(c['object']) for cs_ in conns for c in cs_}
            return [o for o in objs if id(o) not in gone]
        with self.assertRaisesRegex(ReplacementError, 'no pipeline segment ends at port'):
            self.plan('p1-g041', 'butterfly', drop=without_pipes)

    def test_planner_and_editor_agree_on_accepted_geometry(self):
        paths, prov = self.plan('p1-g041', 'butterfly')
        rec = self.edit('p1-g041', 'butterfly')
        self.assertEqual(len(paths), rec['inserted_count'])
        for p, items in zip(paths, rec['expected_inserted_items']):
            for (op, a), (op2, b) in zip(p['items'], items):
                self.assertEqual(op, op2)
                np.testing.assert_allclose(np.asarray(a, float).reshape(-1, 2), np.asarray(b, float).reshape(-1, 2),
                                           atol=1e-12)

    def test_refusal_leaves_no_partial_edit(self):
        with self.fitz.open(stream=DRAWING.read_bytes(), filetype='pdf') as doc:
            before = [doc.xref_stream(x) for x in doc[0].get_contents()]
            with self.assertRaises(ReplacementError):
                vr.edit_document(doc, 0, self.cands['p1-g039'], 'butterfly', self.lib, list(self.cands.values()))
            self.assertEqual([doc.xref_stream(x) for x in doc[0].get_contents()], before)


@needs_drawing
class CollisionInsideEnvelopeTest(unittest.TestCase):
    """Unrelated marks inside the source envelope (test_ownership's synthetic butterfly fixture).

    test_ownership.SyntheticOwnershipTest.test_multiple_unrelated_paths_inside_envelope_preserved_end_to_end
    expects a ball to be inserted although two of its three marks lie on the ball's diagonals; the earlier engine
    drew the ball across them. The Phase 3 collision rule refuses that placement. That existing test is left
    unchanged (and now fails by design, pending a decision). These two tests pin the new behaviour: the same
    layout is refused naming the collision, and marks clear of the target are preserved end to end."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / 'tests'))
        import test_ownership
        cls.T = test_ownership

    def test_marks_on_the_target_diagonals_refuse_the_placement(self):
        extra = [('S', [(.05, .45), (.20, .45)], False), ('S', [(-.40, .30), (-.30, .40)], False),
                 ('S', [(.25, -.42), (.38, -.42), (.38, -.35)], False)]          # the existing test's marks
        path, fr = self.T.build(extra)
        with self.assertRaisesRegex(ReplacementError, r'would touch 2 object\(s\) the original symbol did not touch'):
            self.T.edit(path)

    def test_marks_clear_of_the_target_are_preserved_end_to_end(self):
        extra = [('S', [(.05, .45), (.20, .45)], False), ('S', [(-.20, .44), (-.08, .44)], False),
                 ('S', [(.08, -.44), (.20, -.44), (.20, -.38)], False)]
        path, fr = self.T.build(extra)
        doc, rec = self.T.edit(path)
        self.assertEqual(len(rec['ownership']['unrelated_paths_in_envelope_preserved']), 3)
        self.assertEqual(len(rec['removed']), 9)
        self.assertEqual(rec['uniform_plan']['collision']['new_contacts'], [])
        self.assertGreater(rec['uniform_plan']['collision']['clearance_pt'], 0)
        for pts in extra:
            self.assertEqual(self.T.count_paths(doc, fr, pts[1]), 1)


if __name__ == '__main__':
    unittest.main()
