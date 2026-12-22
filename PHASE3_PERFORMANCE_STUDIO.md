# Phase 3: replacement performance and Correction Studio improvements

**Date:** 22 December 2026. **Status:** development checkpoint for independent Codex verification. Not merged, not pushed.

**Safety state:**
- C-01 is CRITICAL and open.
- Production correction is disabled. `TENOVA_LIVE_CORRECTION` was never set in any run.
- Every replacement is a SIMULATED, DEMO ONLY copy.
- Customer originals, the frozen 4300 artifact `dfa3942e…`, the Phase 3 branch and Codex's worktrees are unchanged.
- The pending collision-policy decision is unchanged. Its by-design test failure is still present (§9).

## 1. Summary

| Item | Result |
|---|---|
| Branch | `implementation/phase3-performance-studio`, from `777fe0c` (Phase 3 checkpoint, unchanged and still available for Codex) |
| Worktree | `local_evidence/phase3_perf_studio_20261222/worktree` |
| Backend, single replacement (benchmark, mean of 5 valves) | Preview + apply **69.3 s → 52.9 s (−24 %)**: preview 11.5 → 6.6 s, apply 57.7 → 46.3 s. Every case is between 49.6 and 54.8 s. Cold load 35.1 → 36.5 s (+1.4 s, cache seeding) |
| Studio, backend-logged (§4.1) | Preview 7.6 s, and 3.3 s in a second session (baseline app: 14.8 s, browser-timed). Apply 44.9 s and 44.7 s (baseline app: 97–129 s as shipped, 59.2 s with the same launcher fix) |
| Saved PDFs | Byte-identical to the baseline's apart from the trailer `/ID`, in every benchmarked case (§6) |
| Verification | All 35 checks unchanged, with the same mandatory/advisory status; saved-document verification still parses the saved file independently; legend still re-isolated independently by the verifier |
| Regression | 645 tests, 636 passing. The same 8 non-passing tests as Phase 3, with identical exception text (the 7 known failures and the by-design collision-policy test), and 1 expected failure. The 20 additional tests are new and pass |
| Studio | Side-by-side view with headings, borders and a fixed divider; stage-by-stage progress for Preview and Apply |
| Found and fixed during testing | A background Preview could stall for over 10 minutes in a second browser session (§7.3). The Side-by-side headings were half covered (§7.1) |

The task brief gave a baseline of 85.2 s per replacement (13.5 s preview + 71.7 s apply). That figure came from my earlier profile, which used line-level monitoring. Line monitoring slows tight Python loops heavily, so it overstated the real time. Measured without line monitoring, under identical conditions (§3), the real baseline is 69.3 s for preview + apply, and the optimized build takes 52.9 s (§4). That is below the requested 55–60 s. All numbers in this report are measured, not estimated.

## 2. Commits

| Commit | Content |
|---|---|
| `1c6c2e6` | Performance: session geometry cache, linear-time annotation boxes, exact bounding-box pre-tests; fingerprint gap fixed; `tests/test_geometry_cache.py` |
| `347f2da` | Studio: stage reporting from the backend (`replacement/progress_stages.py`), background Preview, progress display, tests |
| `295d280` | Studio: Side-by-side view |
| `748646b` | Workbench launcher: no forced full garbage collection after every rerun (fix for §7.3) |
| `cf17b35` | Studio: Side-by-side headings no longer covered by the canvas (fix for §7.1) |
| (this commit) | This report and the Codex handover; no code |

Diff to review: `git diff 777fe0c cf17b35` (19 files). Performance and UI changes are in separate commits. Backend code has been unchanged since `347f2da`.

## 3. How it was measured

- **Tool:** `local_evidence/phase3_perf_studio_20261222/tools/bench.py`. It drives `BackendSession`, the path the Studio uses: cold load with OCR, `preview`, `apply_requests`.
  - Timing is wall clock per stage.
  - Inside each stage, the inclusive time of named functions is taken with `sys.monitoring` call and return events on those functions only. No line events are used.
