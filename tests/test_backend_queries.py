"""Read-only projections: no inferred rules, identity correction or proximity connections."""
import copy
import json
import unittest

import fitz

import backend_queries as q
from association.network import Network, Scene
from association.scene import load_config


def instance(cid, number=None, status='classified', typ='ball', page=0, state='algorithmically_supported', line='LINE-A'):
    return {'instance_id':cid,'valve_number':number,'recognition_status':status,'type_id':typ,'page':page,
            'bbox':[10.,10.,20.,20.],'center':[15.,15.],
            'pipeline_association':{'state':state,'line_tag':{'normalized':line,'raw_text':line} if line else None,
                'evidence':{'inline_edge':0}, 'valve_label':{}}}


def candidate(row, confidence=95., label=True):
    if label:
        row['pipeline_association']['valve_label']={'number_candidates':[row['valve_number']], 'valve_number':row['valve_number']}
    row['pipeline_association']['line_tag']=None
    return {'id':row['instance_id'],'type':row['type_id'],'center':row['center'],'bbox':fitz.Rect(row['bbox']),
            'valve_number':row['valve_number'],'recognition_status':row['recognition_status'],
            'ocr':{'status':'read','confidence':confidence,'raw':row['valve_number']}}


def tag(raw='QCW-24"-AD01JS-FA00.3695', ident='p1:L01', page=0):
    return {'pipeline_id':ident,'raw_text':raw,'normalized':raw,'rect':[2,3,4,5],'page':page}


class SearchInventoryTest(unittest.TestCase):
    def setUp(self):
        self.rows=[instance('p1-g001','4300'),instance('p1-g002','4305',typ='butterfly',state='provisional'),
                   instance('p1-g003',status='ambiguous',line=None,state='ambiguous'),
                   instance('p1-g004',status='unknown',typ='unknown',line=None,state='unresolved'),
                   instance('p1-g005',status='rejected_lookalike',typ='check',line=None,state='unresolved')]
        self.tags=[tag('LINE-A')]

    def test_counts_keep_ambiguous_unknown_and_rejected_separate(self):
        self.assertEqual({k:q.counts(self.rows)[k] for k in ['total_candidates','classified','ambiguous','unknown','rejected']},
                         dict(total_candidates=5,classified=2,ambiguous=1,unknown=1,rejected=1))

    def test_search_id_type_pipeline_and_combined_filters(self):
        self.assertEqual([r['instance_id'] for r in q.search(self.rows,self.tags,component_id='4300')['components']],['p1-g001'])
        self.assertEqual(len(q.search(self.rows,self.tags,type_id='BUTTERFLY',pipeline_tag='line-a')['components']),1)
        self.assertFalse(q.search(self.rows,self.tags,component_id='4300',type_id='gate')['components'])
        self.assertFalse(q.search(self.rows,self.tags,component_id='p1.g001')['components'])
        self.assertFalse(q.search(self.rows,self.tags,component_id='4300')['pipelines'])

    def test_ambiguous_pipeline_candidates_are_searchable_without_upgrading_state(self):
        self.rows[2]['pipeline_association']['candidates']=['LINE-A','LINE-B']
        r=q.search(self.rows,self.tags,pipeline_tag='line-b')['components']
        self.assertEqual(len(r),1);self.assertEqual(r[0]['pipeline_association']['state'],'ambiguous')

    def test_label_identity_can_be_found_without_inventing_an_ocr_identity(self):
        row=instance('p1-g006',None)
        row['pipeline_association']['valve_label']={'number_candidates':['1234','1235']}
        r=q.search([row],[],component_id='1234')['components']
        self.assertEqual(len(r),1);self.assertIsNone(r[0]['valve_number'])
        self.assertEqual(r[0]['pipeline_association']['valve_label']['number_candidates'],['1234','1235'])

    def test_type_inventory_includes_zero_count_legend_type(self):
        r=q.inventory(self.rows,self.tags,['ball','butterfly','globe','check'],'type')
        g={x['group_id']:x for x in r['groups']}
        self.assertEqual(g['globe']['counts']['total_candidates'],0)
        self.assertEqual(g['ball']['counts']['classified'],1)
        self.assertEqual(g['ball']['counts']['ambiguous'],1)
        self.assertEqual(sum(x['counts']['total_candidates'] for x in r['groups']),len(self.rows))

    def test_pipeline_inventory_retains_provisional_membership_and_page_identity(self):
        self.rows.append(instance('p2-g006','5000',page=1))
        r=q.inventory(self.rows,self.tags+ [tag('LINE-A','p2:L01',1)],[],'pipeline')
        groups={g['group_id']:g for g in r['groups']}
        self.assertIn('p1:LINE-A',groups);self.assertIn('p2:LINE-A',groups)
        self.assertEqual(groups['p1:LINE-A']['association_state_counts']['provisional'],1)
        self.assertEqual(groups['p1:__ambiguous__']['counts']['ambiguous'],1)
        self.assertEqual(sum(g['counts']['total_candidates'] for g in groups.values()),6)

    def test_projections_do_not_mutate_source(self):
        before=copy.deepcopy(self.rows)
        r=q.inventory(self.rows,self.tags,[],'type');r['groups'][0]['components'][0]['center'][0]=-99
        q.search(self.rows,self.tags,pipeline_tag='a')
        self.assertEqual(self.rows,before)


