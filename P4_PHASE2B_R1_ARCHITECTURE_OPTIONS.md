# P4 Phase 2B-R1 — Ownership architecture options

**Scope.**
- Phase 2B-R1 only: architecture investigation and non-mutating feasibility experiments.
- No production ownership engine has been implemented, no PDF has been edited, live correction is disabled, and
  the frozen demonstration and customer originals are unchanged.
- C-01 remains CRITICAL and open.

**Baseline:** 1ab9f716b998a3319e8dfb684512d9f3698221c5 (branch `p4-integrated-engineering-correctness`).
- Infrastructure fixes B2-04 and B2-05 are in a separate commit, cd4b480.

**Companion documents:**
- `P4_PHASE2B_R1_OWNERSHIP_CONTRACT.md` (proposed contract);
- `P4_PHASE2B_R1_FEASIBILITY_RESULTS.md` (all measurements);
- `ISSUE_REGISTER.md` (C-01 and B2-01…B2-05).

**Decision requested:** approve, amend or reject the recommended architecture in section 6, before any production
implementation.

---

## 1. Failure-mode analysis of the 2B resolver

Codex's 50 independent cases were reproduced unmodified at 1ab9f71, with identical verdicts and fields (0
differences):
- 6 correct manifests;
- 27 unsafe ownership acceptances;
- 16 conservative refusals;
- 1 invalid-template acceptance.

The 28 failures fall into five groups with four architectural causes:

| Group | Cases | Mechanism in `replacement/ownership.py` (1ab9f71) | Architectural cause |
|---|---|---|---|
| G1 self-referenced radius | 8: annular partitions R 3.28, 3.5, 4, 5, 6; single foreign path; vertex repetition ×8, ×32 | The disc is fitted from candidate fill vertices (vertex-majority robust fit). Foreign quadrants sharing the disc's vertices move the fit, and coverage is then measured against the moved disc | **AC1** no independent reference; **AC3** vertex-count evidence |
| G2 sliver family | 7: the sliver at rotations 30, 90, 173 and at cm scale 0.1, 0.25, 0.5 | 0.10 pt edge tolerance and pixel thresholds in absolute points. At small scale a 0.10 pt band is large relative to the symbol | **AC3** absolute and representation-dependent tolerances; **AC2** inclusion by consistency |
| G3 corner triangles | 5: reach 0.08–2 pt | A foreign fill connected to the disc mesh, in the same layer and contiguous, is "explained" and therefore owned. Nothing tests whether template ink accounts for it | **AC2** inclusion by consistency (no exclusivity or excess-area test) |
| G4 thin overlaid triangles | 2: 0.02 and 0.08 pt high | `_hidden_fills` erodes the mask, and the `core.sum() < 4` branch skips the overlap test | **AC4** raster semantics; **AC3** resolution-dependent evidence |
| G5 foreign rings | 5: R 3.3, 3.8, 4.0, 4.09, concentric 3.2 | Ring agreement within 2 × 0.45 pt makes any concentric ring an optional symbol part | **AC1**, **AC2** |
| Invalid template | `false_disc_tangent_hole` | `_raster_fills` unions subpaths regardless of `f*`, so a 60.9% body reports coverage 1.0 | **AC4** incorrect painting semantics |

**Architectural causes:**
- **AC1** No independent reference geometry: what is expected was derived from what is present.
- **AC2** Inclusion by consistency: any path consistent with the derived model was owned. There was no exclusivity
  test, no excess-area test and no competing-explanation test.
- **AC3** Representation-dependent evidence: vertex statistics, absolute point tolerances and pixel counts.
- **AC4** Incorrect painting semantics: fill rule ignored, and erosion-based overlap.

These causes compound. AC1 lets AC2 grow the model, and AC3/AC4 make the evidence for that model wrong. This is why
Codex judged that threshold changes cannot close C-01, and the R1 measurements agree: 0.10 pt was never the
problem.

---

## 2. Actual PDF structural evidence (Approach B)

Probe: `evaluation/ownership_r1/structure_probe.py`, read-only. Values measured on the customer files and kept
local.