- **Baseline:** `777fe0c` in a clean detached worktree. **Optimized:** `cf17b35` in a clean detached worktree.
- **Conditions:** identical environment for both builds (`TENOVA_*` unset, `OMP_NUM_THREADS` unset, same interpreter, PyMuPDF 1.26.7). Runs were interleaved per case (baseline, then optimized), one at a time, with nothing else benchmarked concurrently. The reference case was repeated in the opposite order.
- **Outputs:** every saved PDF is kept with its SHA-256 (`bench/final/<run>/`).
- **Driver:** `tools/final_bench.sh`. **Comparison:** `tools/compare_outputs.py`. **Tables:** `tools/summarise_bench.py`.

## 4. Before and after

#### Single replacement, fresh session (wall clock, seconds)

| Case | Orientation | Build | Cold load | Preview | Apply | Preview + apply | Change | Checks | Revalidation |
|---|---|---|---|---|---|---|---|---|---|
| 4300 → ball | horizontal | 777fe0c | 33.0 | 11.8 | 58.15 | 69.9 |  | 35/35 | True |
| 4300 → ball | horizontal | cf17b35 | 36.2 | 7.4 | 47.07 | 54.4 | -22 % | 35/35 | True |
| 4081 → ball | horizontal | 777fe0c | 35.5 | 12.4 | 60.26 | 72.7 |  | 35/35 | True |
| 4081 → ball | horizontal | cf17b35 | 36.5 | 7.7 | 46.23 | 53.9 | -26 % | 35/35 | True |
| 4303 → butterfly | vertical | 777fe0c | 35.5 | 11.8 | 58.23 | 70.0 |  | 35/35 | True |
| 4303 → butterfly | vertical | cf17b35 | 36.2 | 6.7 | 48.07 | 54.8 | -22 % | 35/35 | True |
| 4304 → gate | vertical | 777fe0c | 35.3 | 11.1 | 56.36 | 67.4 |  | 35/35 | True |
| 4304 → gate | vertical | cf17b35 | 37.1 | 6.0 | 45.63 | 51.6 | -24 % | 35/35 | True |
| 4305 → globe | horizontal | 777fe0c | 36.1 | 10.6 | 55.65 | 66.3 |  | 35/35 | True |
| 4305 → globe | horizontal | cf17b35 | 36.4 | 5.1 | 44.43 | 49.6 | -25 % | 35/35 | True |
| **mean of 5** | | 777fe0c | 35.1 | 11.5 | 57.7 | 69.3 |  | | |
| **mean of 5** | | cf17b35 | 36.5 | 6.6 | 46.3 | 52.9 | -24 % | | |

#### Apply broken down (inclusive seconds of the named function; independent passes are kept)

| Case | Build | saved-doc verification | revalidation | edit | source re-detection | native accounting | recognition calls (s) | page_paths calls |
|---|---|---|---|---|---|---|---|---|
| 4300 → ball | 777fe0c | 23.19 | 15.15 | 11.27 | 8.29 | 3.63 | 3 (19.90) | 9 (11.09 s) |
| 4300 → ball | cf17b35 | 21.03 | 15.93 | 2.81 | 7.45 | 3.19 | 3 (19.69) | 7 (8.46 s) |
| 4081 → ball | 777fe0c | 23.60 | 15.90 | 12.41 | 8.13 | 3.75 | 3 (20.05) | 9 (11.86 s) |
| 4081 → ball | cf17b35 | 20.32 | 15.51 | 2.93 | 7.55 | 3.29 | 3 (19.40) | 7 (8.27 s) |
| 4303 → butterfly | 777fe0c | 23.37 | 15.85 | 10.67 | 8.55 | 3.56 | 3 (20.35) | 9 (12.04 s) |
| 4303 → butterfly | cf17b35 | 19.80 | 16.12 | 3.90 | 8.70 | 3.79 | 3 (21.02) | 7 (8.46 s) |
| 4304 → gate | 777fe0c | 22.06 | 16.15 | 9.63 | 9.09 | 3.63 | 3 (20.87) | 9 (11.54 s) |
| 4304 → gate | cf17b35 | 18.81 | 15.88 | 3.23 | 8.69 | 3.23 | 3 (20.32) | 7 (8.33 s) |
| 4305 → globe | 777fe0c | 21.72 | 16.20 | 9.39 | 8.15 | 3.77 | 3 (20.35) | 9 (11.62 s) |
| 4305 → globe | cf17b35 | 18.14 | 15.61 | 3.19 | 8.11 | 3.27 | 3 (19.86) | 7 (8.33 s) |

