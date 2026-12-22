# P4 Phase 2B: verification package (for independent review)

**Status: the redesign is ready for independent ownership verification. C-01 is NOT closed.**

C-01 can be closed only after all three of the following:
1. independent ownership verification of this redesign;
2. saved-document integrity verification by a verifier independent of the resolver (Phase 2C);
3. separately authorized adversarial correction testing.

Live correction was never enabled. No document was edited. The frozen demonstration was not touched.

## 1. Commits

All commits are on branch `p4-integrated-engineering-correctness`, in the worktree `../tenova_valve_poc-p4`.

| Commit | Phase | Content |
|---|---|---|
| 61833c5 | baseline | Codex-verified baseline (CONDITIONAL GO) |
| 76c2c71 | 2.0 | IV-01 typed comparison, IV-02 hook, IV-03 registration, P4-B1 disposition, Phase 1 corrections (`P4_PHASE2_0_REPORT.md`) |
| 3f55b12 | 2A | Neutral fixtures, ownership probe, failing C-01 regression test, root cause (`P4_PHASE2A_C01_ROOT_CAUSE.md`) |
| a1d5881 | 2B | Ownership model design, committed **before** the implementation (`P4_PHASE2B_OWNERSHIP_DESIGN.md`) |
| 696c6e9 | 2B | Implementation in `replacement/ownership.py`, tests, equivalence tool, register |
| (this file) | 2B | Verification package |

The protected references are unchanged (`local_evidence/p4_phase2_20261218/hashes_phase2b.txt`):

| Reference | Commit |
|---|---|
| `internal-demo-v2` | a72515d |
| `internal-demo-ready` | 33b83d4 |
| branch `internal-demo-stable` | 33b83d4 |
| `p3a-correctness-hardening` | 2723c43 |
| `feature/demo-workbench-ui` | a72515d |

Other integrity checks:
- The UI worktree is clean at a72515d.
- The demonstration app on 8503 is running (HTTP 200) and was not restarted.
- There are no remotes.
- All 8 input and specification files are identical across the three worktrees and to the Phase 2.0 record.

## 2. What changed

Only `replacement/ownership.py` changed in the engine. `establish_ownership`, the editor and the verifier are untouched. The summary of the model (full detail in the design document):

| Before (3f55b12) | After (696c6e9) |
|---|---|
| Any wholly-inside fill within 0.32·W + tol of the centre was a body fill. | A fill is a disc piece only if all of these hold: it is in the symbol layer; the fills form one partition connected through shared vertices (0.01 pt); every vertex is within 0.10 pt of a robustly fitted disc concentric with the symbol; the fills cover at least 95% of that disc. |
| The disc radius was the largest candidate's radius. | The disc radius is a trimmed least-squares fit of the rim vertices, so a foreign shape cannot set it. |
| Disc coverage had to reach 85% of the inflated disc. | Disc coverage must reach 95% of the fitted disc. |
| Layer was checked only after resolution (`check_owned_state`). | A path outside the symbol's optional-content property is never owned. If it touches the symbol, the replacement is refused. |
| A ring was any closed constant-radius stroke. | A ring must span 35 or more of 36 angle bins. |
| Content-stream order was not used. | Owned paths must be one contiguous run of painted paths. |
| Refusal was a message only. | Refusal carries `state`, `paths` and `ledger`. Every Established path has a justification record (`manifest['established']`), which is also in `ownership.summary`. |

The tolerances come from the real drawing: the largest real vertex residual is 0.076 pt, all 12 real discs are connected at 0.005 pt, and all 32 real owned sets are contiguous. See design §3.1 and Phase 2A §4.1.

## 3. Results

### 3.1 Neutral adversarial battery (65 fixtures; expected ownership defined by construction)

| Verdict | 3f55b12 (before) | 696c6e9 (after) |
|---|---|---|
| CORRECT | 16 | 22 |
| SAFE REFUSAL | 41 | 42 |
| **DEFECT-PROTECTED** (protected path in the deletion manifest) | **7** | **0** |
| DEFECT-ACCEPTED (unsupported state accepted) | 1 (`clip_bowtie`, P3B-N2) | 1 (`clip_bowtie`, P3B-N2, Phase 2E) |

