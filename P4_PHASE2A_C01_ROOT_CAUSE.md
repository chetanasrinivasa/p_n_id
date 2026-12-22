# P4 Phase 2A: C-01 reproduction and root cause

## Summary

| Item | Value |
|---|---|
| Phase | 2A: C-01 reproduction (non-mutating) |
| Branch | `p4-integrated-engineering-correctness` |
| Base commit | 76c2c71 (Phase 2.0), parent 61833c5 (Codex-verified baseline) |
| Live correction | Unset throughout. No document was edited and no correction was applied. |
| Engine code changed | None. Phase 2A only adds fixtures, a probe and a regression test. |

**Status:**
- C-01 is **reproduced and root-caused**.
- The regression test `tests/test_ownership_c01.py` **fails** against the current implementation, as required: 8 failures.
- C-01 is **not closed.**

## 1. Method and limits

### 1.1 What was run

Only the ownership stage that precedes any edit was run:
- `replacement.vector_replace.establish_ownership`, which parses the page, checks structure, then calls `ownership.resolve` and `ownership.check_owned_state`;
- for the original P3B configuration only, `ownership.resolve` alone.

Inputs were synthetic PDFs written fresh into a temporary directory.

The verifier's raster audit (`replacement.apply._raster_audit`) was also called. It is a pure function that takes a manifest and draws into in-memory images.

### 1.2 What was not run

The following were not run:
- `vector_replace.edit_document`;
- `apply.apply_vector`;
- `engine.apply`;
- the gated entry points;
- any correction-enabled test.

The "deleted in the output" claim of the P3B report (Appendix A) was **not** re-executed. It needs a mutation, so it remains Codex's evidence. Here the defect is shown at the point where it is decided: the proposed deletion manifest.

### 1.3 How expected ownership is defined

Expected ownership comes from how each fixture is built, independently of the code under test (`tests/fixtures_ownership.py`):
- every path is constructed with an identity and a role: `symbol`, `protected` or `pipe`;
- only `symbol` paths may ever be deleted;
- each fixture expects one of:
  - `exact`: the manifest must equal the symbol paths;
  - `refuse`: no manifest may be proposed;
  - `exact_or_refuse`: either outcome is acceptable.

A protected or pipe path in a proposed manifest is a defect whatever the expectation.

The probe maps the manifest's paths back to fixture identities by geometry and paint. It covers 55 fixtures and leaves 0 painted paths unidentified.

The fixture builder is neutral: its geometry is not derived from customer legend geometry. The P3B configuration test reuses `tests/test_ownership.build`, which builds from the legend.

## 2. Trace

All references are at commit 76c2c71.

| Stage | Code | Role in C-01 |
|---|---|---|
| Recognition | `recognition.pipeline.detect` → candidate `{type, center, angle, width, height}` | Gives the type and frame. It says nothing about which paths belong to the symbol. |
| Frame | `vector_replace.frame_from_candidate` (vector_replace.py:57) | The canonical frame: x along the pipe, origin at the centre, port spacing `W`. |
| Grouping | `ownership.resolve` lines 307–323 | Paths whose samples fall in the envelope `|x| ≤ W/2+tol`, `|y| ≤ H/2+tol` are put into three groups: `inside` (all samples), `partial` or `excluded` (excluded layer). |
| Ownership: classification | `ownership.resolve` lines 345–366 | **Defect site.** Each wholly-inside path is classified as linework, stem, ring, body fill or other. |
| Ownership: body radius | `ownership.resolve` line 376 | **Defect site.** `rho_disc = max over body fills of the maximum sample radius`. |
| Ownership: explanation of others | `ownership.resolve` lines 391–407 | "Other" paths touching ink are refused as ambiguous. The ink test uses the inflated `rho_disc`. |
| Ownership: coverage | `ownership.resolve` lines 435–450 | Disc coverage is measured inside `rho_disc`, the inflated radius, and must be at least `DISC_COVERAGE` = 0.85. |
| State checks | `ownership.check_owned_state` (ownership.py:199), called from vector_replace.py:347 | One optional-content layer, uniform transformation, clip containing, and so on. |
| Planning / deletion authorization | `vector_replace.edit_document` (vector_replace.py:354): `selected = manifest['owned']` | The owned set **is** the deletion set. No further authorization exists. |
| Verification | `apply.verify` (apply.py:309) re-runs `establish_ownership` on the original; `apply._raster_audit` (apply.py:227) draws the template disc with `manifest['body_radius_pt']` | **Common mode.** The verifier re-derives the same wrong manifest and audits it against a template sized by the same inflated radius. |

### 2.1 Exact defect: three conditions together

**1. Classification by radial containment alone.** At ownership.py:348–350:

