# Codex handover: generalized valve replacement, Phase 3 implementation

**Date:** 22 December 2026.

**Request:** independently validate the Phase 3 implementation. **Do not merge.** Merging into the stable application branch needs your validation and then explicit approval from the user.

**Full report:** `GENERALIZED_REPLACEMENT_PHASE3.md` (same branch); section references below point to it.

**Safety state:**
- C-01 is CRITICAL and open.
- Production correction is disabled (`TENOVA_LIVE_CORRECTION` was never set in any run; the existing tests that patch it in-process are unchanged).
- Customer originals, the frozen 4300 artifact `dfa3942e…`, the tag `p4-controlled-4300-verified`, earlier branches and evidence are unchanged.
- Every replacement is a SIMULATED, DEMO ONLY copy; none is an engineering correction.

## 1. Branch and commits

Branch `implementation/generalized-valve-phase3` (local only, not pushed, not merged), worktree `local_evidence/generalized_replacement_phase3_20261222/worktree`.

| Commit | Content |
|---|---|
| `d8e11fd` | Starting point: Phase 2 documentation tip (code identical to `ea08af5`) |
| `d814638` | Checkpoint 1: `uniform_target.py`, `uniform_verify.py`, `scale_policy.json`, `plan_uniform` in `vector_replace.py`, the eleven checks in `apply.verify`, preview and backend exposure, fingerprint, tests |
| `c614962` | Checkpoint 2: one connection per pipe stroke (closed two-point subpaths), collision tests, `test_backend_requests` check count. **All results below are at this commit** |
| `62a7c13` | This handover and the implementation report; no code |

Diff to review: `git diff d8e11fd c614962`.

## 2. What to validate first (highest risk first)

1. **The new collision rule and the one existing test it breaks (§7 of the report).** `test_ownership.SyntheticOwnershipTest.test_multiple_unrelated_paths_inside_envelope_preserved_end_to_end` expects a ball to be drawn over two unrelated marks that lie on the ball's diagonals. The planner now refuses that placement. The test was **not** changed. Decide whether the refusal is the intended behaviour (our view) and, if so, how that test's expectation should be restated.
2. **Invisible SHX-text annotation boxes are reported, not refused (§4.4).** All 1,202 annotations are Square comments without an appearance stream. Check that they draw nothing, and that the `ITTEXT` glyph strokes (checked as paths) are the visible text. If you find any visible content this misses, the rule must be reverted to refusal.
3. **Port measurement (`uniform_target.end_strokes`).** Challenge the outermost-perpendicular-line rule, the merge of collinear pieces, the 0.06 pt equal-length rule and the 0.05 pt agreement with the recognition frame. Try mirrored, rotated and broken strokes.
4. **The size policy values (`replacement/scale_policy.json`).** They are provisional and drawn from one drawing. Check the bands against the Phase 2 measurements; confirm that no compact source is accepted and that no source is enlarged or reduced across classes.
5. **The eleven saved-file checks (`replacement/uniform_verify.py`).** They re-isolate the template and re-measure the ports. Confirm that they would fail on a distorted output: the frozen 4300 artifact measures 0.7112 % with the same fit (`frozen_4300_proportion.json`). Try a hand-stretched output.
6. **The one edited existing test:** `test_backend_requests` now expects `24+11` checks (`23+11` mandatory) instead of 24 (23). No assertion was removed.
7. **No valve-specific logic.** `grep` the new code for valve numbers, ids or coordinates: there are none outside tests.

## 3. Results to reproduce

Evidence is in `local_evidence/generalized_replacement_phase3_20261222/` (git-ignored; contains customer drawing content).

