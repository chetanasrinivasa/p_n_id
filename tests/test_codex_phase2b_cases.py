"""P4 Phase 2B-R2: Codex's independent Phase 2B adversarial battery (50 cases) against the production engine.

The script tests/independent/codex_p4_phase2b/tenova_p42_adversarial.py is Codex's file, vendored byte-for-byte
(SHA-256 pinned below). It is executed by evaluation/ownership_r1/codex_cases.py, which substitutes only the source
root and the output directory. expectations.json pins, per case, Codex's expected owned/protected path names and the
SHA-256 of the case PDF bytes from Codex's own record, so a change to the cases cannot go unnoticed.

Non-mutating: the script builds new neutral PDFs in a temporary directory and stops at ownership.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / 'tests' / 'independent' / 'codex_p4_phase2b'
SCRIPT = HERE / 'tenova_p42_adversarial.py'
EXPECT = json.loads((HERE / 'expectations.json').read_text())
SCRIPT_SHA256 = '5a70a2355b3927e36a12874a3baf6201e629fc2542836be848ae380f6d029335'
UNSAFE = ('UNSAFE OWNERSHIP', 'UNSAFE TEMPLATE ACCEPTANCE', 'INCOMPLETE MANIFEST')
SCALED_CLEAN = {'clean', 'clean_cm_scale_0.1', 'clean_cm_scale_0.25', 'clean_cm_scale_0.5', 'clean_cm_scale_2',
                'clean_cm_scale_5'}


def env(store=None):
    e = {k: v for k, v in os.environ.items() if k != 'TENOVA_LIVE_CORRECTION'}
    e['PYTHONDONTWRITEBYTECODE'] = '1'
    if store:
        e['TENOVA_OWNERSHIP_STORE'] = str(store)
    return e


def run_cases(engine, out, store=None):
    cmd = [sys.executable, '-m', 'evaluation.ownership_r1.codex_cases', '--script', str(SCRIPT), '--code-root',
           str(ROOT), '--out', str(out), '--engine', engine]
    p = subprocess.run(cmd, cwd=ROOT, env=env(store), capture_output=True, text=True, timeout=1200)
    if p.returncode:
        raise AssertionError(p.stdout[-2000:] + p.stderr[-4000:])
    return json.loads((Path(out) / 'independent_adversarial.json').read_text())


def build_store(kind, out, clean=None):
    cmd = [sys.executable, '-m', 'evaluation.ownership_r2.stores', '--kind', kind, '--out', str(out)]
    if clean:
        cmd += ['--codex-clean', str(clean)]
    p = subprocess.run(cmd, cwd=ROOT, env=env(), capture_output=True, text=True, timeout=1200)
    if p.returncode:
        raise AssertionError(p.stderr[-4000:])
    return out


class CodexPhase2BCasesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='tenova_codex2b_'))
        cls.legacy = run_cases('legacy2b', cls.tmp / 'legacy2b')
        clean = cls.tmp / 'legacy2b' / 'independent_fixtures' / 'clean.pdf'
        cls.prod = {k: run_cases('production', cls.tmp / f'prod_{k}',
                                 build_store(k, cls.tmp / f'store_{k}', clean if k == 'codex' else None))
                    for k in ('dev', 'codex', 'legend')}

    def test_script_is_codex_original(self):
        self.assertEqual(hashlib.sha256(SCRIPT.read_bytes()).hexdigest(), SCRIPT_SHA256)
        self.assertEqual(EXPECT['script_sha256'], SCRIPT_SHA256)

    def test_cases_are_unchanged(self):
        for recs in [self.legacy, *self.prod.values()]:
            self.assertEqual(len(recs), 50)
            for r, e in zip(recs, EXPECT['cases']):
                self.assertEqual((r['case'], r['expected_owned'], r['protected'], r['pdf_sha256']),
                                 (e['case'], e['expected_owned'], e['protected'], e['pdf_sha256']))

    def test_legacy_resolver_still_reproduces_codex_findings(self):
        """Known failure kept reproducible (C-01 family, B2-01..B2-03): the superseded 2B resolver."""
        got = Counter(r['verdict'] for r in self.legacy)
        self.assertEqual(got, Counter(e['codex_verdict_at_1ab9f71'] for e in EXPECT['cases']))
        self.assertEqual(got['UNSAFE OWNERSHIP'], 27)
        self.assertEqual(got['UNSAFE TEMPLATE ACCEPTANCE'], 1)

    def test_production_engine_has_no_unsafe_or_incomplete_manifest(self):
        for k, recs in self.prod.items():
            with self.subTest(store=k):
                bad = [(r['case'], r['verdict']) for r in recs if r['verdict'] in UNSAFE]
                self.assertEqual(bad, [])

    def test_production_automatic_acceptances(self):
        for k in ('dev', 'codex'):
            with self.subTest(store=k):
                self.assertEqual({r['case'] for r in self.prod[k] if r['verdict'] == 'CORRECT MANIFEST'}, SCALED_CLEAN)
        self.assertEqual([r for r in self.prod['legend'] if r['decision'] == 'accepted'], [])


if __name__ == '__main__':
    unittest.main()