| Evidence | PSO-3005 (drawing) | PSO-0100 (legend) | Component identity? |
|---|---|---|---|
| Producer / creator | pdfplot16.hdi 16.03.061; AutoCAD Plant 3D 2024 | same | — |
| Form XObjects | 0 | 0 | No (absent) |
| Images | 0 | 0 | — |
| Structure tree / MarkInfo / MCIDs | none / null / 0 | none / null / 0 | No (absent) |
| PieceInfo, XMP | none | none | No (absent) |
| Content streams | 5 | 5 | No |
| Optional-content groups | 19 | 14 | **Layer** membership only |
| BDC marked content | 477, all `/OC` | 304, all `/OC` | Layer switches, not components |
| OC block size (paths) | median 3, max 5706 | median 7, max 5854 | No |
| q/Q blocks | 583; median 1 path, max 6883 | 192; median 1, max 10347 | No: single fill triangles, or very long runs |
| Annotations | 1202 | 1562 | Not linked to symbols |
| Operators | S 21600, b 404, f 77, c 1290, cm 170, W 10, no `f*`/`B*`/`sh`/`Do` | similar | — |

**Per-symbol structure** (the 32 candidates resolved by 1ab9f71):
- 16 of 32 exclusively fill their OC block, because a layer change happens to delimit them;
- 30 of 32 are delimited by q/Q or BDC/EMC at both ends;
- fill triangles are each wrapped in their own q/Q (w 0, painted with `b`), while linework sits in one q block of
  5592 paths;
- the neighbours of a symbol in the stream are frequently in other layers (instrument, dimension, text) but also in
  the same layer.

**Repeated structures (serialization families):**

| Family | Instances | Serialization | Same as the legend? |
|---|---|---|---|
| ball, legend form | 2 | [S2, S4, S33] | yes |
| ball, variant | 17 | [S4, S4, S33] | no: different block (H/W 0.50, ring radius ≈ 0.245 W vs legend 0.67 and 0.167 W) |
| butterfly, legend form | 6 | 9 paths (3 strokes, 6 fill triangles) | yes (geometry differs by up to 0.007 W) |
| butterfly, ring variant | 5 + 1 | 34 / 35 paths: ring + 30–31 fill triangles, mutually overlapping, some zero-area | no: not shown in the legend |
| gate | 1 | [S6], one closed path | no: legend [S2, S4] |

**Conclusion for Approach B:**
- The files carry layer membership and serialization order, nothing at component level.
- PDF object boundaries do not correspond to CAD components: q/Q wraps single triangles and BDC wraps layer runs.
- Structural provenance can therefore serve only as **conformance evidence**: "this run has exactly the template's
  structure". It cannot serve as **identity evidence**: "these are the paths of instance k".
- Approach B alone is infeasible for these producers. It is a necessary component of C.

---

## 3. The approaches

### Approach A: reference-driven template correspondence
- **Template.** References are extracted from the legend (`legend_region` of each symbol specification) and
  normalised to their own port spacing. They are independent of the resolver and of the candidate.
- **Pose.** A similarity transform estimated from linework only (symmetric ICP), bounded against the recognition
  frame. Every template stroke must be reproduced, and the mirror image is tried as a declared variant.
- **Correspondence.** Each source path is classified by exact geometry:
  - one-sided maximum distance per subpath to template ink, attained at vertices, so repetition-invariant;
  - exact polygon intersection with refusal of non-simple compound fills;
  - pairwise exact overlap;
  - both area identities (explained area and total owned area).
- **Variants.** Several approved variants per type: exactly one, or identical path sets.
- **Strengths:**
  - removes AC1: the body is never measured;
  - removes most of AC2 through exclusivity and area identities;
  - removes AC3: template-relative tolerances, distances at vertices;
  - removes AC4: exact areas, unsupported compound fills refused.
- **Weaknesses:**
  - geometric correspondence is not ownership. Foreign geometry inside the correspondence band and below the area
    tolerance is accepted (developer band probe: aligned bands 0.005–0.01 pt, and 0.02 pt at tolerance ×2);
  - an identical substituted path is accepted;
  - on the real drawing, 24 of the 36 candidates do not reproduce the legend template's linework at all. They are
    other blocks, not tolerance misses.

### Approach B: PDF structural provenance
- As shown in section 2, there is no component identity to read. Alone it is not feasible.

### Approach C: conservative hybrid
- A, plus the structural conformance condition N7: the owned set is one contiguous run, with no interleaved
  painted path, and a serialization signature equal to the approved template's.
