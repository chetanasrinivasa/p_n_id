# Generalized valve replacement — Phase 1 baseline and approval plan

Date: 22 December 2026. Integration checkpoint: **bc2fe417fecda39ff9e41c63799122f5ba5a821d**, `feature/layered-inventory-app`. Phase 1 branch: `implementation/generalized-valve-phase1`.

Phase 1 is complete. The full regression was executed on the committed checkpoint, including the final viewer change. The same seven known failures/errors remain, with no new failing identity. The eligibility results reproduce: five sources pass simulated geometric preflight; this does not establish successful individual saved replacements for the four additional valves. Two missing safety coverage areas now have passing tests that reach the intended code. No application/UI or core replacement algorithm was changed; Phase 2 and algorithm changes await approval of this plan.

## Acceptance and actual results

| Phase 1 requirement | Result |
|---|---|
| Exact checkpoint and clean integration baseline | PASS: bc2fe41, verified before execution; existing integration worktree remains clean |
| Review Phase 3 handover and prior independent audit | PASS: claims, limitations, adversarial identity failure and seven known failures reviewed |
| Full regression after final viewer fix | **592 run: 584 pass, 3 fail, 4 error, 1 expected failure; 0 skip**. 44 modules, 1177.14 seconds. No new failure identity, abnormal process or timeout |
| Restore shared-stream isolation and non-stretch policy coverage | PASS: **7 new tests**, 66.47 seconds, no skips. Existing failing cases preserved |
| Independently reproduce inventory and eligibility | PASS: 171 components / 48 provisional valves; all 36 classified-source decisions and target support maps match delivered evidence |
| Preserve 4300 | PASS: frozen tag/controlled artifacts unchanged; fresh original regression checks the nine-path removal, three-path ball insertion and saved verification |
| Preserve originals, application, prior development and frozen demo | PASS: input hashes, existing project branches/tags, original controlled evidence and prior staged work unchanged; only new tests and this report added on a separate branch |
| Production correction and C-01 | Production app remains disabled; C-01 remains open. Existing regression modules use process-local mock environments and simulated fixture approvals only |

The full run starts with `TENOVA_LIVE_CORRECTION`, `TENOVA_SIMULATED_DEMO` and `TENOVA_OWNERSHIP_STORE` unset. Legacy workflow tests intentionally patch their own child-process environment while testing temporary outputs; no running application environment or configuration is enabled. New coverage tests need no live flag. Customer-derived artifacts remain local and Git-ignored. No remotes were configured and nothing was pushed.

Raw before/after ref snapshots are retained. Codex's internal `refs/codex/turn-diffs/...` metadata rotated during the user's continuation message; these differences are recorded separately from the unchanged project branches and frozen tags. The new Phase 1 branch/worktree is the only intended project-history addition.

## The seven known failures

| Existing test | Fresh result and interpretation | Action |
|---|---|---|
| `test_ownership.CodexC01Test.test_unrelated_stroke_in_4300_envelope_survives_verified_replacement` | ERROR: `ReviewRequired` for another painted path interleaved with the symbol run. This execution refuses before unsafe editing; it does not independently close C-01 | Preserve the adversarial test and review the interleaving/paint-order contract; do not remove the guard merely to pass |
| `test_replacement.ApplyVectorTest.test_compact_variant_uses_drawing_block_not_stretched_legend` | ERROR: unsupported source butterfly reference fails completeness before donor selection | New independent donor/proportion tests restore target-stage coverage. Actual compact source still requires diagnosis |
| `test_replacement.ApplyVectorTest.test_inseparable_symbol_is_refused` | FAIL: refusal happens; assertion expects `cross the symbol body`, while the message contains `crosses the symbol body` among other reasons | Message assertion is brittle. Left unchanged; future test maintenance can assert a structured reason without weakening refusal |
| `test_replacement.ApplyVectorTest.test_sequential_replacement_keeps_earlier_one` | ERROR: the second source, 4302, fails source correspondence | Unsupported source, not proof that a successful first edit was corrupted. Retain failure and separately test supported sequences |
| `test_replacement.SharedStreamTest.test_shared_stream_is_isolated` | ERROR: fixture repaints each flattened fill subpath separately, changing the symbol from 6 filled paths to 16; ownership requires review before stream copying | New topology-preserving fixture reaches actual private-stream creation, editing and reopening; original failure remains visible |
| `test_workflow.PageTest.test_page_approve_apply_revalidate_download` | FAIL: legacy page does not reach the expected success message for its automatically selected mismatch | Existing unsupported correction scenario; exact selected finding is not emitted in the failure log. Do not claim a new rendering defect or fix it by changing safety |
| `test_workflow.TransactionTest.test_sequential_batch_duplicate_revalidate_report` | FAIL: batch containing unsupported ring-family 4307 rolls back as `FAILED_NO_CHANGES` instead of expected `APPLIED` | Preserve atomic refusal. Existing supported-source transaction tests are reported separately in the full regression |

