"""Select a verified reference without changing any ownership-set arbitration guard."""
import copy,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import numpy as np
from replacement import ownership_engine as E,template_library as T,raster_support as R,ownership as ow

class SelectionPolicyTest(unittest.TestCase):
 def outcomes(self):
  p=SimpleNamespace(stream=1,start=10,end=20);q=SimpleNamespace(stream=1,start=30,end=40)
  def out(name,owned,stage=4,paths=(),complete=False):
   return {'name':name,'stage':stage,'template':SimpleNamespace(id=name),'owned':owned,'paths':paths,'state':E.SHARED,'reason':'competing reference','complete':complete}
  return p,q,out
 def run_policy(self,outs,compatible):
  ts=[{'component_type':'ball'} for _ in outs];frame=SimpleNamespace(center=np.array([0.,0.]))
  with mock.patch.object(T,'is_approved',return_value=True),mock.patch.object(E,'candidates',return_value=[]), \
       mock.patch.object(E,'compiled_variants',return_value=list(range(len(outs)))), \
       mock.patch.object(E,'evaluate',side_effect=outs), \
       mock.patch.object(E,'_reference_supports_removed',side_effect=lambda x,f:compatible.get(x['name'],False)) as audit, \
       mock.patch.object(E,'_manifest',side_effect=lambda x,*a:x['name']), \
       mock.patch.object(E,'_proposal',side_effect=lambda x,*a:{'name':x['name'],'owned':x['owned']}):
   return E.verify([],{},frame,'ball',ts),audit.call_count
 def test_choose_compatible_reference_for_the_same_removal_set(self):
  p,q,out=self.outcomes();self.assertEqual(self.run_policy([out('bad',[p]),out('good',[p])],{'good':True})[0],'good')
 def test_no_compatible_reference_keeps_mandatory_downstream_refusal(self):
  p,q,out=self.outcomes();self.assertEqual(self.run_policy([out('bad',[p]),out('also_bad',[p])],{})[0],'bad')
 def test_different_automatic_path_sets_are_still_refused(self):
  p,q,out=self.outcomes()
  with self.assertRaises(ow.OwnershipError):self.run_policy([out('a',[p]),out('b',[q])],{'a':True,'b':True})
 def test_competing_review_set_is_still_refused(self):
  p,q,out=self.outcomes()
  with self.assertRaises(E.ReviewRequired):self.run_policy([out('a',[p]),out('review',[q],3)],{'a':True})
 def test_complete_foreign_path_veto_is_still_mandatory(self):
  p,q,out=self.outcomes()
  with self.assertRaises(E.ReviewRequired):self.run_policy([out('a',[p]),out('veto',[],1,[p],True)],{'a':True})
 def test_unsupported_audit_cannot_mark_a_reference_compatible(self):
  x={'template':SimpleNamespace(eps_line=.006),'pose_raw':(1.,np.eye(2),np.zeros(2)),'owned':[]}
  with mock.patch.object(E,'_expected_geometry_pt',return_value={}),mock.patch.object(R,'audit_paths',side_effect=ValueError('unsupported')):
   self.assertFalse(E._reference_supports_removed(x,SimpleNamespace(width=20.)))

@unittest.skipUnless((Path(__file__).resolve().parents[1]/'inputs/214THP1-DOINA-PSO-3005-001-02.pdf').exists(),'actual local drawing required')
class ActualReferenceSelectionTest(unittest.TestCase):
 def test_continuous_gate_compatible_reference_is_order_independent(self):
  import fitz
  from recognition import library,pipeline
  from replacement import contentstream as C,vector_replace as V,apply as A
  sys.path.insert(0,str(Path(__file__).resolve().parent));import approved_fixture_store as F
  root=Path(__file__).resolve().parents[1];drawing=root/'inputs/214THP1-DOINA-PSO-3005-001-02.pdf';lib=library.load()
  candidates={c['id']:c for c in pipeline.detect(str(drawing),lib,ocr=False)['candidates']}
  with fitz.open(drawing) as d:
   objs,layers=C.page_paths(d,d[0]),C.oc_layers(d,d[0]);templates=[]
   for ident in ['p1-g007','p1-g040']:
    c=candidates[ident];f=V.frame_from_candidate(c);sel=ow.resolve(objs,layers,f,'ball',tuple(lib.config['drawing']['exclude_layers']))['owned']
    t=T.template_from_paths('ball-selection-'+ident,'ball','independent reference',sel,f,{'kind':'drawing_instance','document_sha256':T.sha256_file(drawing),'instance':ident,'created_by':__name__})
    templates.append(F.approve_in_memory(t,'SIMULATED selection test; not engineering approval'))
   c=candidates['p1-g039'];f=V.frame_from_candidate(c)
   for order in (templates,templates[::-1]):
    m=E.verify(objs,layers,f,'ball',order,tuple(lib.config['drawing']['exclude_layers']))
    self.assertEqual(m['template']['template_id'],'ball-selection-p1-g040')
    self.assertTrue(A._raster_audit(m['owned'],f,m)[0])