- Geometric correspondence without structural conformance is **Review**, never automatic.
- Every multiple-explanation situation refuses:
  - template variants that disagree;
  - Shared or Ambiguous paths;
  - overlap or excess area.
- **Strengths:** everything A removes, plus the band and fragmentation cases. Foreign paths in the band change the
  serialization signature and go to Review.
- **Weaknesses:**
  - legitimate re-serializations (split streams, fragmented meshes) also go to Review;
  - an identical substituted path in an identical structural slot is undecidable (section 6.2 of the contract);
  - the band residual is bounded and template-relative, but not zero.

### Approach D: engineer-assisted authorization
- **Roles.** Two roles:
  1. enrolling template variants that the legend does not show;
  2. confirming the exact path set of a Review candidate.
- **Workflow (design, not implemented):**
  - show the candidate at high zoom with three overlays: proposed editable paths, Protected surrounding paths, and
    Ambiguous or Shared paths together with the template outline under the pose;
  - list every path with its state and reason;
  - the engineer confirms or rejects the exact path set;
  - the system records the authorization: document hash, candidate frame, path spans, template id and hash, state
    reasons, residual bound (ε, δ), engineer identity and time.
- **Limits:**
  - an engineer cannot authorize Shared or Unsupported paths, or bypass the independent verifier (Phase 2C);
  - an engineer cannot resolve sub-visual band ambiguity;
  - enrolment uses one instance's paths, so it is only as trustworthy as that instance. It must be rendered and
    inspected, and it is never automatic.

---

## 4. Representation invariance (assessment)

| Encoding difference | 2B resolver | A / C prototype | Mechanism |
|---|---|---|---|
| Repeated vertices ×8, ×32 | Unsafe (B2-01) | Identical decisions (Codex 3/3 refused, developer 3/3 correct) | Distances are one-sided maxima attained at vertices; areas are exact. Duplicates change neither. `clean()` removes repeats for the signature |
| Zero-length segments | Unsafe | Same as above | Same |
| Tessellation density | Fit weight changes with density | Tolerance on distance, not on counts | A denser polygon of the same ink has the same distance and area |
| Fragmented or combined paths | Accepted if connected | A: identical decision (developer `fragmented_mesh` correct). C: Review | Authority never increases. C's structural check deliberately downgrades |
| Equivalent Béziers | Flattened at 8 chords per curve | Same flattening | Chord error ≤ 0.5% of the curve radius (≈ 0.0008 W for a ring of 0.167 W), below ε. Recommended: adaptive flattening with a recorded bound ≤ ε/10 |
| Rotation (30°, 90°, 173°) | Unsafe slivers | Clean correct, slivers refused | Pose plus template-relative tolerances |
| Uniform CTM scale 0.1–5 | Slivers unsafe at 0.1–0.5 | Clean correct at all scales; slivers refused at all scales | Template-relative tolerances (fractions of W) |
| Non-uniform CTM | Refused | Refused (Unsupported) | Similarity pose only |

---

## 5. PDF geometry semantics (assessment)

**Libraries available:** PyMuPDF 1.26.7, numpy and Pillow. Shapely, pyclipper, scipy, scikit-image and matplotlib
are not installed. PyMuPDF renders and extracts but has no polygon Boolean operations.

| Semantics | 2B resolver | R1 prototype (`geometry.py`, numpy only) | Recommendation |
|---|---|---|---|
| Nonzero and even-odd, simple polygon | Raster union | Exact shoelace area (both rules agree for a simple polygon) | Exact (implemented) |
| Compound path, disjoint subpaths | Raster union | Exact: subpaths summed after a pairwise disjointness check | Exact (implemented) |
| Compound path, overlapping or holed subpaths | Raster union: **wrong for `f*`** (B2-02) | **Refused as Unsupported**: rules differ and no winding computation is implemented | Refuse. If a later drawing needs holes: Clipper (pyclipper or Clipper2), whose fill types are exactly EvenOdd/NonZero, in integer coordinates. A justified new dependency, to be raised then |
| Self-intersecting fill | Raster | Refused (vectorised segment-intersection test) | Refuse |
| Overlap between fills | Eroded raster, thin cores skipped (B2-03) | Exact polygon intersection: Sutherland–Hodgman when either polygon is convex, ear-clipping triangulation otherwise (≤ 600 vertices, else Unsupported) | Exact (implemented). Raster never decides |
| Thin geometry (0.02 pt) | Missed | Exact; independent of resolution | Exact (implemented) |
| Clipping (`W`) | Rectangle check (P3B-N2 open) | Production `check_owned_state` refuses clipped symbols | Refuse any clip intersecting the symbol unless it is provably the page clip |
| Nested `cm` | Composed by the parser | Composed; non-uniform scale or shear refused | Keep the refusal |
| Shared or reused paths, Form XObjects | Refused by structure checks | Refused (Codex `reused_form_twice`, `reused_disc`, `nested_form_present`) | Refuse |
| Strokes: width, caps, joins | Centreline | Centreline with ε; stroke outline not modelled | Adequate for deletion of whole paths. Record as a limitation for partial overlap of wide strokes |

