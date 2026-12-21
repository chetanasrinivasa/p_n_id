"""Checkpoint regression cases: preserve disconnected subpaths and closing edges."""
import unittest
import tempfile
from types import SimpleNamespace

import numpy as np

from replacement import ownership_engine as E
from replacement import template_library as TL


class GeometryCheckpoint(unittest.TestCase):
    def test_disconnected_strokes_do_not_create_phantom_coverage(self):
        template = SimpleNamespace(
            eps_line=.006, delta_area=.01, fills=[],
            strokes=[(np.array([[0., 0.], [1., 0.]]), False)])
        left = np.array([[0., 0.], [.1, 0.]])
        right = np.array([[.9, 0.], [1., 0.]])
        for paths in ([(None, [left, right], 0.)],
                      [(None, [left], 0.), (None, [right], 0.)]):
            with self.subTest(separate_paths=len(paths)):
                coverage, short = E._coverage(template, paths, [])
                self.assertLess(coverage['stroke_0'], .3)
                self.assertIn('stroke_0', short)

    def test_closed_template_includes_closing_edge(self):
        template = SimpleNamespace(
            strokes=[(np.array([[0., 0.], [1., 0.], [1., 1.]]), True)], fills=[])
        self.assertAlmostEqual(TL.Compiled.stroke_distance(template, [[.5, .5]])[0], 0.)
        self.assertAlmostEqual(TL.Compiled.ink_distance(template, [[.5, .5]])[0], 0.)
        self.assertTrue(np.allclose(TL.Compiled.stroke_samples(template, .01)[-1], [0., 0.]))

    def test_open_template_does_not_gain_a_closing_edge(self):
        template = SimpleNamespace(
            strokes=[(np.array([[0., 0.], [1., 0.], [1., 1.]]), False)], fills=[])
        self.assertAlmostEqual(TL.Compiled.stroke_distance(template, [[.5, .5]])[0], .5)

    def test_missing_closing_edge_is_incomplete_coverage(self):
        points = np.array([[0., 0.], [1., 0.], [1., 1.]])
        template = SimpleNamespace(eps_line=.006, delta_area=.01, fills=[], strokes=[(points, True)])
        coverage, short = E._coverage(template, [(None, [points], 0.)], [])
        self.assertLess(coverage['stroke_0'], .7)
        self.assertIn('stroke_0', short)

    def test_expected_geometry_retains_closed_edge(self):
        points = np.array([[0., 0.], [1., 0.], [1., 1.]])
        template = SimpleNamespace(strokes=[(points, True)], fills=[])
        expected = E._expected_geometry_pt(
            template, (1., np.eye(2), np.zeros(2)), SimpleNamespace(width=20.))
        self.assertEqual(expected['strokes'][0][0], expected['strokes'][0][-1])

    def test_compound_end_strokes_do_not_duplicate_a_real_diagonal(self):
        """End-to-end: joining the two ends would invent the second gate diagonal."""
        import fitz
        import fixtures_ownership as F
        import ownership_templates as OT
        from replacement import vector_replace as vr

        original = F.bowtie()
        symbols = [F.FPath('ends', 'symbol', [original[0].subpaths[0], original[1].subpaths[0]])] + original[2:]
        fx = F.Fixture('compound_gate_checkpoint', symbols + F.pipes(), vtype='gate')
        template = OT.template_from_fixture('gate', symbols, template_id='compound-gate-checkpoint')
        with tempfile.TemporaryDirectory() as tmp:
            store = TL.TemplateStore(tmp)
            store.save(template)
            store.approve(template['template_id'], 1, OT.SIMULATED_APPROVER,
                          'neutral regression fixture only; not engineering approval')
            with fitz.open(F.write(fx)) as doc:
                manifest = vr.establish_ownership(
                    doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), 'gate', OT.lib_with(store))
            ids = F.identify(fx, manifest['owned'])
            self.assertEqual({ids[id(o)] for o in manifest['owned']}, fx.symbol_ids)


if __name__ == '__main__':
    unittest.main()
