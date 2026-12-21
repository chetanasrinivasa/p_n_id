"""Correction Studio execution (feature/correction-studio-manual): background job, observed stages, terminal states,
duplicate-submission refusal, re-adoption, and the real 4300 butterfly -> ball correction on PSO-3005.

Run: python -m unittest tests.test_workbench_studio
"""
import gc
import hashlib
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import demo_mode
from workbench_ui import jobs

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
BASE = {k: v for k, v in os.environ.items() if k not in (demo_mode.ENV, 'TENOVA_OWNERSHIP_STORE')}
DEMO_ENV = {**BASE, 'TENOVA_SIMULATED_DEMO': 'enabled'}
REQ = {'instance_id': 'p1-x', 'target_type': 'ball', 'source_sha256': 'abc', 'source_type': 'butterfly',
       'valve': '4300', 'bbox': [0, 0, 10, 10]}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class FakeSession:
    """Writes the same transaction artefacts as demo_correction.requests.apply_requests, slowly."""

    def __init__(self, outcome='APPLIED', exc=None, delay=0.25, handshake=False):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.outcome, self.exc, self.delay, self.calls, self.handshake = outcome, exc, delay, 0, handshake

    def _seen(self, stage):
        """With handshake, hold each artefact until the job's watcher has reported its stage, so the stage-order
        test does not depend on thread scheduling (a loaded machine could otherwise starve the watcher)."""
        time.sleep(self.delay)
        end = time.time() + 30
        while self.handshake and (jobs.latest(self) or {}).get('stage') != stage and time.time() < end:
            time.sleep(0.01)

    def apply_requests(self, reqs, confirm, reviewer, progress=None):
        self.calls += 1
        time.sleep(self.delay)
        if self.exc:
            raise self.exc
        tx = self.root / 'manual_tx_1'
        tx.mkdir()
        try:
            try:
                progress(0, 1, reqs[0]['instance_id'])
                self._seen('replace')
                (tx / 'step_1.pending.pdf').write_bytes(b'x')
                self._seen('verify')
                (tx / 'step_1.pending.pdf').rename(tx / 'step_1.pdf')
                self._seen('revalidate')
                if self.outcome != 'APPLIED':
                    raise RuntimeError('verification failed: ports_connected')
                (self.root / '.manual_pending_1.pdf').write_bytes(b'x')
                self._seen('publish')
                (self.root / '.manual_pending_1.pdf').unlink()
                return {'status': 'APPLIED', 'steps': [{}]}
            except Exception as e:
                return {'status': 'FAILED_NO_CHANGES', 'failure': f'{type(e).__name__}: {e}', 'head_unchanged': True,
                        'failed_verification': {'checks': [{'check': 'ports_connected', 'passed': False}]}}
        finally:
            for p in tx.iterdir():
                p.unlink()
            tx.rmdir()


class JobTest(unittest.TestCase):
    def test_a_terminal_state_is_never_observed_without_its_end_time(self):
        for exc in (None, KeyError('boom')):
            j = jobs.start(FakeSession(exc=exc, delay=0.01), REQ, 'Demo operator')
            while True:                                  # what the page's poll does, as fast as possible
                st_, ended = j['state'], j['ended']
                if st_ != 'running':
                    self.assertIsNotNone(ended)
                    break

    def test_success_reaches_applied_through_observed_stages(self):
        s = FakeSession(handshake=True)
        j = jobs.wait(jobs.start(s, REQ, 'Demo operator', poll=0.02), timeout=60)
        self.assertEqual(j['state'], 'applied')
        seen = [k for k, _ in j['timeline']]
        self.assertEqual(seen, ['check', 'replace', 'verify', 'revalidate', 'publish'])
        self.assertIsNotNone(j['ended'])

    def test_second_submission_while_running_is_refused(self):
        s = FakeSession(delay=0.4)
        j = jobs.start(s, REQ, 'Demo operator')
        with self.assertRaises(jobs.Busy):
            jobs.start(s, REQ, 'Demo operator')
        jobs.wait(j, timeout=20)
        self.assertEqual(s.calls, 1)
        j2 = jobs.wait(jobs.start(s, REQ, 'Demo operator', poll=0.02), timeout=20)   # allowed once terminal
        self.assertEqual(j2['state'], 'applied')

    def test_safety_rejection_and_execution_failure_are_terminal_and_distinct(self):
        import backend_workbench as bw
        r = jobs.wait(jobs.start(FakeSession(exc=bw.BackendError('Stale request document hash; refresh preview')),
                                 REQ, 'Demo operator'), timeout=20)
        self.assertEqual(r['state'], 'rejected')
        self.assertIn('Stale request', r['error'])
        e = jobs.wait(jobs.start(FakeSession(exc=KeyError('boom')), REQ, 'Demo operator'), timeout=20)
        self.assertEqual(e['state'], 'error')
        self.assertIn('Traceback', e['diagnostics'])

    def test_verification_failure_is_rolled_back_and_reported(self):
        j = jobs.wait(jobs.start(FakeSession(outcome='FAILED'), REQ, 'Demo operator', poll=0.02), timeout=20)
        self.assertEqual(j['state'], 'failed')
        self.assertIn('ports_connected', j['error'])
        self.assertTrue(j['result']['head_unchanged'])

    def test_injected_failure_goes_through_the_backend_rollback(self):
        j = jobs.wait(jobs.start(FakeSession(), REQ, 'Demo operator', inject_failure=True), timeout=20)
        self.assertEqual(j['state'], 'failed')
        self.assertIn('failure demonstration', j['error'])
        self.assertIn('before the first edit', j['error'])     # worded for where it is raised, not the legacy app's

    def test_latest_job_is_re_adoptable_and_not_confused_by_id_reuse(self):
        s = FakeSession(delay=0.01)
        j = jobs.wait(jobs.start(s, REQ, 'Demo operator'), timeout=20)
        self.assertIs(jobs.latest(s), j)
        sid = id(s)
        del s
        gc.collect()
        other = FakeSession()
        if id(other) == sid:      # an id reused after collection must not inherit the old job
            self.assertIsNone(jobs.latest(other))
        self.assertIsNone(jobs.latest(FakeSession()))

    def test_worker_never_calls_streamlit_and_progress_has_no_invented_percentages(self):
        src = (ROOT / 'workbench_ui' / 'jobs.py').read_text()
        self.assertNotIn('import streamlit', src)
        from workbench_ui.views import studio
        j = {'stage': 'verify', 'timeline': [('check', 0.0), ('replace', 1.0), ('verify', 30.0)], 'started': 0.0,
             'request': REQ}
        html = studio.progress_html(j, now=75.0)
        self.assertIn('Verifying drawing integrity', html)
        self.assertIn('1 min 15 s elapsed', html)
        self.assertNotRegex(html, r'\d+\s*%')


