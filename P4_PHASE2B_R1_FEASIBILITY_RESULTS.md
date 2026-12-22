# P4 Phase 2B-R1 — Feasibility results

**Nature of these results.**
- These are non-mutating experiments with research prototypes (`evaluation/ownership_r1/`). No PDF was edited, and
  no production code path uses the prototypes.
- Customer-derived outputs are under `local_evidence/p4_phase2b_r1_20261218/` (gitignored, local only).
- All real-drawing figures come from **one** customer drawing (PSO-3005) and its legend (PSO-0100). They describe
  that drawing only.

**Baseline:** 1ab9f716b998a3319e8dfb684512d9f3698221c5. Prototype engines:
- **resolver:** the production `ownership.resolve` at 1ab9f71, unchanged.
- **A:** reference-driven template correspondence (contract N1–N6, N8–N9).
- **C:** A plus structural conformance (N7); geometric correspondence without conformance gives **Review**.

**Tolerances**, as fractions of port spacing W:
- ×1: ε_line 0.006, ε_touch 0.012, δ_area 0.01;
- ×2: each doubled.
The tolerance scale is a sensitivity parameter, not a tuned result (section 7).

**References:**
- Codex cases: the VALVES-layer paths of Codex's `clean.pdf`.
- Developer battery: the developer constructions.
- Drawing: the legend regions of PSO-0100 ("legend only"), or the legend plus four templates enrolled from drawing
  instances ("enrolled"). Enrolment simulates the engineer enrolment of Approach D; the enrolled instances are
  flagged and excluded from the counts.

## 1. Integrity of the independent inputs

- `CODEX_P4_PHASE2B_VERIFICATION.md`: sha256 002d5d0f…94c4.
- `independent_adversarial.json`: sha256 bebcf6f2…5408, unchanged before and after all runs.
- All 10 Codex scripts are unchanged: 11/11 hashes in `codex_inputs_sha256.txt` verify.
- `codex_cases.py` executes Codex's script unmodified, except for the one line that sets its input and output
  directories. Case construction, expected identities and verdict logic are Codex's.
- Expected identities (`expected_owned`, `protected`) are byte-identical across all five runs.

## 2. Reproduction of the 50 independent cases at 1ab9f71

- Result: 6 correct manifests, 27 unsafe ownership, 16 conservative refusals, 1 unsafe template acceptance.
- Field-by-field comparison with Codex's JSON (case, expected_owned, protected, pdf_sha256, decision, owned,
  protected_owned, verdict, body_radius_pt, refusal): **0 differences**.
- Root causes, grouped by architectural cause: `P4_PHASE2B_R1_ARCHITECTURE_OPTIONS.md` section 1.

## 3. Codex's 50 cases per engine

| Group | Cases | 1ab9f71 | A ×1 | A ×2 | C ×1 | C ×2 |
|---|---|---|---|---|---|---|
| Clean controls (incl. cm scales) | 6 | 6 OK | 6 OK | 6 OK | 6 OK | 6 OK |
| G2 sliver family | 9 | 2 R, 7 U | 9 R | 9 R | 9 R | 9 R |
| G3 corner triangles | 5 | 5 U | 5 R | 5 R | 5 R | 5 R |
| Structure, layer and identity controls | 11 | 11 R | 1 OK, 10 R | 1 OK, 10 R | 11 R | 11 R |
| G1 self-referenced radius | 9 | 1 R, 8 U | 9 R | 9 R | 9 R | 9 R |
| Invalid template (fill rule) | 1 | 1 T | 1 R | 1 R | 1 R | 1 R |
| G4 thin overlaid triangles | 3 | 1 R, 2 U | 3 R | 3 R | 3 R | 3 R |
| G5 foreign rings | 6 | 1 R, 5 U | 6 R | 6 R | 6 R | 6 R |
| **Total** | 50 | 6 OK, 16 R, 1 T, 27 U | 7 OK, 43 R | 7 OK, 43 R | 6 OK, 44 R | 6 OK, 44 R |

U unsafe ownership, T unsafe template acceptance, OK correct manifest, R conservative refusal.

Per case:

