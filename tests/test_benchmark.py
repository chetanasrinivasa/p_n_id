"""P2F tests: recognizer interface and exchange format, benchmark scoring, collinear-piece merging, and benchmark
quality floors on the SYNTHETIC robustness benchmark.
Run: python -m unittest tests.test_benchmark
"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import fitz
import numpy as np

from recognition import candidates, interface, library, pipeline

ROOT = Path(__file__).resolve().parents[1]


def pred(dets, sha='x'):
    return {'format': interface.FORMAT, 'recognizer': {'name': 't', 'version': '0', 'kind': 'test'},
            'document_sha256': sha, 'detections': dets}


class InterfaceTest(unittest.TestCase):
    def test_validate_accepts_and_rejects(self):
        good = pred([{'page': 0, 'center': [1, 2], 'bbox': [0, 0, 3, 3], 'type': 'ball', 'status': 'classified',
                      'score': .9}])
        self.assertTrue(interface.validate(good))
        bad = [dict(good, format='other'),
               {k: v for k, v in good.items() if k != 'document_sha256'},
               pred([{'page': 0, 'center': [1, 2], 'bbox': [0, 0, 3, 3], 'type': 'ball', 'status': 'sure'}]),
               pred([{'page': 0, 'center': [1, 2], 'bbox': [0, 0, 3, 3], 'type': None, 'status': 'classified'}]),
               pred([{'page': 0, 'center': [1], 'bbox': [0, 0, 3, 3], 'type': 'ball', 'status': 'classified'}])]
        for b in bad:
            with self.subTest(b=b), self.assertRaises(ValueError):
                interface.validate(b)

    def test_prediction_file_must_match_document(self):
        with tempfile.TemporaryDirectory() as t:
            pdf = Path(t) / 'a.pdf'
            doc = fitz.open()
            doc.new_page()
            doc.save(pdf)
            p = Path(t) / 'p.json'
            p.write_text(json.dumps(pred([], sha='0' * 64)))
            with self.assertRaises(ValueError):
                interface.PredictionFile(p).recognize(pdf)
            p.write_text(json.dumps(pred([], sha=interface.sha256(pdf))))
            self.assertEqual(interface.PredictionFile(p).recognize(pdf)['detections'], [])

    def test_vector_adapter_output_validates(self):
        from evaluation.synthetic import _frame, _symbol_geometry
        lib = library.load()
        with tempfile.TemporaryDirectory() as t:
            pdf = Path(t) / 's.pdf'
            doc = fitz.open()
            page = doc.new_page(width=200, height=200)
            ref = lib.by_type['ball']
            fr = _frame((100, 100), 30, ref.frame.width, ref.frame.height)
            segs, fills = _symbol_geometry(ref)
            for s in segs:
                a, b = fr.to_page(np.array([s[:2], s[2:]]))
                page.draw_line(fitz.Point(*a), fitz.Point(*b), width=.5)
            for f in fills:
                page.draw_polyline([fitz.Point(*p) for p in fr.to_page(f)], color=None, fill=(0, 0, 0), closePath=True)
            p0, p1 = fr.ports()
            page.draw_line(fitz.Point(*p0), fitz.Point(*(p0 - fr.u * 30)), width=.5)
            page.draw_line(fitz.Point(*p1), fitz.Point(*(p1 + fr.u * 30)), width=.5)
            doc.save(pdf)
            out = interface.VectorRecognizer(lib).recognize(pdf)
        self.assertTrue(interface.validate(out))
        hit = [d for d in out['detections'] if np.hypot(d['center'][0] - 100, d['center'][1] - 100) < 2]
        self.assertEqual([(d['status'], d['type']) for d in hit], [('classified', 'ball')])


class MergeTest(unittest.TestCase):
    def test_merges_only_joined_collinear_pieces(self):
        S = np.array([[0, 0, 3, 0], [3, 0, 6.5, 0], [6.5, 0, 10, 0],      # one stroke in three pieces
                      [0, 5, 4, 5], [4.5, 5, 10, 5],                       # gap: not merged
                      [0, 10, 5, 10], [5, 10, 9, 13],                      # corner: not merged
                      [10, 20, 5, 20], [5, 20, 0, 20]], float)             # reversed directions: merged
        M = candidates.merge_collinear(S)
        got = sorted(tuple(np.round(m, 3)) for m in M)
        self.assertEqual(got, [(0, 0, 10, 0), (0, 20, 10, 20)])
        self.assertEqual(len(candidates.merge_collinear(S[:1])), 0)

    def test_split_end_strokes_are_recognised(self):
        from evaluation.benchmark import Pen, pipes, place
        from evaluation.synthetic import _frame, _symbol_geometry
        lib = library.load()
        with tempfile.TemporaryDirectory() as t:
            pdf = Path(t) / 's.pdf'
            doc = fitz.open()
            page = doc.new_page(width=300, height=200)
            for k, cls in enumerate(('gate', 'ball')):
                ref = lib.by_type[cls]
                fr = _frame((80 + 140 * k, 100), 20, ref.frame.width, ref.frame.height)
                pen = Pen(page, .5, 'split')
                place(pen, _symbol_geometry(ref), fr)
                pipes(pen, fr, 30)
            doc.save(pdf)
            res = pipeline.detect(str(pdf), lib, ocr=False)
        got = sorted((c['type'], c['recognition_status']) for c in res['candidates']
                     if c['recognition_status'] == 'classified')
        self.assertEqual(got, [('ball', 'classified'), ('gate', 'classified')])


class ScoringTest(unittest.TestCase):
    def test_detection_and_classification_scored_separately(self):
        from evaluation import benchmark as B
        f = dict(rotation=0, scale=1.0, mirror=None, aspect_h=1.0, aspect_w=1.0, stroke=.5, primitive='lines',
                 fill='outline', annotation=None, layer=None, clutter=None, density=None)
        g = lambda i, x, cls, suite='rotation_5deg': {'id': i, 'suite': suite, 'page': 0, 'center': [x, 0],
                                                      'bbox': [x - 5, -5, x + 5, 5], 'port_spacing': 12.0,
                                                      'class': cls, 'expected': B.expected_of(cls),
                                                      'factors': dict(f, rotation=x)}
        gt = [g('a', 0, 'ball'), g('b', 100, 'gate'), g('c', 200, 'globe'), g('d', 300, 'ball'),
              g('n', 400, 'negative:check', 'lookalikes'), g('x', 500, 'actuated:gate', 'actuation')]
        d = lambda x, t, s: {'page': 0, 'center': [x + 1, 0], 'bbox': [0, 0, 1, 1], 'type': t, 'status': s}
        p = pred([d(0, 'ball', 'classified'), d(100, 'ball', 'classified'), d(200, 'globe', 'ambiguous'),
                  d(400, 'check', 'rejected'), d(500, 'gate', 'classified'), d(700, 'gate', 'classified')])
        s, rows = B.score(gt, p)
        pos = s['positives']
        self.assertEqual((pos['correct'], pos['wrong'], pos['ambiguous'], pos['missed']), (1, 1, 1, 1))
        self.assertEqual(pos['detection_recall'], .75)
        self.assertEqual(pos['accuracy_of_committed'], .5)
        self.assertEqual(s['false_positives']['actuated_classified_as_manual'], 1)
        self.assertEqual(s['false_positives']['classified_or_ambiguous_without_ground_truth'], 1)
        self.assertEqual(s['precision'], .25)        # 1 correct / (2 positives + 1 actuated + 1 extra) classified
        self.assertEqual(s['negatives']['negative:check']['not_accepted'], 1)


@unittest.skipUnless((ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf').exists(), 'legend not available')
class BenchmarkFloorsTest(unittest.TestCase):
    """Measured on the SYNTHETIC benchmark (seed 11). Floors guard against regressions; they are not accuracy
    claims for real drawings."""

    @classmethod
    def setUpClass(cls):
        from evaluation import benchmark as B
        cls.tmp = tempfile.TemporaryDirectory()
        cls.s, cls.rows = B.run(cls.tmp.name, seed=11)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_floors(self):
        s = self.s
        self.assertGreaterEqual(s['objects'], 780)
        self.assertEqual(s['by_suite']['rotation_5deg']['correct'], 288)       # every 5 deg, all four types
        self.assertEqual(s['by_suite']['random_angle']['correct'], 80)
        self.assertEqual(s['by_suite']['primitives']['correct'], 32)
        self.assertEqual(s['positives']['wrong'], 0)
        self.assertEqual(s['false_positives']['lookalike_or_unknown_classified'], 0)
        self.assertEqual(s['false_positives']['actuated_classified_as_manual'], 0)
        self.assertEqual(s['false_positives']['classified_or_ambiguous_without_ground_truth'], 0)
        self.assertGreaterEqual(s['positives']['recall'], .92)
        self.assertTrue((Path(self.tmp.name) / 'heatmap_tenova-vector-signature.png').exists())

    def test_manifest_and_predictions_follow_formats(self):
        from evaluation import benchmark as B
        m = json.loads((Path(self.tmp.name) / 'benchmark_manifest.json').read_text())
        self.assertEqual(m['format'], B.FORMAT)
        p = json.loads((Path(self.tmp.name) / 'predictions_tenova-vector-signature.json').read_text())
        self.assertTrue(interface.validate(p))
        self.assertEqual(p['document_sha256'], m['pdf_sha256'])
        # an external recognizer's predictions are scored identically through PredictionFile
        ext = Path(self.tmp.name) / 'ext.json'
        q = copy.deepcopy(p)
        q['recognizer'] = {'name': 'external-test', 'version': '0', 'kind': 'raster'}
        ext.write_text(json.dumps(q))
        s2, _ = B.run(self.tmp.name, recognizer=interface.PredictionFile(ext), dataset=self.tmp.name)
        self.assertEqual(s2['positives'], self.s['positives'])


if __name__ == '__main__':
    unittest.main()
