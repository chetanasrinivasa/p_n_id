import unittest
import numpy as np
from replacement.raster_support import audit_masks

class ContinuousTests(unittest.TestCase):
    def test_grid_phase_and_rotation(self):
        p=np.array([[-2.,0.],[2.,0.]])
        for angle in [0,17,37,90,143]:
            a=np.deg2rad(angle); R=np.array([[np.cos(a),-np.sin(a)],[np.sin(a),np.cos(a)]])
            for phase in np.linspace(0,.03125,9):
                q=p@R.T+[phase,phase]; v=np.array([0.,.12])@R.T
                with self.subTest(angle=angle,phase=phase):
                    self.assertFalse(audit_masks(dict(strokes=[q],fills=[]),[([(q,False),(q+v,False)],None)],5,.1022)[0])
    def test_gap_between_reference_segments(self):
        a=np.array([[-2.,0],[-.2,0]]); b=np.array([[.2,0],[2.,0]])
        self.assertFalse(audit_masks(dict(strokes=[a,b],fills=[]),[([(np.array([[-2.,0],[2.,0]]),False)],None)],5,.1022)[0])
    def test_clean_shift(self):
        p=np.array([[-2.,0],[2.,0]])
        self.assertTrue(audit_masks(dict(strokes=[p],fills=[]),[([(p+[.08,0],False)],None)],5,.1022)[0])
    def test_foreign_fill(self):
        p=np.array([[-2.,-2],[2,-2],[2,2],[-2,2]])
        self.assertFalse(audit_masks(dict(strokes=[],fills=[[p]]),[([(p+[.12,0],True)],'nonzero')],5,.1022)[0])
