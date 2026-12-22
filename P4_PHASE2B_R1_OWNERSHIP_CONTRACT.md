# P4 Phase 2B-R1 — Proposed ownership contract

**Status (R2):** approved with conditions and implemented in Phase 2B-R2 (`replacement/ownership_engine.py`). See §8
for the approved amendments and `P4_PHASE2B_R2_IMPLEMENTATION_REPORT.md` for the results. The implementation is not
yet independently verified.
- C-01 remains CRITICAL and open.
- Live correction remains disabled.
- Phase 2C remains blocked.

*Original R1 status: proposal for architectural review; `replacement/ownership.py` (the 2B resolver) is unchanged
from 1ab9f71 and is retained in R2 only as the non-production `establish_ownership_legacy_2b`.*

The research prototypes that test these conditions are in `evaluation/ownership_r1/`. Their measured results are in
`P4_PHASE2B_R1_FEASIBILITY_RESULTS.md`.

**Purpose.** This contract states when a source path of a layered vector PDF may be deleted as part of a valve
symbol. It also says what evidence is admissible for that decision, and when the system must refuse instead.

---

## 1. Five separate properties

These are different properties. Establishing one never implies another.

| # | Property | Question it answers | Established by | Not established by |
|---|---|---|---|---|
| 1 | **Recognition confidence** | Is there a valve of type T near point P, with this orientation and scale? | Recognition pipeline (template matching, OCR, classification) | — |
| 2 | **Geometric correspondence** | Does every primitive of an approved template appear in the document under a constrained pose, and does a given source path lie wholly on template ink? | Exact geometry against an independent template (sections 3.1–3.3) | Recognition confidence; candidate-derived dimensions |
| 3 | **Semantic ownership** | Was this source path drawn as part of this valve instance, and as nothing else? | Not directly observable in these PDFs (section 6). Approximated by geometric correspondence, exclusivity, no competing explanation, and structural conformance with an approved template | Geometric correspondence alone; same layer; stream adjacency; connectivity |
| 4 | **Authorized modification** | May this exact path set be removed, and the replacement inserted, in this document? | The contract conditions (section 3), or a recorded engineer authorization (section 4), together with the operating-mode gate | Ownership evidence alone; a UI click without a recorded manifest |
| 5 | **Saved-document integrity** | Does the saved output differ from the original exactly by the authorized removal and insertion? | An independent verifier that re-derives the expected change from the original and the template, not from the editor's manifest (Phase 2C) | Re-running the same resolver; raster masks built from the same manifest |

The 2B failures came from collapsing these properties:
- geometric consistency was taken for ownership (2 → 3);
- ownership was taken as the verification of the edit (3 → 5).

---

## 2. Admissible and inadmissible evidence

**Admissible for deletion authority:**
- **An approved reference template** for the type variant: legend-derived, or engineer-enrolled under section 4.
  - It is recorded with its source document, region or instance, extraction code, hash and approver.
  - Its primitives (strokes, fills, rings), their roles and its serialization signature are fixed before any
    candidate is examined.
- **A pose** estimated from linework only, by symmetric ICP. It is a similarity transform: no shear and no
  non-uniform scale; reflection only as the template's declared mirror.
  - It is bounded against the recognition frame: |s − 1| ≤ 0.05, shift ≤ 0.05 W, rotation ≤ 0.1 rad.
  - Every reference stroke must be reproduced.
  - The body is never measured. Its expected dimensions come from the template under that pose.
- **Exact geometry** under the declared painting semantics (section 5): areas, intersections and one-sided
  distances.
- **PDF structural facts**:
  - optional-content membership;
  - content-stream order and contiguity;
  - graphics state (CTM, clip, Form XObjects, patterns);
  - the serialization signature: path classes plus vertex counts per subpath after removing repeated vertices.

**Inadmissible as authority** (it may be recorded, never used to grant deletion):
- dimensions fitted from candidate geometry (radius, centre, coverage circle);
- vertex counts, vertex density, vertex majorities;
- raster masks at finite resolution, including eroded masks and pixel-count thresholds;
- connectivity, a shared vertex, same layer, or stream adjacency taken alone;
- recognition confidence;
- the editor's own manifest, when it is used to verify the edit.

---

## 3. Necessary conditions for automatic deletion authority

All conditions must hold. Any failure refuses automatic correction. The state is **Ambiguous**, **Shared**,
**Unsupported** or **Review**, and the reason is recorded. Tolerances are fractions of port spacing W, never
absolute points. Prototype values: ε_line = 0.006 W, ε_touch = 0.012 W, δ_area = 0.01.

### 3.1 Independently established component geometry
- **N1 Template.** An approved template exists for the recognised type. If several variants are approved, exactly
  one may explain the candidate, or all that do must give the identical path set.
