"""Actual-drawing controlled manual requests, including an absent legend target.

No UI, no production store/approval, no changes to source documents. About 3 min.
"""
import hashlib
import json
import os
import unittest
from pathlib import Path
from unittest import mock

import backend_workbench as b
import demo_mode
import simulated_demo as sd
from replacement import template_library as tl

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT/'inputs/214THP1-DOINA-PSO-3005-001-02.pdf'


@unittest.skipUnless(DRAWING.exists(), 'actual local drawing required')
class ManualRequestsTest(unittest.TestCase):
    def test_absent_globe_target_batch_rollback_revalidation_and_isolation(self):
        env = {k:v for k,v in os.environ.items() if k not in ('TENOVA_LIVE_CORRECTION','TENOVA_OWNERSHIP_STORE')}
        env['TENOVA_SIMULATED_DEMO'] = 'enabled'
        original = DRAWING.read_bytes()
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tl.TemplateStore, '__init__', side_effect=AssertionError('production store opened')):
            s = b.BackendSession((DRAWING.name, original), simulated=True)
            self.addCleanup(s.close)
            self.assertFalse(demo_mode.live_correction_enabled())
            inventory = s.legend_inventory()
            rows = {r['type_id']:r for r in inventory['components']}
            self.assertEqual(set(rows), {'butterfly','ball','globe','gate','check','plug'})
            self.assertEqual(rows['globe']['recognized_instance_count'], 0)
            self.assertTrue(rows['globe']['replacement_target_supported'])
            self.assertFalse(rows['check']['replacement_target_supported'])
            self.assertFalse(inventory['coverage']['complete_legend_recognition'])
            self.assertTrue(inventory['coverage']['unextracted_valve_labels'])
            instances = {r['valve_number']:r for r in s.instances() if r['valve_number']}
            requests, previews = [], []
            for number, target in [('4300','globe'),('4305','gate'),('4304','butterfly')]:
                c = instances[number]
                p = s.preview(c['instance_id'], target)
                self.assertTrue(p['eligible'], p['reason'])
                self.assertEqual(p['target_insertion']['source']['kind'], 'legend')
                self.assertTrue(p['target_insertion']['paths'])
                self.assertTrue(p['source_ownership']['audit_passed'])
                geometry=p['source_ownership']['paths']
                self.assertEqual(len(geometry),len(p['source_ownership']['owned_spans']))
                self.assertEqual(sorted(x['span'] for x in geometry),p['source_ownership']['owned_spans'])
                self.assertTrue(all(len(x['bbox'])==4 and x['items'] for x in geometry))
                json.dumps(geometry)
                self.assertNotIn(c['instance_id'], p['source_ownership']['template'])
                self.assertTrue(p['removal_png'].startswith(b'\x89PNG'))
                self.assertTrue(p['replacement_png'].startswith(b'\x89PNG'))
                requests.append({'instance_id':c['instance_id'],'target_type':target,'source_sha256':p['source_sha256']})
                previews.append(p)
            c = instances['4307']
            self.assertFalse(s.preview(c['instance_id'],'gate')['eligible'])
            self.assertFalse(s.preview(instances['1180']['instance_id'],'globe')['eligible'])
            with self.assertRaises(b.BackendError):
                s.apply_requests([{'instance_id':c['instance_id'],'target_type':'gate'}],True,'QA')
            with self.assertRaises(b.BackendError):s.apply_requests(requests,False,'QA')
            with self.assertRaises(sd.SimulatedDemoDisabled):s.apply_requests(requests,True,'')
            with self.assertRaises(b.BackendError):s.apply_requests([requests[0],requests[0]],True,'QA')
            stale={**requests[0],'source_sha256':'0'*64}
            with self.assertRaises(b.BackendError):s.apply_requests([stale],True,'QA')
            with mock.patch.dict(os.environ, {'TENOVA_LIVE_CORRECTION':'enabled'}):
                with self.assertRaises(b.BackendError):s.apply_requests(requests,True,'QA')
            before = s._head_sha
            def fail_second(i,n,cid):
                if i==1:raise RuntimeError('controlled fault after verified first step')
            failed=s.apply_requests(requests,True,'QA',progress=fail_second)
            self.assertEqual(failed['status'],'FAILED_NO_CHANGES',failed)
            self.assertEqual(failed['verified_steps_rolled_back'],1,failed)
            self.assertTrue(failed['head_unchanged'])
            self.assertEqual(s._head_sha,before)
            self.assertFalse(list(s.root.glob('manual_corrected*')))
            self.assertFalse(list(s.root.glob('manual_tx*')))
            with self.assertRaises(b.BackendError):s.corrected_pdf_bytes()
            result=s.apply_requests(requests,True,'QA')
            self.assertEqual(result['status'],'APPLIED',result)
            self.assertTrue(result['original_unchanged'])
            self.assertEqual(result['native_accounting']['removed'],21)
            self.assertEqual(result['native_accounting']['inserted'],sum(p['target_insertion']['path_count'] for p in previews))
            self.assertTrue(result['native_accounting']['layers_preserved'])
            self.assertTrue(result['native_accounting']['reopened_without_repair'])
            for step in result['steps']:
                self.assertEqual(step['approval_mode'],'SIMULATED')
                self.assertTrue(all(c['passed'] for c in step['change']['verification']['checks'] if c['mandatory']))
                # Phase 3: the 24 existing checks (23 mandatory) plus 11 mandatory uniform-scale checks
                self.assertEqual(len(step['checks']),24+11)
                self.assertEqual(sum(c['mandatory'] for c in step['checks']),23+11)
                self.assertTrue(all(c['name'] and c['passed'] for c in step['checks']))
            self.assertTrue(s.revalidate()['passed'])
            self.assertEqual(s.legend_inventory()['components'][2]['type_id'],'globe')
            globes=[r for r in s.instances() if r['type_id']=='globe' and r['recognition_status']=='classified']
            self.assertEqual(len(globes),1)
            self.assertEqual(globes[0]['valve_number'],'4300')
            self.assertEqual(hashlib.sha256(s.corrected_pdf_bytes()).hexdigest(),s._head_sha)
            self.assertEqual(s.change_report()['engineering_compliance'],'not asserted')
            with self.assertRaises(b.BackendError):s.apply_requests(requests,True,'QA')
            self.assertEqual(DRAWING.read_bytes(),original)
            self.assertIsNone(s._ctx.registry.root)
            self.assertTrue(all(t['approval'].get('simulated_demo') for t in s._ctx.registry.templates))
            # Optional local evidence capture, never a tracked/customer input path.
            if os.environ.get('TENOVA_BACKEND_EVIDENCE_DIR'):
                from demo_correction import evidence as ev
                out=Path(os.environ['TENOVA_BACKEND_EVIDENCE_DIR']).resolve()
                self.assertIn('local_evidence',out.parts)
                out.mkdir(parents=True,exist_ok=False)
                (out/'corrected_absent_globe_batch_SIMULATED.pdf').write_bytes(s.corrected_pdf_bytes())
                (out/'change_report.json').write_text(json.dumps(s.change_report(),indent=1))
                (out/'rollback.json').write_text(json.dumps(failed,indent=1))
                for number,p in zip(('4300','4305','4304'),previews):
                    center=instances[number]['center']
                    before,after=ev.crop_pair(s._original,s._head,center)
                    (out/(number+'_before.png')).write_bytes(before)
                    (out/(number+'_after.png')).write_bytes(after)
                    (out/(number+'_removal.png')).write_bytes(p['removal_png'])
                    (out/(number+'_target.png')).write_bytes(p['replacement_png'])
                image,count=ev.fullpage_difference(s._original,s._head,focus=[instances[n]['center'] for n in ('4300','4305','4304')])
                (out/'fullpage_difference.png').write_bytes(image)
                (out/'evidence_summary.json').write_text(json.dumps({'changed_pixels_1x':count,'native':result['native_accounting'],
                    'absent_target':'globe','globe_count_before':0,'globe_count_after':1,'all_checks_pass':True},indent=1))


if __name__=='__main__':unittest.main()
