"""Performance work on the generalized replacement: the session geometry cache, the linear-time annotation boxes and
the exact bounding-box pre-tests must change nothing but time.

Covered: equality with the uncached results, binding to document content (path vs stream, edited bytes, unsaved
in-memory changes), read-only cached geometry and tamper detection, legend-template binding (policy, templates,
legend bytes), planner and editor results identical with and without the pre-tests, the reference registry
identical with and without the cache, and, through the simulated backend, sequential replacements identical
(bytes apart from the trailer /ID) with and without the cache, no cache use for saved documents, stale previews
refused, and a batch transaction.
"""
import copy
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

import fitz  # noqa: E402

from replacement import contentstream as cs  # noqa: E402
from replacement import geometry_cache as G  # noqa: E402
from replacement import uniform_target as ut  # noqa: E402
from replacement import uniform_verify as uv  # noqa: E402
from replacement import vector_replace as vr  # noqa: E402
from replacement.annotations import page_annots  # noqa: E402

DRAWING = ROOT / 'inputs/214THP1-DOINA-PSO-3005-001-02.pdf'
LEGEND = ROOT / 'inputs/214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
needs_drawing = unittest.skipUnless(DRAWING.exists() and LEGEND.exists(), 'TENOVA drawing and legend not present')
_STATE = {}
ID = re.compile(rb'/ID\s*\[\s*<[0-9A-Fa-f]+>\s*<[0-9A-Fa-f]+>\s*\]')


def setUpModule():
    if DRAWING.exists() and LEGEND.exists():
        import approved_fixture_store as AFS
        _STATE['patch'] = AFS.EnginePatch()
        _STATE['patch'].start()


def tearDownModule():
    if 'patch' in _STATE:
        _STATE['patch'].stop()


def sigs(objs, layers):
    return [uv.exact_signature(o, layers) for o in objs]


def old_page_text_boxes(page, policy):
    """The Phase 3 implementation before this change (Page.annots(), quadratic), kept here as the reference."""
    col = policy['collision']
    boxes = []
    if col.get('check_text_words', True):
        boxes += [('word', tuple(w[:4])) for w in page.get_text('words')]
    if col.get('check_annotation_boxes', True):
        doc = page.parent
        for a in page.annots() or []:
            visible = doc.xref_get_key(a.xref, 'AP')[0] != 'null'
            boxes.append(('annotation' if visible else 'annotation_without_appearance', tuple(a.rect)))
    return boxes


