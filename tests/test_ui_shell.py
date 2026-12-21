"""UI workbench (feature/demo-workbench-ui): page loading, read-only presentation, benchmark display, layer view.

Fast checks only; the full page workflows on the real drawing are covered by test_workbench, test_demo_mode,
test_workflow, test_validation, test_association and test_recognition.
Run: python -m unittest tests.test_ui_shell
"""
import hashlib
import json
import os
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
BENCH = ROOT / 'evaluation' / 'results' / 'p2f' / 'benchmark_results_tenova-vector-signature.json'


def read_only():
    env = dict(os.environ)
    env.pop('TENOVA_LIVE_CORRECTION', None)
    return mock.patch.dict(os.environ, env, clear=True)


class EmptyPagesReadOnlyTest(unittest.TestCase):
    def test_pages_load_read_only_without_inputs(self):
        from streamlit.testing.v1 import AppTest
        with read_only():
            for page in ('app.py', 'pages/1_Engineering_validation.py'):
                at = AppTest.from_file(str(ROOT / page), default_timeout=60)
                at.run()
                self.assertFalse(at.exception, page)
                text = ' '.join(m.value for m in at.markdown)
                self.assertIn('READ-ONLY DEMONSTRATION MODE', text)
                self.assertIn('C-01', text)                          # the open integrity defect is disclosed
                self.assertIn('synthetic', text.lower())
                self.assertFalse([b for b in at.button if b.label.startswith(('Approve', 'Apply'))])
                self.assertFalse(at.get('download_button'))
                self.assertFalse([r for r in at.radio if r.key == 'correction_choice'])   # hidden when read-only


class BenchmarkPageTest(unittest.TestCase):
    def test_shows_committed_synthetic_results(self):
        from streamlit.testing.v1 import AppTest
        b = json.loads(BENCH.read_text())
        at = AppTest.from_file(str(ROOT / 'pages' / '2_Recognition_benchmark.py'), default_timeout=60)
        at.run()
        self.assertFalse(at.exception)
        m = {x.label: x.value for x in at.metric}
        p = b['positives']
        self.assertEqual(m['Synthetic positive symbols'], str(p['n']))
        self.assertEqual(m['Correct classifications'], str(p['correct']))
        self.assertEqual(m['Detected (incl. abstentions)'], str(p['n'] - p['missed']))
        self.assertEqual(m['Missed detections'], str(p['missed']))
        self.assertEqual(m['Rotation tests passed'], f"{b['by_suite']['rotation_5deg']['correct']} / "
                                                      f"{b['by_suite']['rotation_5deg']['n']}")
        self.assertEqual(m['Random-angle tests passed'], f"{b['by_suite']['random_angle']['correct']} / "
                                                          f"{b['by_suite']['random_angle']['n']}")
        text = ' '.join(x.value for x in at.markdown)
        self.assertIn('synthetic transformation benchmark results', text)
        self.assertIn('not</b> customer-drawing accuracy', text)


@unittest.skipUnless(DRAWING.exists(), 'customer drawing not available')
class LayerViewTest(unittest.TestCase):
    def test_hidden_layers_change_the_view_only(self):
        import workbench as wb
        before = hashlib.sha256(DRAWING.read_bytes()).hexdigest()
        clip = (300, 300, 700, 600)
        shown = wb.render_png(DRAWING, 0, (), clip, 1.0)
        hidden = wb.render_png(DRAWING, 0, (), clip, 1.0, hide_layers=('I09PRIMARY LINE', 'ITTEXT'))
        self.assertNotEqual(shown, hidden)
        self.assertEqual(shown, wb.render_png(DRAWING, 0, (), clip, 1.0, hide_layers=()))
        self.assertEqual(before, hashlib.sha256(DRAWING.read_bytes()).hexdigest())   # input never modified

    def test_layer_names_are_the_pdf_layers(self):
        import fitz
        import workbench as wb
        with fitz.open(DRAWING) as doc:
            names = {o['name'] for o in doc.get_ocgs().values()}
        self.assertEqual(set(wb.drawing_layers(DRAWING)), names)


if __name__ == '__main__':
    unittest.main()
