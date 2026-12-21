"""P4 Phase 2A: C-01 regression. A protected path must never enter a proposed deletion manifest.

Non-mutating: fixtures are written as new synthetic PDFs and only the ownership stage that precedes any edit is
run (`vector_replace.establish_ownership`, or `ownership.resolve` for the legend-based P3B configuration). No
document is edited and no correction is applied.

Expected ownership is defined by fixture construction (tests/fixtures_ownership.py), independently of the code
under test: the deletion set may only ever be exactly the symbol's own paths, or there is a refusal.

P4 Phase 2B-R2: the call site below was retargeted to `vector_replace.establish_ownership_legacy_2b` (the superseded
2B resolver, which these tests were written against); the assertions are unchanged. The same C-01 sweep is run
against the R2 engine (`establish_ownership`) in tests/test_ownership_engine.py.
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import fixtures_ownership as F  # noqa: E402
from replacement import vector_replace as vr  # noqa: E402
from replacement.errors import ReplacementError  # noqa: E402

LIB = SimpleNamespace(config={'drawing': {'exclude_layers': []}})


def proposed_deletion(fx):
    """Fixture IDs in the proposed deletion manifest, or None if ownership was refused."""
    path = F.write(fx)
    with fitz.open(path) as doc:
        try:
            m = vr.establish_ownership_legacy_2b(doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), fx.vtype, LIB)
        except ReplacementError:
            return None
        ids = F.identify(fx, m['owned'])
        return {ids[id(o)] for o in m['owned']}


class C01NeutralFixtureTest(unittest.TestCase):
    def assertNoProtectedPathDeleted(self, fx):
        got = proposed_deletion(fx)
        if got is None:
            return
        self.assertFalse(got & (fx.protected_ids | {None}),
                         f'{fx.name}: protected path(s) in the deletion manifest: {sorted(map(str, got - fx.symbol_ids))}')
        self.assertEqual(got, fx.symbol_ids, f'{fx.name}: deletion manifest is not exactly the symbol')

    def test_c01_filled_mark_overlapping_the_body_edge_is_never_deleted(self):
        """The neutral reproduction: a filled mark straddling the disc edge (canonical x 0.155..0.165, disc edge at
        0.16) was absorbed as 'body fill' and proposed for deletion."""
        fx = F.Fixture('c01_mark_x0.155', F.butterfly() + F.pipes() + [F._mark(.155, .165)])
        self.assertNoProtectedPathDeleted(fx)

    def test_c01_mark_sweep_never_deletes_the_mark(self):
        for x0 in (0.150, 0.155, 0.158, 0.16, 0.162, 0.165, 0.17, 0.18, 0.20, 0.25, 0.30):
            with self.subTest(x0=x0):
                self.assertNoProtectedPathDeleted(
                    F.Fixture(f'c01_sweep_{x0}', F.butterfly() + F.pipes() + [F._mark(x0, x0 + .01)]))

    def test_c01_marks_in_other_layers_or_without_layer_are_never_deleted(self):
        for layer in (F.OTHER_LAYER, None):
            for x0 in (0.155, 0.17):
                with self.subTest(layer=layer, x0=x0):
                    self.assertNoProtectedPathDeleted(
                        F.Fixture('c01_layer', F.butterfly() + F.pipes() + [F._mark(x0, x0 + .01, layer=layer)]))

    def test_whole_battery_never_deletes_a_protected_path(self):
        for fx in F.battery():
            with self.subTest(fixture=fx.name):
                got = proposed_deletion(fx)
                if got is not None:
                    self.assertFalse(got & (fx.protected_ids | {None}), sorted(map(str, got)))


@unittest.skipUnless((ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf').exists(),
                     'legend PSO-0100 required (local input, read only)')
class C01OriginalP3BConfigurationTest(unittest.TestCase):
    """The configuration of CODEX_P3B_REVERIFICATION.md Appendix A: the legend butterfly (test_ownership.build) and a
    filled mark at canonical x 0.165..0.175, y +-0.035, in the same layer. Only ownership.resolve is run."""

    def test_p3b_filled_mark_is_not_owned(self):
        import numpy as np
        import test_ownership as T
        from replacement import contentstream as cs, ownership
        for x0 in (0.155, 0.16, 0.165, 0.17, 0.175, 0.18):
            with self.subTest(x0=x0):
                mark = [(x0, -.035), (x0 + .01, -.035), (x0 + .01, .035), (x0, .035)]
                path, fr = T.build([('f', mark, True)])
                with fitz.open(path) as doc:
                    objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
                try:
                    m = ownership.resolve(objs, layers, fr, 'butterfly', tuple(T.lib().config['drawing']['exclude_layers']))
                except ownership.OwnershipError:
                    continue
                target = fr.to_page(np.array(mark, float))
                absorbed = [o for o in m['owned'] if o.filled and len(o.subpaths) == 1
                            and len(o.subpaths[0]) >= 4 and np.allclose(o.subpaths[0][:4], target, atol=.01)]
                self.assertFalse(absorbed, f'mark at x0={x0} is in the ownership (deletion) manifest')


if __name__ == '__main__':
    unittest.main()
