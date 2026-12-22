"""Restore shared-stream and non-stretching coverage beyond legacy ownership refusals.

Only temporary PDFs and explicitly simulated in-memory test approvals are used.
No production approval, live-correction flag, safety patch or customer edit.
The original seven failing legacy cases remain unchanged.
The existing 5% aspect policy is unchanged; it is not a zero-distortion guarantee.
"""
import copy
import hashlib
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import fitz
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

import approved_fixture_store as AFS
import fixtures_ownership as F
from recognition import library, pipeline
from replacement import contentstream as cs, ownership, template_library as TL
from replacement import vector_replace as vr

LEGEND = ROOT / 'inputs/214THP1-DOINA-PSO-0100-001-02-ISO.pdf'
needs_legend = unittest.skipUnless(LEGEND.exists(), 'actual project legend required')


def fixture_library():
    # load() is cached: never attach a simulated store to the shared production object.
    lib = copy.copy(library.load())
    templates, log = AFS.legend_templates(lib)
    if any(r[1] != 'approved (fixture)' for r in log):
        raise AssertionError(log)
    lib.template_store = AFS.FixtureStore(templates, log)
    return lib


def frame(center, angle, width, height):
    return vr.frame_from_candidate(dict(center=center, angle_deg=angle,
        scale=dict(port_spacing=width, end_length=height)))


def signatures(doc, page_no):
    page = doc[page_no]
    layers = cs.oc_layers(doc, page)
    return [vr._signature(o, layers) for o in cs.page_paths(doc, page)]


def shared_fixture(lib, path, contents_array):
    """Keep each complete legend PDF path: never paint each flattened subpath separately."""
    sym = lib.by_type['butterfly']
    with fitz.open(LEGEND) as leg:
        objs, layers = cs.page_paths(leg, leg[0]), cs.oc_layers(leg, leg[0])
    src = ownership.resolve(objs, layers, sym.frame, 'butterfly',
        tuple(lib.config['legend']['exclude_layers']))['owned']
    assert len(src) == 9 and sum(o.filled for o in src) == 6
    fr = frame([100.,60.], 0., sym.frame.width, sym.frame.height)
    mapped = vr._map_paths(src, sym.frame, fr)
    with fitz.open() as doc:
        p0 = doc.new_page(width=200, height=120)
        p0x = p0.xref
        valve_oc = doc.add_ocg('VALVES')
        pipe_oc = doc.add_ocg('PIPES')
        props = f'<</Properties <</V {valve_oc} 0 R /P {pipe_oc} 0 R>>>>'
        transform = np.array([[1.,0.,0.],[0.,-1.,0.],[0.,120.,1.]])
        state = dict(w=.48, J=0, j=0, _scale=1.)
        p0port, p1port = fr.ports()
        # Two pipes and an unrelated mark on the SAME valve layer; fixture truth is explicit.
        body = b'/OC /V BDC\n' + vr.emit(mapped, transform, state) + b'EMC\n'
        body += (f'/OC /P BDC\n.48 w 30 60 m {p0port[0]:.6f} 60 l S\n'
                 f'{p1port[0]:.6f} 60 m 170 60 l S\nEMC\n'
                 '/OC /V BDC\n.48 w 12 108 m 25 108 l S\nEMC\n').encode()
        stream = doc.get_new_xref()
        doc.update_object(stream, '<<>>')
        doc.update_stream(stream, body)
        contents = f'[{stream} 0 R]' if contents_array else f'{stream} 0 R'
        doc.xref_set_key(p0x, 'Contents', contents)
        doc.xref_set_key(p0x, 'Resources', props)
        p1x = doc.new_page(width=200, height=120).xref
        doc.xref_set_key(p1x, 'Contents', contents)
        doc.xref_set_key(p1x, 'Resources', props)
        doc.save(path)
    return fr


