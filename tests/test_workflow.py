"""P2E tests: integrated workflow. Approved findings, transactional vector corrections (sequential and batch),
duplicate and stale protection, rollback on failure, revalidation, change report and audit, page.
Run: python -m unittest tests.test_workflow   (about 6 minutes: every correction is a verified P2D replacement)
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
import approved_fixture_store as AFS  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
PSM = ROOT / 'inputs' / '214THP1-SPINM-PSM-1000-001-7P00.docx'
REV_A = ROOT / 'specs' / 'synthetic' / 'SYN-VSS-001_revA.pdf'
REV_B = ROOT / 'specs' / 'synthetic' / 'SYN-VSS-001_revB.pdf'


def digest(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

# These tests exercise the correction workflow itself, so they enable live correction explicitly for this module
# (the application default is read-only demonstration mode, demo_mode.py; covered by test_demo_mode).
from unittest import mock as _mock  # noqa: E402
_LIVE = _mock.patch.dict('os.environ', {'TENOVA_LIVE_CORRECTION': 'enabled'})
# R2-T1: since Phase 2B-R2 every ownership decision needs an approved template. This module's tests get a
# test-only, in-memory store for their run (tests/approved_fixture_store.py). Test setup only; no assertion changed.
_FIXTURE_STORE = AFS.EnginePatch()


def setUpModule():
    _LIVE.start()
    _FIXTURE_STORE.start()


def tearDownModule():
    _FIXTURE_STORE.stop()
    _LIVE.stop()



@unittest.skipUnless(DRAWING.exists(), 'customer drawing not available')
class WorkflowBase(unittest.TestCase):
    def setUp(self):
        import review as rv
        self.rv = rv
        self.state = {}
        self.sha0 = digest(DRAWING)

    def tearDown(self):
        if self.state.get('ev_workdir'):
            self.state['ev_workdir'].cleanup()
        self.assertEqual(digest(DRAWING), self.sha0, 'original input document modified')

    def load(self, spec=REV_A):
        self.rv.set_inputs(self.state, (DRAWING.name, DRAWING.read_bytes()), (spec.name, spec.read_bytes()),
                           (PSM.name, PSM.read_bytes()) if PSM.exists() else None)
        self.assertTrue(self.rv.analyze(self.state), self.state.get('ev_error'))
        return {f['valve_number']: f['finding_id'] for f in self.state['ev_analysis']['findings'] if f['valve_number']}

    def resolve_4300(self):
        """P3A M-05: 4300's line context is provisional (H-02), so it is REVIEW_REQUIRED and cannot authorise a
        correction. The engineer confirms the line explicitly; the finding is re-evaluated to MISMATCH."""
        rv, s = self.rv, self.state
        f = next(x for x in s['ev_analysis']['findings'] if x['valve_number'] == '4300')
        self.assertEqual(f['status'], 'REVIEW_REQUIRED')
        with self.assertRaises(rv.ReviewError):
            rv.decide(s, f['finding_id'], 'approve', 'QA')
        rv.resolve_line(s, f['finding_id'], 'QA', f['facts']['line']['line'][0], 'line followed on the drawing')
        f = rv.finding(s, f['finding_id'])
        self.assertEqual(f['status'], 'MISMATCH')

    def workfiles(self):
        return sorted(p.name for p in Path(self.state['ev_workdir'].name).iterdir())


class GuardsTest(WorkflowBase):
    def test_guards(self):
        rv, s = self.rv, self.state
        v = self.load()
        with self.assertRaises(rv.ReviewError):
            rv.revalidate(s)                                        # nothing applied yet
        self.resolve_4300()
        rv.decide(s, v['4300'], 'approve', 'QA')
        rv.decide(s, v['4307'], 'reject', 'QA')
        # P3A M-05 (expectation corrected): a REVIEW_REQUIRED finding is acknowledged, never approved as a correction
        # (formerly 4083 'approve' with no correction; 4083's number is now conflicting, so 4302 is used)
        rv.decide(s, v['4302'], 'acknowledge', 'QA')
        self.assertEqual(s['ev_decisions'][v['4302']]['correction'], 'none')
        self.assertEqual([d['finding_id'] for d in rv.pending_corrections(s)], [v['4300']])
        cases = [dict(fids=[v['4300']], confirm=False, reviewer='QA'),        # no confirmation
                 dict(fids=[v['4300']], confirm=True, reviewer=' '),          # no reviewer
                 dict(fids=[], confirm=True, reviewer='QA'),                  # nothing selected
                 dict(fids=[v['4307']], confirm=True, reviewer='QA'),         # rejected
                 dict(fids=[v['4305']], confirm=True, reviewer='QA'),         # not decided
                 dict(fids=[v['4302']], confirm=True, reviewer='QA'),         # acknowledged, nothing authorised
                 dict(fids=[v['4300'], v['4300']], confirm=True, reviewer='QA')]   # duplicate in one request
        for kw in cases:
            with self.subTest(kw=kw), self.assertRaises(rv.ReviewError):
                rv.apply_corrections(s, kw['fids'], confirm=kw['confirm'], reviewer=kw['reviewer'])
        # working copy tampered with outside the workflow: refused before any edit
        d, _, _ = rv.paths(s)
        orig = d.read_bytes()
        d.write_bytes(orig + b'\n%tampered\n')
        with self.assertRaises(rv.ReviewError):
            rv.apply_corrections(s, [v['4300']], confirm=True, reviewer='QA')
        d.write_bytes(orig)
        # stale: decisions belong to another analysis
        s['ev_decisions'][v['4300']] = {**s['ev_decisions'][v['4300']], 'analysis_id': 'other'}
        with self.assertRaises(rv.ReviewError):
            rv.apply_corrections(s, [v['4300']], confirm=True, reviewer='QA')
        self.assertFalse(rv.corrections(s)['applied'])
        self.assertFalse([n for n in self.workfiles() if n.startswith(('corrected', 'tx_'))])
        # a changed specification discards decisions and corrections
        self.load(REV_B)
        self.assertEqual(rv.pending_corrections(s), [])
        self.assertIsNone(rv.corrections(s)['head'])


class TransactionTest(WorkflowBase):
    def test_sequential_batch_duplicate_revalidate_report(self):
        rv, s = self.rv, self.state
        v = self.load()
        self.resolve_4300()
        rv.decide(s, v['4300'], 'approve', 'QA')
        rv.decide(s, v['4307'], 'approve', 'QA')
        rv.decide(s, v['4305'], 'approve', 'QA', 'process engineer: isolation duty', resolved_type='gate')
        rv.decide(s, v['1179'], 'reject', 'QA', 'duty not known')
        r1 = rv.apply_corrections(s, [v['4300']], confirm=True, reviewer='QA')          # sequential step
        self.assertEqual(r1['status'], 'APPLIED')
        head1 = rv.corrections(s)['head_sha256']
        r2 = rv.apply_corrections(s, [v['4307'], v['4305']], confirm=True, reviewer='QA')   # batch on top
        self.assertEqual(r2['status'], 'APPLIED')
        self.assertEqual(r2['base_sha256'], head1)
        self.assertEqual(r2['steps'][0]['input_sha256'], head1)
        self.assertEqual(r2['steps'][1]['input_sha256'], r2['steps'][0]['output_sha256'])
        c = rv.corrections(s)
        self.assertEqual([(x['valve_number'], x['from'], x['to']) for x in c['applied']],
                         [('4300', 'butterfly', 'ball'), ('4307', 'butterfly', 'gate'), ('4305', 'butterfly', 'gate')])
        self.assertTrue(all(x['checks_passed'] == x['checks_total'] for x in c['applied']))
        self.assertTrue(r2['original_unchanged'])
        self.assertEqual(digest(rv.paths(s)[0]), s['ev_inputs']['drawing']['sha256'])
        self.assertNotIn('tx_1', self.workfiles())
        with self.assertRaises(rv.ReviewError):                                          # duplicate correction
            rv.apply_corrections(s, [v['4300']], confirm=True, reviewer='QA')
        self.assertEqual(rv.pending_corrections(s), [])

        pdf = rv.corrected_pdf_bytes(s)
        with fitz.open(stream=pdf, filetype='pdf') as doc:
            self.assertIn('DEMO ONLY', doc.metadata['title'])
            self.assertEqual(len(doc[0].search_for('DEMO ONLY')), 1)                     # stamped once

        rev = rv.revalidate(s)
        self.assertTrue(rev['passed'], [r for r in rev['rows'] if not r['as_expected']])
        # M-03: complete revised findings are persisted and compared fact by fact, distinct from the original
        self.assertEqual(len(rev['revised_findings']), len(s['ev_analysis']['findings']))
        self.assertEqual(rev['document_described'], 'corrected copy (revised findings)')
        for k in ('line', 'line_certainty', 'fluid', 'piping_class', 'governing_rules', 'required_type',
                  'valve_number_certainty', 'psm_status'):
            self.assertIn(k, rev['compared_facts'])
        self.assertEqual(rev['resolutions_lost'], [])
        # M-03 regression: same status and symbol type but a different line / governing rule / PSM result or
        # certainty is no longer "as expected" (simulated by altering the recorded original findings)
        orig = s['ev_analysis']['findings']
        changed = {v['1179']: lambda f: {**f, 'psm': {**(f.get('psm') or {}), 'status': 'COMPLIANT'}},
                   v['4307']: lambda f: {**f, 'governing_rules': ['SYN-R99']},
                   v['4302']: lambda f: {**f, 'facts': {**f['facts'], 'line': {**f['facts']['line'],
                                                                               'line': ('QCW-1"-X', 'certain')}}}}
        s['ev_analysis']['findings'] = [changed[f['finding_id']](f) if f['finding_id'] in changed else f for f in orig]
        rev2 = rv.revalidate(s)
        self.assertFalse(rev2['passed'])
        self.assertEqual(sorted(rev2['unexpected']), sorted(changed))
        r = {x['finding_id']: x for x in rev2['rows']}
        self.assertIn('psm_status', r[v['1179']]['changed_facts'])
        self.assertIn('governing_rules', r[v['4307']]['changed_facts'])
        self.assertIn('line', r[v['4302']]['changed_facts'])
        self.assertEqual(r[v['4302']]['before'], r[v['4302']]['after'])               # status alone would hide it
        s['ev_analysis']['findings'] = orig
        rev = rv.revalidate(s)
        self.assertTrue(rev['passed'])
        rows = {r['valve_number']: r for r in rev['rows'] if r['valve_number']}
        self.assertEqual((rows['4300']['after'], rows['4300']['symbol_after']), ('COMPLIANT', 'ball'))
        self.assertEqual((rows['4307']['after'], rows['4307']['symbol_after']), ('COMPLIANT', 'gate'))
        # the specification conflict persists; the symbol now has the engineer-resolved type
        self.assertEqual((rows['4305']['after'], rows['4305']['symbol_after']), ('CONFLICTING_RULES', 'gate'))
        self.assertEqual(rows['4300']['code_consistency_after'], 'inconsistent')         # valve code NOT updated
        self.assertEqual(rows['4302']['after'], rows['4302']['before'])
        self.assertEqual(rev['summary_after']['MISMATCH'], 0)

        rep = json.loads(rv.change_report_json(s))
        self.assertTrue(rep['original_drawing_unchanged'])
        self.assertEqual(len(rep['corrections']), 3)
        self.assertIn('NOT an updated native Autodesk', rep['output_notice'])
        self.assertIn('NOT updated', rep['output_notice'])
        events = [e['event'] for e in rep['audit']]
        for e in ('inputs_loaded', 'analysis', 'line_resolved', 'decision', 'correction_started', 'correction_applied',
                  'revalidation'):
            self.assertIn(e, events)
        self.assertEqual(rep['revalidation']['corrected_sha256'], rep['corrected_pdf_sha256'])
        full = json.loads(rv.report_json(s))
        self.assertEqual(len(full['corrections']), 3)

    def test_failure_rolls_back_whole_transaction(self):
        """Step 1 verifies, step 2 fails verification: nothing is applied and no output is kept."""
        rv, s = self.rv, self.state
        v = self.load()
        self.resolve_4300()
        rv.decide(s, v['4300'], 'approve', 'QA')
        rv.decide(s, v['4307'], 'approve', 'QA')
        from replacement import apply as ap
        from replacement.vector_replace import ReplacementError
        real, calls = ap.apply_vector, []

        def flaky(*a, **kw):
            calls.append(a[0])
            if len(calls) == 2:
                err = ReplacementError('Vector replacement failed verification: injected test failure')
                err.verification = {'checks': [{'check': 'injected', 'passed': False}]}
                raise err
            return real(*a, **kw)
        with mock.patch.object(ap, 'apply_vector', flaky):
            r = rv.apply_corrections(s, [v['4300'], v['4307']], confirm=True, reviewer='QA')
        self.assertEqual(r['status'], 'FAILED_NO_CHANGES')
        self.assertEqual(r['outcomes'], {v['4300']: 'verified in this transaction, rolled back',
                                         v['4307']: 'refused or failed verification'})
        self.assertEqual(r['failure']['failed_checks'], ['injected'])
        self.assertTrue(r['head_unchanged'])
        c = rv.corrections(s)
        self.assertEqual((c['applied'], c['head']), ([], None))
        self.assertFalse([n for n in self.workfiles() if n.startswith(('corrected', 'tx_'))])
        self.assertEqual(len(rv.pending_corrections(s)), 2)                           # still pending, not lost
        self.assertIn('correction_failed', [e['event'] for e in s['ev_audit']])
        with self.assertRaises(rv.ReviewError):
            rv.corrected_pdf_bytes(s)
        # a real refusal (symbol not re-detected as the reviewed type) is also a failed transaction, not success
        f = rv.finding(s, v['4300'])
        s['ev_analysis']['findings'] = [dict(x, symbol_type='gate') if x['finding_id'] == v['4300'] else x
                                        for x in s['ev_analysis']['findings']]
        r = rv.apply_corrections(s, [v['4300']], confirm=True, reviewer='QA')
        self.assertEqual(r['status'], 'FAILED_NO_CHANGES')
        self.assertIn('Stale or ambiguous detection', r['failure']['error'])
        self.assertEqual(rv.corrections(s)['applied'], [])
        self.assertEqual(f['symbol_type'], 'butterfly')


class TransactionRobustnessTest(WorkflowBase):
    """Review section 7: any failure inside a transaction (not only a refused replacement) leaves no output, no
    ledger entry and an audit record. The replacement itself is simulated here; real replacements are covered by
    TransactionTest."""

    def prepare(self):
        rv, s = self.rv, self.state
        v = self.load()
        self.resolve_4300()
        rv.decide(s, v['4300'], 'approve', 'QA')
        rv.decide(s, v['4307'], 'approve', 'QA')
        return v

    @staticmethod
    def fake(record=None, wrong_hash=False):
        import hashlib

        def apply_vector(src, spec, rep, out, confirm=False):
            data = Path(src).read_bytes() + b'\n%step\n'
            Path(out).write_bytes(data)
            digest_ = hashlib.sha256(data + (b'x' if wrong_hash else b'')).hexdigest()
            return record if record is not None else {
                'from': 'butterfly', 'to': 'ball', 'output_sha256': digest_, 'time': 0,
                'edit': {'layer': 'L', 'ocg_xref': 1, 'replacement_source': {'kind': 'legend'}, 'ownership': {}},
                'verification': {'tally': {'pass': 1, 'inconclusive': 0, 'total': 1}, 'checks': []}}
        return apply_vector

    def assert_nothing_applied(self, r):
        rv, s = self.rv, self.state
        self.assertEqual(r['status'], 'FAILED_NO_CHANGES')
        self.assertTrue(r['head_unchanged'])
        c = rv.corrections(s)
        self.assertEqual((c['applied'], c['head']), ([], None))
        self.assertFalse([n for n in self.workfiles() if n.startswith(('corrected', 'tx_', '.pending'))])
        self.assertEqual(s['ev_audit'][-1]['event'], 'correction_failed')
        self.assertEqual(len(rv.pending_corrections(s)), 2)

    def test_failures_anywhere_in_the_transaction_roll_back(self):
        from replacement import apply as ap
        rv, s = self.rv, self.state
        v = self.prepare()
        fids = [v['4300'], v['4307']]

        def bad_progress(i, n, fid):
            if i == 1:
                raise RuntimeError('progress display failed')
        with mock.patch.object(ap, 'apply_vector', self.fake()):
            r = rv.apply_corrections(s, fids, confirm=True, reviewer='QA', progress=bad_progress)
        self.assert_nothing_applied(r)
        self.assertIn('progress display failed', r['failure']['error'])
        with mock.patch.object(ap, 'apply_vector', self.fake(record={'from': 'butterfly'})):   # malformed record
            r = rv.apply_corrections(s, fids, confirm=True, reviewer='QA')
        self.assert_nothing_applied(r)
        self.assertEqual(r['failure']['finding_id'], v['4300'])
        with mock.patch.object(ap, 'apply_vector', self.fake(wrong_hash=True)):   # output != its record
            r = rv.apply_corrections(s, fids, confirm=True, reviewer='QA')
        self.assert_nothing_applied(r)
        self.assertIn('does not match', r['failure']['error'])
        import review
        with mock.patch.object(ap, 'apply_vector', self.fake()), \
                mock.patch.object(review.shutil, 'copyfile', side_effect=OSError('disk full')):   # publication
            r = rv.apply_corrections(s, fids, confirm=True, reviewer='QA')
        self.assert_nothing_applied(r)
        self.assertEqual(r['failure']['stage'], 'publication')
        self.assertEqual(r['outcomes'], {f: 'verified in this transaction, rolled back' for f in fids})
        # the same request then succeeds and is recorded once
        with mock.patch.object(ap, 'apply_vector', self.fake()):
            r = rv.apply_corrections(s, fids, confirm=True, reviewer='QA')
        self.assertEqual(r['status'], 'APPLIED')
        self.assertEqual(len(rv.corrections(s)['applied']), 2)
        self.assertEqual(digest(rv.current_pdf(s)), rv.corrections(s)['head_sha256'])
        self.assertFalse([n for n in self.workfiles() if n.startswith(('tx_', '.pending'))])


@unittest.skipUnless(DRAWING.exists(), 'customer drawing not available')
class PageTest(unittest.TestCase):
    def test_page_approve_apply_revalidate_download(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / 'pages' / '1_Engineering_validation.py'), default_timeout=400)
        at.run()
        at.file_uploader(key='ev_up_drawing').set_value((DRAWING.name, DRAWING.read_bytes(), 'application/pdf'))
        at.file_uploader(key='ev_up_spec').set_value((REV_A.name, REV_A.read_bytes(), 'application/pdf'))
        at.run()
        next(b for b in at.button if b.label == 'Run validation').click()
        at.run()
        try:
            self.assertFalse(at.exception)
            first = at.session_state['ev_analysis']
            # P3A safety gate: the first finding shown by default is REVIEW_REQUIRED and offers no correction
            fid0 = __import__('review').rows(at.session_state, ['MISMATCH', 'CONFLICTING_RULES', 'REVIEW_REQUIRED'])[0]
            if next(x for x in first['findings'] if x['finding_id'] == fid0['Finding'])['status'] == 'REVIEW_REQUIRED':
                self.assertFalse(any(b.label == 'Authorise correction' for b in at.button))
                self.assertTrue(any(b.label == 'Acknowledge' for b in at.button))
            at.multiselect(key='ev_filter').set_value(['MISMATCH'])
            at.run()
            fid = __import__('review').rows(at.session_state, ['MISMATCH'])[0]['Finding']
            f = next(x for x in first['findings'] if x['finding_id'] == fid)
            self.assertEqual(f['status'], 'MISMATCH')                      # first row shown is a mismatch
            at.text_input(key=f'ev_who_{fid}').set_value('QA')
            at.run()
            next(b for b in at.button if b.label == 'Authorise correction').click()
            at.run()
            self.assertIn(fid, at.session_state['ev_decisions'])
            self.assertTrue(any(b.label.startswith('Apply 1 correction') and b.disabled for b in at.button))
            at.text_input(key='ev_apply_who').set_value('QA')
            at.checkbox(key='ev_apply_ok').check()
            at.run()
            next(b for b in at.button if b.label.startswith('Apply 1 correction')).click()
            at.run()
            self.assertFalse(at.exception)
            self.assertTrue(any('applied and verified' in m.value for m in at.success))
            next(b for b in at.button if b.label == 'Revalidate corrected PDF').click()
            at.run()
            self.assertFalse(at.exception)
            self.assertTrue(any('Revalidation as expected' in m.value for m in at.success))
            self.assertTrue(at.session_state['ev_revalidation']['passed'])
        finally:
            at.session_state['ev_workdir'].cleanup()


if __name__ == '__main__':
    unittest.main()
