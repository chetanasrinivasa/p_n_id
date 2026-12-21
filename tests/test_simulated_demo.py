"""Isolated end-to-end correction demonstration with SIMULATED approvals (simulated_demo.py, demo_correction/).

1. Isolation (fast): production correction stays disabled whatever the demo flag says; the simulated context exists
   only with TENOVA_SIMULATED_DEMO=enabled, only with its in-memory registry and only for SIMULATED reviewer labels;
   the cached recognition library and the ownership engine are left as they were; the production application never
   imports the demo; the demo entry point refuses to run beside production correction.
2. Workflow on the actual drawing (about 6 minutes): the real backend operations of the demonstration. 4300, 4305 and
   4304 are supported, 4307 is routed to review, a transaction with 4307 rolls back after 4300 was verified, an
   injected failure rolls back, and the supported batch is applied, verified, revalidated and downloadable.
Run: python -m unittest tests.test_simulated_demo
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import demo_mode  # noqa: E402
import simulated_demo as sd  # noqa: E402

DRAWING = ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf'
PSM = ROOT / 'inputs' / '214THP1-SPINM-PSM-1000-001-7P00.docx'
BASE = {k: v for k, v in os.environ.items() if k not in (demo_mode.ENV, sd.ENV, 'TENOVA_OWNERSHIP_STORE')}
DEMO_ENV = {**BASE, sd.ENV: 'enabled'}


def digest(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class IsolationTest(unittest.TestCase):
    def test_production_gate_unchanged_when_demo_flag_is_set(self):
        import review as rv
        with mock.patch.dict(os.environ, DEMO_ENV, clear=True), \
                mock.patch('replacement.apply.apply_vector', side_effect=AssertionError('must not be called')):
            self.assertFalse(demo_mode.live_correction_enabled())
            with self.assertRaises(rv.ReviewError) as cm:
                rv.apply_corrections({}, ['F-x'], confirm=True, reviewer='SIMULATED APPROVAL by QA')
            self.assertIn('READ-ONLY', str(cm.exception))

    def test_simulated_context_requires_its_flag_registry_and_label(self):
        import review as rv
        from recognition import library as reclib
        reg = sd.ReferenceRegistry([], {}, [], [])
        for value in (None, '1', 'true', 'Enabled', ' enabled'):
            env = dict(BASE) if value is None else {**BASE, sd.ENV: value}
            with self.subTest(value=value), mock.patch.dict(os.environ, env, clear=True):
                self.assertFalse(sd.enabled())
                with self.assertRaises(sd.SimulatedDemoDisabled):
                    sd.DemoContext(reg, reclib.load())
        with mock.patch.dict(os.environ, DEMO_ENV, clear=True):
            with self.assertRaises(sd.SimulatedDemoDisabled):
                sd.DemoContext(object(), reclib.load())        # never a production TemplateStore
            ctx = sd.DemoContext(reg, reclib.load())
            with self.assertRaises(sd.SimulatedDemoDisabled):
                ctx.authorise('QA')                             # not labelled SIMULATED
            ctx.authorise(sd.simulated_reviewer('QA'))
            with mock.patch('replacement.apply.apply_vector', side_effect=AssertionError('must not be called')):
                with self.assertRaises(rv.ReviewError):         # label checked before any work
                    rv.apply_corrections({}, ['F-x'], confirm=True, reviewer='QA', simulated=ctx)
            with mock.patch('replacement.apply.apply_vector', side_effect=AssertionError('must not be called')):
                fake = type('Fake', (), {'authorise': lambda self, r: None})()
                with self.assertRaises(rv.ReviewError):         # any other object is refused
                    rv.apply_corrections({}, ['F-x'], confirm=True, reviewer='SIMULATED x', simulated=fake)
            ctx.lib.template_store = object()                   # registry swapped out: refused
            with self.assertRaises(sd.SimulatedDemoDisabled):
                ctx.authorise(sd.simulated_reviewer('QA'))
        with mock.patch.dict(os.environ, BASE, clear=True):     # flag withdrawn after creation: refused
            with self.assertRaises(sd.SimulatedDemoDisabled):
                sd.DemoContext.__new__(sd.DemoContext).authorise('SIMULATED x')

    def test_cached_library_and_engine_are_not_modified(self):
        from recognition import library as reclib
        from replacement import ownership_engine as E
        before_verify = E.verify
        with mock.patch.dict(os.environ, DEMO_ENV, clear=True):
            ctx = sd.DemoContext(sd.ReferenceRegistry([], {'t-a': [10.0, 10.0]}, [], []), reclib.load())
            self.assertIsNone(getattr(reclib.load(), 'template_store', None))
            self.assertIs(ctx.lib.template_store, ctx.registry)
            with ctx.scope():
                self.assertIsNot(E.verify, before_verify)
            self.assertIs(E.verify, before_verify)
            self.assertEqual(ctx.registry.excluded_for((10.5, 10.0)), {'t-a'})
            self.assertEqual(ctx.registry.excluded_for((12.0, 10.0)), set())
            self.assertIsNone(ctx.registry.root)

    def test_reviewer_label_and_explanations(self):
        self.assertEqual(sd.simulated_reviewer('Ana'), 'SIMULATED APPROVAL by Ana')
        self.assertEqual(sd.simulated_reviewer('SIMULATED x'), 'SIMULATED x')
        with self.assertRaises(sd.SimulatedDemoDisabled):
            sd.simulated_reviewer('  ')
        from demo_correction import explain
        self.assertEqual(explain.explain('something new'), 'something new')   # passed through, never reworded
        self.assertIn('engineer review', explain.explain('[x] the linework does not reproduce every stroke of the '
                                                         'template'))
        self.assertIn('rolled back', explain.explain('RuntimeError: DEMO fault injection: controlled failure'))

    def test_demo_specification_is_synthetic_and_deterministic(self):
        import tempfile
        from demo_correction import demo_spec
        from validation import rules
        a, b = demo_spec.build_bytes(), demo_spec.build_bytes()
        self.assertEqual(a, b)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / demo_spec.FILENAME
            p.write_bytes(a)
            import fitz
            with fitz.open(p) as doc:
                text = '\n'.join(pg.get_text() for pg in doc)
            self.assertIn('SYN-D01', text)
            self.assertEqual(rules.provenance(digest(p), text), ('self-declared synthetic', True))

    def test_production_application_never_reaches_the_demo(self):
        import ui_shell
        sources = [ROOT / 'app.py', ROOT / 'workbench.py', ROOT / 'engine.py', *sorted((ROOT / 'pages').glob('*.py'))]
        for p in sources:
            with self.subTest(p=p.name):
                text = p.read_text()
                self.assertNotIn('simulated_demo', text)
                self.assertNotIn('demo_correction', text)
        self.assertFalse((ROOT / 'demo_correction' / 'pages').exists())   # no production pages attach to the demo
        self.assertFalse(any('demo_correction' in page for page, _ in ui_shell.PAGES))

    def test_demo_entry_point_refuses_without_flag_or_beside_production(self):
        from streamlit.testing.v1 import AppTest
        app = str(ROOT / 'demo_correction' / 'app.py')
        cases = ((BASE, 'disabled'), ({**DEMO_ENV, demo_mode.ENV: 'enabled'}, 'refuses to run'))
        for env, text in cases:
            with self.subTest(text=text), mock.patch.dict(os.environ, env, clear=True):
                at = AppTest.from_file(app, default_timeout=60).run()
                self.assertTrue(any(text in e.value for e in at.error), [e.value for e in at.error])
                self.assertFalse(at.button)   # nothing to operate
        with mock.patch.dict(os.environ, DEMO_ENV, clear=True):
            at = AppTest.from_file(app, default_timeout=60).run()
            self.assertFalse(at.error)
            self.assertTrue(any('Load the documents' in i.value for i in at.info))
            self.assertTrue(any(sd.LABEL in m.value for m in at.markdown))


@unittest.skipUnless(DRAWING.exists(), 'customer drawing not available')
class WorkflowTest(unittest.TestCase):
    """The demonstration's backend sequence on the actual drawing, exactly as the page calls it."""

    @classmethod
    def setUpClass(cls):
        import review as rv
        from demo_correction import demo_spec
        from replacement import template_library as TL
        cls.env = mock.patch.dict(os.environ, DEMO_ENV, clear=True)
        cls.env.start()
        # the production template store is never opened by the demonstration: any construction fails the test
        cls.no_store = mock.patch.object(TL.TemplateStore, '__init__',
                                         side_effect=AssertionError('production TemplateStore opened'))
        cls.no_store.start()
        cls.rv, cls.S, cls.sha0 = rv, {}, digest(DRAWING)
        rv.set_inputs(cls.S, (DRAWING.name, DRAWING.read_bytes()), (demo_spec.FILENAME, demo_spec.build_bytes()),
                      (PSM.name, PSM.read_bytes()) if PSM.exists() else None)
        assert rv.analyze(cls.S), cls.S.get('ev_error')
        cls.ctx = sd.DemoContext.for_drawing(rv.paths(cls.S)[0], cls.S['ev_analysis']['candidates'])
        cls.F = {f['valve_number']: f for f in cls.S['ev_analysis']['findings'] if f['valve_number']}
        cls.C = {c['id']: c for c in cls.S['ev_analysis']['candidates']}

    @classmethod
    def tearDownClass(cls):
        if cls.S.get('ev_workdir'):
            cls.S['ev_workdir'].cleanup()
        cls.no_store.stop()
        cls.env.stop()

    def tearDown(self):
        self.assertEqual(digest(DRAWING), self.sha0, 'original input document modified')

    def fid(self, v):
        return self.rv.finding(self.S, self.F[v]['finding_id'])['finding_id']

    def test_end_to_end(self):
        rv, S, ctx = self.rv, self.S, self.ctx
        who = sd.simulated_reviewer('QA')
        # findings the demonstration relies on (synthetic demo specification)
        status = {v: self.F[v]['status'] for v in ('4300', '4304', '4305', '4307')}
        self.assertEqual(status, {'4300': 'REVIEW_REQUIRED', '4304': 'MISMATCH', '4305': 'CONFLICTING_RULES',
                                  '4307': 'MISMATCH'})
        # read-only previews: actual engine decision and removal gate; no own-instance reference ever used
        pv = {}
        for v, tt in (('4300', 'ball'), ('4305', 'gate'), ('4304', 'butterfly'), ('4307', 'gate')):
            f = self.F[v]
            pv[v] = sd.preview(ctx, rv.current_pdf(S), self.C[f['candidate_id']], tt,
                               detections=S['ev_analysis']['candidates'])
            self.assertNotIn(f['candidate_id'], pv[v].get('template') or '', v)
        self.assertEqual(digest(rv.current_pdf(S)), self.sha0)            # previews never edit
        for v, n in (('4300', 9), ('4305', 9), ('4304', 3)):
            self.assertTrue(pv[v]['supported'], pv[v]['route'])
            self.assertEqual(len(pv[v]['owned_spans']), n)
            self.assertTrue(pv[v]['replacement_png'].startswith(b'\x89PNG'))
            self.assertTrue(pv[v]['removal_png'].startswith(b'\x89PNG'))
        self.assertFalse(pv['4307']['supported'])
        self.assertIn('routed to engineer review', pv['4307']['route'])
        # decisions: 4300's provisional line resolved first (a REVIEW_REQUIRED finding cannot authorise a correction)
        with self.assertRaises(rv.ReviewError):
            rv.decide(S, self.fid('4300'), 'approve', who, 'SIMULATED')
        f = rv.finding(S, self.fid('4300'))
        rv.resolve_line(S, f['finding_id'], who, f['facts']['line']['line'][0], 'SIMULATED demo resolution')
        self.F = {g['valve_number']: g for g in S['ev_analysis']['findings'] if g['valve_number']}
        rv.decide(S, self.fid('4300'), 'approve', who, 'SIMULATED')
        rv.decide(S, self.fid('4305'), 'approve', who, 'SIMULATED: conflict resolved to gate', resolved_type='gate')
        rv.decide(S, self.fid('4304'), 'approve', who, 'SIMULATED')
        rv.decide(S, self.fid('4307'), 'approve', who, 'SIMULATED (unsupported variant)')
        # a SIMULATED context never substitutes for the production gate, and vice versa
        with self.assertRaises(rv.ReviewError):
            rv.apply_corrections(S, [self.fid('4300')], confirm=True, reviewer=who)
        # real refusal: 4300 verified, 4307 refused by ownership -> whole transaction rolled back
        base = digest(rv.current_pdf(S))
        r = rv.apply_corrections(S, [self.fid('4300'), self.fid('4307')], confirm=True, reviewer=who, simulated=ctx)
        self.assertEqual(r['status'], 'FAILED_NO_CHANGES', r)
        self.assertEqual(r['outcomes'], {self.fid('4300'): 'verified in this transaction, rolled back',
                                         self.fid('4307'): 'refused or failed verification'})
        self.assertIn('OwnershipError', r['failure']['error'])
        self.assertTrue(r['head_unchanged'])
        self.assertEqual(digest(rv.current_pdf(S)), base)
        self.assertFalse(rv.corrections(S)['applied'])
        self.assertFalse(list(Path(S['ev_workdir'].name).glob('tx_*')))
        # injected failure after the first verified step -> rolled back
        def fail_second(i, n, fid):
            if i == 1:
                raise RuntimeError('DEMO fault injection: controlled failure after the first verified step')
        r = rv.apply_corrections(S, [self.fid('4304'), self.fid('4300')], confirm=True, reviewer=who,
                                 progress=fail_second, simulated=ctx)
        self.assertEqual(r['status'], 'FAILED_NO_CHANGES', r)
        self.assertEqual(r['outcomes'][self.fid('4304')], 'verified in this transaction, rolled back')
        self.assertEqual(digest(rv.current_pdf(S)), base)
        self.assertFalse(rv.corrections(S)['applied'])
        # supported batch
        r = rv.apply_corrections(S, [self.fid(v) for v in ('4300', '4305', '4304')], confirm=True, reviewer=who,
                                 simulated=ctx)
        self.assertEqual(r['status'], 'APPLIED', r)
        self.assertTrue(r['original_unchanged'])
        self.assertTrue(r['approval_mode'].startswith('SIMULATED'))
        for s_ in r['steps']:
            with self.subTest(valve=s_['valve_number']):
                self.assertTrue(all(ch['passed'] for ch in s_['verification'] if ch.get('mandatory', True)))
                self.assertTrue(s_['approval_mode'].startswith('SIMULATED'))
                self.assertTrue(s_['approved_by'].startswith('SIMULATED'))
                self.assertNotIn(self.F[s_['valve_number']]['candidate_id'], s_['ownership']['template']['template_id'])
        self.assertEqual([(s_['from'], s_['to']) for s_ in r['steps']],
                         [('butterfly', 'ball'), ('butterfly', 'gate'), ('ball', 'butterfly')])
        # independent saved-file accounting agrees with the previews (removed = proposed for removal)
        from demo_correction import evidence as ev
        n = ev.native_accounting(DRAWING, rv.current_pdf(S))
        self.assertEqual(n['removed'], sum(len(pv[v]['owned_spans']) for v in ('4300', '4305', '4304')))
        self.assertEqual(n['inserted'], sum(pv[v]['replacement_paths'] for v in ('4300', '4305', '4304')))
        self.assertTrue(n['layers_preserved'] and n['reopened_without_repair'] and n['demo_stamp_present'])
        # duplicate correction refused
        with self.assertRaises(rv.ReviewError):
            rv.apply_corrections(S, [self.fid('4300')], confirm=True, reviewer=who, simulated=ctx)
        # revalidation of the corrected copy
        rev = rv.revalidate(S)
        self.assertTrue(rev['passed'], rev['unexpected'])
        after = {x['valve_number']: x['after'] for x in rev['rows'] if x['corrected']}
        self.assertEqual(after, {'4300': 'COMPLIANT', '4305': 'CONFLICTING_RULES', '4304': 'COMPLIANT'})
        # download: the exact verified bytes, labelled as simulated
        data = rv.corrected_pdf_bytes(S)
        self.assertEqual(digest(rv.current_pdf(S)), rv.corrections(S)['head_sha256'])
        self.assertTrue(data.startswith(b'%PDF'))
        rep = rv.change_report(S)
        self.assertIn('SIMULATED APPROVAL', rep['simulated_approval_notice'])
        self.assertTrue(rep['original_drawing_unchanged'])
        # the in-memory registry wrote nothing and created no production approval
        self.assertTrue(all(t['approval'].get('simulated_demo') for t in ctx.registry.templates))
        self.assertIsNone(ctx.registry.root)


if __name__ == '__main__':
    unittest.main()
