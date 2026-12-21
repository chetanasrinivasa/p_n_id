"""P4 Phase 2.0 (IV-02): the repository confidentiality hooks, tested in isolated temporary Git repositories.

Every case builds its own throw-away repository containing neutral fixture bytes only (no customer content), with
global and system Git configuration disabled and core.hooksPath pointing at a copy of tools/git-hooks/. A case
passes when `git commit` is refused (or accepted) exactly as the policy states and HEAD is unchanged on refusal.
Includes the four counterexamples of the independent Phase 1 verification (CODEX_P4_PHASE1_VERIFICATION.md).
No push is ever executed: pre-push is invoked directly.
"""
import bz2
import gzip
import io
import lzma
import os
import shutil
import tarfile
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / 'tools' / 'git-hooks'
NEUTRAL = b'NEUTRAL HOOK TEST FIXTURE - no customer content\n'


def neutral_tar(compression=''):
    """A valid TAR archive holding one neutral text file, optionally compressed (B2-05 fixtures)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w' + (':' + compression if compression else '')) as t:
        info = tarfile.TarInfo('neutral.txt')
        info.size = len(NEUTRAL)
        t.addfile(info, io.BytesIO(NEUTRAL))
    return buf.getvalue()


class Repo:
    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix='tenova_hooktest_'))
        self.hooks = self.dir.parent / (self.dir.name + '_hooks')
        shutil.copytree(HOOKS, self.hooks)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        self.env.update({'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull, 'HOME': str(self.dir),
                         'GIT_AUTHOR_NAME': 'fixture', 'GIT_AUTHOR_EMAIL': 'fixture@invalid',
                         'GIT_COMMITTER_NAME': 'fixture', 'GIT_COMMITTER_EMAIL': 'fixture@invalid'})
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'core.hooksPath', str(self.hooks))
        for rel, data in (('inputs/example.pdf', NEUTRAL + b'original A'), ('inputs/notes.txt', NEUTRAL + b'B'),
                          ('src/code.py', b'x = 1\n'), ('src/old.py', b'y = 2\n'), ('docs/figure.png', NEUTRAL),
                          ('specs/synthetic/existing.pdf', NEUTRAL + b'synthetic')):
            self.write(rel, data)
        self.git('add', '-A')
        self.git('commit', '-q', '--no-verify', '-m', 'neutral fixture base')   # fixture setup only

    def git(self, *args, check=True):
        return subprocess.run(['git', *args], cwd=self.dir, env=self.env, capture_output=True, check=check)

    def write(self, rel, data):
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def head(self):
        return self.git('rev-parse', 'HEAD').stdout.strip()

    def commit(self, *extra):
        before = self.head()
        r = self.git('commit', '-q', '-m', 'case', *extra, check=False)
        return r.returncode, before == self.head(), r.stderr.decode(errors='replace')

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)
        shutil.rmtree(self.hooks, ignore_errors=True)


class PreCommitGuardTest(unittest.TestCase):
    def setUp(self):
        self.r = Repo()

    def tearDown(self):
        self.r.cleanup()

    def refused(self, *extra):
        code, unchanged, err = self.r.commit(*extra)
        self.assertNotEqual(code, 0, 'commit was accepted')
        self.assertTrue(unchanged, 'HEAD moved although the commit was refused')
        self.assertIn('commit refused', err)
        return err

    def accepted(self, *extra):
        code, unchanged, err = self.r.commit(*extra)
        self.assertEqual(code, 0, err)
        self.assertFalse(unchanged)

    def add(self, rel, data=NEUTRAL):
        self.r.write(rel, data)
        self.r.git('add', '-f', '--', rel)

    # -- the four independent-verification counterexamples
    def test_codex_mixed_case_pdf(self):
        self.add('customer.Pdf')
        self.refused()

    def test_codex_unicode_input_path(self):
        self.add('inputs/é.txt')
        self.refused()

    def test_codex_protected_input_renamed_to_binary(self):
        self.r.git('mv', 'inputs/example.pdf', 'archive.bin')
        err = self.refused()
        self.assertIn('inputs/example.pdf', err)

    def test_codex_protected_input_renamed_into_synthetic_exemption(self):
        self.r.git('mv', 'inputs/example.pdf', 'specs/synthetic/fixture.pdf')
        self.refused()

    # -- protected inputs
    def test_new_input_refused(self):
        self.add('inputs/new.txt')
        self.refused()

    def test_upper_case_input_directory_refused(self):
        self.add('INPUTS/x.txt')
        self.refused()

    def test_modified_input_refused(self):
        self.add('inputs/notes.txt', NEUTRAL + b'changed')
        self.refused()

    def test_modified_input_with_commit_all_refused(self):
        self.r.write('inputs/notes.txt', NEUTRAL + b'changed')
        self.refused('-a')

    def test_deleted_input_refused(self):
        self.r.git('rm', '-q', 'inputs/notes.txt')
        self.refused()

    def test_rename_into_inputs_refused(self):
        self.r.git('mv', 'src/code.py', 'inputs/code.py')
        self.refused()

    def test_copy_of_protected_content_under_neutral_name_refused(self):
        self.add('data/copy.bin', (self.r.dir / 'inputs/example.pdf').read_bytes())
        err = self.refused()
        self.assertIn('identical to a protected customer input', err)

    def test_copy_of_protected_content_into_synthetic_dir_refused(self):
        self.add('specs/synthetic/copy.pdf', (self.r.dir / 'inputs/example.pdf').read_bytes())
        self.refused()

    # -- documents, images, evidence
    def test_document_and_image_names(self):
        for rel in ('my figure.PNG', 'a"quote.jpeg', 'résumé.DOCX', 'scan.TiF', 'plan.Dwg', 'line\nbreak.png',
                    'Specs/Synthetic/wrong_case.pdf', 'specs/synthetic_extra/x.pdf', 'bundle.ZIP'):
            with self.subTest(rel=rel):
                r = Repo()
                try:
                    r.write(rel, NEUTRAL)
                    r.git('add', '-f', '--', rel)
                    code, unchanged, _ = r.commit()
                    self.assertNotEqual(code, 0)
                    self.assertTrue(unchanged)
                finally:
                    r.cleanup()

    def test_deleting_a_tracked_image_refused(self):
        self.r.git('rm', '-q', 'docs/figure.png')
        self.refused()

    def test_local_evidence_and_recognition_reports_refused(self):
        for rel in ('local_evidence/r.json', 'deep/Local_Evidence/x.txt', 'recognition_report.json',
                    'out/Recognition_Report_v2.txt', 'my_recognition_report.json',
                    'local_ownership/templates/ball-legend.v1.json', 'x/Local_Ownership/authorizations/a.json'):
            with self.subTest(rel=rel):
                r = Repo()
                try:
                    r.write(rel, b'{}')
                    r.git('add', '-f', '--', rel)
                    code, unchanged, _ = r.commit()
                    self.assertNotEqual(code, 0)
                    self.assertTrue(unchanged)
                finally:
                    r.cleanup()

    def test_codex_b2_05_tar_and_compressed_tar_refused(self):
        """B2-05 (CODEX_P4_PHASE2B_VERIFICATION.md): valid bundle.tar and bundle.tar.gz were accepted."""
        cases = {'bundle.tar': neutral_tar(), 'bundle.tar.gz': neutral_tar('gz'), 'bundle.TGZ': neutral_tar('gz'),
                 'bundle.tar.bz2': neutral_tar('bz2'), 'bundle.tbz2': neutral_tar('bz2'),
                 'bundle.tar.xz': neutral_tar('xz'), 'bundle.txz': neutral_tar('xz'),
                 'notes.txt.gz': gzip.compress(NEUTRAL), 'notes.bz2': bz2.compress(NEUTRAL),
                 'notes.xz': lzma.compress(NEUTRAL), 'deep/dir/bundle.Tar': neutral_tar()}
        for rel, data in cases.items():
            with self.subTest(rel=rel):
                r = Repo()
                try:
                    r.write(rel, data)
                    r.git('add', '-f', '--', rel)
                    code, unchanged, err = r.commit()
                    self.assertNotEqual(code, 0, err)
                    self.assertTrue(unchanged)
                finally:
                    r.cleanup()

    def test_archive_content_under_a_neutral_name_refused(self):
        for rel, data in (('bundle.bin', neutral_tar()), ('data.json', neutral_tar('gz')), ('blob', neutral_tar('xz')),
                          ('payload.dat', bz2.compress(NEUTRAL)), ('x.txt', b'PK\x03\x04' + NEUTRAL)):
            with self.subTest(rel=rel):
                r = Repo()
                try:
                    r.write(rel, data)
                    r.git('add', '-f', '--', rel)
                    code, unchanged, err = r.commit()
                    self.assertNotEqual(code, 0, err)
                    self.assertTrue(unchanged)
                    self.assertIn('archive', err)
                finally:
                    r.cleanup()

    def test_archive_in_synthetic_dir_allowed_and_deletion_refused(self):
        self.add('specs/synthetic/fixture_bundle.tar.gz', neutral_tar('gz'))
        self.accepted()
        self.r.git('rm', '-q', 'specs/synthetic/fixture_bundle.tar.gz')
        self.refused()

    def test_one_violation_refuses_the_whole_commit(self):
        self.add('src/fine.py', b'z = 3\n')
        self.add('customer.pdf')
        self.refused()

    # -- legitimate changes stay committable
    def test_source_tests_docs_and_json_allowed(self):
        self.add('src/new_module.py', b'def f():\n    return 1\n')
        self.add('tests/test_new.py', b'import unittest\n')
        self.add('README.md', b'# notes\n')
        self.add('evaluation/result.json', b'{"a": 1}\n')
        self.accepted()

    def test_neutral_synthetic_fixture_allowed(self):
        self.add('specs/synthetic/new_fixture.pdf', NEUTRAL + b'new synthetic')
        self.add('specs/synthetic/existing.pdf', NEUTRAL + b'regenerated synthetic')
        self.accepted()

    def test_rename_and_delete_of_source_allowed(self):
        self.r.git('mv', 'src/code.py', 'src/code2.py')
        self.r.git('rm', '-q', 'src/old.py')
        self.accepted()

    def test_initial_commit_without_head(self):
        d = Path(tempfile.mkdtemp(prefix='tenova_hooktest_unborn_'))
        try:
            env = dict(self.r.env, HOME=str(d))
            run = lambda *a: subprocess.run(['git', *a], cwd=d, env=env, capture_output=True)  # noqa: E731
            run('init', '-q')
            run('config', 'core.hooksPath', str(self.r.hooks))
            (d / 'a.py').write_bytes(b'x = 1\n')
            (d / 'inputs').mkdir()
            (d / 'inputs' / 'b.txt').write_bytes(NEUTRAL)
            run('add', 'a.py')
            self.assertEqual(run('commit', '-q', '-m', 'ok').returncode, 0)
            run('add', 'inputs/b.txt')
            self.assertNotEqual(run('commit', '-q', '-m', 'bad').returncode, 0)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class PrePushTest(unittest.TestCase):
    def test_every_push_is_refused_without_pushing(self):
        r = Repo()
        try:
            p = subprocess.run([str(r.hooks / 'pre-push'), 'origin', 'file:///nonexistent'],
                               input=b'refs/heads/main ' + b'0' * 40 + b' refs/heads/main ' + b'0' * 40 + b'\n',
                               cwd=r.dir, env=r.env, capture_output=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn(b'push refused', p.stderr)
            p = subprocess.run([str(r.hooks / 'pre-push')], input=b'', cwd=r.dir, env=r.env, capture_output=True)
            self.assertEqual(p.returncode, 1)
        finally:
            r.cleanup()


if __name__ == '__main__':
    unittest.main()
