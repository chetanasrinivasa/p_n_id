"""P4 Phase 2B: explicit ownership states and per-path justification (P4_PHASE2B_OWNERSHIP_DESIGN.md).

Non-mutating: synthetic fixtures (tests/fixtures_ownership.py) are written as new PDFs and only the ownership stage
that precedes any edit is run (`vector_replace.establish_ownership`). No document is edited, no correction applied.
These tests do not demonstrate saved-document integrity.

P4 Phase 2B-R2: the resolver these tests document was superseded (independent verification NO-GO, B2-01..B2-03) and
moved to `vector_replace.establish_ownership_legacy_2b`; `establish_ownership` is now the Approach C engine. Only the
two call sites below were retargeted to the legacy entry point; every assertion is unchanged. The R2 engine is tested
in tests/test_ownership_engine.py.
"""
import inspect
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import fitz
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import fixtures_ownership as F  # noqa: E402
from replacement import ownership as ow  # noqa: E402
from replacement import vector_replace as vr  # noqa: E402

LIB = SimpleNamespace(config={'drawing': {'exclude_layers': []}})

# Fixtures whose expectation is not met for a reason tracked elsewhere (never a protected-path deletion).
KNOWN_OPEN = {'clip_bowtie': 'P3B-N2: contentstream._is_rect accepts a bow-tie clip (Phase 2E)'}

# Refusing state expected for representative fixtures of each category.
EXPECTED_STATE = {
    'c01_mark_x0.155': ow.AMBIGUOUS, 'c01_mark_contiguous_x0.155': ow.AMBIGUOUS, 'mark_sharing_disc_vertex': ow.AMBIGUOUS,
    'c01_mark_other_layer_x0.155': ow.AMBIGUOUS, 'c01_mark_no_layer_x0.155': ow.AMBIGUOUS,
    'symbol_split_across_layers': ow.AMBIGUOUS, 'interleaved_foreign_path': ow.AMBIGUOUS,
    'outlined_rect_beside_disc': ow.AMBIGUOUS, 'neighbour_overlaps_envelope': ow.AMBIGUOUS,
    'duplicate_end_stroke': ow.SHARED, 'neighbour_shares_end_stroke': ow.SHARED,
    'pipe_and_end_stroke_one_path': ow.SHARED, 'foreign_extension_of_end_stroke': ow.SHARED,
    'reused_disc_twice': ow.SHARED, 'duplicate_disc_other_layer': ow.AMBIGUOUS,
    'disc_path_with_detached_subpath': ow.SHARED, 'c01_thin_mark_x0.155': ow.SHARED,
    'symbol_without_layer': ow.UNSUPPORTED, 'form_xobject_on_page': ow.UNSUPPORTED,
    'symbol_inside_form': ow.UNSUPPORTED, 'non_uniform_cm': ow.UNSUPPORTED, 'clip_cutting_symbol': ow.UNSUPPORTED,
}


def run(fx):
    """(manifest, error, fixture ids of the owned paths)."""
    path = F.write(fx)
    with fitz.open(path) as doc:
        try:
            m = vr.establish_ownership_legacy_2b(doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), fx.vtype, LIB)
        except ow.OwnershipError as e:
            return None, e, None
        ids = F.identify(fx, m['owned'])
        return m, None, {ids[id(o)] for o in m['owned']}


BATTERY = {fx.name: fx for fx in F.battery()}