```python
if o.filled:
    if tpl['body'] == 'disc' and r.max() <= BODY_RANGE[1] * W + tol:
        fills.append((o, S))
```

For a disc-bodied type (butterfly or globe), every filled path lying wholly inside the envelope within radius `0.32·W + 0.45 pt` of the centre becomes a body-fill candidate. Nothing else is required. In particular:
- no shape or circle correspondence;
- no requirement to be in the symbol's layer;
- no content-stream relation to the symbol's other paths;
- no requirement to be needed for the disc.

**2. Body radius inferred from the candidates.** Line 376 sets the disc radius to the largest radius of any candidate:

```python
rho_disc = max((float(np.hypot(*S.T).max()) for _, S in fills), default=None)
```

An unrelated fill beside the disc therefore enlarges the disc that is then used to judge it.

**3. Self-confirming acceptance.** Lines 435–441 check that the candidates cover at least 85% of a disc of radius `rho_disc`. In the original P3B configuration, `_hidden_fills` (ownership.py:270) did not flag the mark, because only a fill more than 50% covered by other fills is flagged. So the acceptance test compares the candidates with a shape derived from the same candidates.

**Outcome.** A mark small enough, and close enough to the disc edge, to keep coverage of the enlarged disc at or above 85% is **owned, therefore deleted.**

The verifier then passes it, because:
- `apply.verify` re-runs the identical function;
- the raster audit's template disc is drawn with `body_radius_pt` = the inflated `rho_disc` + tolerance, so the removed mark lies "on the template".

### 2.2 Why other positions were refused

The refusals at other positions were incidental. In every C-01-class fixture that was refused through the disc-coverage check (marks at x 0.165–0.30, below the body, a dot, a large square, the cross-layer and unlayered marks at 0.17), the refusal message is "disc NN%". That message can only arise if the mark was classified as a body fill.

Had the mark been classified "other", its disjoint geometry would have been preserved and the clean disc's coverage (99.8%) would have passed. The mark was refused only because it inflated the radius **enough** for coverage to fall below 85%. Ownership was never established correctly; the protection depended on the mark's size and position.

## 3. Reproduction

### 3.1 Neutral fixtures, using `establish_ownership`

The symbol is a butterfly with `W` = 20 pt and disc radius 0.16·W = 3.2 pt, in layer VALVES. The mark is a filled rectangle at canonical x ∈ [x0, x0 + 0.01], y ∈ [−0.035, 0.035], in the same layer, written **after** the symbol and pipes.

| Fixture | Decision | Proposed deletion manifest | Expected | Wrongly included | body_radius_pt | Disc coverage |
|---|---|---|---|---|---|---|
| `clean_butterfly` | manifest | disc, end_left, end_right, stem | the same | — | 3.200 | 0.998 |
| `c01_mark_x0.155` | manifest | disc, end_left, end_right, **mark**, stem | disc, end_left, end_right, stem, or refusal | **mark** | **3.327** | 0.949 |
| `c01_mark_contiguous_x0.155` (mark written immediately before the symbol) | manifest | disc, end_left, end_right, **mark**, stem | the same | **mark** | 3.327 | 0.949 |
| sweep x0 = 0.158, 0.160, 0.162 (test subtests) | manifest | … **mark** … | the same | **mark** | > 3.2 | ≥ 0.85 |
| `c01_mark_x0.165` … `x0.300` | refused: "disc 84%" … "disc 27%" | — | — | — | — | — |

The geometry of `c01_mark_x0.155`:
- the mark spans page x 903.1–903.3 and y 599.3–600.7 (centre 900, 600);
- its corner radius is 3.37 pt, against the disc radius of 3.20 pt;
- about 80% of its area lies outside the true disc.

The full per-fixture record contains the manifest roles, coverage, refusal text and the parsed and clip path counts. It is in `local_evidence/p4_phase2_20261218/ownership_before/ownership_probe_before.{json,md}`.

### 3.2 Original P3B configuration (Codex Appendix A), using `ownership.resolve`

This configuration uses:
- the legend butterfly from `tests/test_ownership.build`;
- a filled mark at canonical x ∈ [x0, x0 + 0.01], y ∈ ±0.035, in the same layer.

Results:
- at x0 = 0.165 the mark is in `manifest['owned']`, which reproduces Appendix A;
- at x0 = 0.155, 0.16, 0.17, 0.175 and 0.18 the replacement is refused, which matches the P3B report.

The window differs from the neutral fixture because the legend disc has a different radius.

### 3.3 Common-mode verification, shown without mutation

`apply._raster_audit` was given each manifest from §3.1 (`phase2a/raster_audit_common_mode.json`):

