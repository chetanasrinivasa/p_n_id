"""Run the read-only test selection under process guards (P4 Phase 2).

Usage (from the source-tree root):
    env -u TENOVA_LIVE_CORRECTION PYTHONDONTWRITEBYTECODE=1 python tools/run_readonly_tests.py <out-dir>

Writes <out-dir>/readonly_tests.log and readonly_tests_result.json; put <out-dir> outside tracked files.

Guards installed before any test module is imported:
  * setting TENOVA_LIVE_CORRECTION to 'enabled' raises (also through mock.patch.dict, which uses __setitem__);
  * the UNGATED entrypoints that edit a PDF raise GuardTripped unconditionally:
    replacement.vector_replace.edit_document, replacement.apply.apply_vector, engine.apply;
  * the GATED entrypoints (review.apply_corrections, workbench.approve) may run only while live correction is
    disabled, so that their own read-only refusal is what the demo-mode tests exercise. If their gate ever failed,
    the work they would do reaches the blocked low-level mutators above and trips the guard.
A selected test that trips a guard fails or errors loudly; it is never counted as passed or silently skipped.

The selection is explicit. The other tests are NOT run: they set the enabling flag in their fixtures
(test_recognition, test_replacement, test_workbench, test_workflow, test_demo_mode's predicate test) or invoke
the editor or apply_vector (the remaining test_ownership tests). Their status is "not executed under the
correction-disabled constraint", not "passed". See NOT_EXECUTED below.
"""
import json
import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SELECTION = [
    # independently executed by Codex in Phase 1 (103 tests)
    'test_association', 'test_benchmark', 'test_ui_shell', 'test_validation',
    'test_demo_mode.GateTest.test_backends_refuse_before_any_work', 'test_demo_mode.CommandLineTest',
    'test_demo_mode.ReadOnlyPagesTest',
    # P4 Phase 2.0
    'test_baseline_compare', 'test_git_hooks',
    # test_ownership: tests that only build fixtures and call ownership.resolve or pure policy functions
    'test_ownership.LegendTemplateTest',
    *[f'test_ownership.SyntheticOwnershipTest.{n}' for n in (
        'test_strokes_near_each_boundary_preserved_when_disjoint', 'test_stroke_along_end_stroke_is_ambiguous',
        'test_tick_touching_end_stroke_is_ambiguous', 'test_stroke_touching_stem_end_is_ambiguous',
        'test_extra_filled_shape_disjoint_is_preserved', 'test_extra_filled_shape_on_body_is_ambiguous',
        'test_extra_filled_shape_touching_body_is_ambiguous', 'test_intersecting_unrelated_stroke_is_ambiguous',
        'test_foreign_path_crossing_body_from_outside_is_refused', 'test_second_stem_is_ambiguous',
        'test_ball_and_gate_templates_on_synthetic_symbols')],
    'test_ownership.AcceptancePolicyTest', 'test_ownership.RealDrawingOwnershipTest',
    # P4 Phase 2A/2B: C-01 regression (failed before Phase 2B) and the ownership-state tests (non-mutating)
    'test_ownership_c01', 'test_ownership_2b',
    # P4 Phase 2B-R2: Approach C engine, template library, engineer review prototype, Codex 50 cases, real drawing
    'test_geometry_exact', 'test_template_library', 'test_ownership_engine', 'test_ownership_review',
    'test_codex_phase2b_cases', 'test_ownership_real_r2',
    # Geometry checkpoint and the independent, read-only reference renderer.
    'test_geometry_checkpoint', 'test_golden_reference', 'test_reference_consensus', 'test_reference_overlap', 'test_reference_selection',
    # R2-T1: isolation of the test-only, in-memory approved-template store.
    'test_approved_fixture_store',
]
EXTRA = [s for s in os.environ.get('TENOVA_READONLY_EXTRA', '').split(',') if s]   # later phases append here

NOT_EXECUTED = {
    'test_recognition': 'module fixture sets TENOVA_LIVE_CORRECTION=enabled',
    'test_replacement': 'module fixture sets TENOVA_LIVE_CORRECTION=enabled; applies corrections',
    'test_workbench': 'module fixture sets TENOVA_LIVE_CORRECTION=enabled; approves corrections',
    'test_workflow': 'module fixture sets TENOVA_LIVE_CORRECTION=enabled; applies corrections',
    'test_demo_mode.GateTest (predicate test)': 'sets the enabling value to test the predicate',
    'test_ownership (editor/apply tests)': 'invoke edit_document or apply_vector (PDF mutation); since 2B-R2 these '
                                           'also need an approved template store (not provided: not executed)',
}


class GuardTripped(RuntimeError):
    pass


def install_guards():
    os.environ.pop('TENOVA_LIVE_CORRECTION', None)
    base = os._Environ.__setitem__

    def guarded(self, key, value):
        if key == 'TENOVA_LIVE_CORRECTION' and value == 'enabled':
            raise GuardTripped('enabling live correction is forbidden in the read-only run')
        return base(self, key, value)
    os._Environ.__setitem__ = guarded

    sys.path[:0] = [str(ROOT / 'tests'), str(ROOT)]
    import engine
    import review
    import workbench
    from replacement import apply as rapply, vector_replace as vr

    import demo_mode

    def blocked(name):
        def f(*a, **k):
            raise GuardTripped(f'{name} is blocked in the read-only run (PDF mutation / correction)')
        return f

    def gated(name, original):
        def f(*a, **k):
            if demo_mode.live_correction_enabled():
                raise GuardTripped(f'{name} called with live correction enabled')
            return original(*a, **k)       # expected to refuse through demo_mode before any work
        return f
    for mod, name in ((vr, 'edit_document'), (rapply, 'apply_vector'), (engine, 'apply')):
        setattr(mod, name, blocked(f'{mod.__name__}.{name}'))
    for mod, name in ((review, 'apply_corrections'), (workbench, 'approve')):
        setattr(mod, name, gated(f'{mod.__name__}.{name}', getattr(mod, name)))


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    os.chdir(ROOT)
    install_guards()
    names = SELECTION + EXTRA
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    t0 = time.perf_counter()
    with open(out / 'readonly_tests.log', 'w') as log:
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    tripped = [str(t) for t, tb in result.errors + result.failures if 'GuardTripped' in tb]
    res = {'selection': names, 'discovered': suite.countTestCases(), 'run': result.testsRun,
           'failures': [str(t) for t, _ in result.failures], 'errors': [str(t) for t, _ in result.errors],
           'skipped': [(str(t), r) for t, r in result.skipped],
           'expected_failures': [str(t) for t, _ in result.expectedFailures],
           'unexpected_successes': [str(t) for t in result.unexpectedSuccesses],
           'guard_tripped': tripped, 'wall_s': round(time.perf_counter() - t0, 1),
           'live_flag_at_end': os.environ.get('TENOVA_LIVE_CORRECTION'), 'not_executed': NOT_EXECUTED}
    (out / 'readonly_tests_result.json').write_text(json.dumps(res, indent=1))
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in res.items()
                      if k not in ('selection', 'not_executed')}))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