All seven existing test sources/assertions are retained byte-for-byte. The expected-failure case in `test_ownership_2b` also remains visible. Counts are taken from actual runner results, rather than treating an expected failure as a pass or double-counting the phrase in logs. This baseline is **not a green full suite**.

## Restored coverage

`tests/test_replacement_coverage.py` adds seven tests with actual production ownership, selection, target planning and stream-edit functions; none are mocked to succeed:

- Shared `/Contents` as both direct reference and array: recognized butterfly source, exactly nine removed paths and three inserted ball paths, private stream created, original file unchanged. After save/reopen, the second page's shared bytes, resource reference, vector sequence and rendered pixels are unchanged. Selected-page pipes, same-layer unrelated mark and all OCGs survive; the two pages independently re-recognize as ball and butterfly.
- All four supported target types refuse when source-frame proportions differ by 25% and no compatible donor exists, exceeding the unchanged 5% policy.
- Actual legend geometry maps by the expected uniform scale and rotation for all four types at three scale/orientation combinations, including 37 degrees.
- A separately constructed neutral compact ball reference permits a compatible drawing donor; its points map by uniform scale/rotation, without stretching the legend.
- A wrong-ratio donor does not enable replacement.
- A donor with a foreign mark must refuse or copy exactly the independently specified symbol paths; foreign ink cannot enter the target.
- A fixture library is a separate copy: its in-memory approvals never attach to the cached production library.

Only in-memory, explicitly labelled test approvals are used. Test geometry coordinates belong to neutral fixtures, not production valve special cases. Existing failing fixtures were not reclassified as passing or skipped. The exact-checkpoint full run and the additional seven-test run are separate evidence sets; no second full run is claimed for the test/report-only commit.

## Eligibility baseline and replacement matrix

The new analysis reproduces the component digest:

`f6a13359e181b05d1f1b863ab34b82beb503f4be887dc0185af131d0a81e0280`

There are 48 provisional valve bodies: 24 ball, 12 butterfly, 7 gate/generic, 3 check, 1 four-way and 1 pressure-safety. Six generic/control bodies must not be called definite gates. The engine remains at 115 candidates, 36 classified valves and 24 OCR-numbered candidates. Enhanced SHX associations give 33 source-consistent numbers, but the prior wrong-neighbour adversarial case prevents treating `verified` as authoritative identity.

| Classified-source result | Count / sources | What is established |
|---|---|---|
| Simulated geometric preflight | **5**: 4300, 4305, 4303, 4304, 4081 | Each has three available alternative targets: butterflies to ball/globe/gate; balls to butterfly/globe/gate. **15 preflight combinations**; four additional sources have not received the requested new individual saved-output qualification |
| Source/audit refused | **14** | Four tower-boundary balls; six ring/compact butterflies; 4302/4078 correspondence; 4077 raster boundary; gate 1086 source-reference gap |
| Target proportion/donor refused | **17** | Source audit passes, but no current compatible compact target geometry under the existing frame-aspect policy |
| Added SHX-only sources | **0/6 pass** | 4069, 4072, 4077, 4083, 4090, 4092 remain blocked geometrically; existing apply-time OCR reread also fails for all six |

