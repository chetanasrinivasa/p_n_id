"""Transaction failure injection only. Geometry is separately tested on actual PDFs.

The editor/revalidation/accounting are stubbed here to reach publication errors
deterministically. These tests make no assertion of geometric replacement safety.
"""
import os
import shutil
import unittest
from unittest import mock
import fitz

import backend_workbench as b
import simulated_demo as sd
from demo_correction import requests as req
from replacement import apply as a


class PublicationFailureTest(unittest.TestCase):
    def setUp(self):
        env={k:v for k,v in os.environ.items() if k not in ('TENOVA_LIVE_CORRECTION','TENOVA_OWNERSHIP_STORE')}
        env[sd.ENV]='enabled'
        patch=mock.patch.dict(os.environ,env,clear=True);patch.start();self.addCleanup(patch.stop)
        with fitz.open() as d:
            d.new_page();data=d.tobytes()
        self.c={'id':'p1-g001','type':'ball','center':[50.,50.],'valve_number':'1000','recognition_status':'classified'}
        reg=sd.ReferenceRegistry([],{},[],[])
        with mock.patch.object(b.pipeline,'detect',return_value={'candidates':[self.c]}), \
                mock.patch.object(b.associate,'analyze',return_value={'valves':[]}), \
                mock.patch.object(sd.ReferenceRegistry,'build',return_value=reg):
            self.s=b.BackendSession(('neutral.pdf',data),simulated=True)
        self.addCleanup(self.s.close)
        self.s._preview_bindings[('p1-g001','globe')]=self.s._head_sha
        self.jobs=[{'instance_id':'p1-g001','target_type':'globe'}]
        def editor(src,manifest,report,out,**kwargs):
            shutil.copyfile(src,out)
            return {'output_sha256':b.digest(out),'verification':{'passed':True},
                    'edit':{'removed':[],'inserted_count':0}}
        self.editor=editor
        self.native={'removed':0,'inserted':0,'layers_preserved':True,'reopened_without_repair':True,
                     'page_count_preserved':True,'page_size_preserved':True,'demo_stamp_present':True}

    def run_attempt(self,extra=None):
        with mock.patch.object(a,'apply_vector',side_effect=self.editor), \
                mock.patch.object(req,'_revalidate',return_value=({'passed':True},{'candidates':[self.c]},{})), \
                mock.patch('demo_correction.evidence.native_accounting',return_value=self.native):
            if extra:
                with extra:return self.s.apply_requests(self.jobs,True,'QA')
            return self.s.apply_requests(self.jobs,True,'QA')

    def assert_rolled_back(self,r):
        self.assertEqual(r['status'],'FAILED_NO_CHANGES')
        self.assertTrue(r['head_unchanged'])
        self.assertFalse(self.s._applied)
        self.assertFalse(list(self.s.root.glob('.manual_pending*')))
        self.assertFalse(list(self.s.root.glob('manual_tx*')))

    def test_existing_output_is_never_overwritten_or_deleted(self):
        final=self.s.root/'manual_corrected_1_SIMULATED.pdf';final.write_bytes(b'pre-existing user file')
        r=self.run_attempt();self.assert_rolled_back(r)
        self.assertEqual(final.read_bytes(),b'pre-existing user file')

    def test_publication_failure_preserves_head_and_cleans_pending(self):
        r=self.run_attempt(mock.patch.object(req.os,'link',side_effect=OSError('publication fault')))
        self.assert_rolled_back(r)
        self.assertFalse(list(self.s.root.glob('manual_corrected*')))

    def test_native_accounting_failure_is_not_published(self):
        self.native['layers_preserved']=False
        r=self.run_attempt();self.assert_rolled_back(r)
        self.assertIn('native path/layer/reopen',r['failure'])

    def test_malformed_editor_record_is_not_published(self):
        self.editor=lambda *args,**kwargs:{'output_sha256':'bad'}
        r=self.run_attempt();self.assert_rolled_back(r)

    def test_withdrawn_demo_flag_during_progress_refuses_before_editor(self):
        def withdraw(i,n,cid):os.environ.pop(sd.ENV,None)
        with mock.patch.object(a,'apply_vector',side_effect=AssertionError('must not run')):
            r=self.s.apply_requests(self.jobs,True,'QA',progress=withdraw)
        self.assert_rolled_back(r)
        self.assertEqual(r['verified_steps_rolled_back'],0)

    def test_malformed_public_requests_refuse_before_editor(self):
        for jobs in (None, 'source', [{}], [{'instance_id':1,'target_type':'globe'}]):
            with self.subTest(jobs=jobs), mock.patch.object(a,'apply_vector',side_effect=AssertionError('must not run')):
                with self.assertRaises(b.BackendError):self.s.apply_requests(jobs,True,'QA')


if __name__=='__main__':unittest.main()