@needs_drawing
class PagePathsCacheTest(unittest.TestCase):
    def test_same_result_as_the_parser_and_a_hit_the_second_time(self):
        gc = G.GeometryCache()
        with fitz.open(DRAWING) as doc:
            ref_struct, struct = {}, {}
            ref = cs.page_paths(doc, doc[0], ref_struct)
            layers = cs.oc_layers(doc, doc[0])
            got = gc.page_paths(doc, doc[0], struct)
            self.assertEqual(sigs(got, layers), sigs(ref, layers))
            self.assertEqual(struct, ref_struct)
            self.assertEqual(gc.stats['page_miss'], 1)
            struct2 = {}
            again = gc.page_paths(doc, doc[0], struct2)
            self.assertEqual(gc.stats['page_hit'], 1)
            self.assertEqual(struct2, ref_struct)
            self.assertIsNot(again, got)                             # a new list each call
            self.assertTrue(all(a is b for a, b in zip(again, got)))  # the same (read-only) objects

    def test_bound_to_document_content_not_to_the_file_or_object(self):
        gc = G.GeometryCache()
        data = DRAWING.read_bytes()
        with fitz.open(DRAWING) as a, fitz.open(stream=data, filetype='pdf') as b:
            gc.page_paths(a, a[0])
            gc.page_paths(b, b[0])                                   # same bytes opened from memory: a hit
        self.assertEqual((gc.stats['page_miss'], gc.stats['page_hit']), (1, 1))
        with fitz.open(stream=data, filetype='pdf') as d:            # change one painted path, save, reopen
            x = d[0].get_contents()[0]
            raw = d.xref_stream(x)
            i = raw.index(b' l')
            d.update_stream(x, raw[:i] + b'1' + raw[i:])
            self.assertTrue(d.is_dirty)
            n0 = gc.stats['page_bypass_dirty']
            dirty = gc.page_paths(d, d[0])                           # unsaved changes: parsed directly
            self.assertEqual(gc.stats['page_bypass_dirty'], n0 + 1)
            edited = d.tobytes()
        with fitz.open(stream=edited, filetype='pdf') as e, fitz.open(DRAWING) as o:
            misses = gc.stats['page_miss']
            got = gc.page_paths(e, e[0])
            self.assertEqual(gc.stats['page_miss'], misses + 1)       # different content: never the old entry
            la = cs.oc_layers(e, e[0])
            self.assertEqual(sigs(got, la), sigs(cs.page_paths(e, e[0]), la))
            self.assertEqual(sigs(dirty, la), sigs(got, la))
            self.assertNotEqual(sigs(got, la), sigs(cs.page_paths(o, o[0]), la))

    def test_cached_geometry_is_read_only_and_tampering_is_refused(self):
        gc = G.GeometryCache()
        with fitz.open(DRAWING) as doc:
            objs = gc.page_paths(doc, doc[0])
            o = next(o for o in objs if o.subpaths)
            with self.assertRaises(ValueError):
                o.subpaths[0][0, 0] += 1.0
            with self.assertRaises(ValueError):
                o.ctm[0, 0] = 2.0
            pt = next(p for _, pts in o.items for p in pts)
            with self.assertRaises(ValueError):
                pt[0] = 0.0
            o.state['w'] = 99.0                                      # a mutation the flags cannot stop
            with self.assertRaises(G.GeometryCacheError):
                gc.page_paths(doc, doc[0])
            misses = gc.stats['page_miss']
            fresh = gc.page_paths(doc, doc[0])                        # the entry was dropped: parsed again
            self.assertEqual(gc.stats['page_miss'], misses + 1)
            self.assertNotEqual(fresh[objs.index(o)].state['w'], 99.0)
            q = next(q for q in fresh if q.raw_items and q.raw_items[0][1])
            q.raw_items[0][1][0] += 1.0                               # a raw operand: also refused
            with self.assertRaises(G.GeometryCacheError):
                gc.page_paths(doc, doc[0])

    def test_page_text_boxes_identical_to_the_previous_implementation(self):
        policy = ut.load_policy()
        with fitz.open(DRAWING) as doc:
            old = old_page_text_boxes(doc[0], policy)
            new = vr.page_text_boxes(doc[0], policy)
        self.assertEqual(new, old)
        self.assertEqual(sum(k.startswith('annotation') for k, _ in new), 1202)


