"""Controlled two-valve workflow with independent in-memory test references.

No production approval/store; the source instance is filtered out before each
ownership check. The original legacy failure cases remain unchanged.
"""
import copy,json,os,shutil,sys,unittest
from pathlib import Path
from unittest import mock
import fitz
import numpy as np
sys.path[:0]=[str(Path(__file__).resolve().parent)]
import test_workflow as T
import approved_fixture_store as AFS
from recognition import library,pipeline
from replacement import contentstream as cs,ownership as ow,ownership_engine as E,template_library as TL,vector_replace as vr

ROOT=Path(__file__).resolve().parents[1]
_LIVE=mock.patch.dict(os.environ,{'TENOVA_LIVE_CORRECTION':'enabled'})
_PATCH=None
_FILTER=None


def setUpModule():
 global _PATCH,_FILTER
 lib=library.load();drawing=ROOT/'inputs/214THP1-DOINA-PSO-3005-001-02.pdf'
 if not drawing.exists():return
 store=AFS.fixture_store();templates=copy.deepcopy(store.templates)
 cands={c['id']:c for c in pipeline.detect(str(drawing),lib,ocr=False)['candidates']}
 with fitz.open(drawing) as d:
  objs,layers=cs.page_paths(d,d[0]),cs.oc_layers(d,d[0])
  c=cands['p1-g016'];fr=vr.frame_from_candidate(c)
  sel=ow.resolve(objs,layers,fr,'butterfly',tuple(lib.config['drawing']['exclude_layers']))['owned']
 t=TL.template_from_paths('butterfly-independent-4300-test','butterfly','controlled test reference',sel,fr,
   {'kind':'drawing_instance','document_sha256':TL.sha256_file(drawing),'instance':'p1-g016',
    'created_by':__name__,'selection':'source paths for independent OTHER-instance testing only'})
 templates.append(AFS.approve_in_memory(t,'SIMULATED transaction test; never engineering approval'))
 centers={i:np.asarray(cands[i]['center']) for i in cands}
 original=E.verify
 def independent(objs,layers,frame,vtype,templates,exclude=()):
  chosen=[t for t in templates if t['provenance'].get('instance') not in centers or
          np.linalg.norm(centers[t['provenance']['instance']]-frame.center)>1.]
  return original(objs,layers,frame,vtype,chosen,exclude)
 _PATCH=AFS.EnginePatch(store=AFS.FixtureStore(templates));_PATCH.start()
 _FILTER=mock.patch.object(E,'verify',side_effect=independent);_FILTER.start();_LIVE.start()


def tearDownModule():
 if _FILTER:_FILTER.stop()
 if _PATCH:_PATCH.stop()
 _LIVE.stop()


class SupportedTransactions(T.WorkflowBase):
 def ready(self):
  v=self.load();self.resolve_4300();rv=self.rv;s=self.state
  rv.decide(s,v['4300'],'approve','SIMULATED workflow test')
  rv.decide(s,v['4305'],'approve','SIMULATED workflow test','test isolation duty',resolved_type='gate')
  return v
 def save_evidence(self,name,record):
  dest=os.environ.get('TENOVA_CONTROLLED_EVIDENCE')
  if not dest:return
  p=Path(dest)/name;p.mkdir(parents=True,exist_ok=True)
  cur=Path(self.rv.current_pdf(self.state));shutil.copyfile(cur,p/'corrected_SIMULATED.pdf')
  (p/'transaction.json').write_text(json.dumps(record,indent=1))
  (p/'change_report.json').write_text(self.rv.change_report_json(self.state))
 def crop_4300(self):
  with fitz.open(self.rv.current_pdf(self.state)) as d:
   return d[0].get_pixmap(matrix=fitz.Matrix(6,6),clip=fitz.Rect(322.6,515.18,362.6,555.18),alpha=False).samples
 def test_supported_sequential_corrections_preserve_first_and_revalidate(self):
  v=self.ready();rv=self.rv;s=self.state
  r1=rv.apply_corrections(s,[v['4300']],confirm=True,reviewer='SIMULATED test')
  self.assertEqual(r1['status'],'APPLIED',r1);before=self.crop_4300()
  r2=rv.apply_corrections(s,[v['4305']],confirm=True,reviewer='SIMULATED test')
  self.assertEqual(r2['status'],'APPLIED',r2);self.assertEqual(before,self.crop_4300())
  self.assertEqual(r2['base_sha256'],r1['output_sha256'])
  with self.assertRaises(rv.ReviewError):rv.apply_corrections(s,[v['4300']],confirm=True,reviewer='SIMULATED test')
  revised=rv.revalidate(s);self.assertTrue(revised['passed'],revised)
  self.save_evidence('supported_sequence',{'first':r1,'second':r2,'revalidation':revised})
 def test_supported_batch_preserves_layers_ports_and_reports(self):
  v=self.ready();rv=self.rv;s=self.state
  with self.assertRaises(rv.ReviewError):rv.apply_corrections(s,[v['4300'],v['4300']],confirm=True,reviewer='SIMULATED test')
  result=rv.apply_corrections(s,[v['4300'],v['4305']],confirm=True,reviewer='SIMULATED test')
  self.assertEqual(result['status'],'APPLIED',result)
  for step in result['steps']:
   self.assertTrue(all(ch['passed'] for ch in step['verification'] if ch.get('mandatory',True)),step)
   self.assertEqual(step['ocg_xref'],110)
  revised=rv.revalidate(s);self.assertTrue(revised['passed'],revised)
  self.save_evidence('supported_batch',{'transaction':result,'revalidation':revised})
 def test_failure_after_verified_first_step_rolls_back_completely(self):
  v=self.ready();rv=self.rv;s=self.state;before=T.digest(rv.current_pdf(s));reached=[]
  def fail_second(i,n,fid):
   reached.append(i)
   if i==1:raise RuntimeError('controlled failure after the verified first step')
  result=rv.apply_corrections(s,[v['4300'],v['4305']],confirm=True,reviewer='SIMULATED test',progress=fail_second)
  self.assertEqual(reached,[0,1]);self.assertEqual(result['status'],'FAILED_NO_CHANGES',result)
  self.assertEqual(before,T.digest(rv.current_pdf(s)));self.assertFalse(rv.corrections(s)['applied'])
  self.assertFalse(list(Path(s['ev_workdir'].name).glob('tx_*')))
  dest=os.environ.get('TENOVA_CONTROLLED_EVIDENCE')
  if dest:
   p=Path(dest)/'rollback';p.mkdir(parents=True,exist_ok=True);(p/'result.json').write_text(json.dumps(result,indent=1))