Source ownership and target insertion are separate results. The source templates are independently filtered through the existing simulation's leave-one-out scope. No candidate is approved using its own extracted geometry. All 36 refuse with the read-only empty approval interface when simulated approvals are absent.

Local CSVs record the baseline:

- `CLASSIFIED_SOURCE_MATRIX_36x3.csv`: **108 source/alternative combinations**, including rejection before target evaluation.
- `BASELINE_REPLACEMENT_MATRIX_48x15.csv`: **720 cells** covering 48 recognized instances and 15 catalogued legend valve families. This is an explicit capability ledger, **not 720 executed replacements**. It distinguishes frozen verified reference, simulated preflight only, source rejected, incompatible available geometry, uncertain/unqualified and same-type requests.

| Baseline cell status | Count |
|---|---:|
| uncertain_source | 47 |
| uncertain_unqualified_target | 523 |
| not_applicable_same_type | 42 |
| incompatible_available_target_geometry | 51 |
| rejected_source | 42 |
| verified_frozen_reference | 1 |
| simulated_preflight_only | 14 |
| **Total** | **720** |

Only 4300-to-ball carries the existing frozen-reference verification status. Unsupported target families and the 12 enhanced-only source bodies remain uncertain/unqualified; their compatibility has not been invented. Phase 4 must reconcile the complete legend and qualify each supported pair before promoting matrix status. The 108 cells include 42 source-stage rejections and 51 current-target incompatibilities; downstream compatibility is not established for an already rejected source.

## Findings that guide generalization

1. **Target height is currently tied to the old symbol.** `replacement_paths` compares the old frame's width/height ratio to the legend and maps both axes into that old frame. This causes the 17 compact-source target barriers. It may be unnecessarily restrictive when only the two connection ports must stay fixed, but that hypothesis requires collision and saved-output verification.
2. **“Non-stretch” needs a precise contract.** A separate read-only probe at 4% aspect difference is accepted by the existing 5% policy, with mapping singular values **1.04 and 1.00**. This is anisotropic scaling, despite the current broad “never stretched” wording. No threshold was changed. The restored tests enforce the current refusal boundary and verify exact uniform mappings; they do not claim that every accepted near-ratio mapping is uniform.
3. **Ownership failures are not all recognition failures.** Foreign tower walls/shared boundaries are valid safety restrictions until exact ports and owned paths are proven. Ring/compact and singleton references are incomplete coverage. Interleaved paint raises order/occlusion questions even when native unrelated paths could be retained. Do not remove structure checks wholesale.
4. **Numerical cases need explanation before repair.** The existing 4077 evidence has nine owned paths, passing continuous support and one outside raster pixel at 32 px/pt, tolerance 0.1022 pt. Prior grid-phase probes still refused. Keep that refusal until exact geometry/cap/join/coverage conventions explain it; do not add a pixel allowance.
5. **Manual selection is still unnecessarily coupled to OCR identity.** `BackendSession.preview` requires a unique OCR number; `apply_requests` uses number-based duplicate handling; `apply_vector` rereads the number. A manually selected source can instead be bound to document, page, exact paths and ports, while printed-ID preservation is checked separately. Existing manual requests already avoid requiring an engineering specification mismatch or pipeline tag; preserve that separation.
6. **Layer-aware extraction can help localization, not authorize deletion.** `Sheet.Path` retains a sequential index, layer, polygons and filled flag. It drops stream byte spans, native operators, CTM/state, fill rule, closure structure and direct original `PathObject` identity. Its recognition primitives can flatten/concatenate contours. Reuse the existing content-stream parser and retain original path provenance before using this information for ownership; a polygon box/layer membership is insufficient authority.
7. **Previous generalization work exists, but is not the checkpoint.** The separate staged worktree at f2aa8b9 contains manual instance binding, legend options and unread-tag preservation work. Its code, report and previous focused results were reviewed as reuse candidates. It is unchanged, uncommitted and not independently qualified against bc2fe41 here; do not merge its core/UI changes blindly.
8. **Source/target shared geometry needs explicit verification.** `replacement/apply.py:390–394` checks whether any source path geometry occurs again, without subtracting independently justified target geometry. A legitimate alternative can reuse end strokes or bowtie geometry. This is a source-inspection risk and a reuse candidate from the staged work, not a newly demonstrated successful actual-drawing replacement. Phase 2 must capture the actual behaviour before a verifier change is proposed.

