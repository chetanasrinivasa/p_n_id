"""P4 Phase 2B-R2: exact region geometry used as ownership evidence (replacement/geometry_exact.py).

Pure geometry, no documents. Expected values are computed here analytically from the constructions.
"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from replacement import geometry_exact as G  # noqa: E402


def ngon(r, n=64, cx=0.0, cy=0.0, ccw=True):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    P = np.c_[cx + r * np.cos(t), cy + r * np.sin(t)]
    return P if ccw else P[::-1]


def ngon_area(r, n):
    return 0.5 * n * r * r * math.sin(2 * math.pi / n)


class RegionSemanticsTest(unittest.TestCase):
    def test_evenodd_hole(self):
        r = G.Region([ngon(4), ngon(2)], 'evenodd')
        self.assertIsNone(r.unsupported)
        self.assertAlmostEqual(r.area, ngon_area(4, 64) - ngon_area(2, 64), places=9)
        self.assertFalse(r.contains([[0, 0]])[0])
        self.assertTrue(r.contains([[3, 0]])[0])

    def test_nonzero_same_orientation_fills_the_hole(self):
        r = G.Region([ngon(4), ngon(2)], 'nonzero')
        self.assertAlmostEqual(r.area, ngon_area(4, 64), places=9)
        self.assertTrue(r.contains([[0, 0]])[0])

    def test_nonzero_opposite_orientation_is_a_hole(self):
        r = G.Region([ngon(4), ngon(2, ccw=False)], 'nonzero')
        self.assertAlmostEqual(r.area, ngon_area(4, 64) - ngon_area(2, 64), places=9)

    def test_tangent_hole_is_unsupported(self):
        r = G.Region([ngon(3.2, 96), ngon(2, 96, cx=1.2)], 'evenodd')
        self.assertIsNotNone(r.unsupported)

    def test_crossing_contours_are_unsupported(self):
        r = G.Region([ngon(2), ngon(2, cx=1.5)], 'nonzero')
        self.assertIsNotNone(r.unsupported)

    def test_bowtie_is_unsupported_not_degenerate(self):
        r = G.Region([np.array([[0, 0], [1, 1], [1, 0], [0, 1]], float)], 'nonzero')
        self.assertIsNotNone(r.unsupported)

    def test_adjacent_subpaths_share_an_edge(self):
        r = G.Region([np.array([[0, 0], [1, 0], [0, 1]], float), np.array([[1, 0], [1, 1], [0, 1]], float)])
        self.assertIsNone(r.unsupported)
        self.assertAlmostEqual(r.area, 1.0, places=12)

    def test_redundant_vertices_do_not_change_the_region(self):
        P = ngon(3, 48)
        rep = np.repeat(P, 8, axis=0)
        mid = np.vstack([np.vstack([a, (a + b) / 2]) for a, b in zip(P, np.roll(P, -1, axis=0))])
        base = G.Region([P]).area
        for Q in (rep, mid, np.roll(P, 7, axis=0), P[::-1]):
            self.assertAlmostEqual(G.Region([Q]).area, base, places=9)

    def test_zero_area_contour_is_degenerate(self):
        r = G.Region([np.array([[0, 0], [1, 0], [2, 0]], float)])
        self.assertEqual(r.area, 0.0)
        self.assertEqual(len(r.degenerate), 1)

    def test_exact_intersection_of_a_thin_triangle(self):
        disc = G.Region([ngon(3.2, 96)])
        tri = G.Region([np.array([[3.2, 0], [-3.2, 0], [0, 0.02]], float)])
        self.assertAlmostEqual(disc.inter(tri), 0.5 * 6.4 * 0.02, places=9)

    def test_vertex_limit(self):
        self.assertIsNotNone(G.Region([ngon(1, G.MAX_VERTICES + 10)]).unsupported)


class FlatteningTest(unittest.TestCase):
    def test_cubic_flattening_within_tolerance(self):
        k = 4 * (math.sqrt(2) - 1) / 3            # quarter-circle cubic
        items = [('m', [(1, 0)]), ('c', [(1, k), (k, 1), (0, 1)])]
        (P, closed), = G.flatten_items(items, lambda X: np.asarray(X, float), 1e-4)
        self.assertFalse(closed)
        r = np.hypot(*P.T)
        self.assertLess(np.abs(r - 1).max(), 3e-4)    # cubic approximation error of the circle is 2.7e-4

    def test_polyline_and_curve_encodings_of_a_segment_agree(self):
        line = G.flatten_items([('m', [(0, 0)]), ('l', [(3, 0)])], lambda X: np.asarray(X, float), 1e-4)
        curve = G.flatten_items([('m', [(0, 0)]), ('c', [(1, 0), (2, 0), (3, 0)])], lambda X: np.asarray(X, float),
                                1e-4)
        self.assertEqual(G.clean(line[0][0], False).tolist(), G.clean(curve[0][0], False).tolist())


if __name__ == '__main__':
    unittest.main()