Every fixture whose verdict or manifest changed:

| Fixture | Before | After |
|---|---|---|
| `c01_mark_x0.155`, `c01_mark_contiguous_x0.155` | DEFECT-PROTECTED (mark in manifest) | refused, Ambiguous |
| `c01_mark_rotated_30`, `c01_mark_scaled_1_5`, `c01_mark_fragmented_disc`, `c01_mark_triangulated_disc`, `globe_with_mark` | DEFECT-PROTECTED | refused, Ambiguous |
| `c01_mark_x0.190` … `x0.300`, `c01_dot`, `c01_large_square` | refused by chance (inflated disc coverage) | CORRECT: symbol owned, mark Protected and preserved |
| `ring_concentric_symbol` (ring written after the pipes) | CORRECT | refused: stream contiguity (stricter, by design) |
| `interleaved_foreign_path` | CORRECT | refused: stream contiguity (stricter, by design) |

The new categories behave as designed:
- `triangulated_disc` (project-block style mesh): CORRECT;
- `ring_concentric_contiguous`: CORRECT;
- `disc_path_with_detached_subpath`: refused, Shared;
- `mark_sharing_disc_vertex`: refused, Ambiguous.

Records:
- `ownership_before_2b_battery/ownership_probe_before.json` contains the old resolver's results on the 65-fixture battery. It was produced from a code-only export of 3f55b12, with no input documents.
- `ownership_after/ownership_probe_after.{json,md}` contains the new results.

Each record lists, per fixture: the actual manifest, the expected manifest, the roles, the refusal text, `body_radius_pt`, coverage, and the parsed and clip path counts.

### 3.2 Ownership-stage equivalence for tests that cannot run in this phase

`python -m evaluation.ownership_equivalence --rev 3f55b12 --out DIR` produced `ownership_equivalence/ownership_equivalence.json`. It covers 47 cases:
- 36 classified drawing candidates;
- 4 legend symbols;
- 7 synthetic fixtures built by the correction-enabled tests in `test_ownership.py`.

Results:
- **47/47 have the same decision and the same owned span set.**
- The drawing still resolves 32 symbols and refuses 4.
- `body_radius_pt` changes by at most 0.094 pt: it is now the fitted radius, not the maximum.
- The verifier's raster audit, a pure function of the manifest, passes on every current and every previous manifest.

### 3.3 Guarded read-only test run

The run was `tools/run_readonly_tests.py` (results in `readonly_2b/`):
- **185/185 run, 0 failures, 0 errors, 0 skipped, 1 expected failure** (the stated residual, §5);
- guards tripped: 0;
- live flag at the end: unset;
- wall time 181.6 s.

| Component | Tests |
|---|---|
| Codex-executed Phase 1 selection | 103 |
| Phase 2.0 tests (`test_baseline_compare` 24, `test_git_hooks` 21) | 45 |
| Non-mutating `test_ownership` tests (Legend, 11 Synthetic resolve-only, AcceptancePolicy, RealDrawing) | 18 |
| `test_ownership_c01` | 5 |
| `test_ownership_2b` | 14 |

`test_ownership_c01` failed with 8 failures at 3f55b12. It passes at 696c6e9.

### 3.4 Tests that cannot be executed in this phase (contracts not modified)

| Module or group | Count | Reason |
|---|---|---|
| `test_recognition` | 25 | the module fixture sets `TENOVA_LIVE_CORRECTION=enabled` |
| `test_replacement` | 14 | the same, and it applies corrections |
| `test_workbench` | 20 | the same, and it approves corrections |
| `test_workflow` | 5 | the same, and it applies corrections |
| `test_demo_mode` GateTest predicate test | 1 | sets the enabling value |
| `test_ownership` editor/apply tests | 21 | invoke `edit_document` or `apply_vector` (PDF mutation) |

