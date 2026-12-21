"""P4 Phase 2B-R2: the ownership engine on the real drawing (PSO-3005) with legend templates and with drawing-instance
templates (evaluation/ownership_r2/stores.py: SIMULATED engineer enrolment and approval, temporary stores).

Read-only: the local input PDFs are opened, never written. Skipped when the local inputs are absent.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
LEGEND = ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf'


@unittest.skipUnless(DRAWING.exists() and LEGEND.exists(), 'local inputs (PSO-3005, PSO-0100) required, read only')
class RealDrawingR2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import fitz
        from evaluation.ownership_r2 import stores
        from recognition import library, pipeline
        cls.lib = library.load()
        cls.cands = {c['id']: c for c in pipeline.detect(str(DRAWING), cls.lib, ocr=False)['candidates']}
        cls.legend_store, _ = stores.legend(tempfile.mkdtemp(prefix='tenova_r2_legend_'))
        cls.enrolled_store, cls.enrol_log = stores.enrolled(tempfile.mkdtemp(prefix='tenova_r2_enrol_'))
        cls.doc = fitz.open(DRAWING)

    @classmethod
    def tearDownClass(cls):
        cls.doc.close()

    def outcome(self, cid, store):
        from replacement import ownership as ow
        from replacement import ownership_engine as E
        from replacement import vector_replace as vr
        c = self.cands[cid]
        lib = SimpleNamespace(config=self.lib.config, template_store=store)
        fr = vr.frame_from_candidate(c)
        try:
            legacy = sorted((o.stream, o.start) for o in
                            vr.establish_ownership_legacy_2b(self.doc, self.doc[0], fr, c['type'], lib)['owned'])
        except ow.OwnershipError:
            legacy = None
        try:
            m = vr.establish_ownership(self.doc, self.doc[0], fr, c['type'], lib)
            return 'auto', sorted((o.stream, o.start) for o in m['owned']), legacy
        except E.ReviewRequired:
            return 'review', None, legacy
        except ow.OwnershipError:
            return 'refused', None, legacy

    def test_legend_template_establishes_the_matching_ball(self):
        kind, got, legacy = self.outcome('p1-g041', self.legend_store)
        self.assertEqual(kind, 'auto')
        self.assertEqual(got, legacy)

    def test_variants_the_legend_does_not_reproduce_are_refused(self):
        for cid in ('p1-g007', 'p1-g016', 'p1-g011'):
            with self.subTest(cid):
                self.assertNotEqual(self.outcome(cid, self.legend_store)[0], 'auto')

    def test_enrolled_variant_establishes_other_instances(self):
        for cid in ('p1-g039', 'p1-g077', 'p1-g069'):
            with self.subTest(cid):
                kind, got, legacy = self.outcome(cid, self.enrolled_store)
                self.assertEqual(kind, 'auto')
                self.assertEqual(got, legacy)

    def test_ring_butterfly_template_is_rejected_for_overlapping_fills(self):
        row = [r for r in self.enrol_log if r[0] == 'butterfly-p1-g047'][0]
        self.assertEqual(row[1], 'rejected')
        self.assertIn('overlap', row[2])

    def test_candidates_with_foreign_contact_stay_refused(self):
        for cid in ('p1-g021', 'p1-g055', 'p1-g073'):
            with self.subTest(cid):
                self.assertNotEqual(self.outcome(cid, self.enrolled_store)[0], 'auto')


if __name__ == '__main__':
    unittest.main()