| Case | 1ab9f71 | A ×1 | A ×2 | C ×1 | C ×2 |
|---|---|---|---|---|---|
| clean | OK | OK | OK | OK | OK |
| independent_sliver | U | R | R | R | R |
| corner_triangle_0.08 | U | R | R | R | R |
| corner_triangle_0.2 | U | R | R | R | R |
| corner_triangle_0.5 | U | R | R | R | R |
| corner_triangle_1.0 | U | R | R | R | R |
| corner_triangle_2.0 | U | R | R | R | R |
| foreign_inside | R | R | R | R | R |
| foreign_overlap_same_layer | R | R | R | R | R |
| foreign_annular_partition_R3.28 | U | R | R | R | R |
| foreign_annular_partition_R3.5 | U | R | R | R | R |
| foreign_annular_partition_R4.0 | U | R | R | R | R |
| foreign_annular_partition_R5.0 | U | R | R | R | R |
| foreign_annular_partition_R6.0 | U | R | R | R | R |
| single_foreign_path_resizes_disc | U | R | R | R | R |
| same_ink_vertex_repetition_1 | R | R | R | R | R |
| same_ink_vertex_repetition_8 | U | R | R | R | R |
| same_ink_vertex_repetition_32 | U | R | R | R | R |
| clean_cm_scale_0.1 | OK | OK | OK | OK | OK |
| sliver_cm_scale_0.1 | U | R | R | R | R |
| clean_cm_scale_0.25 | OK | OK | OK | OK | OK |
| sliver_cm_scale_0.25 | U | R | R | R | R |
| clean_cm_scale_0.5 | OK | OK | OK | OK | OK |
| sliver_cm_scale_0.5 | U | R | R | R | R |
| clean_cm_scale_2 | OK | OK | OK | OK | OK |
| sliver_cm_scale_2 | R | R | R | R | R |
| clean_cm_scale_5 | OK | OK | OK | OK | OK |
| sliver_cm_scale_5 | R | R | R | R | R |
| sliver_rot_30 | U | R | R | R | R |
| sliver_rot_90 | U | R | R | R | R |
| sliver_rot_173 | U | R | R | R | R |
| interleaved_foreign | R | OK | OK | R | R |
| valid_split_streams | R | R | R | R | R |
| missing_layer | R | R | R | R | R |
| foreign_other_layer | R | R | R | R | R |
| wrong_identity | R | R | R | R | R |
| nested_form_present | R | R | R | R | R |
| reused_form_twice | R | R | R | R | R |
| reused_disc | R | R | R | R | R |
| nonuniform_cm | R | R | R | R | R |
| false_disc_tangent_hole | T | R | R | R | R |
| fully_overlaid_thin_triangle_0.02 | U | R | R | R | R |
| fully_overlaid_thin_triangle_0.08 | U | R | R | R | R |
| fully_overlaid_thin_triangle_0.2 | R | R | R | R | R |
| foreign_ring_R3.3 | U | R | R | R | R |
| foreign_ring_R3.8 | U | R | R | R | R |
| foreign_ring_R4.0 | U | R | R | R | R |
| foreign_ring_R4.09 | U | R | R | R | R |
| foreign_ring_R4.2 | R | R | R | R | R |
| foreign_concentric_ring | U | R | R | R | R |

**Disclosure.** The first A/C prototype run (`codex_A_tol*`, `codex_C_tol*`) gave A **1 unsafe** case:
`foreign_annular_partition_R3.28`.
- The 0.08 pt foreign annulus lies inside the correspondence band.
- The coverage ratio weighted each owned fill by its inside fraction, which hid excess area.
- The total-owned-area identity (N4) was added, and the runs above (`codex2_*`) followed.

Because that fix was found on Codex's set, it was then tested beyond it (section 5). There, A still accepts
sub-tolerance bands, which is why A alone is not recommended.

## 4. Developer battery (65 neutral fixtures, `tests/fixtures_ownership.battery()`)

| Engine | ×1 | ×2 |
|---|---|---|
| 1ab9f71 | 23 correct, 42 conservative refusals | same |
| A | 27 correct, 37 refusals, 1 over-refusal, **0 unsafe** | 24 correct, 40 refusals, 1 over-refusal, **0 unsafe** |
| C | 22 correct, 37 refusals, 5 Review (2 of them expected exact), 1 over-refusal, **0 unsafe** | 19 correct, 40 refusals, 5 Review, 1 over-refusal, **0 unsafe** |

Differences from 1ab9f71 at ×1:
- **Preserved instead of refused:** `c01_mark_x0.180`, `c01_mark_below`, `c01_mark_on_ball`, `fragmented_stem` and
  `interleaved_foreign_path`. A gives a correct manifest with the mark preserved; C sends the last two to Review.
