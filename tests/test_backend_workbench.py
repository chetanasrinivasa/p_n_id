"""Focused v1 interface, graph-boundary and display-isolation tests (no UI)."""
import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import fitz
from PIL import Image

import backend_workbench as b
from association.network import Edge


def graph(edges, uncertain=(), ambiguous=()):
    adj = {}
    for e in edges:
        for n in (e.a, e.b):
            adj.setdefault(n, []).append(e.id)
    net = SimpleNamespace(edges=edges, nodes=[(i*10., 0.) for i in range(12)],
                          adjacency=lambda: adj, uncertain_junctions=dict.fromkeys(uncertain),
                          valve_edge={}, port_evidence={})
    if ambiguous:
        net.port_evidence['v'] = [{'contact': 'ambiguous',
                                  'candidates': [{'node': n, 'compatible': True} for n in ambiguous]}]
    return net


def tag(name='A', edge=0, status='attached'):
    return {'id': name, 'normalized': name, 'attachment_status': status, 'attached_edge': edge}


class PipelineExtentTest(unittest.TestCase):
    def result(self, net, tags):
        return {'network': net, 'line_tags': tags, 'valves': []}

    def test_crossing_and_nearby_geometry_are_not_connections(self):
        # Edge 2 crosses the drawing extent but shares no network endpoint with it.
        es = [Edge(0, 0, 1, 'pipe', (0, 0), (10, 0), tags=['A']),
              Edge(1, 1, 2, 'pipe', (10, 0), (20, 0)),
              Edge(2, 3, 4, 'pipe', (5, -5), (5, 5))]
        r = b.pipeline_extent(self.result(graph(es), [tag()]), tag())
        self.assertEqual([s['edge_id'] for s in r['segments']], [0, 1])
        self.assertEqual(r['extent_status'], 'connected_geometry')

    def test_competing_line_tag_is_a_boundary(self):
        es = [Edge(0, 0, 1, 'pipe', (0, 0), (10, 0), tags=['A']),
              Edge(1, 1, 2, 'pipe', (10, 0), (20, 0), tags=['B'])]
        r = b.pipeline_extent(self.result(graph(es), [tag(), tag('B', 1)]), tag())
        self.assertEqual(len(r['segments']), 1)
        self.assertTrue(r['boundaries'])

    def test_unparsed_different_tags_are_not_conflated_by_null_normalization(self):
        ta={**tag(),'normalized':None,'raw_text':'unparsed A'}
        tb={**tag('B',1),'normalized':None,'raw_text':'unparsed B'}
        es=[Edge(0,0,1,'pipe',(0,0),(10,0),tags=['A']),Edge(1,1,2,'pipe',(10,0),(20,0),tags=['B'])]
        r=b.pipeline_extent(self.result(graph(es),[ta,tb]),ta)
        self.assertEqual(len(r['segments']),1)
        self.assertTrue(r['uncertainty'])

    def test_reducer_uncertain_junction_and_ambiguous_contact_stop_extent(self):
        for mode in ('reducer', 'uncertain', 'ambiguous'):
            with self.subTest(mode=mode):
                es = [Edge(0, 0, 1, 'pipe', (0, 0), (10, 0), tags=['A']),
                      Edge(1, 1, 2, 'inline', (10, 0), (20, 0),
                           contents=[{'kind': 'reducer'}] if mode == 'reducer' else [])]
                n = graph(es, uncertain=[1] if mode == 'uncertain' else [],
                          ambiguous=[1] if mode == 'ambiguous' else [])
                r = b.pipeline_extent(self.result(n, [tag()]), tag())
                self.assertEqual([s['edge_id'] for s in r['segments']], [0])
                self.assertEqual(r['extent_status'], 'provisional')

    def test_tee_extent_is_explicitly_provisional_and_loop_terminates(self):
        es = [Edge(0, 0, 1, 'pipe', (0, 0), (10, 0), tags=['A']),
              Edge(1, 1, 2, 'pipe', (10, 0), (20, 0)), Edge(2, 1, 3, 'pipe', (10, 0), (10, 10)),
              Edge(3, 3, 2, 'pipe', (10, 10), (20, 0))]
        r = b.pipeline_extent(self.result(graph(es), [tag()]), tag())
        self.assertEqual(len(r['segments']), 4)
        self.assertEqual(r['extent_status'], 'provisional')

    def test_unattached_or_ambiguous_tag_asserts_no_extent(self):
        for status in ('unassociated', 'ambiguous'):
            t = tag(status=status)
            self.assertFalse(b.pipeline_extent(self.result(graph([]), [t]), t)['segments'])


