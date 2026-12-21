"""Independent quantization reference construction; no ownership tolerance change."""
import copy,sys,unittest
from pathlib import Path
import numpy as np
sys.path[:0]=[str(Path(__file__).resolve().parent)]
import fixtures_ownership as F
import ownership_templates as OT
from replacement import template_library as TL,ownership_engine as E,ownership as ow
from replacement.reference_consensus import consensus_template
from replacement.raster_support import audit_masks

class ReferenceConsensusTest(unittest.TestCase):
 def refs(self,delta=.006):
  t=OT.template_from_fixture('butterfly',F.butterfly());u=copy.deepcopy(t)
  u['paths'][2]['subpaths'][0]['points'][0][0]+=delta
  u['structure']=TL.signature_of(u['paths'])
  return [{'template':p,'port_spacing_pt':20.,'identity':{'document_sha256':'neutral-construction','instance':str(i),'center':[100.+i*100,100.]}} for i,p in enumerate((t,u))]
 def test_one_grid_unit_has_a_pending_independent_reference(self):
  refs=self.refs();t=consensus_template('consensus-neutral',refs,.12)
  self.assertEqual(t['approval']['status'],'pending');self.assertFalse(TL.is_approved(t))
  self.assertEqual(t['tolerance'],refs[0]['template']['tolerance'])
  self.assertAlmostEqual(t['paths'][2]['subpaths'][0]['points'][0][0],refs[0]['template']['paths'][2]['subpaths'][0]['points'][0][0]+.003,places=8)
 def test_two_grid_units_do_not_get_a_larger_tolerance(self):
  with self.assertRaisesRegex(TL.TemplateError,'do not intersect'):consensus_template('consensus-neutral',self.refs(.012),.12)
 def test_a_single_or_duplicate_source_cannot_establish_consensus(self):
  refs=self.refs()
  with self.assertRaises(TL.TemplateError):consensus_template('consensus-neutral',refs[:1],.12)
  refs[1]['identity']=refs[0]['identity']
  with self.assertRaises(TL.TemplateError):consensus_template('consensus-neutral',refs,.12)
 def test_provenance_changes_invalidate_simulated_approval(self):
  t=consensus_template('consensus-neutral',self.refs(),.12)
  t['approval'].update(status='approved',approved_by='SIMULATED test only',content_sha256=TL.content_hash(t))
  self.assertTrue(TL.is_approved(t));t['provenance']['quantization']['grid_pt']=.24;self.assertFalse(TL.is_approved(t))
 def test_self_reference_is_not_accepted_by_the_engine(self):
  import fitz
  from replacement import contentstream as cs,vector_replace as vr
  t=consensus_template('consensus-neutral',self.refs(0),.12)
  t['approval'].update(status='approved',approved_by='SIMULATED test only',content_sha256=TL.content_hash(t))
  fx=F.Fixture('consensus_self',F.butterfly()+F.pipes())
  f=vr.frame_from_candidate(F.frame_args(fx));t['provenance']['reference_instances'][0]['center']=f.center.tolist()
  t['approval']['content_sha256']=TL.content_hash(t)
  with fitz.open(F.write(fx)) as d:
   with self.assertRaisesRegex(ow.OwnershipError,'no approved ownership template'):E.verify(cs.page_paths(d,d[0]),cs.oc_layers(d,d[0]),f,'butterfly',[t])
 def test_consensus_never_owns_an_added_grid_band_stroke(self):
  import fitz
  from replacement import contentstream as cs,vector_replace as vr
  t=consensus_template('consensus-neutral',self.refs(0),.12)
  t['approval'].update(status='approved',approved_by='SIMULATED test only',content_sha256=TL.content_hash(t))
  stem=np.array([[-5.,-5.4],[5.,5.4]])
  normal=np.array([-10.8,10.]);normal/=np.linalg.norm(normal)
  for offset in (.06,.119,.12):
   foreign=F.FPath('foreign','protected',[(stem+normal*offset).tolist()],space='pt')
   fx=F.Fixture('consensus_foreign',F.butterfly()+[foreign]+F.pipes())
   with fitz.open(F.write(fx)) as d:
    with self.subTest(offset=offset),self.assertRaises(ow.OwnershipError):
     E.verify(cs.page_paths(d,d[0]),cs.oc_layers(d,d[0]),vr.frame_from_candidate(F.frame_args(fx)),'butterfly',[t])
 def test_foreign_geometry_at_grid_distance_still_fails_continuous_gate(self):
  p=np.array([[-2.,0],[2,0]])
  for phase in (0.,.017):
   q=p+[0,phase]
   self.assertFalse(audit_masks({'strokes':[q],'fills':[]},[([(q,False),(q+[0,.12],False)],None)],5,.1022)[0])
