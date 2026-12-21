"""Overlapping fill references need exact path correspondence; extras never auto-own."""
import copy,sys,unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parent)]
import fitz
import fixtures_ownership as F
import ownership_templates as OT
from replacement import template_library as TL,ownership_engine as E,contentstream as cs,vector_replace as vr,ownership as ow

class ReferenceOverlapTest(unittest.TestCase):
 def symbols(self):
  return F.butterfly()+[F.FPath('overlap','symbol',[[(-.05,-.05),(.05,-.05),(0,.05)]],filled=True,closed=True)]
 def template(self,policy=True):
  t=OT.template_from_fixture('butterfly',self.symbols())
  if policy:t['provenance']['fill_policy']='reference_paths'
  return t
 def run_case(self,paths):
  t=self.template();self.assertFalse(TL.validate(t));t['approval'].update(status='approved',approved_by='SIMULATED overlap fixture only',content_sha256=TL.content_hash(t))
  fx=F.Fixture('overlap',paths+F.pipes())
  with fitz.open(F.write(fx)) as d:
   m=E.verify(cs.page_paths(d,d[0]),cs.oc_layers(d,d[0]),vr.frame_from_candidate(F.frame_args(fx)),'butterfly',[t])
   ids=F.identify(fx,m['owned']);return {ids[id(o)] for o in m['owned']}
 def test_overlap_still_rejected_without_explicit_reference_policy(self):
  self.assertTrue(any('overlap' in p for p in TL.validate(self.template(False))))
 def test_genuine_reference_overlaps_match_each_individual_path(self):
  symbols=self.symbols();self.assertEqual(self.run_case(symbols),{p.id for p in symbols})
 def test_extra_foreign_fill_does_not_become_automatic(self):
  foreign=F.FPath('foreign','protected',[[(-.03,-.03),(.03,-.03),(0,.03)]],filled=True,closed=True)
  with self.assertRaises(ow.OwnershipError):self.run_case(self.symbols()+[foreign])
 def test_missing_reference_fill_is_not_explained_by_the_union(self):
  with self.assertRaises(ow.OwnershipError):self.run_case(self.symbols()[:-1])
 def test_a_duplicate_cannot_replace_the_independent_overlap_shape(self):
  symbols=self.symbols();symbols[-1]=copy.deepcopy(symbols[-2]);symbols[-1].id='foreign_duplicate'
  with self.assertRaises(ow.OwnershipError):self.run_case(symbols)
 def test_zero_area_reference_paths_keep_their_vector_identity(self):
  syms=self.symbols()+[F.FPath('degenerate','symbol',[[(-.04,0),(.04,0)]],filled=True,closed=True)]
  self.symbols=lambda: copy.deepcopy(syms)
  self.assertEqual(self.run_case(copy.deepcopy(syms)),{p.id for p in syms})
  moved=copy.deepcopy(syms)
  moved[-1].subpaths=[[(-.04,.02),(.04,.02)]]
  with self.assertRaises(ow.OwnershipError):self.run_case(moved)
 def test_union_equivalence_cannot_bypass_reference_path_correspondence(self):
  # Same filled square, same path counts and corner signatures, different
  # diagonal partition: individual path identity is not established.
  strokes=F.butterfly()[:3]
  ref=strokes+[F.FPath('a','symbol',[[(-.1,-.1),(.1,-.1),(.1,.1)]],filled=True,closed=True),
               F.FPath('b','symbol',[[(-.1,-.1),(.1,.1),(-.1,.1)]],filled=True,closed=True)]
  self.symbols=lambda:copy.deepcopy(ref)
  alternate=strokes+[F.FPath('c','symbol',[[(-.1,-.1),(.1,-.1),(-.1,.1)]],filled=True,closed=True),
                      F.FPath('d','symbol',[[(-.1,.1),(.1,-.1),(.1,.1)]],filled=True,closed=True)]
  with self.assertRaisesRegex(ow.OwnershipError,'individual reference path correspondence'):
   self.run_case(alternate)
 def test_overlap_policy_is_bound_to_the_approval_hash(self):
  t=self.template();t['approval'].update(status='approved',approved_by='SIMULATED test only',content_sha256=TL.content_hash(t));self.assertTrue(TL.is_approved(t))
  t['provenance']['fill_policy']='other';self.assertFalse(TL.is_approved(t))