#### Preview broken down (inclusive seconds)

| Case | Build | ownership | planner | annotation boxes | collisions | pipe connections | page_paths |
|---|---|---|---|---|---|---|---|
| 4300 → ball | 777fe0c | 2.33 | 6.61 | 2.70 | 1.64 | 0.69 | 2.13 (2×) |
| 4300 → ball | cf17b35 | 1.89 | 5.22 | 0.11 | 0.18 | 0.25 | 1.57 (1×) |
| 4081 → ball | 777fe0c | 2.57 | 6.98 | 2.75 | 1.72 | 0.77 | 2.23 (2×) |
| 4081 → ball | cf17b35 | 1.95 | 5.51 | 0.11 | 0.17 | 0.21 | 1.54 (1×) |
| 4303 → butterfly | 777fe0c | 3.08 | 5.68 | 2.95 | 1.74 | 0.72 | 2.21 (2×) |
| 4303 → butterfly | cf17b35 | 2.65 | 3.80 | 0.12 | 0.17 | 0.22 | 1.58 (1×) |
| 4304 → gate | 777fe0c | 3.42 | 4.69 | 2.85 | 1.71 | 0.76 | 2.24 (2×) |
| 4304 → gate | cf17b35 | 2.87 | 2.84 | 0.11 | 0.18 | 0.21 | 1.61 (1×) |
| 4305 → globe | 777fe0c | 2.66 | 5.00 | 2.81 | 1.71 | 0.73 | 2.35 (2×) |
| 4305 → globe | cf17b35 | 1.88 | 3.00 | 0.11 | 0.18 | 0.22 | 1.51 (1×) |

#### Session (three replacements in one session)