@needs_legend
class SharedStreamCoverage(unittest.TestCase):
    def test_shared_direct_and_array_streams_edit_only_selected_page_after_reopen(self):
        lib = fixture_library()
        for contents_array in (False, True):
            with self.subTest(contents_array=contents_array), tempfile.TemporaryDirectory() as tmp:
                original, revised = Path(tmp)/'original.pdf', Path(tmp)/'revised.pdf'
                fr = shared_fixture(lib, original, contents_array)
                original_hash = hashlib.sha256(original.read_bytes()).hexdigest()
                candidates = pipeline.detect(str(original), lib, ocr=False)['candidates']
                hits = [c for c in candidates if c['page']==0 and c['type']=='butterfly'
                        and c['recognition_status']=='classified' and np.linalg.norm(np.array(c['center'])-fr.center)<1]
                self.assertEqual(len(hits),1,hits)
                with fitz.open(original) as doc:
                    self.assertEqual(doc[0].get_contents(),doc[1].get_contents())
                    shared = doc[1].get_contents()
                    untouched_streams = [doc.xref_stream(x) for x in shared]
                    untouched_resources = doc.xref_get_key(doc[1].xref,'Resources')
                    untouched_paths = signatures(doc,1)
                    untouched_render = doc[1].get_pixmap(matrix=fitz.Matrix(3,3),annots=False).samples
                    before_ocgs = doc.get_ocgs()
                    before_paths = cs.page_paths(doc,doc[0])
                    layers = cs.oc_layers(doc,doc[0])
                    # Constructed truth: the nine symbol paths are near centre; the same-layer mark is far away.
                    expected_removed = [vr._signature(o,layers) for o in before_paths
                        if layers.get(o.oc)=='VALVES' and o.bbox()[1]>45]
                    self.assertEqual(len(expected_removed),9)
                    expected_retained = Counter(map(repr,signatures(doc,0)))-Counter(map(repr,expected_removed))
                    self.assertEqual(sum(expected_retained.values()),3)
                    record = vr.edit_document(doc,0,hits[0],'ball',lib,candidates)
                    self.assertTrue(record['stream_copied_because_shared'])
                    self.assertEqual(Counter(map(repr,record['removed_signatures'])),Counter(map(repr,expected_removed)))
                    self.assertEqual(record['inserted_count'],3)
                    self.assertEqual(record['layer'],'VALVES')
                    self.assertEqual([doc.xref_stream(x) for x in doc[1].get_contents()],untouched_streams)
                    self.assertNotEqual(doc[0].get_contents(),shared)
                    doc.save(revised)
                with fitz.open(revised) as doc:
                    self.assertEqual(doc.page_count,2)
                    self.assertEqual(doc[1].get_contents(),shared)
                    self.assertEqual([doc.xref_stream(x) for x in shared],untouched_streams)
                    self.assertEqual(doc.xref_get_key(doc[1].xref,'Resources'),untouched_resources)
                    self.assertEqual(signatures(doc,1),untouched_paths)
                    self.assertEqual(doc[1].get_pixmap(matrix=fitz.Matrix(3,3),annots=False).samples,untouched_render)
                    self.assertEqual(doc.get_ocgs(),before_ocgs)
                    after = Counter(map(repr,signatures(doc,0)))
                    self.assertEqual(after & expected_retained,expected_retained)
                    self.assertEqual(sum(after.values()),6)
                found = pipeline.detect(str(revised),lib,ocr=False)['candidates']
                for page, typ in ((0,'ball'),(1,'butterfly')):
                    self.assertEqual([(c['type'],c['recognition_status']) for c in found
                        if c['page']==page and np.linalg.norm(np.array(c['center'])-fr.center)<1],[(typ,'classified')])
                self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(),original_hash)