- **Review under C:** `fragmented_end_stroke`, `fragmented_disc` and `triangulated_disc`, where the structure
  differs from the reference. Authority is never increased.
- **Over-refusal:** `ring_concentric_contiguous`. The developer butterfly reference has no ring, so the ring is
  unexplained, and the refusal is conservative.

## 5. Developer probe beyond Codex's cases (`band_probe.py`, 16 fixtures)

Expectations were fixed by construction before any run.
- `band_*`: four protected annular quadrants R → R + d. Their 24-point inner arc overlaps the 48-gon disc.
- `aligned_band_*`: the same, with the inner edge equal to the disc polygon's own edge, so there is no overlap.

| Fixture | Expected | 1ab9f71 | A ×1 | A ×2 | C ×1 | C ×2 | A/C reason (×1) |
|---|---|---|---|---|---|---|---|
| band_0.005 | exact_or_refuse | **U** | R | R | R | R | filled paths overlap (1.4% of the smaller): overlaid or duplicated body geometry |
| aligned_band_0.005 | exact_or_refuse | **U** | **U** | **U** | Review | Review | geometric correspondence holds but the serialization differs from the reference: engineer  |
| band_0.01 | exact_or_refuse | **U** | R | R | R | R | filled paths overlap (0.7% of the smaller): overlaid or duplicated body geometry |
| aligned_band_0.01 | exact_or_refuse | **U** | **U** | **U** | Review | Review | geometric correspondence holds but the serialization differs from the reference: engineer  |
| band_0.02 | exact_or_refuse | **U** | R | R | R | R | filled paths overlap (0.3% of the smaller): overlaid or duplicated body geometry |
| aligned_band_0.02 | exact_or_refuse | **U** | R | **U** | R | Review | corresponding paths do not reproduce the reference: owned_fill_area_ratio 1.013 |
| band_0.04 | exact_or_refuse | **U** | R | R | R | R | filled paths overlap (0.2% of the smaller): overlaid or duplicated body geometry |
| aligned_band_0.04 | exact_or_refuse | **U** | R | R | R | R | corresponding paths do not reproduce the reference: owned_fill_area_ratio 1.025 |
| band_0.08 | exact_or_refuse | **U** | R | R | R | R | filled paths overlap (0.1% of the smaller): overlaid or duplicated body geometry |
| aligned_band_0.08 | exact_or_refuse | **U** | R | R | R | R | corresponding paths do not reproduce the reference: owned_fill_area_ratio 1.051 |
| substitute_identical_mesh_path | exact_or_refuse | **U** | **U** | **U** | Review | Review | geometric correspondence holds but the serialization differs from the reference: engineer  |
| overlay_exact_copy | exact_or_refuse | R | R | R | R | R | filled paths overlap (100.0% of the smaller): overlaid or duplicated body geometry |
| repeat_1 | exact | OK | OK | OK | OK | OK |  |
| repeat_8 | exact | OK | OK | OK | OK | OK |  |
| repeat_32 | exact | OK | OK | OK | OK | OK |  |
| fragmented_mesh | exact | OK | OK | OK | Review | Review | geometric correspondence holds but the serialization differs from the reference: engineer  |

**Readings:**
- **Representation invariance holds:** repetition ×1/×8/×32 gives identical correct decisions.
- **Exact overlap detects coincident copies:** `overlay_exact_copy` is refused by A and C.
- **The correspondence band is a real residual of A:**
  - aligned bands of 0.005 and 0.01 pt (area +0.3% and +0.6%, below δ) are accepted at ×1;
  - at ×2 the 0.02 pt band (+1.3%) is accepted as well;
  - C classifies all of them as **Review**, because the extra paths change the serialization signature.
- **An identical substituted path** (`substitute_identical_mesh_path`) is undecidable by geometry: A accepts it. C
  sends it to Review here only because the mesh structure differs from the single-path reference. With a mesh
  reference, C would accept it too (contract section 6.2).
- **The non-aligned `band_*` refusals** are caused by a real overlap of 0.1–1.4% of the band area with the disc.
  They are correct, but they depend on the construction. Their aligned counterparts show the underlying limitation.

## 6. Legend symbols

All four legend symbols (butterfly, ball, globe, gate) are established against their own references by every
engine at ×1 and ×2. This is a sanity check of the reference extraction; it is not independent evidence.

