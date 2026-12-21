"""Phase P1 verification: review-workbench state, approval workflow and UI smoke tests.

Runs the real engine on the supplied PSO-3005 drawing and demo specification
(no mocked recognition). Run: python -m unittest discover -s tests -v
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fitz  # noqa: E402

import engine  # noqa: E402
import workbench as wb  # noqa: E402
from create_spec import make_spec  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
SPEC = ROOT / 'demo_customer_spec.pdf'
REFERENCE = ROOT / 'tested_report.json'
HAVE_INPUTS = DRAWING.exists() and SPEC.exists() and shutil.which('tesseract')
needs_inputs = unittest.skipUnless(HAVE_INPUTS, 'PSO-3005 drawing, demo spec and tesseract required')


def spec_bytes(valve_id='4300', required='Ball valve'):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / 'spec.pdf'
        make_spec(p, valve_id, required)
        return p.read_bytes()

# These tests exercise the correction workflow itself, so they enable live correction explicitly for this module
# (the application default is read-only demonstration mode, demo_mode.py; covered by test_demo_mode).
from unittest import mock as _mock  # noqa: E402
_LIVE = _mock.patch.dict('os.environ', {'TENOVA_LIVE_CORRECTION': 'enabled'})


def setUpModule():
    _LIVE.start()


def tearDownModule():
    _LIVE.stop()



class Base(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.originals = {p: engine.digest(p) for p in (DRAWING, SPEC)}

    def tearDown(self):
        wd = self.state.get('workdir')
        if wd:
            wd.cleanup()
        for p, h in self.originals.items():  # repository inputs must never change
            self.assertEqual(engine.digest(p), h, f'{p.name} was modified')

    def load(self, spec=None, drawing=None):
        return wb.set_inputs(self.state, ('214THP1-DOINA-PSO-3005-001-02.pdf', drawing or DRAWING.read_bytes()),
                             ('spec.pdf', spec or SPEC.read_bytes()))

    def validated(self, **kw):
        self.load(**kw)
        self.assertTrue(wb.run_validation(self.state), self.state.get('error'))
        return self.state['report']


@needs_inputs
class TestBaselinePreserved(Base):
    def test_six_candidates_five_ids_unique_4300_mismatch(self):
        r = self.validated()
        ref = json.loads(REFERENCE.read_text())
        self.assertEqual(len(r['candidates']), 6)
        self.assertEqual(sum(bool(c['valve_number']) for c in r['candidates']), 5)
        self.assertEqual([(c['id'], c['valve_number'], c['bbox']) for c in r['candidates']],
                         [(c['id'], c['valve_number'], c['bbox']) for c in ref['candidates']])
        self.assertEqual(r['finding'], ref['finding'])
        self.assertEqual(wb.target(self.state)['valve_number'], '4300')
        self.assertEqual(wb.metrics(self.state), {'candidates': 6, 'ids_read': 5, 'uncertain': 1, 'mismatches': 1,
                                                  'open': 1, 'rejected': 0, 'resolved': 0})

    def test_raw_ocr_preserved_and_unread_not_normalised(self):
        r = self.validated()
        unread = [c for c in r['candidates'] if c['valve_number'] is None]
        self.assertEqual(len(unread), 1)
        self.assertTrue(unread[0]['raw_ocr'])  # raw text kept verbatim
        row = next(x for x in wb.classify(self.state) if x['id'] == unread[0]['id'])
        self.assertEqual((row['Valve no.'], row['style']), ('(unread)', 'ambiguous'))

    def test_spec_evidence_located_in_document(self):
        r = self.validated()
        ev = wb.spec_evidence(wb.paths(self.state)[1], r['rule'])
        self.assertTrue(ev['section_heading'].startswith('4.2 '))
        self.assertTrue(ev['section_consistent'])
        self.assertTrue(ev['png'].startswith(b'\x89PNG'))


@needs_inputs
class TestApprovalWorkflow(Base):
    def test_approval_without_confirmation_refused(self):
        self.validated()
        for confirmed in (False, None, 'yes'):
            with self.assertRaises(wb.WorkflowError):
                wb.approve(self.state, confirmed)
        self.assertFalse(wb.paths(self.state)[2].exists())
        self.assertEqual(wb.finding_state(self.state), 'open')

    def test_approve_generates_verified_demo_copy_and_preserves_original(self):
        r = self.validated()
        dp, _, op = wb.paths(self.state)
        change = wb.approve(self.state, True, 'QA')
        self.assertEqual(change['changed_pixels_before_stamp_2x'], 278)
        self.assertTrue(op.exists())
        self.assertEqual(engine.digest(dp), r['source_sha256'])
        self.assertTrue(self.state['integrity']['passed'], self.state['integrity'])
        self.assertEqual(wb.finding_state(self.state), 'resolved')
        m = wb.metrics(self.state)
        self.assertEqual((m['open'], m['resolved'], m['mismatches']), (0, 1, 1))
        with fitz.open(op) as doc:
            self.assertIn('DEMO ONLY', doc.metadata['title'])
            self.assertTrue(doc[0].search_for('DEMO ONLY'))
        log = self.state['change_log']
        self.assertIn('DEMO ONLY', log['notice'])
        self.assertEqual(log['decision']['reviewer'], 'QA')
        self.assertIn('engineer-confirmed', log['pipeline_association'])
        self.assertIn('DEMO ONLY', wb.recognition_report(self.state)['notice'])

    def test_duplicate_approval_refused(self):
        self.validated()
        wb.approve(self.state, True)
        sha = engine.digest(wb.paths(self.state)[2])
        with self.assertRaises(wb.WorkflowError):
            wb.approve(self.state, True)
        with self.assertRaises(wb.WorkflowError):
            wb.reject(self.state)
        self.assertEqual(engine.digest(wb.paths(self.state)[2]), sha)

    def test_reject_does_not_modify_drawing(self):
        r = self.validated()
        dp, _, op = wb.paths(self.state)
        wb.reject(self.state, 'QA', 'association not confirmed')
        self.assertFalse(op.exists())
        self.assertEqual(engine.digest(dp), r['source_sha256'])
        self.assertTrue(self.state['integrity']['passed'])
        self.assertEqual(wb.finding_state(self.state), 'rejected')
        self.assertEqual(wb.metrics(self.state)['rejected'], 1)
        with self.assertRaises(wb.WorkflowError):
            wb.approve(self.state, True)
        self.assertFalse(op.exists())

    def test_rerun_validation_resets_decision_and_output(self):
        self.validated()
        wb.approve(self.state, True)
        run = self.state['run_id']
        self.assertTrue(wb.run_validation(self.state))
        self.assertFalse(wb.paths(self.state)[2].exists())
        for k in ('decision', 'change', 'integrity', 'change_log'):
            self.assertNotIn(k, self.state)
        self.assertEqual(wb.finding_state(self.state), 'open')
        self.assertGreater(self.state['run_id'], run)  # confirmation widget keys reset


@needs_inputs
class TestInputChanges(Base):
    def test_changed_spec_invalidates_approval_and_output(self):
        self.validated()
        wb.approve(self.state, True)
        op = wb.paths(self.state)[2]
        self.assertEqual(self.load(spec=spec_bytes(required='Butterfly valve')), 'reset')
        self.assertFalse(op.exists())
        for k in ('report', 'decision', 'change', 'integrity', 'change_log'):
            self.assertNotIn(k, self.state)
        self.assertTrue(wb.run_validation(self.state))
        self.assertEqual(wb.finding_state(self.state), 'match')  # butterfly required: no replacement
        self.assertEqual(wb.metrics(self.state)['open'], 0)
        with self.assertRaises(wb.WorkflowError):
            wb.approve(self.state, True)

    def test_removed_input_clears_results(self):
        self.validated()
        self.assertEqual(wb.set_inputs(self.state, None, ('spec.pdf', SPEC.read_bytes())), 'cleared')
        self.assertNotIn('report', self.state)
        self.assertEqual(wb.stages(self.state)['Documents'], 'active')

    def test_same_documents_keep_results(self):
        self.validated()
        self.assertEqual(self.load(), 'unchanged')
        self.assertIn('report', self.state)

    def test_document_tampered_after_validation_refused(self):
        self.validated()
        dp, _, op = wb.paths(self.state)
        dp.write_bytes(dp.read_bytes() + b'\n%tamper\n')
        with self.assertRaises(wb.WorkflowError):
            wb.approve(self.state, True)
        self.assertFalse(op.exists())

    def test_missing_valve_number_needs_review(self):
        self.validated(spec=spec_bytes(valve_id='9999'))
        self.assertEqual(wb.finding_state(self.state), 'unresolved')
        self.assertEqual(wb.stages(self.state)['Review'], 'attention')
        self.assertEqual(wb.metrics(self.state)['open'], 1)
        with self.assertRaises(wb.WorkflowError):
            wb.approve(self.state, True)

    def test_invalid_spec_reports_error(self):
        self.load(spec=DRAWING.read_bytes())  # a drawing is not a specification
        self.assertFalse(wb.run_validation(self.state))
        self.assertIn('ValueError', self.state['error'])
        self.assertEqual(wb.stages(self.state)['Recognition'], 'error')


class TestClassificationRules(unittest.TestCase):
    """Status rules on engine-shaped results (duplicates cannot be produced from the supplied drawing)."""

    def cand(self, i, number):
        return {'id': f'p1-v{i:03d}', 'page': 0, 'bbox': [0, 0, 1, 1], 'center': [.5, .5], 'type': 'butterfly',
                'orientation': 'horizontal', 'method': 'calibrated vector signature', 'valve_number': number,
                'raw_ocr': str(number), 'recognition_status': 'candidate',
                'association_status': 'requires_engineer_confirmation'}

    def test_duplicate_ids_are_ambiguous_and_unresolved(self):
        cands = [self.cand(1, '4300'), self.cand(2, '4300'), self.cand(3, '4078')]
        rule = {'valve_number': '4300', 'required_type': 'ball'}
        state = {'report': {'candidates': cands, 'rule': rule, 'finding': engine.validate(cands, rule)}}
        self.assertEqual(wb.finding_state(state), 'unresolved')
        styles = [r['style'] for r in wb.classify(state)]
        self.assertEqual(styles, ['ambiguous', 'ambiguous', 'recognized'])
        self.assertEqual(wb.metrics(state)['uncertain'], 2)


@needs_inputs
class TestDisplayIsReadOnly(Base):
    def test_overlay_and_preview_do_not_modify_document(self):
        self.validated()
        dp = wb.paths(self.state)[0]
        before = engine.digest(dp)
        c = wb.target(self.state)
        png = wb.render_png(dp, 0, [(c['bbox'], '#C0392B', '4300', True)], None, .5)
        prev = wb.render_preview(dp, c, wb.region(c), 4)
        self.assertTrue(png.startswith(b'\x89PNG') and prev.startswith(b'\x89PNG'))
        self.assertEqual(engine.digest(dp), before)
        self.assertFalse(wb.paths(self.state)[2].exists())


@needs_inputs
class TestStreamlitApp(unittest.TestCase):
    """Drives app.py through Streamlit's AppTest with real uploads."""

    def app(self, spec=None):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=120)
        at.run()
        self.assertFalse(at.exception)
        at.file_uploader(key='up_drawing').set_value((DRAWING.name, DRAWING.read_bytes(), 'application/pdf'))
        at.file_uploader(key='up_spec').set_value(('spec.pdf', spec or SPEC.read_bytes(), 'application/pdf'))
        at.run()
        next(b for b in at.button if b.label.startswith('Run recognition')).click()
        at.run()
        self.assertFalse(at.exception)
        return at

    def tearDown(self):
        at = getattr(self, 'at', None)
        if at is not None and 'workdir' in at.session_state:
            at.session_state['workdir'].cleanup()

    def metric_values(self, at):
        return {m.label: m.value for m in at.metric}

    def approve_button(self, at):
        return next(b for b in at.button if b.label.startswith('Approve'))

    def test_review_and_approve_flow(self):
        at = self.at = self.app()
        self.assertEqual(self.metric_values(at)['Valve candidates'], '6')
        self.assertEqual(self.metric_values(at)['IDs read (OCR)'], '5 / 6')
        self.assertEqual(at.selectbox(key='focus_id').value, 'p1-v006')  # valve 4300 focused by default
        self.assertTrue(self.approve_button(at).disabled)
        next(c for c in at.checkbox if c.key.startswith('confirm_')).check()
        at.run()
        self.assertFalse(self.approve_button(at).disabled)
        self.approve_button(at).click()
        at.run()
        self.assertFalse(at.exception)
        self.assertFalse(at.error)
        m = self.metric_values(at)
        self.assertEqual((m['Open findings'], m['Resolved']), ('0', '1'))
        self.assertEqual([b.label for b in at.get('download_button')],
                         ['Corrected PDF', 'Change log', 'Recognition report'])

    def test_reject_flow_keeps_drawing(self):
        at = self.at = self.app()
        next(b for b in at.button if b.label == 'Reject').click()
        at.run()
        self.assertFalse(at.exception)
        m = self.metric_values(at)
        self.assertEqual((m['Rejected'], m['Resolved'], m['Open findings']), ('1', '0', '0'))
        self.assertFalse(wb.paths(at.session_state)[2].exists())
        self.assertNotIn('Corrected PDF', [b.label for b in at.get('download_button')])

    def test_selecting_another_valve_updates_finding_panel(self):
        at = self.at = self.app()
        at.selectbox(key='focus_id').set_value('p1-v002')
        at.run()
        self.assertFalse(at.exception)
        self.assertTrue(any('4300' in b.label for b in at.button if b.label.startswith('Go to finding')))
        self.assertFalse([b for b in at.button if b.label.startswith('Approve')])

    def test_changed_spec_in_ui_discards_results(self):
        at = self.at = self.app()
        at.file_uploader(key='up_spec').set_value(('spec2.pdf', spec_bytes(required='Butterfly valve'),
                                                   'application/pdf'))
        at.run()
        self.assertFalse(at.exception)
        self.assertNotIn('report', at.session_state)
        self.assertTrue(any('discarded' in w.value for w in at.warning))


if __name__ == '__main__':
    unittest.main()
