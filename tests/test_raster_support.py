import unittest
import numpy as np
from replacement.raster_support import audit_masks, disk_dilate

class RasterTests(unittest.TestCase):
    def test_disk(self):
        a=np.zeros((9,9),bool); a[4,4]=True
        b=disk_dilate(a,2.1)
        self.assertTrue(b[4,6]); self.assertFalse(b[6,6]); self.assertEqual(b.sum(),13)
    def audit(self, strokes, paths, fills=None, holes=None):
        return audit_masks(dict(strokes=strokes,fills=fills or [],holes=holes or []),paths,5,.1022)[0]
    def test_exact_diagonal(self):
        p=np.array([[-2,-1],[2,1]])
        self.assertTrue(self.audit([p+1e-6],[([(p,False)],None)]))
    def test_endpoint(self):
        p=np.array([[-2.,0],[2.,0]])
        self.assertTrue(self.audit([p],[([(p+ [.04,0],False)],None)]))
    def test_foreign(self):
        p=np.array([[-2.,0],[2.,0]])
        self.assertFalse(self.audit([p],[([(p,False),(p+[0,.3],False)],None)]))
    def test_fill(self):
        p=np.array([[-2.,-2],[2,-2],[2,2],[-2,2]])
        self.assertTrue(self.audit([], [([(p+.04,True)],'nonzero')], [[p]], [[]]))
    def test_hole(self):
        p=np.array([[-2.,-2],[2,-2],[2,2],[-2,2]])
        h=p/2
        self.assertTrue(self.audit([], [([(p,True),(h,True)],'evenodd')], [[p]], [[h]]))
        self.assertFalse(self.audit([], [([(p,True)],'nonzero')], [[p]], [[h]]))
    def test_missing_fill(self):
        p=np.array([[-2.,-2],[2,-2],[2,2],[-2,2]])
        self.assertFalse(self.audit([], [([(p/2,True)],'nonzero')], [[p]], [[]]))
    def test_clipping(self):
        p=np.array([[-6.,0],[2,0]])
        with self.assertRaises(ValueError): self.audit([p],[([(p,False)],None)])
if __name__=='__main__': unittest.main()