class DisplayTest(unittest.TestCase):
    def session(self, data):
        empty = {'candidates': [], 'timings': {}}
        with mock.patch.object(b.pipeline, 'detect', return_value=empty), \
                mock.patch.object(b.associate, 'analyze', return_value={'network': graph([]), 'line_tags': [], 'valves': []}):
            s = b.BackendSession(('neutral.pdf', data), ocr=False)
        self.addCleanup(s.close)
        return s

    def test_rotation_clip_transform_matches_actual_pixels_and_inverse(self):
        for angle in (0, 90, 180, 270):
            with self.subTest(angle=angle), fitz.open() as d:
                p = d.new_page(width=200, height=100)
                p.draw_rect(fitz.Rect(30, 40, 40, 50), color=None, fill=(1, 0, 0))
                p.set_rotation(angle)
                s = self.session(d.tobytes())
                r = s.render(scale=2.5, clip=[20.25, 30.25, 50.75, 60.75])
                m, inv = fitz.Matrix(r['page_to_pixel']), fitz.Matrix(r['pixel_to_page'])
                point = fitz.Point(35, 45); pixel = point * m
                self.assertLess(abs((pixel*inv).x-point.x), 1e-5)
                self.assertLess(abs((pixel*inv).y-point.y), 1e-5)
                im = Image.open(io.BytesIO(r['png'])).convert('RGB')
                self.assertEqual(im.size, (r['width_px'], r['height_px']))
                color = im.getpixel((int(pixel.x), int(pixel.y)))
                self.assertGreater(color[0], 240)
                self.assertLess(color[1], 20)

    def test_layer_ids_isolate_display_without_changing_source_or_other_layer(self):
        with fitz.open() as d:
            p = d.new_page(width=100, height=100)
            a, z = d.add_ocg('same name'), d.add_ocg('same name')
            p.draw_rect(fitz.Rect(10, 10, 30, 30), color=None, fill=(0, 0, 1), oc=a)
            p.draw_rect(fitz.Rect(60, 60, 80, 80), color=None, fill=(1, 0, 0), oc=z)
            s = self.session(d.tobytes())
        before = s._original.read_bytes()
        self.assertEqual(len(s.layers()), 2)
        full = s.render(); hidden = s.render(hidden_layer_ids=[a])
        self.assertNotEqual(full['png'], hidden['png'])
        image = Image.open(io.BytesIO(hidden['png'])).convert('RGB')
        self.assertEqual(image.getpixel((20, 20)), (255, 255, 255))
        self.assertEqual(image.getpixel((70, 70)), (255, 0, 0))
        self.assertEqual(s._original.read_bytes(), before)
        self.assertTrue(all(x['visible'] for x in s.layers()))
        with self.assertRaises(b.BackendError):s.render(hidden_layer_ids=[99999])

    def test_empty_clip_and_invalid_scale_refuse(self):
        with fitz.open() as d:
            d.new_page();s=self.session(d.tobytes())
        for scale in (0, -1, 13):
            with self.assertRaises(b.BackendError):s.render(scale=scale)
        with self.assertRaises(b.BackendError):s.render(clip=[0, 0, 0, 0])

    def test_default_read_only_and_fake_context_cannot_mutate(self):
        with fitz.open() as d:
            d.new_page();s=self.session(d.tobytes())
        env = {k:v for k,v in os.environ.items() if k not in ('TENOVA_LIVE_CORRECTION','TENOVA_SIMULATED_DEMO')}
        env['TENOVA_SIMULATED_DEMO']='enabled'
        with mock.patch.dict(os.environ,env,clear=True):
            with self.assertRaises(b.BackendError):s.apply_requests([],confirm=True,reviewer='QA')
            s._ctx=SimpleNamespace(authorise=lambda x:None)
            with self.assertRaises(b.BackendError):s.apply_requests([],confirm=True,reviewer='QA')
        with self.assertRaises(b.BackendError):s.corrected_pdf_bytes()


if __name__ == '__main__':
    unittest.main()