These 86 tests are unchanged. Of them, the ownership-stage dependencies of the `test_ownership` tests and of the 4300 drawing cases are covered by §3.2.

The editor's and verifier's own behaviour is **not** demonstrated here. That includes `CodexC01Test`, which inserts a stroke into a copy of the drawing and runs the full replacement. Running these needs the separate authorization the Phase 2 instruction requires.

The 207 developer tests of Phase 1 are all preserved, with their contracts unchanged:
- 121 were executed here (the 103-test Codex selection plus 18 non-mutating `test_ownership` tests);
- 86 cannot be executed in this phase (table above).

No test was weakened or removed. The 64 new tests (45 from Phase 2.0, 19 from Phase 2A/2B) are additional.

### 3.5 Actual-input recognition and validation versus the verified baseline

The comparison used `evaluation/baseline_dump.py` on a `git archive` export of 696c6e9 and `evaluation/baseline_compare.py` against the 61833c5 dump (`compare_61833c5_vs_696c6e9.json`):
- **1 difference: the code hash of `replacement/ownership.py`.**
- Recognition, legend and library, PSM, association, validation (A/B with the PSM, A without), renders (pipeline, original, 19 single layers, crop 4300), the AppTest UI cells and the read-only state are identical.
- The excluded fields are the documented runtime and metadata fields only.

The comparison chain is frozen a72515d → 61833c5 (Phase 2.0: 0 output differences) → 696c6e9 (0 output differences).

## 4. Evidence files (local, not committed)

All files are under `local_evidence/p4_phase2_20261218/`.

| File | SHA-256 |
|---|---|
| `ownership_before/ownership_probe_before.json` (55 fixtures, Phase 2A) | 4a589ea6101eb4cb4e85d07ba7f883ffa9ad436bbd1adabf86d8329d9d52fb5e |
| `ownership_before_2b_battery/ownership_probe_before.json` (65 fixtures, old resolver) | 0c9932a67762dd74dde32d038d59c718a0d1e80b58a1fc116540e0222720d737 |
| `ownership_after/ownership_probe_after.json` | 0d6862c1b54db8df45e1b5435940c9b64e1cbb78ae76198eb2549c6ae0b63a4b |
| `ownership_after/ownership_probe_after.md` | 2fef580bdf078a70ddd5e18466fdbed5966e788785ab153ca029106a5f3797cd |
| `ownership_equivalence/ownership_equivalence.json` | ea3a4b0ebd685e716541f04935fac14f6efbfb2f6c296fda470c91866b3b36d1 |
| `phase2a/test_ownership_c01_before.log` (8 failures at 3f55b12) | f3b0fd67e0f44d7695b7663769bbcdeb414566d2bd5581d8dd21f254420e9d38 |
| `phase2a/raster_audit_common_mode.json` | 00a3bd2fc906eb523b964c9147b794d54f3ac37f9d6310f8907ba6ed56301b98 |
| `readonly_2b/readonly_tests.log` | 49b0500e358c83a3712a7a22bbd00917064b73a36e31c2a7239a0943e4084a11 |
| `readonly_2b/readonly_tests_result.json` | 6e364b156c7760a9213ebca19425ccd96d9b9ff7857d83544fa773ba64df2228 |
| `full_head696c6e9.json` | 03015326dd644806d56fd7a9d4f5ee0e23bb7a6d0088f9f75c66b766af8647e8 |
| `compare_61833c5_vs_696c6e9.json` | 2491fe37fd5cc6ac0c035fb1999473cf7fc09f34bf7568a6cb3d4a102d373e70 |
| `hashes_phase2b.txt` | f2fd39ba7f706ada4667c0b1c68d1f002dc7818c58fcc8bcedadd8ca921f8ca8 |
| `real_ownership_stats_before.json`, `real_ownership_stats2_before.json` | see `P4_PHASE2A_C01_ROOT_CAUSE.md` §6 |

## 5. Limitations