class QualityDiagnosticsTest(unittest.TestCase):
    def test_established_duplicate_ids_are_review_evidence_not_resolved_assets(self):
        rows=[instance('one','4300'),instance('two','4300')];cs=[candidate(r) for r in rows]
        before=copy.deepcopy(cs);out=q.quality(cs,rows,[])
        duplicates=[f for f in out['findings'] if f['kind']=='identity_diagnostic']
        self.assertEqual(len(duplicates),1);f=duplicates[0]
        self.assertEqual(f['component_ids'],['one','two']);self.assertEqual(len(f['locations']),2)
        self.assertEqual(f['status'],'REVIEW_REQUIRED');self.assertIsNone(f['severity'])
        self.assertEqual(cs,before)

    def test_uncorroborated_low_confidence_ocr_is_not_a_duplicate_identity_claim(self):
        rows=[instance('one','4300'),instance('two','4300')];cs=[candidate(r,30.,False) for r in rows]
        self.assertFalse(q.quality(cs,rows,[])['findings'])

    def test_repeated_observation_of_one_instance_does_not_count_twice(self):
        row=instance('one','4300');c=candidate(row)
        self.assertFalse(q.quality([c,c],[row],[])['findings'])

    def test_conflicting_label_and_ocr_are_not_promoted_to_duplicate_identity(self):
        rows=[instance('one','4300'),instance('two','4300')];cs=[candidate(r) for r in rows]
        rows[1]['pipeline_association']['valve_label']={'number_candidates':['9999'],'valve_number':'9999'}
        self.assertFalse(q.quality(cs,rows,[])['findings'])

    def test_format_check_uses_existing_parser_without_value_or_notation_rules(self):
        tags=[tag(),tag("QCW-24''-AD01JS-FA00.3695",'p1:L02'),tag('QCW-XX-AD01JS-FA00.3695','p1:L03'),
              tag('ZZZ-24"-AD01JS-FA00.3695-ZZ','p1:L04'),tag('QCW-24"-AD01JS-FA00.bad','p1:L05')]
        out=q.quality([],[],tags);self.assertEqual(len(out['findings']),1)
        f=out['findings'][0];self.assertEqual(f['evidence']['pipeline_id'],'p1:L05')
        self.assertEqual(f['location']['bbox'],[2,3,4,5]);self.assertIsNone(f['severity'])
        self.assertIn('candidate',out['checks'][1]['scope'])

    def test_engineering_rule_status_provenance_and_unknown_severity_are_preserved(self):
        row=instance('one','4300');f={'finding_id':'F-one','candidate_id':'one','status':'REVIEW_REQUIRED',
            'governing_rules':['ACTUAL-R1'],'provisional_result':'would not comply','facts':{'bbox':fitz.Rect(1,2,3,4)}}
        analysis={'ruleset':{'rules':[{'rule_id':'ACTUAL-R1','priority':100,'source':{'page':2}}]},'findings':[f],
                  'summary':{'REVIEW_REQUIRED':1},'psm_lines':{}}
        out=q.quality([], [row],[],analysis);g=out['findings'][0]
        self.assertEqual(g['status'],f['status']);self.assertEqual(g['rule']['sources'][0]['source']['page'],2)
        self.assertEqual(g['evidence']['provisional_result'],'would not comply');self.assertIsNone(g['severity'])
        json.dumps(out)
        g['rule']['sources'][0]['source']['page']=99
        self.assertEqual(analysis['ruleset']['rules'][0]['source']['page'],2)

    def test_missing_component_has_no_invented_location_and_psm_keeps_limits(self):
        f={'finding_id':'F-missing','candidate_id':'missing','status':'NOT_EVALUATED','governing_rules':[]}
        line=tag();result={'status':'REVIEW_REQUIRED','checks':[{'check':'operating conditions','status':'NOT_EVALUATED'}]}
        a={'ruleset':{'rules':[]},'findings':[f],'psm_lines':{line['normalized']:result},'psm_document':'actual PSM'}
        out=q.quality([],[],[line],a)
        self.assertIsNone(out['findings'][0]['location']['bbox'])
        self.assertEqual(out['findings'][1]['evidence']['result'],result)
        self.assertIsNone(out['findings'][1]['severity'])