@needs_drawing
class LegendAndPlannerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from recognition import library, pipeline
        cls.lib = library.load()
        cls.cands = {c['id']: c for c in pipeline.detect(str(DRAWING), cls.lib, ocr=False)['candidates']}

    def session_lib(self):
        lib = copy.copy(self.lib)
        lib.geometry_cache = G.GeometryCache()
        return lib

    def same_template(self, a, b):
        la = vr._legend_paths(str(self.lib.legend_path))[1]
        self.assertEqual(sigs(a[0], la), sigs(b[0], la))
        self.assertEqual(json.dumps(a[1], sort_keys=True, default=str), json.dumps(b[1], sort_keys=True, default=str))
        self.assertEqual(a[2], b[2])

    def test_legend_template_cache_equal_and_bound(self):
        lib, policy = self.session_lib(), ut.load_policy()
        gc = lib.geometry_cache
        ref = vr.legend_template(lib, 'ball', policy)
        first = gc.legend_template(lib, 'ball', policy, vr.legend_template)
        second = gc.legend_template(lib, 'ball', policy, vr.legend_template)
        self.same_template(first, ref)
        self.same_template(second, ref)
        self.assertEqual((gc.stats['legend_miss'], gc.stats['legend_hit']), (1, 1))
        second[1]['ports'] = 'changed by caller'                      # returned measurements are copies
        self.same_template(gc.legend_template(lib, 'ball', policy, vr.legend_template), ref)
        other = copy.deepcopy(policy)                                 # policy change: new entry
        other['end_stroke_equal_length_tol_pt'] = policy['end_stroke_equal_length_tol_pt'] * 0.999
        gc.legend_template(lib, 'ball', other, vr.legend_template)
        self.assertEqual(gc.stats['legend_miss'], 2)
        from replacement import ownership_engine as oe
        store = oe.store_for(lib)
        fewer = mock.Mock(approved_for=lambda t: store.approved_for(t)[:-1])
        with mock.patch.object(oe, 'store_for', return_value=fewer):  # template set change: new entry
            gc.legend_template(lib, 'ball', policy, lambda *a: ref)
        self.assertEqual(gc.stats['legend_miss'], 3)
        with tempfile.TemporaryDirectory() as t:                      # legend bytes change: new entry
            copy_ = Path(t) / 'legend.pdf'
            copy_.write_bytes(LEGEND.read_bytes() + b'\n% different bytes\n')
            moved = copy.copy(lib)                                    # same session cache, other legend file
            moved.legend_path = copy_
            gc.legend_template(moved, 'ball', policy, lambda *a: ref)
        self.assertEqual(gc.stats['legend_miss'], 4)

    def plan(self, cid, target, pretests=True):
        from replacement import ownership as ow
        c = self.cands[cid]
        with fitz.open(DRAWING) as doc:
            objs, layers = cs.page_paths(doc, doc[0]), cs.oc_layers(doc, doc[0])
            boxes = vr.page_text_boxes(doc[0], ut.load_policy())
        fr = vr.frame_from_candidate(c)
        sel = ow.resolve(objs, layers, fr, c['type'], tuple(self.lib.config['drawing']['exclude_layers']))['owned']
        patches = [] if pretests else [mock.patch.object(ut, '_bounds_disjoint', return_value=False),
                                       mock.patch.object(ut, '_box_distance', return_value=0.0)]
        for p in patches:
            p.start()
        try:
            return vr.plan_uniform(self.lib, target, fr, sel, objs, layers, list(self.cands.values()), c['center'],
                                   boxes)
        except Exception as e:   # noqa: BLE001
            return 'REFUSED', str(e)
        finally:
            for p in patches:
                p.stop()

    def test_pretests_change_no_planner_result(self):
        for cid, target in (('p1-g016', 'ball'), ('p1-g016', 'gate'), ('p1-g041', 'butterfly'),
                            ('p1-g025', 'globe'), ('p1-g039', 'ball')):
            with self.subTest(cid=cid, target=target):
                fast, full = self.plan(cid, target), self.plan(cid, target, pretests=False)
                self.assertEqual(json.dumps(fast, sort_keys=True, default=str),
                                 json.dumps(full, sort_keys=True, default=str))

    def test_editor_identical_with_and_without_the_cache(self):
        out = []
        for cached in (True, False):
            lib = self.session_lib() if cached else copy.copy(self.lib)
            with fitz.open(stream=DRAWING.read_bytes(), filetype='pdf') as doc:
                rec = vr.edit_document(doc, 0, self.cands['p1-g016'], 'ball', lib, list(self.cands.values()))
                out.append((json.dumps(rec, sort_keys=True, default=str), ID.sub(b'', doc.tobytes())))
            if cached:
                self.assertEqual(lib.geometry_cache.stats['page_miss'], 1)
                self.assertEqual(lib.geometry_cache.stats['legend_miss'], 1)
        self.assertEqual(out[0], out[1])

    def test_reference_registry_identical_with_and_without_the_cache(self):
        import simulated_demo as sd
        cands = list(self.cands.values())
        with mock.patch.dict(os.environ, {'TENOVA_SIMULATED_DEMO': 'enabled'}):
            a = sd.ReferenceRegistry.build(DRAWING, cands, self.lib)
            gc = G.GeometryCache()
            b = sd.ReferenceRegistry.build(DRAWING, cands, self.lib, gc)
        self.assertEqual(gc.stats['page_miss'], 1)
        # Templates carry creation times, and approval hashes computed over them, so two builds never agree on
        # those fields (two uncached builds differ in exactly the same ones). Everything else must be identical.
        volatile = {'extracted_at', 'at', 'approved_at', 'content_sha256'}

        def leaves(x, path=()):
            if isinstance(x, dict):
                for k, v in x.items():
                    yield from leaves(v, path + (k,))
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    yield from leaves(v, path + (i,))
            else:
                yield path, x
        da = dict(leaves(json.loads(json.dumps([a.templates, a.centres, a.built, a.skipped], default=str))))
        db = dict(leaves(json.loads(json.dumps([b.templates, b.centres, b.built, b.skipped], default=str))))
        self.assertEqual(set(da), set(db))
        differing = {p[-1] for p in da if da[p] != db[p]}
        self.assertLessEqual(differing, volatile)
        self.assertTrue(any(p[-1] == 'paths' or 'paths' in p for p in da))   # the geometry itself was compared