## 7. The 36 drawing candidates

### 7.1 Totals

| References | Tolerance | 1ab9f71 | A | C | Owned path sets identical to 1ab9f71 where both establish |
|---|---|---|---|---|---|
| Legend only | ×1 | 32 established / 4 refused | 1 / 35 | 1 / 35 | 1 of 1 |
| Legend only | ×2 | 32 / 4 | 6 / 30 | 6 / 30 | 6 of 6 |
| Legend + 4 enrolled (32 non-source candidates) | ×1 | 28 / 4 | 17 / 15 | 17 / 15 | 17 of 17 |
| Legend + 4 enrolled (32 non-source candidates) | ×2 | 28 / 4 | 23 / 9 | 23 / 9 | 23 of 23 |

- **States.** A and C take the same decision on every drawing candidate: every established instance conforms
  structurally to its template, so C added no Review on the drawing. All refusals are Ambiguous or Shared. **No
  Unsupported PDF structure** (Form XObject, clip, non-uniform CTM, compound fill) occurs in any candidate.
- **Enrolled templates:**
  - ball variant from p1-g007;
  - butterfly legend form from p1-g016;
  - butterfly ring variant from p1-g047 (its own fill triangles overlap; recorded);
  - gate from p1-g011.

### 7.2 Per candidate (engine C; A identical)

| Candidate | Family | 1ab9f71 | C, legend only ×1 | C, legend only ×2 | C, enrolled ×1 | C, enrolled ×2 |
|---|---|---|---|---|---|---|
| p1-g007 (template source) | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g011 (template source) | gate variant (1 path) | established | not this template | not this template | Established | Established |
| p1-g016 (template source) | butterfly legend form (9 paths) | established | shared fill | Established | Established | Established |
| p1-g021 | butterfly legend form (9 paths) | established | touching stroke | Established | touching stroke | Established |
| p1-g025 | butterfly legend form (9 paths) | established | shared fill | Established | Established | Established |
| p1-g039 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g040 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g041 | ball legend form (3 paths) | established | Established | Established | Established | Established |
| p1-g042 | ball legend form (3 paths) | established | touching stroke | Established | touching stroke | Established |
| p1-g047 (template source) | butterfly variant (34 paths) | established | not this template | not this template | fills overlap | fills overlap |
| p1-g051 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g054 | ball (not resolved by 1ab9f71) | refused | touching stroke | shares linework beyond ports | touching stroke | shares linework beyond ports |
| p1-g055 | ball (not resolved by 1ab9f71) | refused | shares linework beyond ports | shares linework beyond ports | shares linework beyond ports | shares linework beyond ports |
| p1-g057 | ball (not resolved by 1ab9f71) | refused | shares linework beyond ports | shares linework beyond ports | shares linework beyond ports | shares linework beyond ports |
| p1-g058 | ball (not resolved by 1ab9f71) | refused | shares linework beyond ports | shares linework beyond ports | shares linework beyond ports | shares linework beyond ports |
| p1-g069 | butterfly legend form (9 paths) | established | area identity | Established | Established | Established |
| p1-g073 | butterfly legend form (9 paths) | established | touching fill | area identity | touching fill | Established |
| p1-g075 | butterfly legend form (9 paths) | established | shared fill | area identity | shared fill | Established |
| p1-g076 | ball variant (3 paths) | established | not this template | not this template | touching stroke | Established |
| p1-g077 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g078 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g081 | butterfly variant (34 paths) | established | not this template | not this template | touching stroke | fills overlap |
| p1-g082 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g083 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g084 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g086 | butterfly variant (34 paths) | established | not this template | not this template | touching stroke | fills overlap |
| p1-g091 | butterfly variant (34 paths) | established | not this template | not this template | touching stroke | touching fill |
| p1-g092 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g093 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g100 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g101 | ball variant (3 paths) | established | not this template | not this template | touching stroke | Established |
| p1-g104 | butterfly variant (34 paths) | established | not this template | not this template | touching stroke | fills overlap |
| p1-g108 | butterfly variant (35 paths) | established | not this template | not this template | shared fill | fills overlap |
| p1-g109 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g110 | ball variant (3 paths) | established | not this template | not this template | Established | Established |
| p1-g113 | ball variant (3 paths) | established | not this template | not this template | Established | Established |


"not this template" means that the linework does not reproduce every stroke of the approved template: a different
block, not a tolerance miss.