def relation_fixture(tee=False,crossing=False):
    pipes=[{'p0':a,'p1':b,'layer':'process'} for a,b in [((0,0),(10,0)),((20,0),(30,0)),((40,0),(50,0))]]
    if tee:pipes.append({'p0':(25,0),'p1':(25,10),'layer':'process'})
    if crossing:pipes.append({'p0':(25,-10),'p1':(25,10),'layer':'process'})
    valves=[{'id':name,'type':'ball','status':'classified','center':(x+5,0),
             'ports':[(x,0),(x+10,0)],'label':{}} for name,x in [('a',10),('b',30)]]
    net=Network(Scene(pipes,[],valves=valves),load_config())
    vals=[{'valve_id':v['id'],'state':'algorithmically_supported',
           'evidence':{'connectivity':{'ports':[{'contact':'exact'},{'contact':'exact'}]}}} for v in valves]
    result={'network':net,'valves':vals}
    extent={'segments':[{'edge_id':e.id} for e in net.edges if e is not None],
            'extent_status':'connected_geometry','boundaries':[]}
    return result,extent


class RelationshipTest(unittest.TestCase):
    def test_exact_unbranched_relationship_has_graph_path_not_engineer_approval(self):
        result,extent=relation_fixture();r=q.relationships(result,extent)
        self.assertEqual(len(r['component_relationships']),1)
        p=r['component_relationships'][0];self.assertEqual((p['source_instance_id'],p['target_instance_id']),('a','b'))
        self.assertTrue(p['path_edge_ids']);self.assertFalse(p['engineer_verified'])

    def test_tee_is_exposed_but_not_upgraded_to_verified_component_relationship(self):
        r=q.relationships(*relation_fixture(tee=True))
        self.assertTrue(r['branches']);self.assertFalse(r['component_relationships'])
        self.assertEqual(r['branches'][0]['state'],'provisional')

    def test_crossing_is_not_traversed(self):
        result,extent=relation_fixture(crossing=True);r=q.relationships(result,extent)
        self.assertEqual(len(r['component_relationships']),1)
        self.assertFalse(r['branches'])

    def test_provisional_association_or_gap_port_does_not_claim_supported_relationship(self):
        for mode in ['provisional','gap']:
            result,extent=relation_fixture()
            if mode=='provisional':result['valves'][0]['state']='provisional'
            else:result['valves'][0]['evidence']['connectivity']['ports'][0]['contact']='gap'
            self.assertFalse(q.relationships(result,extent)['component_relationships'])

    def test_uncertain_junction_and_reducer_stop_relationships(self):
        for mode in ['uncertain','reducer']:
            result,extent=relation_fixture();net=result['network']
            if mode=='uncertain':net.uncertain_junctions[net.edges[1].a]={'point':net.edges[1].p0}
            else:net.edges[1].kind='inline';net.edges[1].contents=[{'kind':'reducer'}]
            self.assertFalse(q.relationships(result,extent)['component_relationships'])

    def test_two_loop_paths_are_exposed_as_ambiguous_not_arbitrarily_selected(self):
        result,extent=relation_fixture()
        points=[((20,0),(30,0)),((0,0),(10,0)),((0,0),(0,10)),((0,10),(50,10)),
                ((50,10),(50,0)),((40,0),(50,0))]
        pipes=[{'p0':a,'p1':b,'layer':'process'} for a,b in points]
        net=Network(Scene(pipes,[],valves=result['network'].scene.valves),load_config())
        result['network']=net;extent['segments']=[{'edge_id':e.id} for e in net.edges if e is not None]
        r=q.relationships(result,extent)
        self.assertFalse(r['component_relationships'])
        self.assertEqual(len(r['uncertain_relationships']),1)
        self.assertTrue(r['uncertain_relationships'][0]['alternative_path_edge_ids'])


class CheckProjectionTest(unittest.TestCase):
    def test_checks_are_structured_without_changing_verdict_or_source_record(self):
        t={'status':'FAILED_NO_CHANGES','steps':[{'change':{'verification':{'checks':[
            {'check':'actual check','passed':False,'mandatory':True,'status':'INCONCLUSIVE','detail':'evidence missing'}]}}}]}
        original=copy.deepcopy(t);r=q.public_transaction(t)
        self.assertEqual(r['steps'][0]['checks'][0]['name'],'actual check')
        self.assertFalse(r['steps'][0]['checks'][0]['passed']);self.assertEqual(r['status'],t['status'])
        self.assertEqual(t,original)


if __name__=='__main__':unittest.main()