class ExpectedOwnershipTest(unittest.TestCase):
    def test_every_fixture_meets_its_independent_expectation(self):
        for name, fx in BATTERY.items():
            with self.subTest(fixture=name):
                m, err, got = run(fx)
                if got is not None:
                    self.assertFalse(got & (fx.protected_ids | {None}), f'protected path(s) owned: {sorted(map(str, got))}')
                if name in KNOWN_OPEN:
                    continue
                if fx.expect == 'exact':
                    self.assertEqual(got, fx.symbol_ids, f'expected exactly the symbol; refusal: {err}')
                elif fx.expect == 'refuse':
                    self.assertIsNone(got, f'expected a refusal; owned {got}')
                elif got is not None:
                    self.assertEqual(got, fx.symbol_ids)

    def test_known_open_items_are_still_reported(self):
        """The probe must keep showing tracked defects until their own phase fixes them (not silently claimed)."""
        m, err, got = run(BATTERY['clip_bowtie'])
        self.assertIsNotNone(got, 'clip_bowtie is now refused: update KNOWN_OPEN and the issue register (P3B-N2)')


class OwnershipStateTest(unittest.TestCase):
    def test_refusals_carry_their_ownership_state(self):
        for name, state in EXPECTED_STATE.items():
            with self.subTest(fixture=name):
                m, err, got = run(BATTERY[name])
                self.assertIsNone(m, f'expected a refusal, owned {got}')
                self.assertIn(err.state, ow.STATES)
                self.assertEqual(err.state, state, str(err))

    def test_refusal_names_the_responsible_paths(self):
        for name in ('c01_mark_x0.155', 'interleaved_foreign_path', 'duplicate_end_stroke',
                     'disc_path_with_detached_subpath'):
            with self.subTest(fixture=name):
                fx = BATTERY[name]
                _, err, _ = run(fx)
                ids = F.identify(fx, err.paths)
                self.assertTrue(err.paths)
                self.assertTrue({ids[id(o)] for o in err.paths} & fx.protected_ids, str(err))

    def test_unrelated_fill_in_the_recognition_region_is_protected_not_owned(self):
        """Containment in the bounding box and body radius is not ownership: a disjoint same-layer fill within the
        old body-fill radius is preserved, and the disc radius is that of the disc, not inflated by the mark."""
        for name in ('c01_mark_x0.190', 'c01_mark_x0.250', 'c01_dot', 'c01_large_square'):
            with self.subTest(fixture=name):
                fx = BATTERY[name]
                m, err, got = run(fx)
                self.assertEqual(got, fx.symbol_ids, str(err))
                ids = F.identify(fx, m['preserved_in_envelope'])
                self.assertIn('mark', {ids[id(o)] for o in m['preserved_in_envelope']})
                self.assertAlmostEqual(m['body_radius_pt'], F.DISC_R, delta=0.05)
                states = {ids[id(e['path'])]: e['state'] for e in m['ledger'] if id(e['path']) in ids}
                self.assertEqual(states['mark'], ow.PROTECTED)


class JustificationTest(unittest.TestCase):
    def test_every_established_path_has_a_complete_justification(self):
        accepted = 0
        for name, fx in BATTERY.items():
            m, err, got = run(fx)
            if m is None:
                continue
            accepted += 1
            with self.subTest(fixture=name):
                self.assertEqual(len(m['established']), len(m['owned']))
                spans = {(o.stream, o.start, o.end) for o in m['owned']}
                self.assertEqual({(j['stream'], *j['span']) for j in m['established']}, spans)
                for j in m['established']:
                    self.assertIn(j['role'], ('linework', 'stem', 'ring', 'body_fill'))
                    ev = j['evidence']
                    self.assertEqual(j['layer'], m['symbol_layer'])
                    for key in ('symbol_layer', 'contiguous_stream_run', 'not_shared'):
                        self.assertIn(key, ev)
                    measure = {'linework': 'template_line_distance_max_pt', 'stem': 'centre_distance_pt',
                               'ring': 'angle_bins', 'body_fill': 'disc_edge_excess_pt'}[j['role']]
                    self.assertIn(measure, ev)
                    if j['role'] == 'body_fill':
                        self.assertLessEqual(ev['disc_edge_excess_pt'], ow.DISC_EDGE_TOL_PT)
                ledger_states = {id(e['path']): e['state'] for e in m['ledger']}
                for o in m['owned']:
                    self.assertEqual(ledger_states[id(o)], ow.ESTABLISHED)
                for o in m['preserved_in_envelope'] + m['port_contacts']:
                    self.assertEqual(ledger_states[id(o)], ow.PROTECTED)
                self.assertTrue(set(ledger_states.values()) <= {ow.ESTABLISHED, ow.PROTECTED})
        self.assertGreaterEqual(accepted, 15)

    def test_summary_is_json_safe_and_carries_the_justification(self):
        import json
        fx = BATTERY['clean_butterfly']
        path = F.write(fx)
        with fitz.open(path) as doc:
            m = vr.establish_ownership_legacy_2b(doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), fx.vtype, LIB)
            s = ow.summary(m, m['_layers'])
        json.dumps(s)
        self.assertEqual(len(s['established']), 4)
        self.assertEqual(s['states'], {ow.ESTABLISHED: 4, ow.PROTECTED: 2})