Exact arithmetic is IEEE double. The prototype treats overlaps of ≤ 10⁻⁶ of the smaller area as numerical zero,
and refuses beyond that.

---

## 6. Recommendation

**Recommended: Approach C (conservative hybrid) as the only automatic path, with Approach D as the fallback for
Review candidates and for template-variant enrolment. Approach B is used as conformance evidence only.**

**Rationale (measured; see the feasibility results):**
1. **Safety on independent evidence.**
   - On Codex's 50 cases, C gives 0 unsafe and 0 invalid-template acceptances, at tolerance ×1 and ×2. The
     resolver gives 27 and 1.
   - A also reaches 0, but only after the total-area identity was added. The first A prototype accepted
     `foreign_annular_partition_R3.28`.
   - On the developer band probe, A accepts sub-tolerance bands, and C sends them to Review.
2. **Honest coverage.**
   - On the real drawing, C establishes only the candidates that conform both to an approved template and to its
     structure. The rest go to Review or refusal, each with a reason.
   - Measured:
     - legend references only: 1 of 36 (×1) or 6 of 36 (×2);
     - legend plus four engineer-enrolled variants: 17 of 32 (×1) or 23 of 32 (×2) non-source candidates;
     - owned path sets are identical to 1ab9f71 wherever both establish;
     - no Unsupported structure occurs.
   - This is a smaller subset than the 32 of 1ab9f71, as the reassessment permits.
   - The six ring-variant butterflies are never automatic: their genuine fill triangles overlap. They go to an
     engineer.
3. **Explicit residual.** The residual (section 6.2 of the contract) is bounded by the template (ε, δ), not by the
   candidate, and it is reported in every manifest.

**Not recommended:**
- **A alone:** it grants automatic authority on geometric correspondence, which the reassessment says not to treat
  as ownership. It also fails the band probe.
- **B alone:** infeasible; there is no identity in these files.
- **D alone:** it puts sub-visual decisions on engineers and does not scale.

---

## 7. Proposed implementation sequence (after approval; each step independently testable)

1. **Exact geometry module.** Promote `evaluation/ownership_r1/geometry.py` to `replacement/geometry_exact.py`.
   - Unit tests: areas, intersections, refusal of compound overlapping and self-intersecting fills, invariance to
     repetition.
   - Add adaptive Bézier flattening with a recorded bound.
2. **Template registry.**
   - Legend-derived templates, with source region and hash; engineer-enrolled variants as signed records.
   - No candidate-derived dimensions anywhere.
3. **Ownership engine C** (replacing `ownership.resolve`). Contract conditions N1–N9, a full path ledger, the
   states Established / Protected / Ambiguous / Shared / Unsupported / Review, and residual bounds in the manifest.
4. **Regressions.**
   - Codex's 50 cases as maintained tests with their independent expectations and no expected-failure exemptions;
   - the developer battery;
   - the band and substitution probes as Review;
   - the representation-invariance matrix.
5. **Independent saved-document verifier (Phase 2C).** It derives the expected removals from the original plus the
   template, and shares no code with step 3 for that purpose. Synthetic fixtures only.
6. **Engineer authorization (D).** A Review UI using the existing page, without a redesign. Authorization records
   are stored locally, and the operating gate stays off.
7. **Independent verification** against section 7 of the contract, before any separately authorized mutation
   testing.

**Effort (estimate):**
- steps 1–4: about 2–3 days;
- step 5: about 1–2 days;
- step 6: about 1–2 days.
None of this is needed for, or should touch, the Monday demonstration (frozen at `internal-demo-v2`).