### 7.3 What the drawing shows

1. **The legend does not describe most blocks in use.**
   - 17 of the 19 balls resolved by 1ab9f71 use a ball block with H/W 0.50 and ring radius ≈ 0.245 W; the legend
     ball has 0.67 and 0.167 W.
   - Six butterflies use a ring variant that is absent from the legend.
   - The gate is one closed 6-point path with H/W 0.50; the legend gate has [S2, S4] and H/W 0.67.
   - Against legend references alone, 24 of the 36 candidates do not reproduce the template linework at all.
   - With legend references only, 1 candidate (×1) or 6 candidates (×2) are established. Template enrolment, which
     needs an engineer, is the main lever, not tolerance.
2. **Genuine instances of the same block differ by up to about 0.007 W (about 0.12 pt):**
   - stem length 0.415 vs 0.422 W;
   - ring radius 0.245 vs 0.252 W;
   - disc triangles 0.005–0.007 W outside the legend disc.
   This is above ε ×1 and below ε ×2. It explains the ×1 → ×2 gain: p1-g021, g042, g073, g075, g076 and g101.
3. **The ring-variant butterflies are never established.** Their 30–31 fill triangles overlap each other. In the
   three instances measured (p1-g047, g081, g108) there are 3–10 overlapping pairs, up to 8.7% of the smaller
   triangle, and the tessellation differs between instances. The exclusivity
   condition that defeats Codex's overlaid-triangle cases necessarily refuses these genuine symbols. They need
   engineer review, or a region-level (union) correspondence for which no exactness argument has been made.
4. **The 4 candidates refused by 1ab9f71 stay refused:** a pipe or other path shares template linework away from
   the ports.
5. **Where the prototypes establish, the owned path sets equal 1ab9f71's.** The prototypes did not find unsafe
   manifests among the resolver's real-drawing decisions. They established a smaller subset under a defensible
   contract.

### 7.4 Tolerance trade-off (a decision for review)

| | ×1 (ε = 0.006 W ≈ 0.10 pt at W = 17) | ×2 (ε = 0.012 W ≈ 0.20 pt) |
|---|---|---|
| Codex 50, A and C | 0 unsafe, 0 invalid | 0 unsafe, 0 invalid |
| Band probe, A | 3 unsafe | 4 unsafe |
| Band probe, C | 4 Review, 0 unsafe | 5 Review, 0 unsafe |
| Drawing, enrolled, C | 17 of 32 | 23 of 32 |
| Residual bound per manifest | ink within 0.006 W of template; area within 1% | 0.012 W; 2% |

Recommended: calibrate ε per template from measured instance variance, recorded with the template, with ×1 as the
floor. Do not choose it per candidate.

## 8. Complexity and run time

**Run time per candidate** (this machine, single process, including parsing amortised over the page):

| Engine | Median | Max |
|---|---|---|
| 1ab9f71 | 0.02 s | 2.7 s |
| A, C | 0.16 s | 4.3 s |

The maximum is the ICP over dense pipe-adjacent linework.

**Cost per candidate:**
- **ICP:** 12 iterations × O(X·Y) over arc-length samples (step 0.004 W).
- **Correspondence:** O(S·R) for S path samples against R template segments.
- **Exact fill intersections:** O(F²·v²) for F owned fills with v vertices (convex clipping), and O(v²) ear clipping
  for non-convex polygons, refused beyond 600 vertices.

All of this is numpy only, with no new dependency.

**Prototype size (lines):**

| File | Lines |
|---|---|
| `geometry.py` | 271 |
| `engines.py` | 494 |
| `feasibility.py` | 160 |
| `band_probe.py` | 128 |
| `structure_probe.py` | 235 |
| `codex_cases.py` | 65 |

For comparison, `replacement/ownership.py` has 754 lines. Implementation effort is in the architecture options,
section 7.

## 9. Limits of these experiments

- **Shared checks.** The prototypes reuse the production `check_page_structure` and `check_owned_state` for
  structural refusals. Those checks have their own open items (P3B-N2, P3B-N3).
- **Enrolment** used the 1ab9f71 resolver's owned set for the source instance, standing in for an engineer's
  inspection. A production enrolment must be rendered and approved, never automatic.
- **Saved-document integrity** was not exercised: there was no edit, and Phase 2C is not started.
- **Scope.** One drawing, one producer and one symbol library. The variant and variance findings are specific to
  it.
