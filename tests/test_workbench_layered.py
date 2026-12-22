"""Read-only connection of the layer-aware inventory to the workbench (workbench_ui/layered_adapter.py).

The connection must not change anything the correction path uses, must never let a layered-only component reach the
Correction Studio, must invalidate its cache on any content change, and must never raise into a page.
Run: python -m unittest tests.test_workbench_layered
"""
import base64
import hashlib
import json
import os
import pickle
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
BASE = {k: v for k, v in os.environ.items() if k not in ('TENOVA_LIVE_CORRECTION', 'TENOVA_OWNERSHIP_STORE')}

from workbench_ui import layered_adapter as LA  # noqa: E402


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def valve(family='ball_valve', engine=('p1-g001', 'ball', 'classified'), actuator=None, kind='valve'):
    return {'id': 'p1-valve-001', 'kind': kind, 'family': family, 'actuator': actuator, 'number': {'value': '4300'},
            'engine': dict(zip(('id', 'type', 'status'), engine)) if engine else None}


INSTANCES = [{'instance_id': 'p1-g001', 'type_id': 'ball', 'recognition_status': 'classified'},
             {'instance_id': 'p1-g002', 'type_id': 'gate', 'recognition_status': 'ambiguous'}]


class StudioTargetTest(unittest.TestCase):
    """The Studio uses only the engine's instance IDs and the backend's eligibility decision."""

    def test_a_component_at_an_engine_classified_instance_opens_it_through_the_engine_id(self):
        self.assertEqual(LA.studio_target(valve(), INSTANCES), ('p1-g001', None))

    def test_the_inventory_has_no_say_in_eligibility(self):
        # family, kind, actuator and number come from the inventory: none of them may widen or narrow the outcome;
        # the engine's type and the backend preview decide, exactly as for today's Studio list
        for over in ({'family': 'check_valve'}, {'family': 'gate_valve'}, {'actuator': {'type': 'solenoid'}},
                     {'number': None}, {'kind': 'instrument'}):
            with self.subTest(over):
                self.assertEqual(LA.studio_target({**valve(), **over}, INSTANCES), ('p1-g001', None))
        no_link = {'not linked': valve(engine=None), 'ambiguous': valve(engine=('p1-g002', 'gate', 'ambiguous')),
                   'unknown id': valve(engine=('p1-g999', 'ball', 'classified')),
                   'link claims classified, engine does not': valve(engine=('p1-g002', 'gate', 'classified'))}
        for name, comp in no_link.items():
            for over in ({}, {'family': 'ball_valve', 'actuator': None}):
                with self.subTest(name, **over):
                    target, reason = LA.studio_target({**comp, **over}, INSTANCES)
                    self.assertIsNone(target)
                    self.assertEqual(reason, 'Recognised only: not confirmed by the recognition engine')


class CacheKeyTest(unittest.TestCase):
    CANDS = [{'id': 'p1-g001', 'type': 'ball', 'recognition_status': 'classified', 'center': (1.0, 2.0),
              'valve_number': '4300', 'other': object()}]

    def test_key_changes_with_drawing_engine_result_and_layered_code(self):
        k = LA.cache_key('a' * 64, self.CANDS)
        self.assertEqual(k, LA.cache_key('a' * 64, [dict(self.CANDS[0])]))
        self.assertNotEqual(k, LA.cache_key('b' * 64, self.CANDS))
        self.assertNotEqual(k, LA.cache_key('a' * 64, [{**self.CANDS[0], 'valve_number': '4301'}]))
        with mock.patch.object(LA, 'code_hash', return_value='changed'):
            self.assertNotEqual(k, LA.cache_key('a' * 64, self.CANDS))
        import fingerprint
        with mock.patch.object(fingerprint, 'recognition', return_value='changed'):
            self.assertNotEqual(k, LA.cache_key('a' * 64, self.CANDS))

    def test_code_hash_covers_every_file_of_the_layered_package(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / 'a.py').write_text('x = 1')
            (d / 'profile.json').write_text('{}')
            with mock.patch.object(LA, 'LAYERED', d):
                h = LA.code_hash()
                (d / 'profile.json').write_text('{"exclude": []}')
                self.assertNotEqual(h, LA.code_hash())

    def test_only_link_fields_are_passed_and_the_candidates_are_not_modified(self):
        before = pickle.dumps([{k: v for k, v in c.items() if k != 'other'} for c in self.CANDS])
        m = LA.link_material(self.CANDS)
        self.assertEqual(set(m[0]), set(LA._LINK_FIELDS))
        self.assertEqual(m[0]['center'], [1.0, 2.0])
        self.assertEqual(pickle.dumps([{k: v for k, v in c.items() if k != 'other'} for c in self.CANDS]), before)


