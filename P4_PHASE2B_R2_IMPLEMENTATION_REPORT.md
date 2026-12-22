# P4 Phase 2B-R2 — Conservative ownership engine: implementation and internal verification

**Status: implemented and internally verified. Not independently verified.**
- C-01 remains **Open / CRITICAL**.
- Phase 2C remains **blocked**.
- Live correction remains disabled.
- No customer PDF was modified.
- No demo asset, protected branch, tag or remote was touched.

Zero known unsafe acceptances is mandatory, but it does not by itself establish correctness. Codex will verify independently with previously unseen fixtures.

**Branch and commits:**
- Branch: `p4-integrated-engineering-correctness`.
- R1 checkpoint: `ee46a63`.
- R2 implementation commit: see `git log`. The handover bundle records the exact hashes.

## 1. Approved decisions and how they are implemented

| Approved decision | Implementation |
|---|---|
| Approach C is the only automatic ownership mechanism | `replacement/ownership_engine.py`. `vector_replace.establish_ownership` now calls the engine; the editor, `apply.verify`, `find_donor` and `replacement_paths` all route through it. The 2B resolver is kept only as `establish_ownership_legacy_2b`; a test (`LegacyResolverNotUsedTest`) proves that no production module calls `ownership.resolve`. |
| Approach D as engineer-assisted fallback | `replacement/ownership_review.py`: review package, path-level authorization, re-derivation. `pages/3_Ownership_review.py` is the read-only UI prototype. |
| ×1 default tolerance; ×2 not enabled globally | `template_library.DEFAULT_TOLERANCE` (ε_line 0.006 W, ε_touch 0.012 W, δ_area 0.01). A template whose basis is `default` must use exactly ×1. |
| Template-specific tolerance from verified genuine variation | `template_library.calibrate` together with `ownership_engine.measure_instance`. It needs ≥ 2 instances confirmed by a named engineer and is capped at ×2 (above that, enrol a separate variant). The result is a new pending version that needs its own approval. |
| Engineer-approved drawing-derived templates | `provenance.kind = 'drawing_instance'`, created with the document SHA-256 and the exact path spans (`tools/templates.py enrol`, or the page). They are never promoted automatically. |

## 2. Deliverables

| Deliverable | Files |
|---|---|
| Production ownership verification engine | `replacement/ownership_engine.py`, `replacement/geometry_exact.py` |
| Versioned template library and approval mechanism | `replacement/template_library.py`, `tools/templates.py`. The store is `local_ownership/templates` (git-ignored; refused by the pre-commit guard) or `$TENOVA_OWNERSHIP_STORE/templates`. |
| Read-only ownership evidence visualization | `replacement/ownership_viz.py` (PNG: owned, retained, shared/ambiguous, interleaved, unsupported, expected template) |
| Engineer review workflow (prototype) | `replacement/ownership_review.py`, `pages/3_Ownership_review.py` (read-only; authorizations recorded locally and never applied) |
| Regression and adversarial results | Section 4; `evaluation/ownership_r2/report.py` |
| Updated contract and issue register | `P4_PHASE2B_R1_OWNERSHIP_CONTRACT.md` §8 (R2 amendments); `ISSUE_REGISTER.md` |
| Limitations and unsupported cases | Section 5 |
| Codex handover | `P4_PHASE2B_R2_CODEX_HANDOVER.md` |

## 3. Engine summary (per candidate)

