"""Read-only demonstration mode (P3A demo safety gate).

Live correction is disabled unless TENOVA_LIVE_CORRECTION=enabled. Every workflow that writes a corrected PDF must
refuse in the backend (not only hide a button), both pages must say which mode they are in, and uncertain findings
must be labelled as uncertain.
Run: python -m unittest tests.test_demo_mode   (about 2 minutes: two Streamlit page runs on the real drawing)
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import demo_mode  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
SPEC = ROOT / 'demo_customer_spec.pdf'
REV_A = ROOT / 'specs' / 'synthetic' / 'SYN-VSS-001_revA.pdf'
READ_ONLY = {k: v for k, v in os.environ.items() if k != demo_mode.ENV}


class GateTest(unittest.TestCase):
    def test_default_is_read_only_and_only_exact_value_enables(self):
        with mock.patch.dict(os.environ, READ_ONLY, clear=True):
            self.assertFalse(demo_mode.live_correction_enabled())
            self.assertIn('READ-ONLY', demo_mode.mode_label())
        for value in ('1', 'true', 'yes', 'Enabled', ' enabled'):
            with self.subTest(value=value), mock.patch.dict(os.environ, {demo_mode.ENV: value}):
                self.assertFalse(demo_mode.live_correction_enabled())
        with mock.patch.dict(os.environ, {demo_mode.ENV: 'enabled'}):
            self.assertTrue(demo_mode.live_correction_enabled())
            self.assertIn('not independently re-verified', demo_mode.mode_label())

    def test_backends_refuse_before_any_work(self):
        """The refusal comes first: even a state that would otherwise be accepted produces nothing."""
        import review as rv
        import workbench as wb
        with mock.patch.dict(os.environ, READ_ONLY, clear=True), \
                mock.patch('replacement.apply.apply_vector', side_effect=AssertionError('must not be called')), \
                mock.patch.object(wb.engine, 'apply', side_effect=AssertionError('must not be called')):
            with self.assertRaises(wb.WorkflowError) as cm:
                wb.approve({}, True, 'QA')
            self.assertIn('READ-ONLY', str(cm.exception))
            with self.assertRaises(rv.ReviewError) as cm:
                rv.apply_corrections({}, ['F-x'], confirm=True, reviewer='QA')
            self.assertIn('READ-ONLY', str(cm.exception))


class CommandLineTest(unittest.TestCase):
    def test_engine_cli_approve_refused_in_read_only_mode(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'corrected.pdf'
            r = subprocess.run([sys.executable, str(ROOT / 'engine.py'), str(DRAWING), str(SPEC), '--approve',
                                '--output', str(out), '--report', str(Path(tmp) / 'report.json')],
                               cwd=tmp, env=READ_ONLY, capture_output=True, text=True, timeout=120)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('READ-ONLY', r.stderr)
            self.assertFalse(out.exists())


@unittest.skipUnless(DRAWING.exists() and SPEC.exists() and REV_A.exists(), 'inputs not available')
class ReadOnlyPagesTest(unittest.TestCase):
    def test_validation_page_read_only(self):
        """Findings, uncertainty, resolution and authorisation work; nothing can be applied."""
        from streamlit.testing.v1 import AppTest
        import review as rv
        with mock.patch.dict(os.environ, READ_ONLY, clear=True):
            at = AppTest.from_file(str(ROOT / 'pages' / '1_Engineering_validation.py'), default_timeout=400)
            at.run()
            at.file_uploader(key='ev_up_drawing').set_value((DRAWING.name, DRAWING.read_bytes(), 'application/pdf'))
            at.file_uploader(key='ev_up_spec').set_value((REV_A.name, REV_A.read_bytes(), 'application/pdf'))
            at.run()
            next(b for b in at.button if b.label == 'Run validation').click()
            at.run()
            try:
                self.assertFalse(at.exception)
                self.assertTrue(any('READ-ONLY DEMONSTRATION MODE' in m.value for m in at.markdown))
                S = at.session_state
                rows = rv.rows(S, ['REVIEW_REQUIRED'])
                self.assertTrue(rows and all(r['Result basis'].startswith('UNCERTAIN') for r in rows))
                self.assertTrue(all(r['Result basis'].startswith('authoritative')
                                    for r in rv.rows(S, ['MISMATCH', 'COMPLIANT', 'CONFLICTING_RULES'])))
                # the engineer resolves 4300's line and authorises the correction: recorded, never applied
                f = next(x for x in S['ev_analysis']['findings'] if x['valve_number'] == '4300')
                rv.resolve_line(S, f['finding_id'], 'QA', f['facts']['line']['line'][0], 'followed on drawing')
                f = rv.finding(S, f['finding_id'])
                self.assertEqual(f['status'], 'MISMATCH')
                rv.decide(S, f['finding_id'], 'approve', 'QA')
                at.run()
                self.assertFalse(at.exception)
                self.assertFalse([b for b in at.button if b.label.startswith('Apply')])
                self.assertTrue(any('READ-ONLY' in w.value for w in at.warning))
                with self.assertRaises(rv.ReviewError):
                    rv.apply_corrections(S, [f['finding_id']], confirm=True, reviewer='QA')
                self.assertIsNone(rv.corrections(S)['head'])
                self.assertFalse([p for p in Path(S['ev_workdir'].name).iterdir()
                                  if p.name.startswith(('corrected', 'tx_'))])
            finally:
                at.session_state['ev_workdir'].cleanup()

    def test_main_page_read_only(self):
        from streamlit.testing.v1 import AppTest
        import workbench as wb
        with mock.patch.dict(os.environ, READ_ONLY, clear=True):
            at = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=120)
            at.run()
            at.file_uploader(key='up_drawing').set_value((DRAWING.name, DRAWING.read_bytes(), 'application/pdf'))
            at.file_uploader(key='up_spec').set_value(('spec.pdf', SPEC.read_bytes(), 'application/pdf'))
            at.run()
            next(b for b in at.button if b.label.startswith('Run recognition')).click()
            at.run()
            try:
                self.assertFalse(at.exception)
                self.assertTrue(any('READ-ONLY DEMONSTRATION MODE' in m.value for m in at.markdown))
                next(c for c in at.checkbox if c.key.startswith('confirm_')).check()
                at.run()
                self.assertFalse([b for b in at.button if b.label.startswith('Approve')])
                self.assertTrue(any('READ-ONLY' in w.value for w in at.warning))
                with self.assertRaises(wb.WorkflowError):
                    wb.approve(at.session_state, True, 'QA')
                self.assertFalse(wb.paths(at.session_state)[2].exists())
                self.assertNotIn('Corrected PDF', [b.label for b in at.get('download_button')])
            finally:
                if 'workdir' in at.session_state:
                    at.session_state['workdir'].cleanup()


if __name__ == '__main__':
    unittest.main()