- **N2 Pose.** The linework-only pose satisfies the bounds in section 2, and the template's strokes are all
  reproduced (coverage ≥ 0.98 of each stroke's arc length).
  - Expected body geometry comes from the template under this pose and cannot be enlarged by candidate paths. This
    removes AC1: the B2-01 radius self-reference and the foreign rings.

### 3.2 Exclusive source-path ownership
- **N3 Whole correspondence.** Every point of each owned path lies within ε_line of template ink of its role.
  - It is measured as the one-sided maximum distance per subpath: for strokes, over arc-length samples; for fills,
    exactly at vertices.
  - Repeated vertices and zero-length segments therefore change nothing.
- **N4 Exclusivity.**
  - Owned fills are pairwise disjoint under exact intersection: overlap ≤ 10⁻⁶ of the smaller area.
  - The reference area explained by owned fills is 1 ± δ_area of the template area.
  - The total owned fill area is 1 ± δ_area of the template area: excess counts against the candidate.
  - No two owned strokes draw the same linework.
  - This removes AC2 for overlays, duplicates and area excess (B2-03, the annular partitions, the corner
    triangles).
- **N5 Single provenance.** All owned paths are in one optional-content property. Paths of other properties that
  touch template ink are competing explanations (N6).

### 3.3 Competing explanations
- **N6 No competing explanation.** For every path whose ink comes within ε_touch of template ink:
  - if it corresponds wholly (N3), it is a candidate for ownership;
  - if it is wholly disjoint from template ink, it is **Protected**;
  - if one subpath corresponds and another does not, it is **Shared**: refuse;
  - if it touches without corresponding, it is **Ambiguous**: refuse;
  - if it crosses the symbol interior, it is **Ambiguous**: refuse;
  - if it extends beyond the symbol, it must meet template linework only at the ports; otherwise it is **Shared**:
    refuse.
- **N7 Structural conformance.** The owned set must be one contiguous run in content-stream order, with no other
  painted path interleaved. Its serialization signature must equal the approved template's.
  - If geometric correspondence holds but structure does not conform, the state is **Review**, never automatic.
  - This is the only check that separates foreign geometry lying inside the correspondence band (thinner than ε
    and smaller in area than δ) from template geometry (section 6.2).

### 3.4 Representation and semantics
- **N8 Representation invariance.** Decisions must be identical for equivalent encodings:
  - repeated vertices;
  - zero-length segments;
  - Bézier versus flattened curves within the flattening bound;
  - uniform scale and rotation of the CTM.
  An encoding that changes structure (fragmented or combined paths) may move a candidate from automatic to
  Review. It may never increase authority.
- **N9 Painting semantics.** Fill areas and intersections are computed exactly for the operators that occur.
  Anything outside the supported set is **Unsupported** and refused:
  - compound fills whose subpaths overlap or self-intersect (where even-odd and nonzero differ);
  - clipping paths that intersect the symbol;
  - non-uniform or sheared CTMs;
  - Form XObjects, patterns, shadings and images in the symbol;
  - stroke-only paths painted as fills, and similar.
  Insufficient raster resolution is never evidence of non-overlap.

### 3.5 Integrity and gate
- **N10 Independent verification (Phase 2C).** The verifier derives the expected removal set from the original
  document plus the approved template and pose. It does not read the editor's manifest. It compares every source
  path object by identity and geometry before and after the edit.
- **N11 Operating gate.** Correction remains disabled by default (P3B). This contract does not authorize enabling
  it.

---

## 4. Engineer-assisted authorization (Approach D) under the contract

An engineer may do two things.
- **Enrol a template variant** from one drawing instance that the legend does not show. The enrolment is then used
  by N1 for other instances. It must be stored with:
  - the source document hash;
  - the instance frame;
  - the path spans;
  - the rendering shown to the engineer;
  - the engineer's identity and a timestamp.
- **Confirm a Review candidate's exact path set.**

An engineer may not:
- authorize a **Shared** path (a path also drawing other geometry). Partial path modification is unsupported;
- authorize an **Unsupported** structure;
- skip N10, the independent integrity verification;
- authorize paths that fail N3: an engineer confirms ownership among corresponding paths and does not redefine the
  template ad hoc.

Engineer review cannot resolve sub-visual ambiguity (section 6.2). A 0.01 pt band is invisible at any practical
zoom. The authorization therefore records the residual bound that applies.

---

## 5. Answers to the questions of the reassessment

**What constitutes independently established component geometry?**
- The primitives of an approved template (N1), placed by a linework-only similarity pose that is bounded against
  the recognition frame and reproduces every template stroke (N2).
- No dimension is measured from candidate fills or candidate vertices.
- Port positions and outline dimensions are consequences of the template and the pose, never free parameters.

**What establishes exclusive source-path ownership?**
- Whole correspondence of every owned path (N3);
- exact pairwise disjointness, plus both area identities (N4);
- one optional-content property (N5);
- no competing explanation (N6);
- and, for automatic authority, structural conformance with the template (N7).
Geometric correspondence without N7 gives Review, not ownership.

**How are competing ownership explanations identified?**
- Every path within ε_touch of template ink is classified as corresponding, Protected, Shared or Ambiguous (N6).
- Template variants are themselves competing explanations: they must not disagree (N1).
- Overlap or excess area means that more than one path claims the same template ink, or that ink outside the
  template is being claimed (N4).
- Interleaved paths and serialization mismatch mean that the structural explanation differs from the template
  (N7).

**How is unexplained geometry protected?**
- A path is deleted only if it is positively established. Everything else is either Protected (disjoint, and
  preserved in the output) or causes refusal (touching, Shared, Ambiguous).
- There is no default inclusion. This is the inversion of the 2B model, which owned anything consistent with a
  self-fitted disc (AC2).

**How are shared or partially owned source paths handled?**
- They are refused as Shared. Splitting a source path is not supported, and an engineer may not authorize it.
- A pipe that continues through the symbol and meets template linework anywhere other than the ports is Shared.

**When must the operation be refused?**
- When any condition N1–N9 fails. Review states are not automatic.
- When the independent verifier (N10) cannot confirm the saved result.
- Always, while the operating gate (N11) is off.

**What cannot be determined from a layered PDF alone?** See section 6.

---

## 6. What a layered PDF cannot establish (fundamental limitations)

### 6.1 No component identity in PSO-3005 and PSO-0100
- **Structure.** These files have:
  - no Form XObjects;
  - no structure tree;
  - no MCIDs;
  - no PieceInfo or XMP;
  - no per-object metadata.
- **Marked content.** All 477 BDC blocks in PSO-3005 are `/OC` layer switches. They delimit layer runs, not
  components: 16 of 32 symbols exclusively fill an OC block, an artefact of layer changes.
- **q/Q blocks** bound single fill triangles (median 1 path) or 5000+ path runs. They are not components either.
- **Serialization order** is the plotter's order. Adjacency is evidence of structural conformance, not proof of
  identity.
- **Consequence.** Semantic ownership (property 3) is inferred, never read. Its strength is bounded by the template
  and by the structure-conformance evidence.

### 6.2 The correspondence band
- **Genuine variance.** Genuine instances in this drawing differ from each other, and from the legend, by up to
  about 0.007 W (about 0.12 pt):
  - stem length;
  - ring radius;
  - disc tessellation.
- **The conflict.** A tolerance large enough to accept them also admits foreign geometry thinner than ε and smaller
  in area than δ. Developer probe `band_probe.py`: aligned annular quadrants 0.005–0.02 pt thick are accepted by
  geometry alone.
- **What catches them.** Only structural conformance (N7) catches them, and only when the foreign paths change the
  serialization signature.
- **Undecidable case.** A foreign path with identical geometry in the identical structural slot (probe
  `substitute_identical_mesh_path`) is undecidable from the PDF.
- **Bound.** The ink removed then differs from template ink by at most the band:
  - one-sided distance ≤ ε;
  - area within δ of the template.
  This bound comes from the template, not from the candidate. It replaces the unbounded B2-01 failure (2.8 pt
  excursions) with a quantified, template-relative residual.

### 6.3 One drawing
- All real measurements come from one customer drawing (PSO-3005) and its legend (PSO-0100). Both were produced by
  the same plotter driver (`pdfplot16.hdi`, AutoCAD Plant 3D 2024).
- The variants found (two ball blocks, two butterfly blocks, a gate drawn as one closed path) show that the legend
  does not describe every block in use.
- No generalization to other drawings, producers or symbol libraries is claimed.

### 6.4 Intent
- Whether a mark coincident with a symbol was meant by its author as part of it is not represented in the file.
- Where intent matters, an engineer decides (section 4), within the residual bound.

---

## 7. Independent verification acceptance criteria (for the engine built under this contract)

1. **Codex's 50 cases** (`independent_adversarial.json`, unchanged expectations):
   - 0 unsafe ownership acceptances and 0 invalid-template acceptances, with no expected-failure exemptions;
   - every refusal carries a contract reason.
2. **Representation invariance.** Repeated vertices ×1/×8/×32, zero-length segments, Bézier versus flattened,
   rotations and uniform CTM scales from 0.1 to 5 give the identical decision and path set. Fragmentation never
   increases authority.
3. **Fill semantics.**
   - `f*` holes, tangent holes, overlapping compound subpaths and self-intersecting fills are refused as
     Unsupported, or computed exactly.
   - Thin overlaid fills of 0.002–0.2 pt are refused at every thickness, independent of any raster resolution.
4. **Band residual.** The aligned-band and substitution probes are classified Review, never automatic. The residual
   bound (ε, δ) is reported in every manifest.
5. **Real drawing.**
   - The automatic subset is reported per candidate, with the reason for each Review or refusal.
   - No candidate is automatic without N7.
   - Equivalence to the previous resolver is NOT an acceptance criterion.
6. **Integrity (Phase 2C).** An independent verifier, sharing no code path with the resolver for expected removals,
   confirms the saved-output difference on synthetic fixtures. No customer document is edited before separate
   authorization.

---

## 8. R2 amendments (approved decisions and implementation choices)

**Approved decisions (architectural approval for 2B-R2):**
- **A1.** Approach C is the only automatic ownership mechanism.
- **A2.** Approach D is the engineer-assisted fallback.
- **A3.** The ×1 tolerance (ε_line 0.006 W, ε_touch 0.012 W, δ 0.01) is the default; ×2 is not enabled globally.
- **A4.** Template-specific tolerances are allowed only when derived from independently verified genuine variation:
  - at least two engineer-confirmed instances;
  - tolerance = measured maximum deviation × 1.25, floored at ×1 and capped at ×2;
  - above the cap, a separate variant is enrolled instead;
  - the result is a new pending version.
- **A5.** Engineer-approved drawing-derived templates are permitted alongside legend templates. They are never
  promoted automatically.

**Conditions as implemented (amending §3–§4):**
- **N1 (variants).** Multiple approved variants are evaluated, each with its mirror image when allowed. The result is
  automatic only if:
  - every automatic variant owns the identical path set;
  - no review proposal owns a different set;
  - no other *complete* variant treats an owned path as foreign. A complete variant is one whose template ink is
    fully reproduced by the candidate; it "treats a path as foreign" when it classifies that path as Shared,
    Ambiguous or Unsupported.

  Otherwise the result is Ambiguous or Review. This closes the case where a template that includes extra geometry
  would absorb what another approved template treats as foreign.
- **N3 / N8 (encodings).** Canonical subpaths are used:
  - adaptive Bézier flattening (1e-4 W);
  - repeated and collinear vertices removed;
  - an open subpath that returns to its start (within 1e-6 W) treated as closed.

  Zero-area fill contours are kept as degenerate contours. They paint no area but stay part of the structure
  signature.
- **N6 (blockers).** All blocking paths are collected, not just the first, so the variant's completeness is known for
  arbitration. A variant with any blocker never contributes an automatic result.
- **N7 (Review reason).** A structure mismatch states the template and candidate path counts, and that extra paths may
  be foreign geometry within the tolerance band (§6.2).
- **N9 (clips).** Every clip in effect for an owned path must be a strict axis-aligned rectangle containing the
  symbol, verified on the clipping path itself; otherwise the result is Unsupported.
- **N11 / Approach D (rules as implemented in `replacement/ownership_review.py`):**
  - Only Review outcomes can be authorized.
  - The engineer must be named and must confirm every proposed path.
  - The authorized set must be exactly one proposal's corresponding paths: no additions (Shared, Ambiguous,
    Unsupported, Protected and interleaved paths are never removable) and no omissions.
  - Proposals with graphics-state problems are not authorizable.
  - The record binds the document SHA-256, page, exact frame, type, template id/version/content hash and the path
    spans, and is itself hashed.
  - Re-derivation refuses on any difference.
  - Authorizations are not consumed by any editing path while correction is gated.
- **Template validation.** Templates are checked for:
  - schema, identity, provenance (document SHA-256 for legend and drawing sources) and tolerance rules;
  - normalisation to the ports and a recomputed structure signature;
  - linework through both ports;
  - exact fill regions with no pairwise overlap, and no duplicated strokes;
  - type completeness: butterfly/globe body fill, butterfly stem, ball ring around the centre, gate without fill or
    ring;
  - foreign geometry: every primitive must be anchored, directly or through touching primitives, at a port or at the
    symbol centre, and nothing may extend beyond the height of the port linework.

  Approval requires a named, non-reserved approver and binds the content hash. Any edit voids the approval.

**Residual (§6.2, unchanged):** a Review proposal can contain foreign geometry that lies within ε_line of the template
ink. Engineer authorization of such a proposal could remove it. This is disclosed in the proposal reason. It is a
known residual for the Phase 2C verifier and for any future decision to apply authorizations.