1. **Templates.** Only approved templates of the recognised type are used: status approved, a named approver, a content hash equal to the approved hash, and a template that re-validates. Recognition selects the type and bounds the pose; recognition confidence is not an input.
2. **Pose (N2).** For each template, and for its mirror image if allowed, a linework-only similarity ICP is fitted within |s−1| ≤ 0.05, shift ≤ 0.05 W and rotation ≤ 0.1 rad. Every template stroke must be reproduced (≥ 0.98); otherwise the variant does not apply. Expected dimensions come from the template under this pose, never from the candidate's fill or vertices.
3. **Per-path classification (N3, N6, N9).** Curves are flattened adaptively (1e-4 W); repeated and collinear vertices are removed, and an open subpath that returns to its start is treated as closed. Each path is then classified as one of:
   - **Corresponding:** every subpath lies within ε_line of template ink of its class; for fills, the vertex distance is checked and the exact area outside the template must be ≤ ε_line × perimeter.
   - **Shared:** the path partly corresponds.
   - **Ambiguous:** the path touches the template ink, crosses the body, or is a fill covering the symbol.
   - **Unsupported:** a fill region that cannot be computed exactly.
   - **Protected:** disjoint, a port contact, or an excluded layer.
   - A path that extends beyond the symbol may meet the linework only at the ports.
4. **Exclusivity (N4).** Fills are checked pairwise by exact intersection area (≤ 1e-6 of the smaller). There must be no duplicated linework. Both the explained area and the total owned fill area must lie within δ of the template area. Every template stroke must be covered ≥ 0.98.
5. **Provenance (N5).** All owned paths are in one optional-content property. Corresponding geometry in another property refuses.
6. **Structure (N7).** The owned paths must form one contiguous run with the template's serialization signature. Otherwise the result is **Review**: never automatic, and the reason states the template and candidate path counts.
7. **Arbitration.** The result is automatic only if:
   - every automatic variant owns the identical path set;
   - no review proposal owns a different set;
   - no other complete variant (all its template ink reproduced) treats an owned path as foreign.

   Otherwise the result is Ambiguous or Review.
8. **Page and graphics state.** The existing structure checks and owned-state checks apply. In addition, every clip in effect must be a strict axis-aligned rectangle containing the symbol. This refuses the bow-tie clip (P3B-N2) in the production path.
9. **Manifest.** It contains:
   - decision, engine and template reference (id, version, mirrored flag, content hash, approver, provenance kind);
   - pose, coverage, expected geometry (pt) and the residual bound statement;
   - a per-path ledger with a reason for every path.

   `apply._raster_audit` draws the expected template geometry from the manifest, with holes subtracted, rather than the old type template.

## 4. Internal verification results

All results come from the production entry point (`vector_replace.establish_ownership`). Templates are held in temporary stores approved by a clearly labelled **simulated** approver (`evaluation/ownership_r2/stores.py`, `tests/ownership_templates.py`). Report: `python -m evaluation.ownership_r2.report --out DIR` (customer-derived output stays in `local_evidence/`).

### 4.1 Synthetic suites (expected ownership known by construction)

| Suite | Template store | Automatic correct | **Unsafe acceptance** | False rejection | Review required | Conservative refusal |
|---|---|---|---|---|---|---|
| Codex 50 cases | developer templates (independent of Codex geometry) | 6 | **0** | 1 | 1 | 42 |
| Codex 50 cases | Codex `clean` fixture as template | 6 | **0** | 1 | 1 | 42 |
| Codex 50 cases | legend templates | 0 | **0** | 1 | 0 | 49 |
| Developer battery (65) | developer | 21 | **0** | 1 | 5 | 38 |
| R1 band/substitution probes (16) | developer | 3 | **0** | 0 | 4 | 9 |
| R2 additional adversarial (52) | developer | 26 | **0** | 0 | 0 | 26 |
| *Superseded 2B resolver, Codex 50 (reference only)* | — | 6 | *28* (27 ownership + 1 template) | 1 | — | 15 |