| What | Expected | Where |
|---|---|---|
| Baseline regression `d8e11fd` | 599 tests, the 7 known failures | `regression_baseline_d8e11fd/summary.json` |
| Regression `c614962` | 625 tests; the same 7 with identical messages, plus `test_multiple_unrelated_paths_inside_envelope_preserved_end_to_end` (by design, decision required) | `regression_c614962/summary.json` |
| Coverage matrix | 108 pairs; 15 applied with 35/35 checks and revalidation; 51 refused by the planner (compact vs standard); 39 at source ownership; 3 at the removal gate | `matrix_c614962/COVERAGE_MATRIX.md`, `stage1_previews.json`, `stage2_applied.json` |
| Five initial cases | 4300 → ball, 4081 → ball, 4303 → butterfly, 4304 → gate, 4305 → globe all applied | `matrix_c614962/applied/<valve>_to_<target>/result.json` |
| Uniform scale | 1.007092 or 1.000000 | `edit_record.uniform_plan.scale` |
| Anisotropy | ≤ 0.0007 % (backend) / ≤ 0.0018 % (independent); frozen 4300 at 0.7112 % | `result.json`, `independent_crosscheck.json`, `frozen_4300_proportion.json` |
| Port displacement | ≤ 6.1 × 10⁻⁵ pt | `independent_crosscheck.json` |
| Candidate reference | SHA-256 `118bce71…cfb562` | `candidate_reference_4300_uniform_c614962/` |

The planner-only diagnostic in `stage1_previews.json` (`diagnostic_planner`) is **information only**: it runs the planner on sources the engine refused before reaching it, using the backend's own simulated library, and never edits anything.

## 4. How to reproduce

All commands use the repository's `.venv/bin/python`, with `TENOVA_LIVE_CORRECTION`, `TENOVA_OWNERSHIP_STORE` and `TENOVA_SIMULATED_DEMO` unset (the runners enable the simulated demo in their own processes) and `OMP_NUM_THREADS=1`. Run them from a **clean, detached worktree at the commit**, never from a worktree being edited (the backend binding fingerprints the code; the regression runner requires a clean tree).

| What | Command (in `local_evidence/generalized_replacement_phase3_20261222/`) |
|---|---|
| Full regression | `python -I full_regression.py <worktree> <outdir> <commit>` |
| Unit tests only | in the worktree: `python -m unittest tests.test_uniform_replacement` |
| Coverage matrix (preview all pairs, apply every eligible one) | `P3_WORKTREE=<worktree> P3_WORKERS=3 python -I phase3_matrix.py <outdir> all` |
| Matrix tables | `python -I phase3_summarise.py <outdir>` |
| Before/after images | `python -I phase3_visuals.py <outdir>/applied/<case> …` |
| Independent cross-check (Phase 2 verifier, no repository imports) | `python -I independent_crosscheck.py <outdir>/applied` |
| Frozen reference proportion (read-only) | `python -I frozen_4300_proportion.py` |
| Candidate 4300 reference | `python -I make_candidate_reference.py <outdir>/applied/4300_to_ball <commit>` |

## 5. Not done, out of scope, or needing a decision

- No compact replacement is possible: there is no qualified compact template and no approved compact scale tolerance (D3). The mechanism exists and is tested with a hypothetical tolerance only.
- Tower-wall valves (4070, 4071, p1-g055, p1-g058) and 4302 / 4078 are refused at source ownership. In the planner-only diagnostic (report §6A.3) the legacy resolver also refuses the tower-wall valves, but the planner **would accept** 4302 / 4078 (mirrored; inserted in legend handedness) and p1-g075. Please confirm that nothing in the backend can hand the planner source paths that ownership has not established.
- p1-g075 (standard butterfly) is refused by the existing raster removal gate (1 removed-ink pixel outside the template); it also has no valve number, which the backend's existing precondition requires.
- The policy is provisional; Tenova must confirm the size bands and the 0.12 pt tolerance before any production use.
- Pipeline adjustment (Phase 2 §8.6) is not implemented and not authorized.
- No UI change. The Correction Studio can use the mechanism through the unchanged backend interface; `target_insertion.uniform_plan` carries the measurements.