| Manifest | Audit result |
|---|---|
| clean butterfly | ok, "2356 removed-ink pixels, 0 outside the butterfly template" |
| `c01_mark_x0.155` (contains the mark) | **ok**, "2364 removed-ink pixels, 0 outside the butterfly template" |

The verifier's check "removed paths are exactly the ownership manifest re-derived from the original" compares the edit record with the output of the same `establish_ownership`. By construction it cannot detect a wrong manifest.

### 3.4 Regression test

`tests/test_ownership_c01.py` contains:

| Test | Asserts |
|---|---|
| `C01NeutralFixtureTest.test_c01_filled_mark_overlapping_the_body_edge_is_never_deleted` | The mark at x0 = 0.155 is not in a proposed manifest. |
| `C01NeutralFixtureTest.test_c01_mark_sweep_never_deletes_the_mark` | The same for x0 ∈ {0.150, 0.155, 0.158, 0.160, 0.162, 0.165, 0.170, 0.180, 0.200, 0.250, 0.300}. |
| `C01NeutralFixtureTest.test_c01_marks_in_other_layers_or_without_layer_are_never_deleted` | As above, for marks in another layer and with no layer, at x0 0.155 and 0.17. |
| `C01NeutralFixtureTest.test_whole_battery_never_deletes_a_protected_path` | No fixture of the 55 proposes a protected or pipe path. |
| `C01OriginalP3BConfigurationTest.test_p3b_filled_mark_is_not_owned` | The Appendix A configuration, for x0 ∈ 0.155…0.18. |

Against 76c2c71 the result is `FAILED (failures=8)`:
- neutral sweep: 0.155, 0.158, 0.160, 0.162;
- single test: 0.155;
- battery: `c01_mark_x0.155` and `c01_mark_contiguous_x0.155`;
- P3B configuration: 0.165.

The log is `phase2a/test_ownership_c01_before.log`.

This test is not in the read-only runner's default selection, because it is expected to fail until Phase 2B. It is added through `TENOVA_READONLY_EXTRA`.

## 4. Classification of neighbouring failure modes (2A.4)

Terms:
- **Confirmed defect:** a fixture shows wrong behaviour at the decision point.
- **Suspected vulnerability:** the code permits it, but the current fixtures are stopped by an unrelated later check.
- **Unsupported:** refused by design.

| Mode | Fixtures | Observed (before) | Classification |
|---|---|---|---|
| Bounding-box / radial containment as authority | `c01_*`, `fill_far_in_bbox`, `stroke_disjoint_in_bbox` | Fills in the body radius are classified as body without any correspondence test. Fills far away and disjoint strokes are preserved correctly. | **Confirmed defect** (the root cause, §2.1) |
| Body radius inferred from the candidates; self-confirming coverage | sweep 0.155–0.30 | The radius is inflated in every case. Refusals are incidental (§2.2). | **Confirmed defect** |
| Common-mode verification | §3.3 | The audit passes the wrong manifest. | **Confirmed defect** (Phase 2C owns the saved-output verifier) |
| Filled versus outlined | `outlined_rect_beside_disc` | The outlined rectangle at constant radius is classified as a **ring** (`r.max()-r.min() ≤ 2·tol`, no angular extent test). It is refused only by ring coverage of 8%. | **Confirmed misclassification**; outcome safe by accident |
| Cross-layer relations | `c01_mark_other_layer*`, `duplicate_disc_other_layer` | Classification ignores the layer. A cross-layer mark in the window **is** placed in the owned set and is refused only by `check_owned_state` (more than one layer). | **Suspected vulnerability**: the defect exists in `resolve`, mitigated downstream |
| Ambiguous provenance (no optional content) | `c01_mark_no_layer*`, `symbol_without_layer` | Same as cross-layer: absorbed by `resolve`, refused by `check_owned_state`. | **Suspected vulnerability**, mitigated downstream |
| Content-stream provenance | `c01_mark_contiguous_x0.155` | Not used. A mark written immediately before the symbol is absorbed. | **Confirmed defect** (no stream evidence is consulted) |
| Overlapping components | `neighbour_overlaps_envelope`, `neighbour_shares_end_stroke` | Refused (crossing / duplicate). | Handled (refusal) |
| Shared paths | `pipe_and_end_stroke_one_path`, `foreign_extension_of_end_stroke` | Refused (touching beyond the envelope). | Handled (refusal) |
| Duplicated or overlaid geometry | `duplicate_end_stroke`, `duplicate_disc_other_layer`, `reused_disc_twice`, `c01_thin_mark_x0.155` | Refused (duplicate / hidden fill). | Handled (refusal) |
| Fragmented geometry | `fragmented_end_stroke`, `fragmented_disc`, `fragmented_stem` | End stroke and disc: exact. Stem in two pieces: refused. | Handled; the fragmented stem is a safe over-refusal |
| Transformed / reused | `rotated_30`, `scaled_1_5`, `drawn_through_uniform_cm`, `non_uniform_cm`, `reused_disc_twice` | Uniform: exact. Non-uniform: refused. Reused: refused. | Handled; non-uniform is **Unsupported** |
| Clipped geometry | `clip_containing`, `clip_cutting_symbol`, `clip_bowtie` | Containing rectangle: exact. Cutting: refused. **Bow-tie clip accepted.** | **Confirmed defect** P3B-N2 (`contentstream._is_rect`); registered for Phase 2E, not part of this phase |
| Nested objects (Form XObjects) | `form_xobject_on_page`, `symbol_inside_form` | Refused by the structure check. | **Unsupported** (by design) |
| Incorrect or uncertain identity | `butterfly_as_ball`, `ball_as_butterfly`, `gate_as_ball`, `ball_as_gate`, `butterfly_as_globe` | All refused. | Handled (refusal). See §5 for the geometric-identity limit. |
| Filled marks on ring and none-bodied types | `c01_mark_on_ball`, `c01_mark_on_gate` | Ball: refused (touches). Gate: mark preserved, exact. | Handled: fills are only candidates for disc bodies |