Notes:
- **Codex 50.** The automatic cases are `clean` and its five uniform CTM scales (0.1–5). Review: `interleaved_foreign`. False rejection: `valid_split_streams`; a symbol spread over two content streams is unsupported (conservative). Every foreign sliver, corner triangle, annular partition, vertex-repetition case, thin overlaid triangle, foreign ring, hollow tangent-hole body, duplicate, cross-layer and missing-layer case is refused with a reason.
- **Developer battery.** Automatic results: ball 2/2, gate 2/2 and butterfly 17. Review (5): fragmented end stroke, fragmented disc, fragmented stem, triangulated disc and interleaved foreign path. False rejection (1): `ring_concentric_contiguous`, whose ring is not part of the approved butterfly template. The ring touches the body, so the case is refused; under the template contract that is correct.
- **R1 probes.** Repetition ×1/×8/×32 is automatic, with coverage identical to 4 decimals. Bands are refused at all widths. Aligned bands of 0.02–0.08 pt are refused; aligned bands of 0.005 and 0.01 pt go to **Review** (see §5.2). The identical-mesh substitution and the fragmented mesh go to Review. The overlay copy is refused.
- **R2 adversarial:**
  - Encodings are automatic: repetition, collinear and zero-length segments, rotated start vertex, reversed direction, rotation 173°, cm scale 2, mirror image, and ball/gate rotation 61°.
  - The adjacent valve is preserved.
  - The C-01 mark sweep (11 positions × 3 layer settings) refuses every mark that touches the body and owns exactly the symbol otherwise.
  - Thin overlaid fills of 0.002–0.2 pt are refused at every height.

  Further cases in `tests/test_ownership_engine.py` cover: a Bézier disc matched against a polygon template; mirroring only when allowed; variant arbitration (identical variants agree; a complete competing template forces Review); a tampered approved template is ignored; pending templates are never used; calibration measurement.

### 4.2 Real drawing PSO-3005 (no independent ownership ground truth)

| Templates (simulated approval) | Automatic | Review | Refused |
|---|---|---|---|
| Legend PSO-0100 only (4 templates) | 1 (ball `p1-g041`) | 0 | 35 |
| Legend + drawing-instance templates `p1-g007` (ball), `p1-g016` (butterfly), `p1-g011` (gate) | **20**: ball 16, butterfly 3, gate 1 | 0 | 16 |

Notes:
- **Enrolment sources.** Three of the 20 are the enrolment sources themselves, which is circular. Excluding them, 17 of 33 candidates are automatic.
- **Rejected template.** `p1-g047` (ring butterfly) is **rejected by template validation**: its genuine fill triangles overlap, as found in R1.
- **Agreement with the old resolver.** Every automatic owned set is identical to the superseded resolver's set for that candidate. Equivalence to the old resolver is not an acceptance criterion.
- **Reasons for each refusal** are recorded per candidate in the report. The most common: the linework does not reproduce the legend variant; a stroked path touches the symbol without corresponding; a path that extends beyond the symbol meets the linework away from the ports.
- **Legend self-check.** Each of the four legend symbols is automatic against its own template (circular; a sanity check only).

### 4.3 Regression suite

`tools/run_readonly_tests.py` (read-only selection under process guards) ran **281 tests: 0 failures, 0 errors, 1 expected failure** (the pre-existing `test_sub_tolerance_sliver_sharing_a_disc_vertex` in `test_ownership_2b`, which documents the legacy resolver), with 0 guard trips. These are the 193 existing tests plus 88 R2 tests in `test_geometry_exact`, `test_template_library`, `test_ownership_engine`, `test_ownership_review`, `test_codex_phase2b_cases` and `test_ownership_real_r2`.

No existing test was weakened or removed. Disclosed changes to existing files:
- `tests/test_ownership_2b.py` (2 call sites) and `tests/test_ownership_c01.py` (1 call site) now call `establish_ownership_legacy_2b`, the resolver those tests were written against. Every assertion is unchanged, and the C-01 sweeps are repeated against the R2 engine in `test_ownership_engine.py`.
- `tests/test_git_hooks.py`: two `local_ownership/` paths were added to the refused-evidence test.
- `tools/run_readonly_tests.py`: the R2 modules were added to the selection, and the NOT_EXECUTED note was updated.
- **Not executed (unchanged policy):** the tests that set the live-correction flag or invoke the editor. Since R2 they also need an approved template store. In particular, `test_ownership.SyntheticVerificationTest` and the editor tests in `test_ownership.py`, `test_replacement.py`, `test_workflow.py` and `test_workbench.py` are expected to refuse with "no approved ownership template" until a store is provided. They are "not executed", not "passed". Adapting them belongs to Phase 2C, under separate mutation-testing authorization.

