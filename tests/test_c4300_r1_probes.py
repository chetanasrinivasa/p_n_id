"""C4300-R1 regression: Codex's raster boundary probes (independent verification of d7448c8, 2026-12-19).

The geometry is copied unchanged from Codex's probe `adversarial_probe.py` (kept, unmodified, in the local evidence
`codex_controlled_4300_d7448c8/` and in the C4300-R1 diagnostic package). The only revised expectation is the
grid-phase case. At d7448c8 a parallel foreign stroke 0.12 pt from the expected stroke (0.0178 pt beyond the 0.1022 pt
tolerance) was accepted at phase 0.0 and rejected at phase 0.017 ([True, False]). The candidate hardening must reject
it at both phases ([False, False]). Tolerance (0.1022 pt) and raster resolution (32 px/pt) are those of the probe and
are not changed. Neutral synthetic geometry only: no PDF, no template, no approval.
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from replacement import apply as A  # noqa: E402
from replacement.raster_support import audit_masks  # noqa: E402

TOL, PX, RADIUS = .1022, 32, 7
P = np.array([[-2., 0.], [2., 0.]])
EXPECTED = {'strokes': [P], 'fills': [], 'holes': []}


def accepted(expected, removed):
    return bool(audit_masks(expected, removed, RADIUS, TOL, PX)[0])


def lines(*subs):
    return [([(s, False) for s in subs], None)]


class C4300R1ProbeTest(unittest.TestCase):
    def test_grid_phase_foreign_stroke_rejected_at_both_phases(self):
        vals = []
        for base in (0., .017):
            q = P + [0, base]
            vals.append(accepted({'strokes': [q], 'fills': [], 'holes': []}, lines(q, q + [0, .12])))
        self.assertEqual(vals, [False, False])   # d7448c8: [True, False]

    def test_clean_endpoint_shift_accepted_and_further_endpoint_foreign_rejected(self):
        self.assertTrue(accepted(EXPECTED, lines(P + [.08, 0])))
        self.assertFalse(accepted(EXPECTED, lines(P, np.array([[2.22, 0.], [2.24, 0.]]))))

    def test_oblique_foreign_beyond_tolerance_rejected(self):
        theta = np.deg2rad(37)
        Q = np.array([[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]])
        q = P @ Q.T + [.017, -.023]
        v = np.array([-np.sin(theta), np.cos(theta)])
        self.assertFalse(accepted({'strokes': [q], 'fills': [], 'holes': []}, lines(q, q + .18 * v)))

    def test_clean_offcentre_hole_accepted_and_foreign_ink_in_hole_rejected(self):
        box = np.array([[-2., -2.], [2, -2], [2, 2], [-2, 2]])
        hole = np.array([[-.8, -.7], [.9, -.7], [.9, .8], [-.8, .8]])
        e = {'strokes': [], 'fills': [[box]], 'holes': [[hole]]}
        base = ([(box, True), (hole, True)], 'evenodd')
        self.assertTrue(accepted(e, [base]))
        self.assertFalse(accepted(e, [base, ([(np.array([[-.3, .1], [.4, .1]]), False)], None)]))

    def test_disconnected_short_ends_cannot_bridge_a_missing_stroke(self):
        self.assertFalse(accepted(EXPECTED, lines(np.array([[-2., 0], [-1.8, 0]]), np.array([[1.8, 0], [2., 0]]))))

    def test_wrapper_out_of_canvas_fails_closed(self):
        frame = SimpleNamespace(width=10., height=10., to_canonical=lambda pts: np.asarray(pts) / 10.)
        obj = SimpleNamespace(items=[('m', [[-2., 0]]), ('l', [[7.01, 0]])], paint='S', filled=False)
        m = {'tolerance_pt': TOL, 'expected_geometry_pt': EXPECTED,
             'template': {'template_id': 'neutral-probe', 'version': 1}}
        ok, detail = A._raster_audit([obj], frame, m)
        self.assertFalse(ok, detail)


if __name__ == '__main__':
    unittest.main()
