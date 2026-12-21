"""P4 Phase 2B-R2: engineer-assisted fallback (replacement/ownership_review.py), evidence rendering
(replacement/ownership_viz.py), the template CLI (tools/templates.py), the read-only review page, and the rule that
production code no longer calls the superseded 2B resolver.

Non-mutating: neutral fixtures only; temporary stores; no PDF is edited.
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import fixtures_ownership as F  # noqa: E402
import ownership_templates as OT  # noqa: E402
from replacement import ownership_review as R  # noqa: E402
from replacement import ownership_viz as V  # noqa: E402
from replacement import vector_replace as vr  # noqa: E402

STORE = OT.dev_store()
LIB = OT.lib_with(STORE)
ENGINEER = 'Fixture Engineer (simulated, tests only)'


def fixture(name):
    return next(f for f in F.battery() if f.name == name)


def package(fx, path=None):
    path = path or F.write(fx)
    with fitz.open(path) as doc:
        frame = vr.frame_from_candidate(F.frame_args(fx))
        pkg = R.review_package(doc, doc[0], frame, fx.vtype, LIB)
        png = V.render(doc, doc[0], frame, pkg)
    return pkg, png, path


class ReviewPackageTest(unittest.TestCase):
    def test_outcomes_and_rendering(self):
        for name, decision in (('clean_butterfly', 'automatic'), ('interleaved_foreign_path', 'review'),
                               ('c01_mark_x0.155', 'refused')):
            with self.subTest(name):
                pkg, png, _ = package(fixture(name))
                self.assertEqual(pkg['decision'], decision)
                self.assertTrue(png.startswith(b'\x89PNG'))
                self.assertTrue(pkg['rows'])
                self.assertTrue(all(r['reason'] for r in pkg['rows']))

    def test_refusal_rows_name_the_offending_path(self):
        fx = fixture('c01_mark_x0.155')
        pkg, _, path = package(fx)
        self.assertTrue(pkg['offending'])
        self.assertTrue(any(r['state'] in ('Shared', 'Ambiguous') for r in pkg['rows']))


class AuthorizationTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='tenova_auth_'))
        self.fx = fixture('interleaved_foreign_path')
        self.pkg, _, self.path = package(self.fx)
        self.p = self.pkg['proposals'][0]

    def test_exact_confirmation_is_recorded_and_reverified(self):
        rec = R.authorize(self.pkg, 0, self.p['owned_spans'], ENGINEER, self.path, 0, 'checked', self.root)
        self.assertTrue(Path(rec['_file']).exists())
        self.assertIn('not applied', rec['status'])
        m = R.manifest_from_authorization(json.loads(Path(rec['_file']).read_text()), self.path, LIB)
        self.assertEqual(m['decision'], 'engineer-authorized')
        ids = F.identify(self.fx, m['owned'])
        self.assertEqual({ids[id(o)] for o in m['owned']}, self.fx.symbol_ids)

    def test_rules(self):
        spans = self.p['owned_spans']
        inter = [R.span(o) for o in self.p['interleaved']]
        for args, msg in (((spans, ''), 'named engineer'), ((spans, 'auto'), 'named engineer'),
                          ((spans[:-1], ENGINEER), 'not confirmed'),
                          ((spans + inter, ENGINEER), 'only corresponding paths')):
            with self.subTest(msg):
                with self.assertRaises(R.AuthorizationError) as cm:
                    R.authorize(self.pkg, 0, args[0], args[1], self.path, 0, '', self.root)
                self.assertIn(msg, str(cm.exception))

    def test_refusals_and_automatic_results_cannot_be_authorized(self):
        for name, msg in (('c01_mark_x0.155', 'cannot be overridden'), ('clean_butterfly', 'nothing to authorize')):
            pkg, _, path = package(fixture(name))
            with self.subTest(name), self.assertRaises(R.AuthorizationError) as cm:
                R.authorize(pkg, 0, [], ENGINEER, path, 0, '', self.root)
            self.assertIn(msg, str(cm.exception))

    def test_authorization_is_void_for_another_document_or_an_altered_record(self):
        rec = R.authorize(self.pkg, 0, self.p['owned_spans'], ENGINEER, self.path, 0, '', self.root)
        rec = json.loads(Path(rec['_file']).read_text())
        other = Path(tempfile.mkdtemp()) / 'other.pdf'
        shutil.copy(self.path, other)
        with open(other, 'ab') as f:
            f.write(b'\n% different bytes\n')
        with self.assertRaises(R.AuthorizationError):
            R.manifest_from_authorization(rec, other, LIB)
        bad = dict(rec, owned_spans=rec['owned_spans'][:-1])
        with self.assertRaises(R.AuthorizationError):
            R.manifest_from_authorization(bad, self.path, LIB)


class TemplateCliTest(unittest.TestCase):
    def run_cli(self, *args, store):
        env = {k: v for k, v in os.environ.items() if k != 'TENOVA_LIVE_CORRECTION'}
        env.update(TENOVA_OWNERSHIP_STORE=str(store), PYTHONDONTWRITEBYTECODE='1')
        return subprocess.run([sys.executable, str(ROOT / 'tools' / 'templates.py'), *args], cwd=ROOT, env=env,
                              capture_output=True, text=True, timeout=300)

    def test_enrol_then_named_approval(self):
        store = Path(tempfile.mkdtemp(prefix='tenova_cli_'))
        fx = F.Fixture('cli', F.butterfly() + F.pipes())
        path = F.write(fx)
        from replacement import contentstream as cs
        with fitz.open(path) as doc:
            objs = [o for o in cs.page_paths(doc, doc[0]) if not o.clip and o.subpaths]
        ids = F.identify(fx, objs)
        spans = [f'{o.stream}:{o.start}:{o.end}' for o in objs if ids.get(id(o)) in fx.symbol_ids]
        fr = [str(v) for v in (*F.CENTER, 0, F.W, F.H)]
        p = self.run_cli('enrol', str(path), '--type', 'butterfly', '--id', 'butterfly-cli', '--variant', 'cli',
                         '--frame', *fr, '--spans', *spans, store=store)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('pending', p.stdout)
        p = self.run_cli('approve', 'butterfly-cli', '--version', '1', store=store)
        self.assertNotEqual(p.returncode, 0)                     # --approver is required
        p = self.run_cli('approve', 'butterfly-cli', '--version', '1', '--approver', 'system', store=store)
        self.assertEqual(p.returncode, 2)
        p = self.run_cli('approve', 'butterfly-cli', '--version', '1', '--approver', ENGINEER, store=store)
        self.assertEqual(p.returncode, 0, p.stderr)
        p = self.run_cli('list', store=store)
        self.assertIn('VALID-APPROVED', p.stdout)


class ReviewPageTest(unittest.TestCase):
    def test_page_is_read_only(self):
        from streamlit.testing.v1 import AppTest
        env = {k: v for k, v in os.environ.items() if k != 'TENOVA_LIVE_CORRECTION'}
        env['TENOVA_OWNERSHIP_STORE'] = tempfile.mkdtemp(prefix='tenova_page_')
        with mock.patch.dict(os.environ, env, clear=True):
            at = AppTest.from_file(str(ROOT / 'pages' / '3_Ownership_review.py'), default_timeout=600)
            at.run()
        self.assertFalse(at.exception)
        text = ' '.join(m.value for m in at.markdown)
        self.assertIn('READ-ONLY DEMONSTRATION MODE', text)
        self.assertIn('C-01', text)
        self.assertIn('not applied', text)
        self.assertFalse([b for b in at.button if b.label.startswith(('Apply', 'Approve correction'))])
        self.assertFalse(at.get('download_button'))


class LegacyResolverNotUsedTest(unittest.TestCase):
    """No production module calls ownership.resolve; only the retained legacy entry point does."""

    def test_no_production_call(self):
        files = [ROOT / f for f in ('app.py', 'review.py', 'workbench.py', 'engine.py', 'ui_shell.py')]
        files += sorted((ROOT / 'replacement').glob('*.py')) + sorted((ROOT / 'pages').glob('*.py'))
        for f in files:
            if f.name == 'ownership.py':
                continue
            tree = ast.parse(f.read_text())
            nodes = [n for n in tree.body
                     if not (isinstance(n, ast.FunctionDef) and n.name == 'establish_ownership_legacy_2b')]
            for node in nodes:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Attribute) and sub.attr == 'resolve' and \
                            isinstance(sub.value, ast.Name) and sub.value.id in ('ownership', 'ow'):
                        self.fail(f'{f.name}:{sub.lineno} calls {sub.value.id}.resolve outside the legacy entry point')

    def test_establish_ownership_is_the_r2_engine(self):
        import inspect
        src = inspect.getsource(vr.establish_ownership)
        self.assertIn('ownership_engine.establish', src)
        self.assertNotIn('resolve(', src)


if __name__ == '__main__':
    unittest.main()