## 5. Limitations and unsupported cases

### 5.1 Unsupported (always refused, never approximated)

- Fill contours that cross, touch while overlapping (including tangent holes), or self-intersect (bow-ties).
- Fill contours with more than 4000 vertices; non-convex intersections above 800 vertices.
- Clips that are not a strict axis-aligned rectangle containing the symbol.
- Non-uniform CTMs; Form XObjects; patterns and shadings; symbol paths spread over several content streams; paths without optional-content provenance (existing structure and state checks).
- Component types without an approved template (globe has no drawing-derived template; the legend globe template exists).

### 5.2 Fundamental limitations (contract §6)

- **Correspondence band.** Foreign geometry inside ε_line of the template ink that also matches the template structure cannot be distinguished from the PDF. Automatic ownership requires structural conformance, so such geometry reaches at most **Review**. A review proposal may contain such paths: the aligned 0.005 and 0.01 pt bands and the identical-mesh substitution are Review proposals that include protected paths. The review reason states the template and candidate path counts and asks the engineer to inspect each path. An engineer authorization could therefore remove sub-tolerance foreign geometry. Authorizations are not applied while correction is gated, and the Phase 2C verifier must treat this as a known residual.
- **No component identity in the PDFs.** There are no XObjects, MCIDs or structure tree (R1 §6.1). Ownership rests on geometry, structure and layer only.
- **One drawing.** Real-drawing figures come from one sheet. Drawing-instance templates come from the same sheet, so their source instances are circular.
- **Template approval is trusted.** An approved template that wrongly includes foreign geometry makes that geometry symbol ink. Validation refuses stray, unanchored, out-of-height, overlapping, duplicated and incomplete geometry, but cannot judge intent. Variant arbitration forces Review when another complete approved template disagrees.

### 5.3 Known conservative behaviour (false rejections or review)

- **Real drawing:** 16 of 36 candidates are refused even with enrolled templates. Causes include foreign linework touching the symbol, pipes crossing the body, legend/variant mismatch, and the unenrollable ring butterfly.
- **Fragmented or triangulated symbols** go to Review, never automatic.
- **Symbols split across content streams** are refused.
- **A ring concentric with the body** is refused unless the template contains it.

### 5.4 Engineering limitations

- **Performance:** about 5 s per real-drawing candidate (pure Python exact geometry); seconds per synthetic fixture.
- **Approach D prototype:** it records authorizations but does not apply them. Enrolment from the page is not implemented; use `tools/templates.py enrol`.
- **Raster audit:** `apply._raster_audit` still shares the manifest's expected geometry, so it is not an independent verifier (Phase 2C).
- **Legacy check unchanged:** the legacy `ownership.check_owned_state` `_is_rect` check is unchanged (P3B-N2 remains open in that function and in `test_ownership_2b`'s `KNOWN_OPEN`). The production path adds its own strict clip check.

## 6. Other changes made in R2

- `evaluation/ownership_probe.py`: `--engine production|legacy2b` (default production, with developer templates or `$TENOVA_OWNERSHIP_STORE`); a REVIEW verdict was added.
- `evaluation/ownership_r1/codex_cases.py`: `--engine legacy2b|production` added; `resolver` keeps its meaning (the code root's own entry point).
- `tests/independent/codex_p4_phase2b/`: Codex's `tenova_p42_adversarial.py`, vendored byte-for-byte (SHA-256 `5a70a235…9335`), plus `expectations.json` with each case's expected owned/protected names and PDF SHA-256 from Codex's record.
- `.gitignore`: `local_ownership/` added. Pre-commit guard rule 3 now also refuses `local_ownership` paths, and the installed hook copy was refreshed. The pre-push hook is unchanged.
- `ui_shell.PAGES`: the "Ownership review" navigation entry was added.
