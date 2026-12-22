"""Redesigned Correction Studio (feature/correction-studio-visual-review): the success gate, verification grouping,
routing and progress wording. The real 4300 correction through the job runner is in tests.test_workbench_studio.

Run: python -m unittest tests.test_workbench_studio_visual
"""
import copy
import re
import unittest
from pathlib import Path

from workbench_ui import jobs
from workbench_ui.views import studio_visual as V

ROOT = Path(__file__).resolve().parents[1]

# The verification check names the backend emits (replacement/apply.py), for a butterfly -> ball replacement.
NAMES = [
    'Original drawing unchanged (SHA-256 matches validated input)', 'Revised PDF is a separate file',
    'Page count and page size preserved', 'Layers (OCGs) preserved: names, objects, default visibility',
    'Annotations preserved', 'Marked DEMO ONLY (metadata and stamp)', 'No other PDF object or shared resource modified',
    'Ownership manifest re-derived from the original document',
    'Removed paths are exactly the ownership manifest re-derived from the original document',
    'Removed ink lies on the butterfly template and accounts for it (raster audit)',
    'All other vector paths identical and in the same drawing order',
    'Unrelated paths in and around the symbol envelope preserved', 'Pipeline segments and endpoints unchanged',
    'Text unchanged (page text and SHX text annotations), apart from the stamp',
    'Original butterfly geometry absent from revised PDF',
    'Replacement belongs to the same optional-content group object as the removed symbol',
    'Replacement in the same layer (I15P FITTINGS) with the original stroke properties',
    'Replacement geometry placed at the symbol frame (scale, orientation)',
    'Revised PDF re-recognised from vectors: ball at the symbol location',
    'Connection ports unchanged (position and connection state)', 'Valve tag still read identically after replacement',
    'All other recognised symbols unchanged', 'No rendered change outside the replaced symbol ink and stamp',
    'Rendered region re-recognised as ball (raster only, non-mandatory)',
]


def check(name, status='PASS', mandatory=True):
    return {'check': name, 'status': status, 'passed': status == 'PASS', 'mandatory': mandatory, 'detail': ''}


def applied_job():
    checks = [check(n, mandatory='non-mandatory' not in n) for n in NAMES]
    tx = {'status': 'APPLIED', 'original_unchanged': True, 'revalidation': {'passed': True, 'rows': []},
          'steps': [{'change': {'verification': {'passed': True, 'checks': checks}}}]}
    return {'state': 'applied', 'result': tx}


class SuccessGateTest(unittest.TestCase):
    def test_verified_only_when_every_mandatory_check_passes(self):
        self.assertTrue(V._verified(applied_job()))

    def test_supplementary_inconclusive_does_not_block_but_mandatory_does(self):
        j = applied_job()
        j['result']['steps'][0]['change']['verification']['checks'][-1].update(status='INCONCLUSIVE', passed=False)
        self.assertTrue(V._verified(j))                     # the raster cross-check is supplementary
        j = applied_job()
        j['result']['steps'][0]['change']['verification']['checks'][0].update(status='INCONCLUSIVE', passed=False)
        self.assertFalse(V._verified(j))                    # an inconclusive mandatory check is never a success

    def test_no_success_without_revalidation_original_integrity_or_backend_acceptance(self):
        for path, value in ((('revalidation', 'passed'), False), (('original_unchanged',), False),
                            (('status',), 'FAILED_NO_CHANGES')):
            j = copy.deepcopy(applied_job())
            target = j['result']
            for k in path[:-1]:
                target = target[k]
            target[path[-1]] = value
            self.assertFalse(V._verified(j), path)
        self.assertFalse(V._verified({'state': 'failed', 'result': {}}))
        self.assertFalse(V._verified(None))


class VerificationGroupingTest(unittest.TestCase):
    def test_every_check_is_grouped_once_into_the_four_groups(self):
        groups = V._group_checks([check(n) for n in NAMES])
        self.assertEqual(list(groups), ['Document integrity', 'Geometry preservation', 'Replacement correctness',
                                        'Visual verification'])
        self.assertEqual(sum(len(g) for g in groups.values()), len(NAMES))
        where = {c['check']: k for k, g in groups.items() for c in g}
        self.assertEqual(where['Ownership manifest re-derived from the original document'], 'Replacement correctness')
        self.assertEqual(where['Original drawing unchanged (SHA-256 matches validated input)'], 'Document integrity')
        self.assertEqual(where['Pipeline segments and endpoints unchanged'], 'Geometry preservation')
        self.assertEqual(where['Rendered region re-recognised as ball (raster only, non-mandatory)'], 'Visual verification')
        self.assertTrue(all(groups.values()))


class WiringTest(unittest.TestCase):
    def test_app_routes_the_studio_to_the_redesign_and_replaces_the_banner_everywhere(self):
        app = (ROOT / 'workbench_ui' / 'app.py').read_text()
        self.assertIn('studio_visual as studio', app)
        self.assertNotIn('status_strip', app)

    def test_every_workspace_opens_with_the_demo_mode_disclosure(self):
        """The banner is replaced by the header Demo mode indicator: each of the five workspaces renders it before
        anything else (also when no drawing is loaded), and the Studio header shares the same disclosure."""
        views = ROOT / 'workbench_ui' / 'views'
        for name in ('library', 'explorer', 'recognition', 'pipelines', 'validation'):
            body = (views / f'{name}.py').read_text().split('def render():', 1)[1]
            first = body.strip().splitlines()[0].strip()
            self.assertTrue(first.startswith('W.header('), (name, first))
            self.assertLess(body.index('W.header('), body.index('state.require_documents()'), name)
        self.assertIn('workspace.demo_status()', (views / 'studio_visual.py').read_text())
        text = (views / 'workspace.py').read_text()
        for needed in ('SIMULATED DEMONSTRATION', 'not for engineering use', 'Production correction disabled',
                       'Independent review C-01 open', 'simulated approvals off', 'T.LIMITATIONS'):
            self.assertIn(needed, text)

    def test_progress_uses_observed_stages_in_plain_words_without_percentages(self):
        self.assertEqual([k for k, _ in jobs.STAGES],
                         ['prepare', 'source', 'align', 'write', 'verify', 'revalidate', 'finalize'])
        self.assertEqual(jobs.STAGE_LABEL['prepare'], 'Preparing replacement')
        self.assertEqual(jobs.STAGE_LABEL['finalize'], 'Finalizing corrected PDF')
        self.assertEqual([k for k, _ in jobs.PREVIEW_STAGES], ['prepare', 'source', 'align'])
        src = (ROOT / 'workbench_ui' / 'views' / 'studio_visual.py').read_text()
        self.assertIsNone(re.search(r'\d+\s*%', src))

    def test_save_pdf_is_gated_on_a_verified_working_copy_and_labelled_not_for_engineering_use(self):
        src = (ROOT / 'workbench_ui' / 'views' / 'studio_visual.py').read_text()
        self.assertIn("disabled=not valid", src)
        self.assertIn('NOT_FOR_ENGINEERING_USE', src)
        self.assertIn('Replace Component', src)
        self.assertNotIn('Manual Operation', src)


if __name__ == '__main__':
    unittest.main()
