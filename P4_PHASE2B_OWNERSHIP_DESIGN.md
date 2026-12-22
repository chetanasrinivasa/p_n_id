# P4 Phase 2B: geometry ownership model (design)

| Item | Value |
|---|---|
| Status | Design, written before the implementation |
| Branch | `p4-integrated-engineering-correctness` |
| Base | 3f55b12 (Phase 2A) |
| Scope | `replacement/ownership.py` (`resolve`, and the manifest's justification record) |
| Unchanged | The `establish_ownership` interface, the editor and the verifier |
| Live correction | Unset. Nothing in this phase edits a document or enables correction. |

## 1. Problem

Phase 2A (`P4_PHASE2A_C01_ROOT_CAUSE.md`) showed that `ownership.resolve` grants deletion authority to filled paths for one reason: they lie within a radius of the symbol centre. It then measures the body disc from those same candidates, and the verifier repeats the same derivation.

Recognition and spatial containment were doing the work of ownership evidence.

## 2. Concepts kept separate

| Concept | Meaning | Where it comes from | May it authorise deletion? |
|---|---|---|---|
| Recognition region | The search box and envelope around a candidate frame | `frame_from_candidate`, `Frame.search_box` | No. It only limits which paths are examined. |
| Recognised component | "A symbol of type T at frame F" | `recognition.pipeline` | No. It names the template to test against. |
| Component identity | The claimed type T | Recognition output | No. A wrong T must fail template correspondence. |
| Component geometry | The template of T in F: end strokes, diagonals or stem, ring, disc | `TEMPLATES`, `template_lines` | No. It is the hypothesis being tested. |
| Authorised editable geometry | Paths in state **Established** (§4) | `resolve` | **Yes, and only this.** |
| Protected geometry | Paths that do not touch template ink, paths in excluded layers, paths extending beyond the envelope that meet the symbol only at its ports | `resolve` | Never deleted. The verifier must prove they survive. |
| Uncertain or shared geometry | Paths in states Ambiguous, Shared or Unsupported | `resolve`, state and structure checks | No. Their presence refuses the whole replacement. |

Recognition confidence plays no part in `resolve`. The function receives only the claimed type and the frame. A high-confidence recognition with an imperfect template match is refused. A low-confidence recognition can never broaden what is owned.

## 3. Evidence

Each owned path must carry its own evidence. The evidence considered is:

| Evidence | Use |
|---|---|
| Template correspondence (legend semantics) | Every sample of a linework path lies within `TOL_PT` of a template line. A stem is one straight stroke through the centre. A ring is a closed constant-radius stroke **covering the full angle** (new). Disc pieces correspond to a disc (below). |
| Primitive correspondence of disc pieces (new) | The body fills must form **one connected partition**: every fill subpath shares a vertex (within `MESH_TOL_PT` = 0.01 pt) with another, directly or through others. Every vertex must lie within `DISC_EDGE_TOL_PT` = 0.10 pt outside a circle **fitted robustly to the pieces' rim vertices**, with the extreme candidate excluded from the fit. The fitted centre must coincide with the symbol centre within `TOL_PT`. The union must cover `DISC_COVERAGE` = 0.95 of the fitted disc. No piece may be overlaid by others. |
| Layer membership (new in `resolve`) | The symbol layer is the single optional-content layer of its linework. A path in another layer, or with none, can never be Established. If such a path touches template ink, the replacement is refused. |
| Content-stream provenance (new) | The Established paths must be **one contiguous run** of painted path objects in one content stream. A foreign painted path interleaved inside the run makes ownership Ambiguous. |
| Transform context | Paths are compared in the symbol's frame after their own CTM. `check_owned_state` refuses non-uniform or skewed transformations (unchanged). |
| Connectivity and ports | Paths extending beyond the envelope may meet the symbol only at its ports. One that crosses the body or touches linework elsewhere is Ambiguous or Shared (unchanged). |
| Cross-layer relations | Excluded layers (text and hatching, from the library configuration) are Protected and verified to survive. Other cross-layer contact is covered by the layer rule above. |
| Clipping | `check_owned_state` accepts only clips that are rectangles containing the symbol. **Known gap:** `contentstream._is_rect` accepts some non-rectangular clips (P3B-N2, Phase 2E). This phase does not fix it, and the probe keeps reporting it. |
| Shared objects and streams | Structure checks refuse Form XObjects and inline images (unchanged). Owned paths must lie in one stream. The editor copies a shared content stream before editing (existing `_private_stream`). The indirect shared `/Contents` array is P3B-N3, Phase 2E. |
| PDF object provenance | Each owned path is identified by its content-stream index and byte span. The verifier compares spans (unchanged). |

**Bounding-box containment and spatial proximity are never sufficient.** They only select which paths are examined. Every rule that admits a path to Established is a correspondence test against the template or against the other pieces of the same symbol.

### 3.1 Why these tolerances

The tolerances were measured on the 32 real symbols that currently resolve. That was a non-mutating run on the read-only input, recorded in Phase 2A §4.1. They were then checked against the neutral fixtures. They are not fitted to any single symbol.

| Constant | Value | Real-drawing evidence | What it excludes |
|---|---|---|---|
| `DISC_EDGE_TOL_PT` | 0.10 pt | Largest outward vertex residual after a robust circle fit: 0.076 pt (12 butterflies). | Any fill vertex more than 0.10 pt outside the disc. The C-01 mark at x0 = 0.155 is 0.17 pt outside. |
| `MESH_TOL_PT` | 0.01 pt | All disc triangles of all 12 butterflies form one component at 0.005 pt. | A detached mark, or a detached subpath inside a fill path. |
| `DISC_COVERAGE` | 0.95 (was 0.85) | Coverage of the median-profile disc is 0.989 or more. | A partial disc. This is stricter than before. |
| Ring angular extent | ≥ 35 of 36 angle bins | Real rings are single closed circles. | Small outlined shapes at constant radius (Phase 2A: `outlined_rect_beside_disc`). |
| Stream contiguity | 0 interleaved paths | All 32 real owned sets are contiguous. | A symbol assembled from paths written in different places. |

## 4. Ownership states

Every path that `resolve` examines ends in exactly one state:

| State | Definition | Effect |
|---|---|---|
| **Established** | It satisfies its role's correspondence test (§3). It is in the symbol layer. It is not drawn twice. It is not overlaid. It lies within the contiguous symbol run. It is not shared with geometry beyond the envelope. | Enters the deletion manifest, with its justification. |
| **Protected** | It does not touch template ink (unrelated, inside the envelope), **or** it is in an excluded layer, **or** it extends beyond the envelope and meets the symbol only at a port. | Preserved. Listed for the verifier. |
| **Ambiguous** | It touches template ink but is not Established: a foreign mark, a path in another layer or with no layer, a fill not in the disc partition, a second stem or ring, interleaved stream provenance, or a wrong-type template mismatch. | **Refusal.** |
| **Shared** | Ink drawn by more than one path, or by a path that also draws geometry beyond the envelope: a duplicate or overlaid stroke, an overlaid fill, or a pipe and end stroke in one path. | **Refusal.** |
| **Unsupported** | A structure or graphics state the interpreter cannot vouch for (`check_page_structure`, `check_owned_state`), a symbol without an optional-content layer, or a type without a template. | **Refusal.** |

**Decision rule.** A manifest is returned only if:
- every examined path is Established or Protected;
- the Established set covers the whole template, as before but with the stricter disc coverage.

Otherwise `OwnershipError` is raised. The error carries:
- `.state`: the refusing state;
- `.paths`: the paths responsible;
- `.ledger`: the per-path record collected so far.

The refusal messages kept by existing tests ("same symbol linework", "touches the … symbol", "cross the symbol body", "on top of other body fills", "stem") are preserved.

**Justification.** Each Established path has a record of:
- its role;
- its stream index and byte span;
- its layer;
- the tests it passed, with measured values (for example the maximum template distance, the disc residual and the mesh component).

The manifest carries this as `ledger` and `established`. `ownership.summary` adds `established` to the edit record.

## 5. Body disc algorithm

This applies to disc types (butterfly, globe).

1. **Candidates.** Filled paths wholly inside the envelope, within `BODY_RANGE[1]·W + TOL_PT` of the centre, **in the symbol layer**. Fills that fail the layer test become "other". If they touch the body they are Ambiguous.
2. **Overlay check.** As before, no candidate's interior may be more than 50% covered by other candidates. Its message is kept.
3. **Robust circle fit.**
   - Take the rim vertices of all candidate subpaths: vertices at radius ≥ 0.6 × the largest candidate radius.
   - Fit a circle by algebraic least squares.
   - Iteratively discard vertices whose residual exceeds max(3 × median residual, 0.02 pt), then refit (up to 6 rounds).
   - The extreme candidate therefore cannot set the radius, as it did at line 376.
   - The fitted centre must be within `TOL_PT` of the frame centre.
   - The radius must be in `BODY_RANGE`.
4. **Edge test.** Every vertex of every candidate is within R + `DISC_EDGE_TOL_PT` of the fitted centre. A candidate failing this is Ambiguous ("extends beyond the body disc").
5. **Partition test.** The candidate subpaths form one connected component under shared vertices (`MESH_TOL_PT`). Otherwise the subpaths outside the largest component are Ambiguous ("not part of the body partition").
6. **Coverage.** The union covers at least `DISC_COVERAGE` of the fitted disc.
7. **Ring agreement.** A ring, if present, must be within 2·`TOL_PT` of R (unchanged).

`body_radius_pt` in the manifest is the fitted R. The verifier's raster audit uses it, so it is no longer inflated by a foreign fill. The audit still comes from the same resolver: see §8.

## 6. Residual limits (stated, not claimed away)

- **Sub-tolerance geometry.** A foreign fill whose every vertex is within 0.10 pt of the disc edge, that shares a vertex with the disc partition, and that is less than half overlaid cannot be told from a disc piece by geometry. The same holds for a foreign ring of exactly the body radius in the symbol layer, contiguous in the stream. Such geometry is visually part of the symbol's ink. It is recorded as a limitation, not a supported case.
- **Optional ring.** The butterfly template accepts an optional ring concentric with the disc, as legend variants draw one. A foreign concentric ring with identical geometry and provenance is the residual case above.
- **Clipping.** P3B-N2 (bow-tie clip accepted) remains open. It is scheduled for Phase 2E.
- **Verification is still common-mode.** `apply.verify` re-runs `establish_ownership`. A wrong manifest would be re-derived identically. Phase 2C must derive expected removals independently.
- **Saved-document integrity is not demonstrated** by these tests. They stop before the edit.

## 7. Tests (non-mutating)

These are in `tests/test_ownership_2b.py` and `tests/test_ownership_c01.py`. The probe battery is extended where a category had no fixture.

| Category | Fixtures / tests |
|---|---|
| C-01 filled mark | sweep 0.150–0.30; contiguous; thin; P3B configuration |
| Unrelated geometry inside the box | `stroke_disjoint_in_bbox`, `fill_far_in_bbox` |
| Same layer / other layer / no layer | `c01_mark_*`, `*_other_layer*`, `*_no_layer*` |
| Overlapping components; shared geometry | `neighbour_*`, `pipe_and_end_stroke_one_path`, `duplicate_*` |
| Rotated / scaled | `rotated_30`, `scaled_1_5`, `drawn_through_uniform_cm`, `non_uniform_cm` |
| Fragmented | `fragmented_*`, plus a triangulated-disc fixture (new) |
| Clipped | `clip_*` (bow-tie: known, P3B-N2) |
| Nested / reused | `form_xobject_on_page`, `symbol_inside_form`, `reused_disc_twice` |
| Missing provenance | `symbol_without_layer`, `c01_mark_no_layer*` |
| Ambiguous ownership | detached fill subpath in the disc path (new), interleaved stream (new), outlined mark (ring extent) |
| Incorrect or uncertain identity | the 5 mislabelled-type fixtures; resolve takes no confidence input |
| Justification | every Established path in every accepted fixture has a complete justification record |

The existing non-mutating ownership tests must still pass, including `RealDrawingOwnershipTest` (32 resolve; the shared-edge ball is refused). The 21 editor and verifier tests that need correction enabled cannot be run in this phase. For them, an **ownership-stage equivalence** check compares the manifests that the prior and new `resolve` produce for their fixtures, without editing.

## 8. Out of scope

| Item | Phase |
|---|---|
| Saved-output verifier independent of the resolver | 2C |
| Transactions; IV-03 | 2D |
| P3B-N2 clip, P3B-N3 `/Contents`, N4 mutator gating, and the other Phase 2E items | 2E |
| PSM completeness | 2F |
