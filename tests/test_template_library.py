"""P4 Phase 2B-R2: independent template library and approval mechanism (replacement/template_library.py).

Templates are built from the neutral developer constructions (tests/ownership_templates.py) in temporary stores.
No customer document is read and the production store (local_ownership/templates) is never touched.
"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import fixtures_ownership as F  # noqa: E402
import ownership_templates as OT  # noqa: E402
from replacement import template_library as TL  # noqa: E402

SYMS = OT.symbol_constructions()
APPROVER = OT.SIMULATED_APPROVER


def tpl(vt='butterfly'):
    return OT.template_from_fixture(vt, SYMS[vt])


def with_paths(t, paths):
    t = copy.deepcopy(t)
    t['paths'] = paths
    t['structure'] = TL.signature_of(paths)
    return t


def stroke(points, closed=False):
    return {'class': 'stroke', 'subpaths': [{'points': [list(map(float, p)) for p in points], 'closed': closed}]}


def fill(contours, rule='nonzero'):
    return {'class': 'fill', 'rule': rule, 'subpaths': [{'points': [list(map(float, p)) for p in c], 'closed': True}
                                                        for c in contours]}


def disc(r, cx=0.0, n=48):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.c_[cx + r * np.cos(t), r * np.sin(t)].round(9).tolist()


class ValidTemplatesTest(unittest.TestCase):
    def test_every_developer_template_validates(self):
        for vt in SYMS:
            with self.subTest(vt):
                self.assertEqual(TL.validate(tpl(vt)), [])

    def test_structure_and_normalisation(self):
        t = tpl('butterfly')
        xs = [p[0] for path in t['paths'] if path['class'] == 'stroke' for s in path['subpaths'] for p in s['points']]
        self.assertAlmostEqual(min(xs), -0.5)
        self.assertAlmostEqual(max(xs), 0.5)
        self.assertEqual(t['structure'], TL.signature_of(t['paths']))
        self.assertEqual(t['approval']['status'], 'pending')
        self.assertEqual(t['tolerance']['basis'], 'default')


class MalformedTemplateTest(unittest.TestCase):
    def assertProblem(self, t, text):
        probs = TL.validate(t)
        self.assertTrue(any(text in p for p in probs), probs)

    def test_missing_fields(self):
        t = tpl()
        del t['tolerance']
        self.assertProblem(t, 'missing fields')

    def test_identity_fields(self):
        for k, v, msg in (('template_id', 'Bad Id!', 'template_id'), ('component_type', 'check', 'unknown component'),
                          ('variant', ' ', 'variant'), ('version', 0, 'version'), ('version', True, 'version'),
                          ('schema', 'x/9', 'schema')):
            with self.subTest(k):
                t = tpl()
                t[k] = v
                self.assertProblem(t, msg)

    def test_provenance(self):
        t = tpl()
        t['provenance'] = {'kind': 'guess'}
        self.assertProblem(t, 'provenance.kind')
        t = tpl()
        t['provenance'] = {'kind': 'drawing_instance'}
        self.assertProblem(t, 'SHA-256')

    def test_tolerance_limits(self):
        t = tpl()
        t['tolerance'] = {**t['tolerance'], 'eps_line': 0.006 * 2.5}
        self.assertProblem(t, 'eps_line')
        t = tpl()
        t['tolerance'] = {**t['tolerance'], 'eps_line': 0.009}
        self.assertProblem(t, "basis 'default'")
        t = tpl()
        t['tolerance'] = {**t['tolerance'], 'eps_line': 0.009, 'basis': 'calibrated', 'calibration': {}}
        self.assertTrue(TL.validate(t))

    def test_non_finite_points(self):
        t = tpl()
        t['paths'][0]['subpaths'][0]['points'][0] = [float('nan'), 0.0]
        self.assertProblem(t, 'finite')

    def test_structure_tampering(self):
        t = tpl()
        t['structure'] = t['structure'][:-1]
        self.assertProblem(t, 'structure')

    def test_not_normalised(self):
        t = tpl()
        t = with_paths(t, [{**p, 'subpaths': [{**s, 'points': [[x * 2, y] for x, y in s['points']]}
                                              for s in p['subpaths']]} for p in t['paths']])
        self.assertProblem(t, 'normalised')


class CompletenessAndForeignGeometryTest(unittest.TestCase):
    def assertProblem(self, t, text):
        probs = TL.validate(t)
        self.assertTrue(any(text in p for p in probs), probs)

    def test_stray_stroke_is_foreign_geometry(self):
        t = tpl()
        t = with_paths(t, t['paths'] + [stroke([(0.30, 0.40), (0.40, 0.40)])])
        self.assertProblem(t, 'not anchored')

    def test_stray_fill_is_foreign_geometry(self):
        t = tpl()
        t = with_paths(t, t['paths'] + [fill([[(0.35, -0.45), (0.45, -0.45), (0.45, -0.40)]])])
        self.assertProblem(t, 'not anchored')

    def test_geometry_beyond_the_port_linework(self):
        t = tpl()
        t = with_paths(t, t['paths'] + [stroke([(0.0, 0.0), (0.0, 0.95)])])
        self.assertProblem(t, 'above or below')

    def test_missing_end_stroke_is_incomplete(self):
        t = tpl()
        t = with_paths(t, [p for i, p in enumerate(t['paths']) if i != 0])
        self.assertTrue(TL.validate(t))

    def test_type_completeness(self):
        b = tpl('butterfly')
        self.assertProblem(with_paths(b, [p for p in b['paths'] if p['class'] != 'fill']), 'no body fill')
        g = tpl('globe')
        self.assertProblem(with_paths(g, [p for p in g['paths'] if p['class'] != 'fill']), 'no body fill')
        ball = tpl('ball')
        no_ring = [p for p in ball['paths'] if not any(s['closed'] for s in p['subpaths'])]
        self.assertProblem(with_paths(ball, no_ring), 'no closed ring')
        gate = tpl('gate')
        self.assertProblem(with_paths(gate, gate['paths'] + [fill([disc(0.1)])]), 'must not contain')
        self.assertTrue(any('stem' in p for p in TL.validate(with_paths(b, [b['paths'][0], b['paths'][1],
                                                                            b['paths'][-1]]))))

    def test_overlapping_fills_are_refused(self):
        b = tpl('butterfly')
        body = [p for p in b['paths'] if p['class'] == 'fill'][0]
        self.assertProblem(with_paths(b, b['paths'] + [copy.deepcopy(body)]), 'overlap')

    def test_duplicated_linework_is_refused(self):
        b = tpl('butterfly')
        self.assertProblem(with_paths(b, b['paths'] + [copy.deepcopy(b['paths'][0])]), 'same linework')

    def test_self_intersecting_fill_is_refused(self):
        b = tpl('butterfly')
        bow = fill([[(-0.1, -0.1), (0.1, 0.1), (0.1, -0.1), (-0.1, 0.1)]])
        self.assertProblem(with_paths(b, [p for p in b['paths'] if p['class'] != 'fill'] + [bow]), 'self-intersecting')


class StoreAndApprovalTest(unittest.TestCase):
    def setUp(self):
        self.st = TL.TemplateStore(Path(tempfile.mkdtemp(prefix='tenova_tpl_test_')))

    def test_saved_templates_are_pending_and_not_used(self):
        self.st.save(tpl())
        self.assertEqual(self.st.approved_for('butterfly'), [])

    def test_cannot_save_an_approved_template(self):
        t = tpl()
        t['approval']['status'] = 'approved'
        with self.assertRaises(TL.TemplateError):
            self.st.save(t)

    def test_named_human_approval_required(self):
        self.st.save(tpl())
        for who in ('', ' ', 'auto', 'System', 'claude', 'test'):
            with self.subTest(who=who), self.assertRaises(TL.TemplateError):
                self.st.approve('butterfly-dev', 1, who)
        self.st.approve('butterfly-dev', 1, APPROVER, 'reviewed')
        got = self.st.approved_for('butterfly')
        self.assertEqual([t['template_id'] for t in got], ['butterfly-dev'])
        self.assertEqual(got[0]['approval']['approved_by'], APPROVER)

    def test_versions_are_immutable(self):
        self.st.save(tpl())
        with self.assertRaises(TL.TemplateError):
            self.st.save(tpl())
        self.st.approve('butterfly-dev', 1, APPROVER)
        with self.assertRaises(TL.TemplateError):
            self.st.approve('butterfly-dev', 1, APPROVER)

    def test_approval_binds_the_content_hash(self):
        self.st.save(tpl())
        self.st.approve('butterfly-dev', 1, APPROVER)
        f = self.st.root / 'butterfly-dev.v1.json'
        t = json.loads(f.read_text())
        t['tolerance'] = {**t['tolerance']}
        t['paths'][0]['subpaths'][0]['points'][0][1] += 0.01
        t['structure'] = TL.signature_of(t['paths'])
        f.write_text(json.dumps(t))
        self.assertEqual(self.st.approved_for('butterfly'), [])
        self.assertFalse(TL.is_approved(t))

    def test_invalid_templates_cannot_be_approved(self):
        b = tpl()
        b = with_paths(b, b['paths'] + [stroke([(0.30, 0.40), (0.40, 0.40)])])
        self.st.save(b)
        with self.assertRaises(TL.TemplateError):
            self.st.approve('butterfly-dev', 1, APPROVER)

    def test_reject_and_revoke(self):
        self.st.save(tpl())
        self.st.approve('butterfly-dev', 1, APPROVER)
        self.st.revoke('butterfly-dev', 1, APPROVER, 'superseded')
        self.assertEqual(self.st.approved_for('butterfly'), [])
        t2 = tpl()
        t2['template_id'] = 'butterfly-two'
        self.st.save(t2)
        self.st.reject('butterfly-two', 1, APPROVER, 'not a genuine variant')
        with self.assertRaises(TL.TemplateError):
            self.st.approve('butterfly-two', 1, APPROVER)

    def test_latest_approved_version_is_used(self):
        self.st.save(tpl())
        self.st.approve('butterfly-dev', 1, APPROVER)
        v2 = TL.calibrate(tpl(), [{'instance': {'i': 1}, 'max_deviation': 0.007},
                                  {'instance': {'i': 2}, 'max_deviation': 0.0065}], APPROVER)
        self.st.save(v2)
        self.assertEqual(self.st.approved_for('butterfly')[0]['version'], 1)   # v2 pending
        self.st.approve('butterfly-dev', 2, APPROVER)
        self.assertEqual(self.st.approved_for('butterfly')[0]['version'], 2)


class CalibrationTest(unittest.TestCase):
    def test_needs_two_engineer_confirmed_instances(self):
        with self.assertRaises(TL.TemplateError):
            TL.calibrate(tpl(), [{'instance': {}, 'max_deviation': 0.007}], APPROVER)
        with self.assertRaises(TL.TemplateError):
            TL.calibrate(tpl(), [{'instance': {}, 'max_deviation': 0.007}] * 2, 'auto')

    def test_never_above_x2(self):
        with self.assertRaises(TL.TemplateError):
            TL.calibrate(tpl(), [{'instance': {}, 'max_deviation': 0.0125}] * 2, APPROVER)

    def test_calibrated_tolerance(self):
        n = TL.calibrate(tpl(), [{'instance': {'a': 1}, 'max_deviation': 0.007},
                                 {'instance': {'a': 2}, 'max_deviation': 0.005}], APPROVER)
        self.assertEqual(n['version'], 2)
        self.assertEqual(n['approval']['status'], 'pending')
        self.assertEqual(n['tolerance']['basis'], 'calibrated')
        self.assertAlmostEqual(n['tolerance']['eps_line'], 0.0088)
        self.assertLessEqual(n['tolerance']['eps_line'], 0.012)
        self.assertEqual(TL.validate(n), [])

    def test_small_variation_keeps_the_default_floor(self):
        n = TL.calibrate(tpl(), [{'instance': {}, 'max_deviation': 0.001}] * 2, APPROVER)
        self.assertEqual(n['tolerance']['eps_line'], 0.006)


if __name__ == '__main__':
    unittest.main()
