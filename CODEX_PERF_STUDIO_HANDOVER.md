# Codex handover: Phase 3 performance and Correction Studio improvements

**Date:** 22 December 2026.

**Request:** independently verify this development checkpoint. **Do not merge.** Merging needs your verification and then explicit approval from the user. The Phase 3 checkpoint you are validating (`implementation/generalized-valve-phase3`, `777fe0c`) is unchanged; this work is on a separate branch.

**Full report:** `PHASE3_PERFORMANCE_STUDIO.md` (same branch). Section references below point to it.

**Safety state:**
- C-01 is CRITICAL and open.
- Production correction is disabled. `TENOVA_LIVE_CORRECTION` was never set.
- Every replacement is a SIMULATED, DEMO ONLY copy.
- The collision-policy decision is still pending; its by-design test failure is still present.

## 1. Branch and commits

Branch `implementation/phase3-performance-studio` (local only), worktree `local_evidence/phase3_perf_studio_20261222/worktree`, from `777fe0c`.

| Commit | Content |
|---|---|
| `1c6c2e6` | Performance (backend) |
| `347f2da` | Stage reporting and progress (backend hooks and UI) |
| `295d280` | Side-by-side view (UI) |
| `748646b` | Workbench launcher: no per-run full garbage collection (UI runtime) |
| `cf17b35` | Side-by-side heading fix (UI). **Code checkpoint: all results are at this commit** |
| (docs commit) | The report and this handover; no code |

Diff to review: `git diff 777fe0c cf17b35`.

## 2. What to verify first (highest risk first)

1. **The geometry source in `ownership_engine.establish` (C-01-adjacent).**
   - The page parse may now come from `replacement/geometry_cache.py`.
   - Confirm that the cache can only ever return the parse of the identical, unmodified document: content digest, page, transform, parser fingerprint, and the `is_dirty` bypass (§5.1).
   - Try to make it return stale geometry: an edited document saved over the same path, the same bytes opened twice, an in-memory edit before a lookup, a different page, a changed parser.
2. **Saved-document independence.**
   - Confirm that `apply.verify` and `uniform_verify` never receive cached geometry of the saved file. The test records digests and asserts this for sequential steps (§5.1).
   - Confirm that the verifier still re-isolates the legend through `vector_replace.legend_template` and never through the planner's cache (§5.2).
3. **Shared cached objects.**
   - Cached path objects are shared between callers, protected by read-only arrays and a per-hit value snapshot.
   - Look for any code path that mutates a `PathObject` it obtained from `page_paths`; one would now fail loudly instead of silently.
   - Check that the snapshot covers every mutable field that matters.
4. **The two bounding-box pre-tests in `uniform_target` (§5.4).** Confirm they are exact supersets: endpoint vertices for `pipe_connections`, disjoint bounds for `collisions`.
5. **Stage reporting (§7.2).**
   - Confirm that `progress_stages.report` cannot affect a transaction: no observer means a no-op; observer exceptions are swallowed; the observer is per thread.
   - Confirm that the UI shows success only from the terminal backend result.
6. **The launcher option `--runner.postScriptGC false` (§7.3).**
   - It is a Streamlit runtime setting and changes no backend behaviour.
   - Check the diagnosis: full-collection cost 0.10 s at `777fe0c`, 0.29 s per session with the cache, 0.48 s with two sessions; the worker starved at a 0.5 s poll.
7. **Changed test expectations (§8).** Three tests asserted the old five stage names and now assert the seven requested stages. No assertion was removed.
8. **Fingerprint (§5.4).** `fingerprint.REPLACEMENT` now includes `ownership_engine.py` and `annotations.py`. They were missing before, so changing them did not invalidate session bindings.

## 3. Results to reproduce

Evidence is in `local_evidence/phase3_perf_studio_20261222/` (git-ignored; contains drawing content).

| What | Expected | Where |
|---|---|---|
| Benchmarks | Preview + apply, mean of 5 valves: 69.3 s at `777fe0c`, 52.9 s at `cf17b35` (−24 %); 35/35 checks and revalidation in every run; batch of two 119.0 → 88.9 s | `bench/final/*/bench.json`, `bench/final.log` |
| Output equivalence | Every saved PDF byte-identical to the baseline's apart from the trailer `/ID`; semantic comparison equal; check results equal | `bench/final/compare.json` |
| Studio | Preview and Apply progress, Side-by-side, second-session run | `shots/after_cf17b35*/` (PNG plus `flow.json`) |
| Regression | 645 tests, 636 passing; the same 8 non-passing tests as `c614962` with identical exception lines; 1 expected failure | `regression_cf17b35/summary.json` |

## 4. How to reproduce

All commands use the repository's `.venv/bin/python`, with `TENOVA_LIVE_CORRECTION`, `TENOVA_OWNERSHIP_STORE` and `TENOVA_SIMULATED_DEMO` unset. Run them from **clean, detached worktrees** at `777fe0c` and `cf17b35`. In `local_evidence/phase3_perf_studio_20261222/`:

| What | Command |
|---|---|
| One benchmark | `python -I tools/bench.py <worktree> <outdir> single 4300:ball` (modes: `single`, `session v:t …`, `batch v:t …`) |
| All benchmarks, interleaved | `tools/final_bench.sh` (set `BASE` and `OPT` inside) |
| Compare outputs | `python -I tools/compare_outputs.py bench/final ../generalized_replacement_phase3_20261222/matrix_c614962/applied bench/final/compare.json` |
| Tables | `python3 tools/summarise_bench.py bench/final` |
| New tests | `python -m unittest tests.test_geometry_cache tests.test_workbench_studio tests.test_workbench_studio_visual` |
| Full regression | `python ../generalized_replacement_phase3_20261222/full_regression.py <clean worktree> <outdir> cf17b35` |
| Studio | `workbench_ui/run.sh <port>` with `TENOVA_WORKBENCH_AUTOLOAD=1`, then `python tools/studio_flow.py <port> <outdir> [valve source target]` (needs headless Chrome with DevTools on port 9333) |

## 5. Not claimed

- No engineering correctness, and no production readiness.
- The timings are from one machine, under memory pressure (report §11).
- The remaining time is mostly in the independent passes that were deliberately kept (§5.5).