class StudioPageTest(unittest.TestCase):
    def test_only_manual_operation_remains_and_apply_label(self):
        src = (ROOT / 'workbench_ui' / 'views' / 'studio.py').read_text()
        self.assertNotIn('From validation finding', src)
        self.assertNotIn('Apply 1 request', src)
        self.assertIn("'Apply Correction'", src)
        self.assertIn('Manual Operation', src)

    def test_every_unsuccessful_outcome_offers_a_retry_and_counts_are_per_correction(self):
        src = (ROOT / 'workbench_ui' / 'views' / 'studio.py').read_text()
        self.assertEqual(src.count('st.caption(RETRY)'), 3)       # failed, rejected, execution error
        self.assertIn("in this correction", src)                  # not the cumulative file comparison alone
        self.assertIn('already corrected in this working copy', src)   # blocked before approval, not only at apply


@unittest.skipUnless(DRAWING.exists(), 'customer drawing not available')
class RealCorrectionTest(unittest.TestCase):
    """4300 butterfly -> ball through the real backend in the worker thread (about 2-3 minutes)."""

    def test_4300_butterfly_to_ball_then_repeat_is_refused(self):
        from workbench_ui import adapter as A
        before = sha(DRAWING)
        with mock.patch.dict(os.environ, DEMO_ENV, clear=True):
            s = A.open_session(DRAWING.name, DRAWING.read_bytes(), simulated=True)
            try:
                inst = {i['valve_number']: i for i in s.instances() if i['recognition_status'] == 'classified'
                        and i['valve_number']}
                v = inst['4300']
                self.assertEqual(v['type_id'], 'butterfly')
                self.assertTrue(s.preview(v['instance_id'], 'globe')['eligible'])        # absent type is offered
                self.assertFalse(s.preview(v['instance_id'], 'check')['eligible'])       # reference negative
                pv = s.preview(v['instance_id'], 'ball')
                self.assertTrue(pv['eligible'], pv.get('reason'))
                req = {'instance_id': v['instance_id'], 'target_type': 'ball', 'source_sha256': pv['source_sha256'],
                       'source_type': 'butterfly', 'valve': '4300', 'bbox': v['bbox']}
                j = jobs.start(s, req, 'Demo operator')
                with self.assertRaises(jobs.Busy):
                    jobs.start(s, req, 'Demo operator')
                jobs.wait(j, timeout=900)
                self.assertEqual(j['state'], 'applied', j['error'])
                tx = j['result']
                ver = tx['steps'][0]['change']['verification']
                self.assertTrue(ver['passed'])
                self.assertEqual(ver['tally']['pass'], ver['tally']['total'])
                self.assertTrue(tx['revalidation']['passed'])
                self.assertTrue(tx['original_unchanged'])
                self.assertIn('verify', [k for k, _ in j['timeline']])
                again = jobs.wait(jobs.start(s, req, 'Demo operator'), timeout=300)       # stale / duplicate
                self.assertEqual(again['state'], 'rejected', again['error'])
                self.assertTrue(s.corrected_pdf_bytes().startswith(b'%PDF'))
            finally:
                s.close()
        self.assertEqual(sha(DRAWING), before)


if __name__ == '__main__':
    unittest.main()