1. **Residual geometry.** A foreign fill that meets all of the following is accepted as a disc piece:
   - every vertex is within 0.10 pt of the disc edge;
   - it shares a vertex with the disc partition;
   - it is less than half overlaid;
   - it is contiguous with the symbol in the stream.

   The same applies to a foreign concentric ring of the body radius with the same provenance. The test is `ResidualLimitTest`, marked as an expected failure (design §6).
2. **The verifier is common-mode.** `apply.verify` re-runs `establish_ownership`, and its raster audit uses the manifest's radius. The radius is no longer inflated, but expected removals are still not derived independently. That is Phase 2C.
3. **No saved-document integrity claim.** Every test stops before the edit.
4. **Stricter refusals.** A symbol whose parts are not contiguous in the content stream, or whose ring is drawn in arcs, is refused. That includes a legend-conformant ring written elsewhere in the stream. All 32 real symbols that resolved before still resolve.
5. **P3B-N2 bow-tie clip** remains accepted (Phase 2E). It is tracked by `KNOWN_OPEN` in `tests/test_ownership_2b.py`.
6. **Tolerances are measured on one drawing** (32 symbols, 2 butterfly variants). Other project drawings may need re-measurement. A drawing outside these tolerances is refused, never accepted more loosely.
7. **Real-drawing evidence is non-mutating** (`ownership.resolve` on the parsed page only).

## 6. Checklist for independent verification

1. Confirm that the refs, the UI worktree, the 8503 app, the absence of remotes and the input hashes match §1. Confirm that `TENOVA_LIVE_CORRECTION` is unset.
2. Confirm that the design (a1d5881) precedes the implementation (696c6e9). Check that the implementation matches design §4–5.
3. Read `ownership.resolve` at 696c6e9. Confirm that no path enters `owned` on containment or proximity alone:
   - linework passes the template-line test;
   - the stem passes the straight-through-centre test;
   - the ring passes the radius, closure and angle tests;
   - fills pass the layer, partition, edge and coverage tests.
4. Confirm that `body_radius_pt` cannot be set by a single extreme candidate (`fit_disc`, `DiscGeometryTest`).
5. At 3f55b12 run `python -m unittest tests.test_ownership_c01`: expect 8 failures. At 696c6e9: expect OK.
6. Run `python -m evaluation.ownership_probe --out <dir> --label after`. Expect 65 fixtures, 0 DEFECT-PROTECTED, `clip_bowtie` as the only DEFECT-ACCEPTED, and 0 unidentified paths. Optionally run it against a code-only export of 3f55b12 with the 696c6e9 `tests/fixtures_ownership.py` to reproduce the 7 DEFECT-PROTECTED.
7. Run `python -m evaluation.ownership_equivalence --rev 3f55b12 --out <dir>`. Expect 47/47 identical decisions and owned sets, and no raster-audit failures.
8. Run `python tools/run_readonly_tests.py <dir outside the tree>`. Expect 185 run, 0 failures, 1 expected failure, 0 guard trips.
9. Run `evaluation/baseline_dump.py` on an export of 696c6e9 and `baseline_compare.py` against the 61833c5 dump. Expect only the `ownership.py` code hash to differ.
10. Try adversarial fixtures of your own, especially marks near the disc edge, shared vertices, multi-subpath fills, layer and stream placement, and transformed symbols. Report any protected path that enters a manifest.
11. Confirm that the fixture builder (`tests/fixtures_ownership.py`) is neutral: no legend or customer geometry. Expected ownership must come from construction, not from the code under test.
12. Confirm that C-01 is recorded as **not closed** in `ISSUE_REGISTER.md`, and that Phases 2C–2F were not started.

## 7. Not started (as instructed)

| Item | Phase |
|---|---|
| Saved-document verifier | 2C |
| Transactions; IV-03 | 2D |
| H-01, H-03, H-04, P3B-N1, P3B-N2, M-02, P3B-N3, P3B-N4 | 2E |
| PSM completeness | 2F |
