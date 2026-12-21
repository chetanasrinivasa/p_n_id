"""Engineering workbench UI (feature/engineering-workbench-redesign): isolation, safety gating, adapter contract.

The workbench is a separate entry point (workbench_ui/app.py) over the v1 backend (backend_workbench). These checks are
focused: production code must not depend on it, it must refuse beside production correction, the landing page must
show the SIMULATED status, and the read-only adapter must present real drawing data without touching the original.
Run: python -m unittest tests.test_workbench_ui
"""
import hashlib
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import demo_mode

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'workbench_ui' / 'app.py'
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
BASE = {k: v for k, v in os.environ.items() if k not in (demo_mode.ENV, 'TENOVA_OWNERSHIP_STORE')}
DEMO_ENV = {**BASE, 'TENOVA_SIMULATED_DEMO': 'enabled'}
SKIP_DIRS = {'workbench_ui', 'tests', '.venv', 'local_evidence', 'local_ownership', '.git', '__pycache__'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class IsolationTest(unittest.TestCase):
    def test_no_production_module_imports_the_workbench(self):
        offenders = []
        for p in ROOT.rglob('*.py'):
            if SKIP_DIRS & set(p.relative_to(ROOT).parts):
                continue
            if 'workbench_ui' in p.read_text(errors='ignore'):
                offenders.append(str(p.relative_to(ROOT)))
        self.assertEqual(offenders, [])

    def test_workbench_does_not_modify_backend_modules(self):
        # The UI reaches the backend through workbench_ui/adapter.py only; it never patches backend source.
        for p in (ROOT / 'workbench_ui').rglob('*.py'):
            text = p.read_text()
            with self.subTest(p=p.name):
                self.assertNotIn("open(ROOT / 'backend_workbench.py'", text)
                self.assertNotIn('TENOVA_LIVE_CORRECTION=enabled', text)

    def test_run_script_refuses_beside_production_correction(self):
        env = {**BASE, demo_mode.ENV: 'enabled'}
        r = subprocess.run(['bash', str(ROOT / 'workbench_ui' / 'run.sh'), '8599'], env=env, capture_output=True,
                           text=True, timeout=30)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('Refusing to start', r.stderr)


class AppShellTest(unittest.TestCase):
    def test_app_refuses_beside_production_correction(self):
        from streamlit.testing.v1 import AppTest
        with mock.patch.dict(os.environ, {**DEMO_ENV, demo_mode.ENV: 'enabled'}, clear=True):
            at = AppTest.from_file(str(APP), default_timeout=60).run()
        self.assertTrue(any('refuses to run' in e.value for e in at.error), [e.value for e in at.error])
        self.assertFalse(at.button)

    def test_landing_without_documents_shows_simulated_status_and_no_fake_results(self):
        from streamlit.testing.v1 import AppTest
        with mock.patch.dict(os.environ, DEMO_ENV, clear=True):
            at = AppTest.from_file(str(APP), default_timeout=60).run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        md = ' '.join(m.value for m in at.markdown)
        self.assertIn('SIMULATED DEMONSTRATION', md)
        self.assertIn('Production correction disabled', md)
        self.assertIn('C-01 open', md)
        self.assertIn('No drawing loaded', md)            # nothing is shown until real documents are analysed
        self.assertTrue(any(b.label == 'Load and analyse' for b in at.button))

    def test_without_simulation_flag_approvals_are_reported_off(self):
        from streamlit.testing.v1 import AppTest
        with mock.patch.dict(os.environ, BASE, clear=True):
            at = AppTest.from_file(str(APP), default_timeout=60).run()
        self.assertFalse(at.exception)
        self.assertIn('simulated approvals off', ' '.join(m.value for m in at.markdown))


@unittest.skipUnless(DRAWING.exists(), 'customer drawing not available')
class ReadOnlyAdapterTest(unittest.TestCase):
    """Real drawing through the read-only adapter (about one minute on first load)."""

    @classmethod
    def setUpClass(cls):
        cls.before = sha(DRAWING)
        with mock.patch.dict(os.environ, BASE, clear=True):
            from workbench_ui import adapter as A
            cls.A = A
            cls.d = A.load_drawing(DRAWING)

    def test_original_is_unchanged(self):
        self.d.render((), 1.0)
        self.assertEqual(sha(DRAWING), self.before)

    def test_page_layers_and_render_come_from_the_drawing(self):
        page = self.d.pages()[0]
        self.assertEqual((page['width_pt'], page['height_pt'], page['rotation_deg']), (2384.0, 1684.0, 0))
        layers = self.d.layers()
        self.assertEqual(len(layers), 19)
        r = self.d.render((), 1.0)
        self.assertTrue(r['png'].startswith(b'\x89PNG'))
        self.assertAlmostEqual(r['view_box'][2], 2384.0, delta=1.0)
        hidden = self.d.render((layers[0]['id'],), 1.0)
        self.assertNotEqual(hidden['png'], r['png'])     # layer visibility really changes the rendering

    def test_legend_inventory_includes_absent_and_reference_types(self):
        inv = {r['type_id']: r for r in self.d.legend_inventory()['components']}
        self.assertEqual(inv['butterfly']['recognized_instance_count'], 12)
        self.assertEqual(inv['ball']['recognized_instance_count'], 23)
        self.assertEqual(inv['globe']['recognized_instance_count'], 0)        # absent but offered as a target
        self.assertTrue(inv['globe']['replacement_target_supported'])
        self.assertFalse(inv['check']['replacement_target_supported'])        # reference negative
        self.assertEqual(inv['check']['rejected_lookalike_count'], 6)
        self.assertTrue(all(r['preview_png'].startswith(b'\x89PNG') for r in inv.values()))
        self.assertEqual(len(self.d.legend_inventory()['unextracted']), 8)

    def test_instances_and_ids_are_stable(self):
        ids = [i['instance_id'] for i in self.d.instances(include_unidentified=True)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 115)
        self.assertEqual(self.d.type_counts()['gate'], {'classified': 1, 'ambiguous': 1})
        with self.assertRaises(self.A.AdapterError):
            self.d.instance('no-such-instance')

    def test_read_only_session_refuses_corrections(self):
        cand = self.d.instances()[0]['instance_id']
        with mock.patch.dict(os.environ, DEMO_ENV, clear=True):
            p = self.d.backend.preview(cand, 'globe')      # the read-only session never creates approvals
        self.assertFalse(p['eligible'])
        self.assertIn('not enabled', p['reason'])
        with mock.patch.dict(os.environ, {**DEMO_ENV, demo_mode.ENV: 'enabled'}, clear=True), \
                self.assertRaises(Exception):
            self.d.backend.apply_requests([], confirm=True, reviewer='test')
        self.assertEqual(sha(DRAWING), self.before)


if __name__ == '__main__':
    unittest.main()