@needs_legend
class NonStretchCoverage(unittest.TestCase):
    def setUp(self):
        self.lib = fixture_library()

    def test_fixture_store_does_not_mutate_cached_library(self):
        cached = library.load()
        marker = object()
        before = getattr(cached,'template_store',marker)
        fixture = fixture_library()
        self.assertIsNot(fixture,cached)
        self.assertIs(getattr(cached,'template_store',marker),before)
        self.assertIsNone(fixture.template_store.root)
        self.assertTrue(all(t['approval']['test_fixture'] for t in fixture.template_store.templates))

    def test_incompatible_legend_without_donor_refuses_for_each_supported_target(self):
        for target in self.lib.supported_types:
            sym = self.lib.by_type[target]
            fr = frame([500.,300.],37.,sym.frame.width*1.25,sym.frame.height)
            with self.subTest(target=target), self.assertRaisesRegex(vr.ReplacementError,'not stretched to fit'):
                vr.replacement_paths(self.lib,target,fr)

    def test_compatible_legend_mapping_preserves_uniform_scale_and_orientation(self):
        for target in self.lib.supported_types:
            sym = self.lib.by_type[target]
            with fitz.open(LEGEND) as doc:
                objs,layers = cs.page_paths(doc,doc[0]),cs.oc_layers(doc,doc[0])
            source = ownership.resolve(objs,layers,sym.frame,target,
                tuple(self.lib.config['legend']['exclude_layers']))['owned']
            for angle,scale in ((0.,.75),(90.,1.8),(37.,1.)):
                with self.subTest(target=target,angle=angle,scale=scale):
                    fr = frame([500.,300.],angle,sym.frame.width*scale,sym.frame.height*scale)
                    result,provenance = vr.replacement_paths(self.lib,target,fr)
                    self.assertEqual(provenance['kind'],'legend')
                    self.assertEqual(len(result),len(source))
                    # Independent rigid-rotation/uniform-scale expectation in page space.
                    a = np.radians(angle-sym.frame.angle)
                    rotation = np.array([[np.cos(a),-np.sin(a)],[np.sin(a),np.cos(a)]])
                    for old,new in zip(source,result):
                        self.assertEqual(old.paint,new['paint'])
                        self.assertEqual(len(old.items),len(new['items']))
                        for (op,pts),(newop,actual) in zip(old.items,new['items']):
                            self.assertEqual(op,newop)
                            expected = (np.asarray(pts)-sym.frame.center)@rotation.T*scale+fr.center if pts else []
                            np.testing.assert_allclose(actual,expected,atol=1e-10)

    def compact_donor(self,tmp,foreign=False):
        # Independently specified neutral ball variant, not customer instance geometry.
        syms = F.ball()
        fx = F.Fixture('compact_donor',syms+F.pipes(),vtype='ball',w=30.,h=15.)
        reference = F.write(fx,tmp)
        with fitz.open(reference) as doc:
            objs = cs.page_paths(doc,doc[0])
            ids = F.identify(fx,objs)
            selected = [o for o in objs if ids[id(o)] in fx.symbol_ids]
        tpl = TL.template_from_paths('neutral-compact-ball','ball','neutral compact fixture',selected,
            vr.frame_from_candidate(F.frame_args(fx)),
            dict(kind='synthetic',construction='explicit tests/fixtures_ownership.py ball at W30 H15',created_by=__name__))
        self.lib.template_store.templates.append(AFS.approve_in_memory(tpl,'neutral donor policy test only'))
        if foreign:
            fx.paths.append(F.FPath('foreign','protected',[[(-.1,.35),(.1,.35)]]))
        path = F.write(fx,tmp)
        with fitz.open(path) as doc:
            objs,layers = cs.page_paths(doc,doc[0]),cs.oc_layers(doc,doc[0])
        cand = dict(F.frame_args(fx),id='neutral-ball',page=0,type='ball',recognition_status='classified',
            orientation='horizontal',match_score=1.)
        cand['scale']['ratio']=fx.w/fx.h
        return objs,layers,cand,path

    def test_compatible_compact_donor_used_without_stretching_legend(self):
        with tempfile.TemporaryDirectory() as tmp:
            objs,layers,cand,path = self.compact_donor(tmp)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            target = frame([500.,300.],90.,45.,22.5)
            paths,src = vr.replacement_paths(self.lib,'ball',target,objs,layers,[cand],target.center)
            self.assertEqual(src['kind'],'drawing_block')
            self.assertEqual(src['paths'],5)
            self.assertEqual(len(paths),5)
            original = [o for o in objs if layers.get(o.oc)=='VALVES']
            rot = np.array([[0.,-1.],[1.,0.]])
            for old,new in zip(original,paths):
                for (op,points),(newop,actual) in zip(old.items,new['items']):
                    self.assertEqual(op,newop)
                    expected=(np.asarray(points)-F.CENTER)@rot.T*1.5+target.center if points else []
                    np.testing.assert_allclose(actual,expected,atol=1e-9)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),digest)

    def test_wrong_ratio_donor_does_not_enable_incompatible_legend(self):
        with tempfile.TemporaryDirectory() as tmp:
            objs,layers,cand,_ = self.compact_donor(tmp)
            target = frame([500.,300.],0.,45.,15.)
            with self.assertRaisesRegex(vr.ReplacementError,'not stretched to fit'):
                vr.replacement_paths(self.lib,'ball',target,objs,layers,[cand],target.center)

    def test_foreign_donor_mark_is_never_copied_to_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            objs,layers,cand,_ = self.compact_donor(tmp,foreign=True)
            target=frame([500.,300.],0.,30.,15.)
            try:
                paths,_ = vr.replacement_paths(self.lib,'ball',target,objs,layers,[cand],target.center)
            except vr.ReplacementError:
                return  # Conservative refusal is safe; the clean-donor test separately requires success.
            self.assertEqual(len(paths),5,'foreign path copied into target symbol')
            clean = F.Fixture('expected',F.ball()+F.pipes(),vtype='ball',w=30.,h=15.)
            ids = F.identify(clean,objs)
            expected = [o for o in objs if ids.get(id(o)) in clean.symbol_ids]
            self.assertEqual(len(expected),5)
            for old,new in zip(expected,paths):
                self.assertEqual(len(old.items),len(new['items']))
                for (op,points),(newop,actual) in zip(old.items,new['items']):
                    self.assertEqual(op,newop)
                    want=np.asarray(points)-F.CENTER+target.center if points else []
                    np.testing.assert_allclose(actual,want,atol=1e-9)


if __name__=='__main__':
    unittest.main()