@needs_drawing
class BackendSessionCacheTest(unittest.TestCase):
    """Through the simulated backend (the Correction Studio path)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='gcache_')
        self.env = mock.patch.dict(os.environ, {'TENOVA_SIMULATED_DEMO': 'enabled'})
        self.env.start()
        os.environ.pop('TENOVA_LIVE_CORRECTION', None)
        self.tempdir = mock.patch.object(tempfile, 'tempdir', self.tmp)
        self.tempdir.start()

    def tearDown(self):
        self.tempdir.stop()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def session(self):
        import backend_workbench as b
        return b.BackendSession(('drawing.pdf', DRAWING.read_bytes()), simulated=True, ocr=True)

    @staticmethod
    def cid(s, valve):
        return next(c['id'] for c in s._detections['candidates']
                    if c['recognition_status'] == 'classified' and c['valve_number'] == valve)

    def run_sequence(self, s, steps, watch=None):
        outs = []
        for valve, target in steps:
            p = s.preview(self.cid(s, valve), target)
            self.assertTrue(p['eligible'], p.get('reason'))
            if watch is not None:
                watch.clear()
            t = s.apply_requests([dict(instance_id=self.cid(s, valve), target_type=target,
                                       source_sha256=p['source_sha256'])], confirm=True, reviewer='SIMULATED test')
            self.assertEqual(t['status'], 'APPLIED', t.get('failure'))
            self.assertEqual(t['steps'][-1]['change']['verification']['tally']['pass'], 35)
            self.assertTrue(t['revalidation']['passed'])
            data = s.corrected_pdf_bytes()
            outs.append((ID.sub(b'', data), data, list(watch or ())))
        return outs

    def test_sequential_replacements_identical_with_and_without_cache_and_stale_preview_refused(self):
        from backend_workbench import BackendError
        steps = [('4300', 'ball'), ('4305', 'globe')]
        seen = []
        real = G.GeometryCache.page_paths

        def watch(self_, doc, page, structure=None):
            seen.append(G.document_digest(doc))
            return real(self_, doc, page, structure)
        s = self.session()
        try:
            stale = s.preview(self.cid(s, '4081'), 'ball')           # taken before the document changes
            self.assertTrue(stale['eligible'])
            with mock.patch.object(G.GeometryCache, 'page_paths', watch):
                cached = self.run_sequence(s, steps, seen)
            gc = s._ctx.lib.geometry_cache
            for _, data, lookups in cached:                           # the saved result is never looked up
                with fitz.open(stream=data, filetype='pdf') as d:
                    self.assertNotIn(G.document_digest(d), lookups)
            self.assertGreaterEqual(gc.stats['page_hit'], 3)
            with self.assertRaises(BackendError):                     # stale preview: refused, nothing applied
                s.apply_requests([dict(instance_id=self.cid(s, '4081'), target_type='ball',
                                       source_sha256=stale['source_sha256'])], confirm=True, reviewer='SIMULATED test')
        finally:
            s.close()
        s = self.session()
        try:
            s._ctx.lib.geometry_cache = None                          # the uncached engine, for comparison
            plain = self.run_sequence(s, steps)
        finally:
            s.close()
        for (a, _, _), (b, _, _) in zip(cached, plain):
            self.assertEqual(a, b)                                    # byte-identical apart from the trailer /ID

    def test_batch_transaction_with_cache(self):
        s = self.session()
        try:
            reqs = []
            for valve, target in (('4081', 'ball'), ('4304', 'gate')):
                p = s.preview(self.cid(s, valve), target)
                self.assertTrue(p['eligible'], p.get('reason'))
                reqs.append(dict(instance_id=self.cid(s, valve), target_type=target, source_sha256=p['source_sha256']))
            t = s.apply_requests(reqs, confirm=True, reviewer='SIMULATED test')
            self.assertEqual(t['status'], 'APPLIED', t.get('failure'))
            self.assertEqual([x['change']['verification']['tally']['pass'] for x in t['steps']], [35, 35])
            self.assertTrue(t['revalidation']['passed'])
        finally:
            s.close()


if __name__ == '__main__':
    unittest.main()