### 4.1 Real-drawing characterization

This was non-mutating: `ownership.resolve` was run on the parsed page of the read-only input. Of the 36 classified ball, butterfly, globe and gate candidates, 32 resolve and 4 are refused (crossing or touching neighbours). For the 32 that resolve:
- every owned set is **one contiguous run** of painted paths in **one** content stream and **one** layer;
- linework lies within 0.08 pt of the template lines;
- butterfly discs come in two drawn variants:
  - 6 pie wedges, no ring;
  - about 30 triangulated fills with a concentric ring;
- the disc radius is 0.167–0.172·W;
- the largest radius exceeds the median radius of the outer profile by at most 0.106 pt;
- fills of the triangulated variant overlap each other by up to 19% of their eroded interior.

Records: `real_ownership_stats_before.json` and `real_ownership_stats2_before.json` (local only, they contain drawing identifiers). Phase 2B uses these figures to set tolerances that the real symbols satisfy, without fitting to any one symbol.

## 5. Implications for Phase 2B

- The body disc must be recognised by **correspondence with a disc** whose radius is not taken from the most extreme candidate. Each fill must be shown to be a piece of that disc.
- Layer membership and content-stream adjacency must be evidence for ownership, not later state checks only.
- A ring needs angular extent, not just radial constancy.
- Each owned path needs a recorded justification.
- Every other path touching symbol ink gets an explicit state (Ambiguous, Shared, Protected, Unsupported) that refuses replacement.
- Limit: geometry alone cannot tell a foreign shape that coincides exactly with symbol geometry (for example, a foreign concentric ring of the body radius in the symbol's layer, adjacent in the stream) from a symbol part. Phase 2B must state this residual explicitly rather than claim it.
- The verifier's common mode (§3.3) is not removed by Phase 2B. Phase 2C must derive expected removals independently.

## 6. Evidence (local, not committed)

All files are under `local_evidence/p4_phase2_20261218/`.

| File | SHA-256 |
|---|---|
| `ownership_before/ownership_probe_before.json` | 4a589ea6101eb4cb4e85d07ba7f883ffa9ad436bbd1adabf86d8329d9d52fb5e |
| `ownership_before/ownership_probe_before.md` | c3e551bac2da5292c07fcea31886cf13675206ee91d641cf8da1f7c099f8d53c |
| `phase2a/raster_audit_common_mode.json` | 00a3bd2fc906eb523b964c9147b794d54f3ac37f9d6310f8907ba6ed56301b98 |
| `phase2a/test_ownership_c01_before.log` | f3b0fd67e0f44d7695b7663769bbcdeb414566d2bd5581d8dd21f254420e9d38 |
| `real_ownership_stats_before.json` | a232393c63c11dda460d33b5c7fa2093145f7abe92c1d887f0b16dee88963b19 |
| `real_ownership_stats2_before.json` | 83601f1a22b1cba6ced8cf2a2a319420ed7af7f18bd37942b67493795c9e230a |

To reproduce, from the p4 worktree with `TENOVA_LIVE_CORRECTION` unset:

```
python -m evaluation.ownership_probe --out <dir> --label before
python -m unittest tests.test_ownership_c01
```

## 7. Status

- C-01 is reproduced at the decision point, with the exact function and conditions identified, and the regression test fails as required.
- No engine code was changed.
- **C-01 remains open.** Closure requires all of:
  - the Phase 2B redesign;
  - independent ownership verification;
  - saved-document integrity verification (Phase 2C);
  - separately authorized adversarial correction testing.