No 4300/4081/4303/4304/4305-specific condition was found in the core ownership/editor/manual request path. A 4304-specific synthetic demonstration specification exists separately; manual geometry requests already use their own request manifest, so that invented rule is not a general replacement prerequisite. The simulation reference pool still uses a fixed supported-source type tuple; make this follow qualified library support when new variants/types are actually validated.

## Implementation plan for approval

### Phase 2 — four individual controlled outputs, algorithms unchanged

Use fresh temporary copies, the current simulated API and source-independent references. Suggested coverage: **4081 → ball; 4303 → butterfly; 4304 → gate; 4305 → globe**. Globe is absent from the current drawing and exercises a legend-only target. Also retain the established 4300 → ball reference. No engineering duty/compliance approval is inferred.

For each output, require exact removed-path membership and counts, independent target geometry/ports, unchanged unrelated native vectors and drawing order, pipeline geometry/endpoints, OCG identity/layers/visibility, annotation/native/SHX text preservation, original input hash, no repair on reopen and all mandatory saved-document checks. Re-recognize the saved result and compare physical source correspondence without trusting an unstable candidate index. Preserve all original files. Any refusal is recorded, not patched around; any unsafe success blocks further work.

### Phase 3A — target mapping and source variants

First specify a **uniform similarity transform from target template ports to the independently established source ports**. For two ports, scale follows their spacing; rotation follows the axis, with no independent x/y scale. Allow the new symbol's transverse extent to differ only after actual path collision/foreign-ink/annotation clearance checks. Preserve endpoint topology and refusal for incompatible port counts. This could remove current compact-target aspect barriers without fabricated compact templates, but no eligibility improvement is claimed before testing.

Port directions/tangents, ordering, roles and actuator/stem interfaces must also be compatible. A two-port angle valve cannot become a straight inline alternative merely because the chord between its ports can be aligned. Multi-port or uncertain source interfaces must refuse until their own contract is qualified.

Keep source ownership independent: compare source paths against valid external references; do not derive deletion authority from the target, source bounding box or a reference extracted from the source under correction. Alternate/ring representations need explicit path/fill/closure semantics and independent references. Template alternatives are selected by actual geometry/ports/orientation and ambiguity margins, never valve ID or location. Pending reference consensus stays pending until the proper approval step; a simulation is never engineer approval.

Acceptance: exact-similarity mapping at arbitrary angles/scales/locations; same port topology and pipeline contacts; incompatible ports refuse; foreign overlaps retained or refused; no tolerance increase or self-reference; independent tests cover compound paths, closing edges, holes, overlapping fills, duplicates, stroke caps/joins and equivalent PDF encodings. Keep frozen 4300 artifacts unchanged and rerun its functional baseline under any changed algorithm.

### Phase 3B — provenance, manual identity and numerical verification

Retain original content-stream path identity with document hash, page, stream, byte spans, native operations/state/CTM/OCG and full subpath/fill semantics through recognition. Recognition may propose an owned set; the unchanged ownership verifier must independently validate it. Mixed-layer and coincident geometry remains explicitly uncertain.

Manual identity should bind the selected source to the current document/page/ports and exact geometry, not a guessed SHX number, detector order or engineering specification. Refresh bindings after every edit; stale or multiple correspondence refuses. Preserve native SHX annotations and drawn digits; identification and post-edit text preservation are separate checks. Resolve the prior sparse-calibration wrong-number case before any authoritative SHX number rule is enabled.

For shared source/target primitives, independently rebuild the intended target from its approved geometry, rather than trusting the edit record or exempting a bounding box. Native geometry, paint state, order and multiplicity must account for exactly the independently owned removal and expected insertion. A foreign-removal injection must still fail, including coincident/overlapping fills. Any change to the source-absence check must replace it with a demonstrably complete requirement, not delete the assertion to obtain a pass.

