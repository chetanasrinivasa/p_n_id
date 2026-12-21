"""Isolation of the test-only approved-template store (tests/approved_fixture_store.py, R2-T1).

Neutral synthetic templates only (tests/fixtures_ownership.py constructions); no customer input is needed.
Checks that the simulated approval lives only in memory, is bound to the template content, never bypasses template
validation, reaches the engine only while the patch is active, and leaves the production store and environment alone.
"""
import copy
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]

import approved_fixture_store as AFS  # noqa: E402
import fixtures_ownership as F  # noqa: E402
import ownership_templates as OT  # noqa: E402
from replacement import ownership as ow  # noqa: E402
from replacement import ownership_engine as E  # noqa: E402
from replacement import template_library as TL  # noqa: E402
from replacement import vector_replace as vr  # noqa: E402


def pending_butterfly():
    return OT.template_from_fixture('butterfly', OT.symbol_constructions()['butterfly'])


def snapshot_production_store():
    d = ROOT / 'local_ownership'
    return sorted((str(p.relative_to(ROOT)), p.stat().st_mtime_ns) for p in d.rglob('*')) if d.exists() else None


class FixtureApprovalTest(unittest.TestCase):
    def test_approval_is_in_memory_labelled_and_bound_to_content(self):
        t = AFS.approve_in_memory(pending_butterfly(), 'isolation test')
        self.assertTrue(TL.is_approved(t))
        self.assertEqual(t['approval']['approved_by'], AFS.FIXTURE_APPROVER)
        self.assertTrue(t['approval']['test_fixture'])
        self.assertNotIn(AFS.FIXTURE_APPROVER.lower(), TL.RESERVED_APPROVERS)
        tampered = copy.deepcopy(t)
        tampered['variant'] = 'altered after approval'
        self.assertFalse(TL.is_approved(tampered))

    def test_template_that_fails_validation_is_not_approved(self):
        bad = pending_butterfly()
        bad['paths'].append(copy.deepcopy(bad['paths'][-1]))   # duplicated body fill
        self.assertTrue(TL.validate(bad))
        with self.assertRaisesRegex(TL.TemplateError, 'does not validate'):
            AFS.approve_in_memory(bad, 'isolation test')
        store = AFS.FixtureStore(*AFS._approve_all([bad, pending_butterfly()], 'isolation test'))
        self.assertEqual([r[1] for r in store.log], ['rejected', 'approved (fixture)'])
        self.assertEqual(len(store.approved_for('butterfly')), 1)

    def test_only_pending_templates_are_approved(self):
        t = AFS.approve_in_memory(pending_butterfly(), 'isolation test')
        with self.assertRaisesRegex(TL.TemplateError, 'pending'):
            AFS.approve_in_memory(t, 'again')

    def test_instance_under_test_is_not_enrolled(self):
        # valve 4300 (pipeline candidate p1-g016) is the target of the real-drawing tests: no template may come from it
        labels = [label for label, _ in AFS.fixture_enrolments()]
        self.assertNotIn('p1-g016', labels)
        self.assertIn(('p1-g025', 'butterfly'), AFS.fixture_enrolments())


class EnginePatchIsolationTest(unittest.TestCase):
    def setUp(self):
        self.store = AFS.FixtureStore(*AFS._approve_all([pending_butterfly()], 'isolation test'))
        self.lib = SimpleNamespace(config={'drawing': {'exclude_layers': []}})

    def test_no_file_no_environment_and_patch_is_scoped(self):
        env_before, prod_before = os.environ.get('TENOVA_OWNERSHIP_STORE'), snapshot_production_store()
        default_root, original = TL.default_store_root(), E.store_for
        patch = AFS.EnginePatch(store=self.store)
        patch.start()
        try:
            self.assertIs(E.store_for(self.lib), self.store)
            explicit = SimpleNamespace(config=self.lib.config, template_store=object())
            self.assertIs(E.store_for(explicit), explicit.template_store)   # an explicit store still wins
            self.assertIsNone(self.store.root)
            with self.assertRaises(RuntimeError):
                patch.start()
        finally:
            patch.stop()
        self.assertIs(E.store_for, original)
        self.assertIsNot(E.store_for(self.lib), self.store)
        self.assertEqual(E.store_for(self.lib).root, default_root)
        self.assertEqual(os.environ.get('TENOVA_OWNERSHIP_STORE'), env_before)
        self.assertEqual(snapshot_production_store(), prod_before)

    def test_engine_reaches_fixture_templates_only_while_patched(self):
        fx = F.Fixture('fixture_store_isolation', OT.symbol_constructions()['butterfly'] + F.pipes(), vtype='butterfly')
        path = F.write(fx)
        patch = AFS.EnginePatch(store=self.store)
        patch.start()
        try:
            with fitz.open(path) as doc:
                m = vr.establish_ownership(doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), 'butterfly',
                                           self.lib)
            self.assertEqual(m['template']['approved_by'], AFS.FIXTURE_APPROVER)
            ids = F.identify(fx, m['owned'])
            self.assertEqual({ids[id(o)] for o in m['owned']}, fx.symbol_ids)
        finally:
            patch.stop()
        empty = AFS.EnginePatch(store=AFS.FixtureStore([]))
        empty.start()
        try:
            with fitz.open(path) as doc, self.assertRaisesRegex(ow.OwnershipError, 'no approved ownership template'):
                vr.establish_ownership(doc, doc[0], vr.frame_from_candidate(F.frame_args(fx)), 'butterfly', self.lib)
        finally:
            empty.stop()


if __name__ == '__main__':
    unittest.main()