class IdentityTest(unittest.TestCase):
    def test_recognition_confidence_is_not_an_input_to_ownership(self):
        params = list(inspect.signature(ow.resolve).parameters)
        self.assertEqual(params, ['objs', 'layers', 'frame', 'vtype', 'exclude_layers', 'tol'])

    def test_wrong_claimed_type_is_refused(self):
        for name in ('butterfly_as_ball', 'ball_as_butterfly', 'gate_as_ball', 'ball_as_gate', 'butterfly_as_globe'):
            with self.subTest(fixture=name):
                m, err, got = run(BATTERY[name])
                self.assertIsNone(got)
                self.assertIn(err.state, (ow.AMBIGUOUS, ow.SHARED))

    def test_unknown_type_is_unsupported(self):
        with self.assertRaises(ow.OwnershipError) as cm:
            ow.resolve([], {}, vr.frame_from_candidate(F.frame_args(BATTERY['clean_gate'])), 'plug')
        self.assertEqual(cm.exception.state, ow.UNSUPPORTED)


class DiscGeometryTest(unittest.TestCase):
    def test_disc_fit_ignores_a_minority_of_foreign_rim_vertices(self):
        disc = np.array(F.circle(3.2, 48))
        mark = np.array([(3.3, -.7), (3.5, -.7), (3.5, .7), (3.3, .7)])
        c, R, n = ow.fit_disc([disc, mark])
        self.assertAlmostEqual(R, 3.2, delta=0.01)
        self.assertLess(np.hypot(*c), 0.01)
        self.assertEqual(n, 48)

    def test_disc_fit_is_not_the_largest_candidate_radius(self):
        disc = np.array(F.circle(3.2, 48))
        far = np.array([(5.0, -.2), (5.4, -.2), (5.4, .2), (5.0, .2)])
        c, R, _ = ow.fit_disc([disc, far])
        self.assertAlmostEqual(R, 3.2, delta=0.01)

    def test_mesh_components(self):
        a = np.array([(0, 0), (1, 0), (0, 1)], float)
        b = np.array([(1, 0), (1, 1), (0, 1)], float)
        c = np.array([(3, 3), (4, 3), (3, 4)], float)
        lab = ow.mesh_components([a, b, c])
        self.assertEqual(lab[0], lab[1])
        self.assertNotEqual(lab[0], lab[2])


class ResidualLimitTest(unittest.TestCase):
    @unittest.expectedFailure
    def test_sub_tolerance_sliver_sharing_a_disc_vertex(self):
        """Design section 6: stated residual. A foreign sliver within DISC_EDGE_TOL_PT of the disc edge that shares a
        disc vertex is indistinguishable from a disc piece by geometry. Expected to fail until stronger provenance
        evidence is available; if it starts passing, update the design and this marker."""
        fx = F.residual_fixtures()[0]
        m, err, got = run(fx)
        self.assertFalse(got and 'mark' in got)


if __name__ == '__main__':
    unittest.main()