| Build | Cold load | Step | Preview | Apply | Checks | Revalidation |
|---|---|---|---|---|---|---|
| 777fe0c | 36.79 | 4300->ball | 12.43 | 59.62 | {'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34} | True |
| 777fe0c |  | 4305->globe | 9.26 | 55.54 | {'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34} | True |
| 777fe0c |  | 4303->gate | 10.48 | 57.73 | {'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34} | True |
| cf17b35 | 37.33 | 4300->ball | 7.29 | 47.82 | {'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34} | True |
| cf17b35 |  | 4305->globe | 5.45 | 46.7 | {'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34} | True |
| cf17b35 |  | 4303->gate | 4.93 | 47.92 | {'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34} | True |

#### Batch (two replacements in one transaction)

| Build | Cold load | Step | Preview | Apply | Checks | Revalidation |
|---|---|---|---|---|---|---|
| 777fe0c | 37.76 | 4081:ball + 4304:gate | 21.92 | 97.09 | [{'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34}, {'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34}] | True |
| cf17b35 | 37.12 | 4081:ball + 4304:gate | 11.38 | 77.48 | [{'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34}, {'pass': 35, 'fail': 0, 'inconclusive': 0, 'total': 35, 'mandatory': 34}] | True |

#### Repeat of 4300 → ball in the opposite order

| Run | Build | Cold load | Preview | Apply |
|---|---|---|---|---|
| single_4300_ball_base | 777fe0c | 33.05 | 11.77 | 58.15 |
| single_4300_ball_opt | cf17b35 | 36.19 | 7.36 | 47.07 |
| single_4300_ball_opt_r2 | cf17b35 | 37.8 | 7.39 | 47.96 |
| single_4300_ball_base_r2 | 777fe0c | 37.57 | 13.12 | 62.23 |

Environment: Python 3.12.3, PyMuPDF 1.26.7, 8 CPUs, OMP_NUM_THREADS None; worktrees clean: True; original unchanged in every run: True; load average before runs 1.36–3.42.

#### Reading the tables

- **Repeated runs:** the reference case was measured twice per build, in opposite order. Preview + apply was 69.9 and 75.4 s for the baseline, and 54.4 and 55.4 s for the optimized build. Every optimized single case is faster than every baseline single case.
- **Preview:** the gains come from the annotation boxes (2.7–3.0 s → 0.11 s), collisions (1.6–1.7 s → 0.17 s), pipe connections (0.7 s → 0.2 s) and one fewer page parse (the engine's parse comes from the cache).
- **Apply:** the edit's ownership parse comes from the cache, together with the same planner gains, so the edit falls from 9.4–12.4 s to 2.8–3.9 s. Saved-document verification falls by 2.2–3.6 s, because its re-derivation from the *original* uses the cached parse; its parses of the *saved* file are unchanged.
- **Unchanged by design:** revalidation (15–16 s), source re-detection (about 8 s) and native accounting (about 3.5 s) are independent passes (§5.5).
- **Repeated replacements in one session:** each step works on a new working copy, so its first parse is a miss. Later lookups of that copy within the step are hits. Apply time per step stays about 47 s, and preview falls to 4.9–5.5 s after the first.
- **Batch of two:** 119.0 s → 88.9 s (−25 %).
- **Cold load:** about 1.4 s slower, because the registry build seeds the cache (parse, read-only flags, snapshot).

### 4.1 In the Correction Studio

Measured by driving the real Studio in headless Chrome (`tools/studio_flow.py`). Times come from the backend's own job log (start to terminal state). The browser's view of the same steps is slightly longer, because it waits for the page to redraw.

| Build | Launcher | Session | Case | Preview: backend (browser) | Apply: backend (browser) |
|---|---|---|---|---|---|
| 777fe0c | as shipped | new session in a process with earlier sessions | 4300 → ball | – (14.9 s; synchronous, not logged) | 128.6 s (140.9 s) |
| 777fe0c | as shipped | new session in a process with earlier sessions | 4305 → globe | – (11.4 s) | 97.3 s (108.5 s) |
| 777fe0c | `postScriptGC false` (environment variable) | first | 4300 → ball | – (14.8 s) | 59.2 s (70.7 s) |
| 295d280 | as shipped (before the §7.3 fix) | first | 4300 → ball | 34.6 s (36.6 s) | 85.6 s (97.5 s) |
| 295d280 | as shipped (before the §7.3 fix) | second | 4305 → globe | **did not finish in 600 s** | – |
| **cf17b35** | `run.sh` (fix included) | first | 4300 → ball | **7.6 s** (9.9 s) | **44.9 s** (55.9 s) |
| **cf17b35** | `run.sh` (fix included) | second | 4305 → globe | **3.3 s** (6.9 s) | **44.7 s** (55.9 s) |

These app runs were sequential, not interleaved, on a machine also running the user's 8517 app and Chrome. They show behaviour, and they attribute the gain between the launcher fix and the code changes. The controlled comparison is §4.

## 5. What changed, and why it is safe

### 5.1 Redundant parsing of the original page (task A)

A caller trace of one 4300 → ball replacement (`trace_4300_ball.json`) shows 18 `contentstream.page_paths` calls: 5 at load, 2 in preview and 11 in apply. Each parse of PSO-3005 (about 22,000 paths) costs about 1.6 s.

- **Now shared:** four calls parse the same unchanged original page for the ownership engine. They are the simulated registry build at load, the preview's ownership review, the edit's ownership, and the verifier's ownership re-derivation from the original. They now share one parse.
- **Now bound to the legend bytes:** the preview's legend parse (§5.2).
- **Unchanged:** the other calls are independent recognition and association passes and saved-document parses, and remain exactly as they were (§5.5).

`replacement/geometry_cache.py` keeps the parse of an **unmodified** page for the session:

- **Binding:** an entry is used only if every element of its key matches:
  - the SHA-256 of the complete document content (every object's source and every raw stream, plus object and page counts; 0.016 s), recomputed at every lookup;
  - the page number, page xref and page transformation matrix;
  - the parser fingerprint (`contentstream.py` source, PyMuPDF and NumPy versions).
- **Dirty documents bypass the cache:** a document with unsaved in-memory edits (`doc.is_dirty`) is always parsed directly. This covers the document being edited, and every sequential or batch step.
- **Saved documents are never served from the cache.** Each saved output has different content, so its digest differs.
  - `test_sequential_replacements_identical_with_and_without_cache_and_stale_preview_refused` records every digest looked up during each step of a sequential run. It asserts that the file saved by that step is never among them, and that the outputs are byte-identical (apart from `/ID`) to an uncached run.
  - A saved file becomes an original only as the *input* of the next step. Being immutable from then on, it may then be cached.
- **Immutability:**
  - Cached path objects are shared between callers.
  - Their NumPy arrays are set read-only, so any write fails loudly.
  - On every hit, a value snapshot of the remaining mutable fields (spans, paint, clip, layer, operators, raw operands, graphics state) is compared with the snapshot taken at parse time. A mismatch raises `GeometryCacheError` and drops the entry.
  - Tests mutate a cached state value and a raw operand and assert the refusal.
- **Lifetime:** at most 4 pages per session, least recently used first. Nothing is persisted; the cache dies with the session.

The only change in decision code is the line in `ownership_engine.establish` that obtains `objs`. It now asks the session cache, which returns exactly what `page_paths` returns. This line is next to the C-01 ownership logic, so it is listed first for Codex in the handover. No ownership, removal-gate or graphics-state decision was changed.

### 5.2 Legend geometry (task B)

- **Planner:** `plan_uniform` (preview and edit) takes the qualified legend template from the cache. The key binds:
  - the SHA-256 of the legend file's bytes and the target type;
  - the legend symbol's frame and region;
  - the legend exclude layers and the scale policy (canonical JSON);
  - the digest of the approved template set;
  - the replacement engine fingerprint.
- **Legend parse:** `_legend_paths` now hashes the legend bytes and opens the legend from those same bytes. A replaced or edited legend file therefore cannot hit an old entry; before this change, the cache was keyed by path only.
- **Verifier:** the saved-file verifier (`uniform_verify._template`) still calls `vector_replace.legend_template` directly and re-isolates the legend independently. It never consults the cache.

### 5.3 Annotation boxes (task C)

`page_text_boxes` read the 1,202 annotations one at a time through `page.annots()`, which is quadratic in PyMuPDF for this page: 2.76 s. It now uses the existing bulk reader `annotations.page_annots`, which takes 0.11 s.

A test keeps the previous implementation as a reference. It asserts that the resulting box list is identical, in order: every text word and all 1,202 annotations, each with its rectangle and its kind (with or without an appearance stream). Visibility and collision policies are unchanged.

### 5.4 Other safe optimizations (task D)

- **Exact bounding-box pre-tests** in `uniform_target.pipe_connections` and `uniform_target.collisions`. Each skips only objects that cannot pass the exact test, and the exact test still decides every remaining object:
  - **Pipe connections:** every straight-segment endpoint is a vertex of the path, so a path whose bounding box is farther than the search radius from both ports cannot contribute.
  - **Collisions:** geometries with disjoint bounds cannot intersect.
  - Both pre-tests keep a margin of 10⁻⁶ pt.
- **Equivalence tests:** the pre-tests change no planner result for ball, gate, butterfly and globe targets or for a compact refusal. The editor's output is identical with and without the cache.
- **Fingerprint gap fixed:** `fingerprint.REPLACEMENT` did not include `ownership_engine.py` or `annotations.py`, so changing them did not invalidate session bindings. Both are now included, together with the two new modules.

### 5.5 Deliberately not changed

These were kept, because they are independent verification or recognition passes ("do not consolidate independent recognition or verification passes merely to improve execution time"):

- the source re-detection before the edit (recognition, without OCR);
- the saved-document verification, which re-parses the saved file and re-isolates the legend;
- the revalidation, which reruns recognition with OCR and association on the saved copy;
- native accounting.

Options considered and **not** taken, each of which would have reused an earlier result inside an independent check:

- reusing the edit's parse in the reopen-integrity check;
- caching native accounting's `get_drawings` of the original;
- pre-filtering legend objects before the ownership engine sees them.

No parallelism was added.

## 6. Output equivalence and the PDF hash difference

Every saved PDF from both builds was compared (`bench/final/compare.json`):

- bytes, after normalizing only the trailer `/ID`;
- per-layer path counts and geometry digests from `get_drawings`;
- content-stream digests;
- annotations (type, rectangle, flags, info, appearance presence);
- OCG names and visibility;
- check names, status and mandatory flags;
- revalidation results.

All 10 compared outputs (six single runs, three session steps, one batch transaction) are byte-identical to the baseline's after normalizing the trailer `/ID`. All semantic comparisons are equal, and all check names, statuses, mandatory flags and revalidation results are equal. No exception was found.

The five single cases are also byte-identical (apart from `/ID`) to the Phase 3 matrix outputs of the same pairs (`matrix_c614962/applied/*/SAVED_*.pdf`).

**The hash difference is metadata only.** PyMuPDF writes a new random trailer `/ID` at every save, so two saves of identical content never share a SHA-256. After replacing the two `/ID` strings with a constant, the files are byte-identical, and all objects and streams are identical.

The optimized 4300 → ball output is therefore also byte-identical (apart from `/ID`) to the Phase 3 candidate reference `118bce71…`, which is a byte-identical copy of the matrix `c614962` output.

## 7. Correction Studio

### 7.1 Side-by-side view (task 2)

- **Layout:** two equal panels headed **Original Drawing** and **Corrected Drawing** (20 px, bold), each with a 1 px border (`#CBD5E0`) and 10 px radius.
- **Divider:** 3 px neutral grey (`#9AA5B1`), drawn by the panel row outside both canvases. It spans the full panel height and ignores the pointer, so zoom, pan and resizing cannot move or hide it.
- **Canvases:** both have the same height. Each loses only the heading row (72 px) compared with the single view.
- **Unchanged:** synchronized zoom and pan (`sync='studio_visual'`), selection and highlighting. The Original and Corrected views and all other screens are unchanged.
- **Fix during testing:** the first version (`295d280`) let the canvas cover the lower half of each heading. Streamlit gives markdown a negative bottom margin, so the 26 px heading occupied only 10 px. `cf17b35` removes that margin for the panel headings, using the same rule the view switcher already used.
- **Measured at 1920×1080 and 1366×768:** heading at 187–213 px, canvas from 219 px, equal panel widths, divider 3 px.

### 7.2 Progress feedback (task 3)

- **Stages:** `replacement/progress_stages.py` defines the seven requested stages. The backend calls `report(key)` where it actually reaches each stage:

| Stage | Reported in | Preview | Apply |
|---|---|---|---|
| 1 Preparing replacement | `simulated_demo.preview`; `demo_correction.requests.apply_requests` after request validation | ✓ | ✓ |
| 2 Verifying source valve geometry | `simulated_demo.preview` before the ownership review; `apply.apply_vector` before re-detection | ✓ | ✓ |
| 3 Aligning replacement symbol | `simulated_demo.preview` and `vector_replace.edit_document`, before `plan_uniform` | ✓ | ✓ |
| 4 Applying vector changes | `edit_document`, before the content-stream edit | | ✓ |
| 5 Verifying saved drawing | `apply_vector`, before `verify` | | ✓ |
| 6 Revalidating components and connectivity | `apply_requests`, before `_revalidate` | | ✓ |
| 7 Finalizing corrected PDF | `apply_requests`, before native accounting and publication | | ✓ |

- **Reporting only:**
  - Without an observer, `report` does nothing.
  - An observer's exception is logged and swallowed, so an observer can neither abort nor alter a transaction.
  - The observer lives in a context variable and belongs to the calling thread only.
- **Interface:** `BackendSession.preview` and `apply_requests` accept an optional `stage=` callback. This is additive; `BACKEND_INTERFACE_CONTRACT.md` is updated and existing callers are unchanged.
- **Page behaviour:**
  - Preview now runs as a background job, like Apply, so the page stays responsive.
  - The panel shows "Stage k of N: …", completed stages with the time each was reached, an indeterminate activity bar (no percentages, because no stage reports a fraction of completed work) and the elapsed time.
  - Selection, Preview and Apply are disabled while either job runs. A second Preview or Apply on the same working copy is refused (`jobs.Busy`).
- **Completion:**
  - Success is shown only from the backend's terminal result. Reaching stage 7 is not completion (test `test_completion_is_shown_only_from_the_terminal_backend_result`).
  - A refusal shows the backend's reason. A failed verification shows the failed checks, as before.
- **Fallback:** for a backend without `stage=`, the earlier artefact watcher still reports the five stages it can observe.

### 7.3 Defect found and fixed: a Preview stalled in a second session

The first end-to-end screenshot run found a real defect:

- **Symptom:** in the second browser session of one app process, a Preview stayed at "Verifying source valve geometry" for more than 10 minutes. The first session's Preview took 34.6 s, against 7 s in the benchmark.
- **Diagnosis:**
  - Per-thread CPU accounting showed the worker thread receiving under 1 % CPU while the process ran at 110 %.
  - A thread dump (temporary `faulthandler`, not committed) showed the main thread garbage-collecting.
  - Streamlit runs `gc.collect(2)` after every script run (`runner.postScriptGC`, default on). That includes each progress poll.
  - With the geometry cache, a session holds about 1.4 million Python objects.
- **Measured cost of one full collection:**

| Build | One session | Two sessions |
|---|---|---|
| `777fe0c` | 0.10 s | 0.10 s |
| `cf17b35` | 0.29 s | 0.48 s |

- **Effect:** at a 0.5 s poll, the collections held the interpreter lock almost continuously. The same mechanism made Apply in the app about twice as slow as the benchmark even at `777fe0c`, which polled once a second.
- **Fix (`748646b`):**
  - The workbench launcher passes `--runner.postScriptGC false`. Python's own generational collection is unchanged.
  - Preview polls once a second.
  - A test guards the launcher option.
- **Verified:** after the fix, the same two-session sequence took 7.6 s and 3.3 s for the two Previews, and 44.9 s and 44.7 s for the two Applies.
- **Attribution:** the baseline `777fe0c` app with the same launcher option, measured separately, took 59.2 s for Apply (§4.1). The app-level gain is therefore partly the launcher fix and partly the code changes; §4.1 reports them separately.
- **Cost of the cache:** the cache holds the parsed page for the session's lifetime: about 22,000 path objects with roughly 530,000 lists and tuples. A full collection over this heap takes 0.29 s instead of 0.10 s. Python triggers such collections rarely, but this memory and collection cost is a real trade-off of the cache.

### 7.4 Screenshots and progress evidence

`local_evidence/phase3_perf_studio_20261222/shots/` (git-ignored; contains drawing content). Each run directory also has `flow.json`, which records the visible progress text and the Preview/Apply button states at each capture.

| Directory | Build | Content |
|---|---|---|
| `before_777fe0c/` | 777fe0c | `01_selected` … `07_side_by_side_1366x768`: the static "Preparing the preview" note; four generic stages for Apply; the side-by-side view without headings or divider |
| `after_cf17b35/` | cf17b35 | The same steps. `02_preview_running_*`: Preview stages 2 and 3 of 3, Preview button disabled ("Previewing…"). `04_apply_running_1–4`: Apply stages 2, 5, 6 and 7 of 7 with completed stages and times. `06/07`: Side-by-side at 1920×1080 and 1366×768 |
| `after_cf17b35_second_session/` | cf17b35 | 4305 → globe in a second session of the same app process (the §7.3 case) |
| `after_295d280/`, `check_4305_globe_8517/`, `check_4305_globe_8519/` | 295d280 and 777fe0c | The runs that exposed §7.1 and §7.3, kept as evidence |
| `base_777fe0c_launcher_nogc/` | 777fe0c | The baseline app with the launcher option, for attribution |

## 8. Test changes

- **New tests:**
  - `tests/test_geometry_cache.py` (cache equality, binding, dirty bypass, read-only and tamper refusal, annotation equivalence, legend binding, planner and editor equivalence, registry equivalence, sequential, stale-preview and batch through `BackendSession`).
  - In `tests/test_workbench_studio.py`: backend-reported stages, completion only from the terminal result, failure after all stages, preview jobs and errors, mutual blocking of Preview and Apply, observer isolation, the requested stage labels, and the launcher option.
- **Changed expectations (equally strict):**
  - `tests/test_workbench_studio_visual.py::test_progress_uses_observed_stages_in_plain_words_without_percentages` and `tests/test_workbench_studio.py::test_success_reaches_applied_through_observed_stages` / `test_worker_never_calls_streamlit_and_progress_has_no_invented_percentages` asserted the old five stage names. They now assert the seven stages the task specifies, still in exact order and still without percentages.
  - `RealCorrectionTest` previously asserted only that `verify` appeared in the timeline. It now asserts that the exact seven-stage order is reached by the real backend, and that Preview reports its three stages.
- No test was removed or weakened. No tolerance or check was changed.

## 9. Regression

Full regression from a clean detached worktree at `cf17b35`: one isolated subprocess per test module, with the same runner as Phase 3 (`full_regression.py`). Evidence: `local_evidence/phase3_perf_studio_20261222/regression_cf17b35/summary.json` and per-module logs.

| | Phase 3 `c614962` (code of `777fe0c`) | This checkpoint `cf17b35` |
|---|---|---|
| Tests run | 625 | 645 (+10 `test_geometry_cache`, +10 `test_workbench_studio`) |
| Passing | 616 | 636 |
| Non-passing | 8 | 8, **the same tests, with identical exception lines** (`tools/compare_failures.py`) |
| Expected failures | 1 | 1 |
| Abnormal modules / tracked files changed | none / no | none / no |

The 8 non-passing tests are:

- **The 7 known failures:** `test_ownership.CodexC01Test.test_unrelated_stroke_in_4300_envelope_survives_verified_replacement`, `test_replacement.ApplyVectorTest.test_compact_variant_uses_drawing_block_not_stretched_legend`, `…test_inseparable_symbol_is_refused`, `…test_sequential_replacement_keeps_earlier_one`, `test_replacement.SharedStreamTest.test_shared_stream_is_isolated`, `test_workflow.PageTest.test_page_approve_apply_revalidate_download`, `test_workflow.TransactionTest.test_sequential_batch_duplicate_revalidate_report`.
- **The by-design failure:** `test_ownership.SyntheticOwnershipTest.test_multiple_unrelated_paths_inside_envelope_preserved_end_to_end`. It still fails with the same planner refusal, and its collision-policy decision is still pending with the user.

No outcome changed. The only changed expectations are the three stage-name assertions described in §8; they pass.

## 10. Constraints

| Constraint | State |
|---|---|
| 35 checks and their mandatory/advisory status | Unchanged; identical `check_results` in every benchmarked case |
| Independent saved-document verification | Unchanged: the saved file is parsed afresh, never from the cache (tested) |
| Independent legend re-isolation in verification | Unchanged: the verifier does not use the cache |
| Ownership and removal gates | Not bypassed; only the geometry source of `establish` changed (identical result, tested) |
| Collision-policy decision | Unchanged; its test still fails by design |
| C-01 | CRITICAL and open |
| Production correction | Disabled |
| Customer originals and frozen references | Unchanged (hash checked in every benchmark run) |
| Codex's worktrees | Not touched |
| Backend interface | Compatible; `stage=` is optional |
| Merge or push | Not done |

## 11. Limitations

- Measured on one machine, which was memory-constrained during the runs (about 5 GB available, swap in use). Absolute times will differ elsewhere; the before/after comparison was run under identical conditions.
- The geometry cache trades memory for time (§7.3).
- The app-level numbers depend on the launcher option. Starting the workbench without `workbench_ui/run.sh` restores Streamlit's per-run collection.
- Most of the remaining time is in the independent passes that were deliberately kept (§5.5): saved-document verification, revalidation with OCR, and source re-detection.