class FailureContainmentTest(unittest.TestCase):
    def test_unreadable_drawing_reports_failure_without_raising(self):
        with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
            f.write(b'not a pdf')
            f.flush()
            key = LA.start(f.name, [])
            st = LA.wait(key, 120)
        self.assertEqual(st['state'], 'failed')
        self.assertIn('inventory process failed', st['error'])
        self.assertIsNone(LA.result(key))

    def test_timeout_reports_failure(self):
        with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
            f.write(b'%PDF-1.4 timeout case')
            f.flush()
            key = LA.start(f.name, [], timeout=0.01)
            st = LA.wait(key, 60)
        self.assertEqual(st['state'], 'failed')
        self.assertIn('timed out', st['error'])

    def test_worker_runs_without_production_correction_or_ownership_store(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen.update(kw['env'])
            raise RuntimeError('stop')
        with tempfile.NamedTemporaryFile(suffix='.pdf') as f, \
                mock.patch.dict(os.environ, {'TENOVA_LIVE_CORRECTION': 'enabled', 'TENOVA_OWNERSHIP_STORE': '/x'}), \
                mock.patch.object(LA.subprocess, 'run', fake_run):
            f.write(b'%PDF-1.4 env case')
            f.flush()
            key = LA.start(f.name, [])
            st = LA.wait(key, 30)
        self.assertEqual(st['state'], 'failed')
        self.assertNotIn('TENOVA_LIVE_CORRECTION', seen)
        self.assertNotIn('TENOVA_OWNERSHIP_STORE', seen)

    def test_worker_refuses_beside_production_correction(self):
        with tempfile.TemporaryDirectory() as t:
            r = subprocess.run([sys.executable, '-B', '-m', 'workbench_ui.layered_adapter', '--worker', t], cwd=ROOT,
                               env={**BASE, 'TENOVA_LIVE_CORRECTION': 'enabled'}, capture_output=True, text=True,
                               timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('TENOVA_LIVE_CORRECTION', r.stderr)

    def test_a_failure_to_start_never_stops_the_documents_from_loading(self):
        from workbench_ui import state
        fake = {'ev_analysis': {'candidates': []}, 'ev_key': 'k', 'wb_drawing_sha': 'x'}
        with mock.patch.object(state, 'S', fake), mock.patch.object(state.rv, 'paths', return_value=(DRAWING,)), \
                mock.patch.object(LA, 'start', side_effect=OSError('disk full')):
            state._start_layered()
            self.assertIsNone(fake['wb_layered_key'])
            status, res = state.layered()
        self.assertEqual(status['state'], 'failed')
        self.assertIsNone(res)

    def test_session_state_gains_only_the_inventory_key(self):
        # nothing the Studio, previews or corrections read from the session is written by the connection
        from workbench_ui import state
        fake = {'ev_analysis': {'candidates': []}, 'ev_key': 'k', 'wb_drawing_sha': 'x', 'studio_iid': 'p1-g001'}
        before = pickle.dumps({k: v for k, v in fake.items()})
        with mock.patch.object(state, 'S', fake), mock.patch.object(state.rv, 'paths', return_value=(DRAWING,)), \
                mock.patch.object(LA, 'start', return_value='key1'), \
                mock.patch.object(LA, 'status', return_value={'state': 'running', 'error': None, 'seconds': None}):
            status, res = state.layered()
        self.assertEqual(set(fake) - set(pickle.loads(before)), {'wb_layered_key'})
        self.assertEqual(pickle.dumps({k: v for k, v in fake.items() if k != 'wb_layered_key'}), before)
        self.assertEqual((status['state'], res), ('running', None))

    def test_an_evicted_result_is_restarted_and_read_under_its_new_key(self):
        from workbench_ui import state
        fake = {'ev_analysis': {'candidates': []}, 'ev_key': 'k', 'wb_drawing_sha': 'x', 'wb_layered_key': 'old'}
        states = {'old': 'absent', 'new': 'ready'}
        with mock.patch.object(state, 'S', fake), mock.patch.object(state.rv, 'paths', return_value=(DRAWING,)), \
                mock.patch.object(LA, 'start', return_value='new'), \
                mock.patch.object(LA, 'status', side_effect=lambda k: {'state': states[k], 'error': None,
                                                                         'seconds': None}), \
                mock.patch.object(LA, 'result', side_effect=lambda k: {'key': k}):
            status, res = state.layered()
        self.assertEqual((status['state'], res), ('ready', {'key': 'new'}))

    def test_load_starts_the_inventory_only_after_the_drawing_is_prepared(self):
        src = (ROOT / 'workbench_ui' / 'state.py').read_text()
        body = src.split('def _load(docs):', 1)[1].split('\ndef ', 1)[0]
        self.assertLess(body.index("S['wb_drawing_sha'] = d.sha"), body.index('_start_layered()'))


class IsolationTest(unittest.TestCase):
    def test_adapter_does_not_reach_the_correction_path(self):
        import ast
        tree = ast.parse((ROOT / 'workbench_ui' / 'layered_adapter.py').read_text())
        imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        imported |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertIn('recognition.layered', imported)
        for mod in imported:
            with self.subTest(mod):
                self.assertFalse(mod.split('.')[0] in ('backend_workbench', 'simulated_demo', 'demo_correction',
                                                       'replacement', 'streamlit', 'review', 'workbench'), mod)
                self.assertNotEqual(mod, 'workbench_ui.adapter')

    # Step 1 asserted that no page used the inventory yet. Step 2 (approved 2026-12-22) shows it in Symbol Library,
    # Drawing Explorer and Component Recognition, so that boundary is replaced by the stricter rules below: pages read
    # it only through state (never the adapter or the recognition package), the correction workspaces never touch it,
    # and the presentation layer cannot decide replacement eligibility.
    PAGES_WITH_INVENTORY = {'library.py', 'explorer.py', 'recognition.py'}

    def imports(self, path):
        import ast
        tree = ast.parse(path.read_text())
        out = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                out |= {n.module or ''} | {f'{n.module}.{a.name}' for a in n.names}
        return out

    def test_pages_read_the_inventory_only_through_state(self):
        files = [*(ROOT / 'workbench_ui' / 'views').glob('*.py'), ROOT / 'workbench_ui' / 'inventory_view.py',
                 ROOT / 'workbench_ui' / 'design.py', ROOT / 'workbench_ui' / 'listview.py',
                 ROOT / 'workbench_ui' / 'docking.py', ROOT / 'workbench_ui' / 'viewer.py']
        for f in files:
            with self.subTest(f.name):
                imp = self.imports(f)
                self.assertFalse(any(m.startswith('recognition') for m in imp), imp)
                self.assertNotIn('workbench_ui.layered_adapter', imp)
                self.assertNotIn('LA.', f.read_text())

    def test_only_the_three_workspaces_show_it_and_the_correction_workspaces_do_not(self):
        for f in (ROOT / 'workbench_ui' / 'views').glob('*.py'):
            text = f.read_text()
            uses = 'inventory_view' in text or 'state.layered(' in text
            with self.subTest(f.name):
                self.assertEqual(uses, f.name in self.PAGES_WITH_INVENTORY)
        for f in ('studio.py', 'studio_visual.py', 'pipelines.py', 'validation.py'):
            self.assertNotIn('layered', (ROOT / 'workbench_ui' / 'views' / f).read_text(), f)

    def test_the_presentation_layer_takes_eligibility_only_from_the_engine(self):
        src = (ROOT / 'workbench_ui' / 'inventory_view.py').read_text()
        body = src.split('def target(r):', 1)[1].split('\ndef ', 1)[0]
        self.assertIn("r['engine_status'] == 'classified'", body)
        self.assertIn('state.studio_target(', body)
        for page in ('recognition.py', 'explorer.py', 'library.py'):
            text = (ROOT / 'workbench_ui' / 'views' / page).read_text()
            with self.subTest(page):
                if 'Correction Studio' in text and "state.go('studio'" in text:
                    self.assertIn('eid = None', text)                 # the Studio button needs an engine decision
                    self.assertIn('disabled=eid is None', text)
                self.assertNotIn('supported_types', text)

    def test_the_eligibility_check_is_the_studio_preview_and_nothing_else(self):
        """Tier 3 of the replacement status: the page runs the Correction Studio's own read-only backend preview
        (cached and shared with the Studio) for an engine-confirmed instance, and shows its result unchanged."""
        text = (ROOT / 'workbench_ui' / 'views' / 'recognition.py').read_text()
        self.assertIn('base._preview(sim, head, eid, tgt)', text)
        self.assertIn("_checks(sel['engine_id'])", text)
        self.assertIn('if eid:', text)                                    # only for an engine-confirmed instance
        for banned in ('.preview(', 'apply_requests', 'apply_corrections', "['eligible'] =", 'eligible=True'):
            self.assertNotIn(banned, text.replace('base._preview(', ''), banned)
        src = (ROOT / 'workbench_ui' / 'inventory_view.py').read_text()
        body = src.split('def eligibility_box(', 1)[1].split('\ndef ', 1)[0]
        self.assertIn('eid, reason = target(r)', body)
        self.assertNotIn('eligible=', body)

    def test_the_display_components_have_no_engineering_input(self):
        for name in ('listview.py', 'docking.py'):
            imp = self.imports(ROOT / 'workbench_ui' / name)
            with self.subTest(name):
                self.assertFalse({m for m in imp if not m.startswith(('streamlit', '__future__', 'json'))}, imp)


class _FakeDrawing:
    """The adapter view's instance list and coordinate mapping, for presentation tests."""
    def __init__(self, inst):
        self._inst = inst

    def instances(self, include_unidentified=False):
        return [dict(i) for i in self._inst if include_unidentified or i['recognition_status'] != 'unknown']

    def rect_to_view(self, b):
        return list(b)

    def to_view(self, p):
        return list(p)


def _engine(iid, typ, status, number=None, box=(0, 0, 10, 10)):
    return {'instance_id': iid, 'type_id': typ, 'recognition_status': status, 'valve_number': number,
            'bbox': list(box), 'ports': [], 'source_layers': ['I15P FITTINGS']}


def _comp(cid, kind, family, engine=None, box=(0, 0, 10, 10)):
    return {'id': cid, 'kind': kind, 'family': family, 'box': list(box), 'ports': [], 'status': 'recognised',
            'engine': {'id': engine, 'type': 'ball', 'status': 'classified'} if engine else None}


class PresentationTest(unittest.TestCase):
    def setUp(self):
        from workbench_ui import inventory_view as IV
        self.IV = IV
        self.d = _FakeDrawing([_engine('g1', 'ball', 'classified', '4300'), _engine('g2', 'gate', 'ambiguous'),
                               _engine('g3', 'check', 'rejected_lookalike'), _engine('g4', 'ball', 'unknown')])
        self.res = {'components': [_comp('p1-valve-001', 'valve', 'ball_valve', 'g1'),
                                   _comp('p1-instrument-001', 'instrument', 'shared_display')],
                    'details': {'p1-valve-001': {'grade': 'A', 'symbol_layers': ['I15P FITTINGS'], 'tag': None},
                                'p1-instrument-001': {'grade': 'B', 'symbol_layers': ['I01INSTRUMENTOS'],
                                                      'tag': 'TIC-130501'}},
                    'legend_coverage': [], 'counts': {}}

    def test_every_engine_instance_stays_visible_once(self):
        rows = self.IV.rows(self.d, self.res)
        self.assertEqual([r['id'] for r in rows], ['p1-valve-001', 'p1-instrument-001', 'g2', 'g3'])
        self.assertEqual(rows[0]['engine_id'], 'g1')
        self.assertEqual(rows[0]['tag'], '4300')                    # the engine's number when the inventory has none
        self.assertEqual(rows[1]['tag'], 'TIC-130501')
        self.assertEqual({r['source'] for r in rows[2:]}, {'engine'})

    def test_without_the_inventory_the_rows_are_the_engine_instances(self):
        rows = self.IV.rows(self.d, None)
        self.assertEqual([r['id'] for r in rows], ['g1', 'g2', 'g3'])
        self.assertTrue(all(r['grade'] is None and r['source'] == 'engine' for r in rows))

    def test_filters_and_search(self):
        rows = self.IV.rows(self.d, self.res)
        m = lambda **kw: [r['id'] for r in rows if self.IV.matches(r, **kw)]
        self.assertEqual(m(kind='instrument'), ['p1-instrument-001'])
        self.assertEqual(m(query='tic 130501'), ['p1-instrument-001'])
        self.assertEqual(m(query='I01INSTRUMENTOS'), ['p1-instrument-001'])
        self.assertEqual(m(engine_confirmed=True), ['p1-valve-001'])
        self.assertEqual(m(family='gate_valve'), ['g2'])
        self.assertEqual(m(query='4300'), ['p1-valve-001'])

    def test_studio_access_comes_from_the_engine_only(self):
        from workbench_ui import state
        rows = {r['id']: r for r in self.IV.rows(self.d, self.res)}
        self.assertEqual(self.IV.target(rows['g2'])[0], None)       # engine: ambiguous
        self.assertEqual(self.IV.target(rows['g3'])[0], None)       # engine: rejected look-alike
        with mock.patch.object(state, 'studio_target', return_value=('g1', None)) as st_:
            self.assertEqual(self.IV.target(rows['p1-valve-001']), ('g1', None))
            st_.assert_called_once_with(rows['p1-valve-001']['component'])
        with mock.patch.object(state, 'studio_target', side_effect=lambda c: LA.studio_target(c, self.d.instances(True))):
            self.assertEqual(self.IV.target(rows['p1-valve-001'])[0], 'g1')
            self.assertIsNone(self.IV.target(rows['p1-instrument-001'])[0])

    def test_category_colours_and_status_text(self):
        from workbench_ui import design as D
        rows = {r['id']: r for r in self.IV.rows(self.d, self.res)}
        self.assertEqual(self.IV.shape(self.d, rows['p1-valve-001'])['c'], 'cat-v')
        self.assertEqual(self.IV.shape(self.d, rows['p1-instrument-001'])['c'], 'cat-i')
        self.assertEqual(self.IV.shape(self.d, rows['g2'], selected=True)['c'], 'cat-sel')
        self.assertEqual({k: v[1] for k, v in D.CATEGORY.items()},
                         {'valve': '#0D9488', 'piping': '#2563EB', 'instrument': '#7C3AED', 'equipment': '#D97706'})
        self.assertEqual(len(set(D.STATE.values())), len(D.STATE))       # one meaning per status colour
        res = {'counts': {'total': 171}, 'seconds': 16}
        self.assertIn('Provisional', self.IV.strip_html({'state': 'ready', 'seconds': 16}, res))
        self.assertIn('engine checks only', self.IV.strip_html({'state': 'ready', 'seconds': 16}, res))
        with mock.patch('workbench_ui.state.layered_expected_seconds', return_value=20):
            self.assertIn('running', self.IV.strip_html({'state': 'running', 'elapsed': 5}, None))
        self.assertIn('unavailable', self.IV.strip_html({'state': 'failed', 'error': 'timed out after 300 s'}, None))
        bar = self.IV.strip_html({'state': 'ready', 'seconds': 16}, res)
        for notice in ('Provisional recognition', 'Simulated demo', 'Production correction off', 'C-01 open'):
            self.assertIn(notice, bar)

    def test_engine_lookalikes_are_hidden_by_default_and_explained(self):
        d = _FakeDrawing([_engine('g1', 'ball', 'classified', '4300'),
                          _engine('g9', 'check', 'rejected_lookalike', box=(100, 100, 130, 110))])
        res = {'components': [_comp('p1-valve-001', 'valve', 'ball_valve', 'g1'),
                              _comp('p1-instrument-009', 'instrument', 'safety_system', box=(98, 96, 112, 112))],
               'details': {}, 'legend_coverage': [], 'counts': {}}
        rows = self.IV.rows(d, res)
        look = [r for r in rows if r['lookalike']]
        self.assertEqual([r['id'] for r in look], ['g9'])
        self.assertEqual([c['id'] for c in look[0]['covered_by']], ['p1-instrument-009'])
        self.assertEqual([r['id'] for r in self.IV.visible(rows)], ['p1-valve-001', 'p1-instrument-009'])
        self.assertEqual(len(self.IV.visible(rows, show_lookalikes=True)), 3)
        note = self.IV.recon_html(rows, res, False)
        self.assertIn('2 components · 1 valve.', note)
        self.assertIn('1 rejected look-alike', note)
        self.assertIn('instruments (1)', note)
        self.assertIn('not counted twice', note)
        self.assertEqual(self.IV.shape(d, look[0])['c'], 'cat-dim')
        self.assertIsNone(self.IV.target(look[0])[0])                       # never opens the Studio
        self.assertEqual(self.IV.recon_html(self.IV.rows(self.d, self.res)[:2], self.res, False), '')

    def test_replacement_status_keeps_recognition_studio_access_and_eligibility_apart(self):
        rows = {r['id']: r for r in self.IV.rows(self.d, self.res)}
        v = rows['p1-valve-001']
        with mock.patch('workbench_ui.state.studio_target', return_value=('g1', None)):
            html, eid = self.IV.eligibility_box(v)
            self.assertEqual(eid, 'g1')
            self.assertIn('Not checked yet', html)
            html, _ = self.IV.eligibility_box(v, [('gate', {'eligible': True, 'source_ownership': {'decision': 'automatic'}})])
            self.assertIn('Gate valve: permitted', html)
            self.assertIn('ownership automatic', html)
            html, _ = self.IV.eligibility_box(v, [('globe', {'eligible': False, 'reason': 'OwnershipError: refused'})])
            self.assertIn('Globe valve: refused', html)
            self.assertIn('OwnershipError: refused', html)
        with mock.patch('workbench_ui.state.studio_target', return_value=(None, 'Recognised only')):
            html, eid = self.IV.eligibility_box(v, [('gate', {'eligible': True})])   # a stale result is not shown
            self.assertIsNone(eid)
            self.assertNotIn('permitted', html)
            self.assertIn('Not applicable', html)
        html, eid = self.IV.eligibility_box(rows['g2'])
        self.assertIsNone(eid)
        self.assertIn('Ambiguous', html)
        for tier in ('1 · Engine recognition', '2 · Correction Studio access', '3 · Replacement eligibility'):
            self.assertIn(tier, html)

    def test_fit_highlighted_focuses_the_joint_extent(self):
        rows = [r for r in self.IV.rows(self.d, {**self.res, 'components': [
            _comp('a', 'piping', 'flange_pair', box=(10, 20, 30, 40)), _comp('b', 'piping', 'flange_pair', box=(200, 5, 220, 25))]})]
        with mock.patch('workbench_ui.state.focus') as f:
            self.assertTrue(self.IV.fit_highlighted(self.d, [r for r in rows if r['kind'] == 'piping'], 'recognition'))
            (box, view), _ = f.call_args
            self.assertEqual(view, 'recognition')
            self.assertTrue(box[0] < 10 and box[1] < 5 and box[2] > 220 and box[3] > 40, box)
            self.assertFalse(self.IV.fit_highlighted(self.d, [], 'recognition'))


def tree_digest(folder):
    folder = Path(folder)
    if not folder.exists():
        return None
    return sorted((str(f.relative_to(folder)), sha(f)) for f in folder.rglob('*') if f.is_file())


def git_state():
    run = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return run('status', '--porcelain', '--untracked-files=all'), hashlib.sha256(run('diff', 'HEAD').encode()).hexdigest()


# The audited Phase 3 inventory: SHA-256 of the 171 components as sorted JSON (layer_aware_phase3 CODEX_HANDOVER, s. 5)
INVENTORY_DIGEST = 'f6a13359e181b05d1f1b863ab34b82beb503f4be887dc0185af131d0a81e0280'
# Baseline valve 4300 and a refused case, exactly as tests/test_simulated_demo.WorkflowTest previews them
PREVIEWS = (('4300', 'ball'), ('4307', 'gate'))
DECISION = ('supported', 'decision', 'reason', 'route', 'owned_spans', 'audit_passed', 'audit_detail', 'template',
            'protected', 'replacement_error', 'replacement_source', 'replacement_paths')


@unittest.skipUnless(DRAWING.exists(), 'customer drawing not available')
class RealDrawingTest(unittest.TestCase):
    """The development drawing end to end (about three minutes).

    Everything the replacement path decides from is captured before the inventory runs and again after it: engine
    instances and legend inventory, the preview binding and engine fingerprint, the backend's eligibility and
    ownership decision for valve 4300 and a refused valve, the ownership store and the repository tree."""

    @classmethod
    def setUpClass(cls):
        import simulated_demo as sd
        from replacement import template_library as TL
        with mock.patch.dict(os.environ, {**BASE, sd.ENV: 'enabled'}, clear=True), \
                mock.patch.object(TL.TemplateStore, '__init__',
                                  side_effect=AssertionError('production TemplateStore opened')), \
                tempfile.TemporaryDirectory() as t:
            import fingerprint
            from demo_correction import requests
            from recognition import library, pipeline
            from workbench_ui import adapter as A
            cls.before = sha(DRAWING)
            cls.store = TL.default_store_root().parent
            cls.store_before, cls.git_before = tree_digest(cls.store), git_state()
            cls.lib = library.load()
            cls.det = pipeline.detect(str(DRAWING), cls.lib, ocr=True)['candidates']
            cls.det_bytes = pickle.dumps(cls.det)
            work = Path(t) / DRAWING.name
            work.write_bytes(DRAWING.read_bytes())
            ctx = sd.DemoContext.for_drawing(work, cls.det)
            cand = {}
            for v, _ in PREVIEWS:
                found = [c for c in cls.det if c['valve_number'] == v and c['recognition_status'] == 'classified']
                assert len(found) == 1, (v, len(found))
                cand[v] = found[0]

            def decisions():
                out = {}
                for v, tt in PREVIEWS:
                    r = sd.preview(ctx, str(work), cand[v], tt, detections=cls.det)
                    out[v] = json.dumps({k: r.get(k) for k in DECISION}, sort_keys=True, default=str)
                return out
            d = A.load_drawing(DRAWING)
            snap = lambda: pickle.dumps((d.instances(include_unidentified=True), d.type_counts(), d.legend_inventory(),
                                         requests.binding(), fingerprint.engine()))
            cls.views_before, cls.decisions_before = snap(), decisions()
            cls.instances = d.instances(include_unidentified=True)
            cls.key = LA.start(DRAWING, cls.det)
            cls.status = LA.wait(cls.key, 600)
            cls.res = LA.result(cls.key)
            cls.views_after, cls.decisions_after = snap(), decisions()
            cls.store_after, cls.git_after = tree_digest(cls.store), git_state()
            cls.work_sha = (sha(work), sha(DRAWING))

    def test_inventory_is_ready_with_the_provisional_notice(self):
        self.assertEqual(self.status['state'], 'ready', self.status)
        self.assertEqual(self.res['status'], 'provisional')
        self.assertEqual(self.res['notice'], 'Provisional. Not checked by a Tenova engineer.')
        self.assertEqual(self.res['counts'],
                         {'valve': 48, 'piping': 39, 'instrument': 79, 'equipment': 5, 'total': 171})

    def test_result_equals_the_inventory_computed_in_process(self):
        from recognition.layered import inventory
        ref = inventory.analyse(str(DRAWING), detections=self.det, lib=self.lib)
        self.assertEqual(self.res['components'], json.loads(json.dumps(ref['components'])))

    def test_engine_views_binding_and_fingerprint_are_unchanged(self):
        self.assertEqual(self.views_after, self.views_before)

    def test_original_and_engine_candidates_are_unchanged(self):
        self.assertEqual(sha(DRAWING), self.before)
        self.assertEqual(pickle.dumps(self.det), self.det_bytes)

    def test_ids_cannot_be_confused_with_engine_ids(self):
        engine_ids = {i['instance_id'] for i in self.instances}
        self.assertFalse(engine_ids & {c['id'] for c in LA.components(self.res)})

    def test_the_inventory_is_the_audited_one(self):
        self.assertEqual(len(self.res['components']), 171)
        digest = hashlib.sha256(json.dumps(self.res['components'], sort_keys=True).encode()).hexdigest()
        self.assertEqual(digest, INVENTORY_DIGEST)

    def test_eligibility_and_ownership_decisions_are_unchanged(self):
        self.assertEqual(self.decisions_after, self.decisions_before)
        b = {v: json.loads(x) for v, x in self.decisions_before.items()}
        self.assertTrue(b['4300']['supported'], b['4300']['route'])          # the verified 4300 baseline
        self.assertEqual(len(b['4300']['owned_spans']), 9)
        self.assertFalse(b['4307']['supported'])
        self.assertEqual(self.work_sha, (self.before, self.before))         # previews never edit

    def test_ownership_store_and_repository_are_untouched(self):
        self.assertEqual(self.store_after, self.store_before, self.store)
        self.assertEqual(self.git_after, self.git_before)

    def test_studio_opens_only_through_engine_classified_instances(self):
        targets = [LA.studio_target(c, self.instances)[0] for c in LA.components(self.res)]
        found = [t for t in targets if t]
        confirmed = {i['instance_id'] for i in self.instances if i['recognition_status'] == 'classified'}
        self.assertEqual(len(found), len(set(found)))
        self.assertEqual(set(found), confirmed)
        self.assertEqual(len(found), 36)

    def test_display_details_match_the_audit_package(self):
        from collections import Counter
        det = self.res['details']
        self.assertEqual(set(det), {c['id'] for c in self.res['components']})
        self.assertEqual(Counter(x['grade'] for x in det.values()), {'A': 109, 'B': 62})   # Phase 3 inventory
        self.assertEqual(det['p1-valve-001']['symbol_layers'], ['I01INSTRUMENTOS'])
        self.assertEqual(det['p1-instrument-001']['tag'], 'TY-130501')
        self.assertTrue(all(x['symbol_layers'] for x in det.values()))

    def test_counts_reconcile_with_the_engine_lookalikes(self):
        """48 valves and 171 components; the engine's 5 unlinked candidates are rejected look-alikes (interlock
        diamonds and reducers at the pump suctions), each already counted as an instrument or a piping item."""
        from workbench_ui import inventory_view as IV
        rows = IV.rows(_FakeDrawing(self.instances), self.res)
        look = [r for r in rows if r['lookalike']]
        self.assertEqual(sorted(r['id'] for r in look), ['p1-g012', 'p1-g061', 'p1-g065', 'p1-g088', 'p1-g103'])
        self.assertTrue(all(r['covered_by'] for r in look))
        self.assertEqual({r['id']: sorted({c['kind'] for c in r['covered_by']}) for r in look},
                         {'p1-g012': ['instrument'], 'p1-g061': ['instrument'], 'p1-g065': ['instrument'],
                          'p1-g088': ['piping'], 'p1-g103': ['piping']})
        shown = IV.visible(rows)
        self.assertEqual((len(shown), sum(r['kind'] == 'valve' for r in shown)), (171, 48))
        self.assertEqual(len(rows), 176)
        self.assertEqual([r for r in rows if r['source'] == 'engine' and not r['lookalike']], [])

    def test_symbol_thumbnails_come_from_the_legend_sheet_or_the_drawing(self):
        from collections import Counter
        th = self.res['thumbnails']
        self.assertEqual(Counter(t['source'] for t in th.values()), {'legend': 71, 'drawing': 5})
        self.assertLessEqual({c['family'] for c in self.res['components']}, set(th))   # every detected component family
        self.assertTrue(all(base64.b64decode(t['png'])[:8] == b'\x89PNG\r\n\x1a\n' for t in th.values()))

    def test_results_are_copies_and_a_second_start_reuses_the_cache(self):
        r = LA.result(self.key)
        r['components'].clear()
        self.assertEqual(len(LA.result(self.key)['components']), 171)
        self.assertEqual(LA.start(DRAWING, self.det), self.key)
        self.assertEqual(LA.status(self.key)['state'], 'ready')


if __name__ == '__main__':
    unittest.main()