Diagnose 4077 and other numerical refusals from exact distances and PDF semantics. Add positive and foreign-geometry negative cases across grid translations, rotations and scale. A legitimate numerical fix must preserve conservative refusal boundaries; no blanket tolerance/pixel allowance or threshold tuning to named fixtures.

### Phase 3C — sequential and batch safety

Reuse existing transaction/publication and independent saved-output checks. Before each step, re-detect and uniquely bind the physical source on the current working head; do not reuse stale candidate IDs, stream offsets or previews. Verify every saved step, preserve previous successful geometry, and verify cumulative native path multiplicities/OCGs/contacts. Test swapped order, duplicate and unread printed IDs, stale previews, source self-reference, publication failure, cancellation and rollback after one successful step. A failed batch publishes nothing and keeps the previous head byte-identical.

Acceptance: supported sequences and batches complete with per-step and cumulative verification; all injected failures leave no published output or partial ledger; source originals unchanged; simulations isolated; no existing safety assertion removed or weakened.

### Phase 4 — complete capability matrix and focused regressions

For every recognized source and independently inventoried legend target, separate **verified saved output**, **preflight only**, **rejected unsafe/unproven source**, **incompatible port/geometry**, **unsupported** and **uncertain**. Record source/target/template hashes, ownership paths, ports/transforms, all checks, refusal reason and evidence. No untested cell becomes verified. Include arbitrary neutral rotations/scales/locations and held-out real instances, not just the four Phase 2 examples.

Run focused tests per change, then a complete regression on the final committed integration checkpoint. Investigate each new failure; keep existing failures visible until their intended coverage and safety requirements are genuinely met. Production correction and C-01 require separate independent resolution; generalized POC functionality alone does not qualify them.

## Evidence and reproduction

Evidence directory on this computer: `/home/chetana/Projects/Tenova/tenova_valve_poc/local_evidence/generalized_replacement_phase1_20261222/`.

Primary records: `PHASE1_RESULTS.json`, `regression_bc2fe41/summary.json`, per-module full logs, `coverage_final.json` / `.log`, `results/eligibility.json`, both matrix CSVs, `nonstretch_policy_probe.json`, `runtime.json`, and before/after preservation manifests. This directory is Git-ignored; customer-derived evidence is not committed.

Exact baseline command: from the evidence directory, with the isolated worktree still clean at bc2fe41, `python full_regression.py` using the project `.venv/bin/python`. It discovers every original `test_*.py` module and runs each in a separate process, with three bounded workers; logs retain the exact commands and return codes. The runner records tracked-file hashes to establish no source change during execution.

The exact executed runner is preserved as `full_regression_executed.py`. For a future rerun after the new test commit, create a separate clean worktree at bc2fe41 and pass it to `full_regression.py <clean-bc2fe41-worktree> <new-output-directory>`; do not reset the current implementation branch or overwrite the retained evidence. The added path/output arguments do not change test selection or logic.

Focused restored coverage, from the implementation worktree:

```bash
env -u TENOVA_LIVE_CORRECTION -u TENOVA_OWNERSHIP_STORE -u TENOVA_SIMULATED_DEMO \
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:tests \
  /home/chetana/Projects/Tenova/tenova_valve_poc/.venv/bin/python \
  -m unittest discover -s tests -p test_replacement_coverage.py -v
```

The eligibility reproduction is read-only, uses fresh `reproduced_inventory.json`, blocks PDF mutation and production-store construction, and calls the existing `simulated_demo.preview`, selection, target-path, span and number-reread functions. Commands: `python reproduce.py`, then `python eligibility_audit.py` from this evidence directory, using the same project interpreter. Tests involving saved outputs in Phase 1 are the existing regression and neutral shared-stream fixture only; the four new individual actual-drawing cases are deliberately deferred to Phase 2.

**Approval requested:** proceed with Phase 2's four controlled individual tests, then the staged implementation plan above. No core algorithm change has been made under Phase 1.
