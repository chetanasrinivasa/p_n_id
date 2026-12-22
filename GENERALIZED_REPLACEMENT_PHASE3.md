# Generalized valve replacement: Phase 3 implementation report

**Date:** 22 December 2026.
**Status:** implementation checkpoint, ready for independent Codex validation. Nothing is merged or pushed. Production correction stays disabled. **C-01 stays CRITICAL and open.** All replacements described here are **simulated** (in-memory SIMULATED approvals, DEMO ONLY stamp) and are **not** engineering corrections.

## Results at a glance (commit `c614962`)

| Item | Result |
|---|---|
| Five initial cases (4300 → ball, 4081 → ball, 4303 → butterfly, 4304 → gate, 4305 → globe) | **All applied.** 35/35 saved-file checks, revalidation passed, original unchanged |
| Full coverage matrix | 36 valve instances × 3 other verified legend types = **108 pairs**. **15 applied** (all 35/35); **93 refused**, each with a named reason (§6A) |
| Applied pairs | The 5 standard-size valves whose source ownership is established automatically: 4300, 4305, 4081 (horizontal butterflies) → ball, gate, globe; 4303, 4304 (vertical balls) → butterfly, gate, globe |
| Uniform scale (applied) | 1.007092 (= 142/141; legend 141 units, drawing 142) or 1.000000 (ball → butterfly, both 142) |
| Port alignment error (applied) | ≤ 3.4 × 10⁻¹³ pt (planner); ≤ 6.1 × 10⁻⁵ pt (independent re-measurement from the saved file) |
| Anisotropy (applied) | ≤ 0.0007 % (backend fit); ≤ 0.0018 % (independent fit). Limit 0.01 %. The frozen 4300 reference measures 0.7112 % |
| Geometry preservation (applied) | Removed paths = ownership manifest; 22,072 / 22,078 other paths unchanged at full precision and in order; connecting pipes identical; layers and annotations identical; no MuPDF repair |
| Refusals | 51 compact source vs standard template (D3, never enlarged); 39 source ownership refused (13 valves); 3 removal gate (1 valve: raster removal gate refused; it also has no valve number) |
| Regression | 625 tests: the 7 baseline failures (unchanged messages) and **1 new failure, by design** (`test_multiple_unrelated_paths_inside_envelope_preserved_end_to_end`, §7; decision required) |
| Candidate undistorted 4300 reference | `CANDIDATE_4300_ball_UNIFORM_SIMULATED.pdf`, SHA-256 `118bce71…cfb562` (§8). Frozen reference `dfa3942e…` unchanged |

---

## 1. Scope and starting point

| Item | Value |
|---|---|
| Implementation branch / worktree | `implementation/generalized-valve-phase3`, worktree `local_evidence/generalized_replacement_phase3_20261222/worktree` |
| Starting commit | `d8e11fd` (Phase 2 documentation tip; code identical to `ea08af5`, which contains the D-1 raster fix `d7448c8`, tag `p4-controlled-4300-verified`, and the C4300-R1 continuous check `69ce510`) |
| Baseline regression at `d8e11fd` | 599 tests; exactly the 7 known failures; tracked files unchanged. Run from a separate clean worktree (`baseline_worktree`). An earlier attempt in the implementation worktree was discarded because files were edited while it ran (kept as `regression_baseline_d8e11fd_INVALID_edited_during_run`) |
| Phase 2 decisions applied | D1–D5 (Phase 2 report §9A), restated in §3 |
| Preserved | frozen 4300 artifact `dfa3942e…`, tag `p4-controlled-4300-verified`, Phase 1/2 branches, worktrees and evidence, customer originals |

The 7 known failures at the baseline are: `test_ownership.CodexC01Test` (ReviewRequired), the compact-variant, inseparable-wording, sequential-4302 and shared-stream tests in `test_replacement`, and the two `test_workflow` tests (page and batch).

## 2. What was wrong (Phase 2 root cause, in one paragraph)

The engine mapped the legend symbol into the old symbol's frame with **two scale factors**: the source's port spacing along the pipe, and the source's end-stroke length across it. It accepted this whenever the two width-to-height ratios were within 5 %. In this project the legend and drawing symbols differ by one 0.12 pt grid unit, so the inserted symbols were stretched by 0.35–1.78 %. No existing check could see it, because the saved-file check compared the output with the engine's own plan.

## 3. Decisions implemented (Phase 2 §9A)

| Decision | Implementation |
|---|---|
| **D1** Keep the frozen 4300 reference; create a separate undistorted candidate | Frozen artifact untouched. The new uniform-scaling check measures it at **0.7112 %** anisotropy (as Phase 2 found) and reports this as its known property (`frozen_4300_proportion.json`). A separate candidate reference is produced (§8) |
| **D2** Ports are fixed anchors; only translation, rotation and one uniform scale; preserve legend proportions; 0.12 pt provisional for standard size only; no tolerance changes | `uniform_target.similarity` takes the template's measured port pair onto the source's measured port pair. One scale, no reflection. The 0.12 pt tolerance is a configured value for the `standard` class only. No existing tolerance or check changed |
| **D3** Keep the compact footprint; never enlarge; refuse if not safe | Size-class rule: a compact source needs a compact template. None exists, and no compact scale tolerance is approved, so every compact source is refused with the named condition |
| **D4** Pipeline unchanged; refuse if both ports cannot be aligned | Each port needs exactly one pipeline segment ending on the source end stroke. The target's end strokes must land on those pipe ends within 0.005 pt. Pipes are never edited. Saved-file check: connecting pipe segments identical at full precision |
| **D5** C-01 open; production disabled; nothing weakened | Unchanged. All changes are additive (new planner, new checks, new policy file); all existing checks still run and must pass |

## 4. Architecture

```
source candidate (recognition)            target type
        |                                      |
  ownership_engine.establish (unchanged)       |
        |  owned source paths                  |
        v                                      v
  end_strokes(source)  ----------------  templates: legend symbol (ownership-verified),
  measured ports, lengths                   then same-class drawing blocks (ownership-verified,
        |                                   selection-checked); end_strokes(template)
  pipe_connections / check_connections         |
        |                                      v
        +------> evaluate_scale (POLICY) <-----+   size class, port-spacing tolerance
                         |
                 similarity(template ports -> source ports)   one scale, rotation, translation
                         |
          port_alignment / check_alignment     target end strokes on source ports and pipe ends
          collisions / check_collisions        no new contact (paths, words, visible annotations)
                         |
                 vector_replace.emit (unchanged)  same stream position, same layer, same stroke state
                         |
        apply.verify: 24 existing checks + 11 Phase 3 checks (uniform_verify), saved file re-read
```

### 4.1 Modules

| File | Role |
|---|---|
| `replacement/uniform_target.py` (new) | Pure geometry and policy. `end_strokes` (measured ports), `similarity`, `transform_paths`, `evaluate_scale`, `pipe_connections` / `check_connections`, `port_alignment` / `check_alignment`, `collisions` / `check_collisions`, `load_policy` / `validate_policy` |
| `replacement/scale_policy.json` (new) | The configurable, **provisional** policy (§5) |
| `replacement/vector_replace.py` | `plan_uniform` (new): orchestrates the above, legend first, then same-class drawing blocks; every template considered is reported with its decision. `legend_template`, `_donor_templates`, `page_text_boxes` (new). `edit_document` now calls `plan_uniform`; the edit record gains `uniform_plan`. The old frame mapping (`replacement_paths`, `_map_paths`, `find_donor`) is unchanged and no longer used by any editing or preview path; it is kept for the existing tests that document it |
| `replacement/uniform_verify.py` (new) | Eleven saved-file checks (§6) |
| `replacement/apply.py` | `verify()` appends the Phase 3 checks; an edit record without a uniform plan fails. Nothing removed |
| `simulated_demo.py`, `backend_workbench.py` | Preview uses `plan_uniform`; `target_insertion.uniform_plan` exposes every measurement and decision |
| `fingerprint.py` | The new files are part of the engine fingerprint, so a policy change invalidates cached bindings and previews |
| `tests/test_uniform_replacement.py` (new) | 26 tests (§9) |

### 4.2 How the ports are measured

The source ports are not taken from the recognition frame (which is rounded to 0.01 pt and 0.01°). They are measured from the owned source paths:

- an end stroke is a straight, perpendicular segment (within 0.06°), at least a quarter of the port spacing long, crossing the axis within 10 % of the nominal port position;
- on each side, the outermost such line is used; collinear pieces on it are merged; a gap is refused as ambiguous;
- the port is the stroke's midpoint; the two lengths must agree within 0.06 pt (half a grid unit), otherwise the symbol size is not established and the replacement is refused;
- the measured ports must agree with the recognition frame within 0.05 pt.

The template ports are measured the same way on the template's own ownership-verified paths. The legend is measured, never assumed.

### 4.3 Placement

`similarity(template_ports, source_ports)` gives a 3×3 transform with one scale *s* = |source port spacing| / |template port spacing|, a rotation and a translation, and no reflection. Every point of the template (including Bézier control points) is mapped by it, so the template's proportions are kept exactly. Template handedness is kept (rotation only). Which side maps to which follows the axis direction, as before.

### 4.4 Collisions

The placed target, buffered by its stroke half-width (at least 0.06 pt), is intersected with every other painted path, every page word and every visible annotation rectangle within 3 pt. A contact is allowed only where the original symbol already touched the same object (within 0.25 pt), such as the pipe ends at the ports. Anything else is a **new contact** and refuses the placement. The smallest distance to an untouched object is reported as the clearance.

**Assumption, stated explicitly:** the drawing's 1,202 annotations are all AutoCAD "SHX Text" comments (Square, `/F 64`, **no appearance stream**, integer-rounded boxes). They draw nothing; the text they describe is drawn as `ITTEXT` vector strokes, which are checked as paths. Overlaps with these invisible boxes are therefore **reported, not refused**. A first implementation refused them; it rejected 4300, 4081 and 4305 because the rounded boxes extend about 1 pt beyond the glyphs. Annotations **with** an appearance are still collisions by their rectangle.

## 5. Scale-acceptance policy (`replacement/scale_policy.json`, `P3-uniform-scale-provisional-1`)

**Provisional engineering assumption**, derived from the Phase 2 measurements of one drawing (36 valves) and its legend. Not a Tenova or customer standard. Every value is configurable; changing the file changes the engine fingerprint.

| Rule | Value | Basis |
|---|---|---|
| Size classes (end length / port spacing) | standard 0.655–0.681; compact 0.486–0.511 | Observed 94–95 / 141–142 units (0.662–0.674) and 70–71 / 141–142 (0.493–0.504), each widened by one grid step of end length |
| Same size class required | yes | D3: no enlargement or reduction across classes |
| Port-spacing tolerance, standard | 0.12 pt (one grid unit) | D2, provisional, standard only |
| Port-spacing tolerance, compact | **none approved** | D2 covers standard only; D3 |
| End strokes equal | within 0.06 pt | All 64 measured strokes pair exactly except one tower-wall valve |
| Pipeline at both ports | exactly one segment ending on each end stroke, within 0.01 pt of the stroke line | D4 |
| Port alignment | target end-stroke midpoints within 0.005 pt of the source's | D2 (ports are anchors) |
| Collision | no new contact (§4.4) | Phase 2 §8.5 |
| Verification limits | anisotropy ≤ 0.01 %, similarity residual ≤ 0.002 pt, proportion deviation ≤ 0.01 % | The PDF encodes coordinates to 0.001 user unit (0.00012 pt); measured anisotropy of correct outputs is ≤ 0.0002 % |

The compact rules are implemented and tested with a hypothetical configured tolerance (test only), but are not enabled.

## 6. Saved-file verification

All 24 existing checks still run unchanged (23 mandatory, 1 raster advisory). Eleven Phase 3 checks are appended, all mandatory, all measured again from the saved file:

| # | Check | How |
|---|---|---|
| 1 | Target symbol identity | Inserted paths have the template's count, paint and construction operators (template re-isolated independently: legend ownership again, or the donor block re-verified in the original) |
| 2 | Uniform scaling | Least-squares **affine** fit from the template's points to the inserted points; anisotropy = σmax/σmin − 1; determinant > 0 (no mirror); similarity residual |
| 3 | Legend proportions | End length / port spacing measured on the inserted strokes vs the template's |
| 4 | Scale within policy | Policy re-evaluated from the measurements; the fit's scale and the measured scale agree |
| 5 | Ports and pipe ends | Inserted end strokes vs source ports (measured on the original); each pipe end on the new end stroke |
| 6 | Connecting pipes unchanged | The pipe segments at the ports exist in the revised file with identical raw operands, CTM, state and layer |
| 7 | Exact removal | Original minus revised (full-precision multiset) equals the re-derived ownership manifest; revised minus original equals the inserted paths |
| 8 | Unrelated geometry | Every other path identical at full precision and in drawing order |
| 9 | Collision clearance | §4.4 on the saved file |
| 10 | Layer structure | OCG objects byte-identical, /OCProperties and page /Properties identical, inserted in the removed symbol's layer |
| 11 | Reopen integrity | No MuPDF repair, all content streams tokenize, page renders, re-serialised copy parses identically |

## 6A. Controlled testing results (commit `c614962`)

All runs used a clean detached worktree at `c614962`, the backend's simulated session (in-memory SIMULATED approvals, simulated leave-one-out ownership registry), a working copy of the drawing (the customer original's SHA-256 was checked before and after every case), and no production template store (the runner refuses to start if one is configured or reachable).

### 6A.1 Applied replacements

Every pair below was previewed, applied through `apply_requests`, saved, re-opened and revalidated. Scale, port error, end-length change and clearance are the planner's values; the saved-file checks re-measure them and must agree. The backend-fit anisotropy is the saved-file check's; the independent anisotropy is from §6A.2. "End length change" is how much each end stroke of the target grows (+) or shrinks (−) relative to the source on each side, a consequence of keeping legend proportions with a fixed port spacing.

| Valve | Change | Orientation | Uniform scale | Port-spacing difference pt | End length change per side pt | Max port error pt (planner) | Anisotropy (backend fit) % | Anisotropy (independent) % | Clearance pt | New contacts | Checks | Revalidation | Saved SHA-256 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4081 | butterfly → ball | horizontal | 1.007092 | 0.120 | +0.100 | 0.0e+00 | 0.0002 | 0.0011 | 0.6168 | 0 | 35/35 | True | `9da4975371b0…` |
| 4081 | butterfly → gate | horizontal | 1.007092 | 0.120 | +0.040 | 0.0e+00 | 0.0007 | 0.0018 | 0.6647 | 0 | 35/35 | True | `558f7a60a227…` |
| 4081 | butterfly → globe | horizontal | 1.007092 | 0.120 | +0.100 | 2.3e-13 | 0.0002 | 0.0007 | 0.6168 | 0 | 35/35 | True | `46a1adfbec30…` |
| 4300 | butterfly → ball | horizontal | 1.007092 | 0.120 | +0.040 | 1.3e-13 | 0.0002 | 0.0012 | 0.5001 | 0 | 35/35 | True | `118bce71bdc3…` |
| 4300 | butterfly → gate | horizontal | 1.007092 | 0.120 | -0.020 | 5.7e-14 | 0.0007 | 0.0016 | 0.5483 | 0 | 35/35 | True | `e0dbe1924731…` |
| 4300 | butterfly → globe | horizontal | 1.007092 | 0.120 | +0.040 | 1.3e-13 | 0.0002 | 0.0004 | 0.5001 | 0 | 35/35 | True | `01f831202111…` |
| 4303 | ball → butterfly | vertical | 1.000000 | 0.000 | -0.000 | 2.3e-13 | 0.0000 | 0.0003 | 1.2162 | 0 | 35/35 | True | `206c7d1f4766…` |
| 4303 | ball → gate | vertical | 1.007092 | 0.120 | -0.020 | 1.1e-13 | 0.0007 | 0.0005 | 0.948 | 0 | 35/35 | True | `99e0adba4df5…` |
| 4303 | ball → globe | vertical | 1.007092 | 0.120 | +0.040 | 2.3e-13 | 0.0002 | 0.0003 | 0.9026 | 0 | 35/35 | True | `4e14af4b4600…` |
| 4304 | ball → butterfly | vertical | 1.000000 | 0.000 | -0.000 | 3.4e-13 | 0.0000 | 0.0002 | 1.2162 | 0 | 35/35 | True | `4382edfc4f57…` |
| 4304 | ball → gate | vertical | 1.007092 | 0.120 | -0.020 | 1.1e-13 | 0.0007 | 0.0005 | 0.948 | 0 | 35/35 | True | `7c715fb4d87a…` |
| 4304 | ball → globe | vertical | 1.007092 | 0.120 | +0.040 | 3.4e-13 | 0.0002 | 0.0003 | 0.9026 | 0 | 35/35 | True | `eea86a2cd4ec…` |
| 4305 | butterfly → ball | horizontal | 1.007092 | 0.120 | +0.040 | 0.0e+00 | 0.0002 | 0.0013 | 0.5001 | 0 | 35/35 | True | `4e76c161a3a3…` |
| 4305 | butterfly → gate | horizontal | 1.007092 | 0.120 | -0.020 | 0.0e+00 | 0.0007 | 0.0018 | 0.5483 | 0 | 35/35 | True | `86f6469341f8…` |
| 4305 | butterfly → globe | horizontal | 1.007092 | 0.120 | +0.040 | 2.3e-13 | 0.0002 | 0.0004 | 0.5001 | 0 | 35/35 | True | `a28ff631a78c…` |

### 6A.2 Independent cross-check

The Phase 2 verifier (`completion/verify_independent.py`, no repository imports; get_drawings and raw-stream based) was run on all 15 saved files:

| Measurement | Result over the 15 files |
|---|---|
| MuPDF repair on open | none |
| Removed / inserted paths | 9 removed for butterfly sources, 3 for ball sources; inserted 3 (ball), 9 (butterfly), 2 (gate), 8 (globe) |
| Other paths unchanged and in order | 22,072 (butterfly sources) / 22,078 (ball sources), all |
| Pipeline layer content identical | yes, all |
| OCG / layer structure identical | yes, all |
| Annotations identical | yes, all |
| Anisotropy (affine fit / end strokes) | ≤ 0.0018 % / ≤ 0.0018 % |
| Determinant sign | +1 (no mirror), all |
| Port displacement | 0 pt, except two gate cases at 6.1 × 10⁻⁵ pt (coordinate rounding) |
| New contacts with paths / words | 0 / 0 |
| Changed pixels outside the symbol and the demo stamp | 0, all |

### 6A.3 Coverage matrix

Full table: `local_evidence/generalized_replacement_phase3_20261222/matrix_c614962/COVERAGE_MATRIX.md` (and `.csv`). Summary per valve instance (each valve tried against the three other legend types):

| Outcome | Valves | Pairs | Exact reason |
|---|---|---|---|
| Applied | 4300, 4305, 4081 (standard butterflies, horizontal); 4303, 4304 (standard balls, vertical) | 15 | – |
| Refused by the planner | 17 compact balls (4306, 4301, 0217, 4080, 4079, 1179, 1180, 4086, 4084, and 8 without a valve number) | 51 | `size class differs (source compact, template standard); valves are not enlarged or reduced across size classes` (D3). No compact template exists in the legend or among ownership-verified drawing blocks, and no compact scale tolerance is approved |
| Refused at source ownership | 6 compact butterflies (4307, 4082, 4088, 4094, 4089, one unnumbered) | 18 | `the linework does not reproduce every stroke of the template` (the existing ownership engine; unchanged) |
| | compact gate 1086 | 3 | `no linework corresponds to the template` |
| | 4302, 4078 (standard butterflies drawn mirrored, with touching linework) | 6 | `a stroked / filled path touches the symbol but does not correspond to the template` |
| | 4070, 4071 and two unnumbered tower-wall balls | 12 | `a path extending beyond the symbol meets its linework away from the ports`; `a path of another object crosses the symbol body` |
| Refused at the removal gate | p1-g075 (standard butterfly, no valve number) | 3 | the existing combined continuous-support and raster removal gate: `26621 removed-ink pixels, 1 outside the approved template … REFUSED`; independently, the backend's precondition `Source must be classified with a unique established valve number` |

Orientations covered by applied cases: horizontal (0°) and vertical (90°). Rotations at other angles are covered by the synthetic tests (§9); the drawing has none. Crowded regions: the collision check found no new contact for any applied pair; the smallest clearance is 0.50 pt (4300, 4305). Ambiguous ownership: the 13 valves refused at source ownership.

**Planner-only diagnostic (information only; nothing edited or applied).** For the 42 pairs refused before the planner, the planner was run on the source paths of the legacy resolver (`ownership.resolve`), with the backend's own simulated library:

| Valves | Pairs | Planner-only outcome |
|---|---|---|
| 6 compact butterflies, compact gate 1086 | 21 | refused: `size class differs (source compact, template standard)` |
| 4070, 4071 and the two unnumbered tower-wall balls | 12 | not reached: the legacy resolver also refuses (`path(s) extending beyond the symbol run along or touch its linework away from the connection ports`; `path(s) of other objects cross the symbol body`) |
| 4302, 4078 (mirrored standard butterflies) | 6 | **would be accepted**, scale 1.000000, clearance 0.53–0.63 pt |
| p1-g075 | 3 | **would be accepted**, scale 1.007092, clearance 0.55–0.60 pt |

So for 4302, 4078 and p1-g075 the **only** barriers are the existing source-ownership engine and removal gate, which are unchanged and correctly refuse. For the mirrored valves, this also means the target would be inserted in the legend's handedness (limitation 5, §11). This is why the planner must never be fed source paths that ownership has not established. The backend never does this; only this diagnostic does.

### 6A.4 Regression

| Run | Tests | Failures | Tracked files unchanged |
|---|---|---|---|
| Baseline `d8e11fd` | 599 | 7 (the known seven, §1) | yes |
| `c614962` | 625 (+26, all in the new module `test_uniform_replacement`) | 8: the same 7, with identical messages, and `test_ownership…test_multiple_unrelated_paths_inside_envelope_preserved_end_to_end` (§7) | yes |

Logs: `regression_baseline_d8e11fd/`, `regression_c614962/`.

### 6A.5 Visual evidence

Each applied case has `before_after.png` (original, revised, and a difference overlay at 20× around the valve), `preview_removal.png` and `preview_target.png` in `matrix_c614962/applied/<valve>_to_<target>/`, next to the saved PDF `SAVED_<valve>_TO_<TARGET>_SIMULATED_PHASE3_CANDIDATE.pdf` and the full `result.json` (preview, edit record with `uniform_plan`, all 35 checks, revalidation). These files contain customer drawing content and stay in the git-ignored evidence folder.

## 7. Existing tests affected

| Test | Effect | Action |
|---|---|---|
| `test_backend_requests …test_absent_globe_target_batch_rollback_revalidation_and_isolation` | Asserted exactly 24 checks (23 mandatory); there are now 35 (34) | Count updated to `24+11` / `23+11` (commit `c614962`). Equally strict; no assertion removed |
| `test_ownership.SyntheticOwnershipTest.test_multiple_unrelated_paths_inside_envelope_preserved_end_to_end` | Places three unrelated marks inside a butterfly's outline and expects a ball to be inserted. Two marks lie exactly on the ball's diagonals; the earlier engine drew the ball across them. The Phase 3 collision rule refuses (`would touch 2 object(s) the original symbol did not touch`) | **Not changed. Fails by design; decision required.** Two new tests pin the new behaviour: the same layout is refused, and marks clear of the target are preserved end to end (`CollisionInsideEnvelopeTest`). Removal safety (C-01) is unaffected: a refusal edits nothing |
| Eight other synthetic `test_ownership` tests | Failed at checkpoint 1: their fixture draws each pipe as a closed two-point subpath (one stroke drawn back on itself), which the first connection rule counted as two pipes | Fixed in the planner (`c614962`): the same path reaching the same endpoint twice is one connection; different paths or endpoints remain ambiguous. New test added. These tests pass again unchanged |

No other existing test was edited. Tolerances of existing checks are unchanged.

## 8. Candidate undistorted 4300 reference (D1)

The frozen reference `corrected_4300_ball_SIMULATED.pdf` (SHA-256 `dfa3942e…007f5b`) is **not modified, not replaced and not re-qualified**. Its hash was checked before and after the read-only proportion measurement. Its known property: 0.7112 % anisotropy, proportion deviation −0.706 %; it would fail the Phase 3 uniform-scaling check (`frozen_4300_proportion.json`).

A separate **candidate** reference was produced for independent approval:

| Item | Value |
|---|---|
| File | `local_evidence/generalized_replacement_phase3_20261222/candidate_reference_4300_uniform_c614962/CANDIDATE_4300_ball_UNIFORM_SIMULATED.pdf` |
| SHA-256 | `118bce71bdc3e5a73a5fa99cdcd3969755f8c8268355b6cbf0ad8c6969cfb562` (774,001 bytes) |
| Produced by | commit `c614962`, matrix case `4300_to_ball` (byte-identical copy of its saved file) |
| Source | p1-g016, valve 4300, standard butterfly, horizontal, port spacing 17.04 pt |
| Target | ball legend template, uniform scale 1.007092, rotation 0°, end strokes +0.040 pt per side |
| Port error | 1.3 × 10⁻¹³ pt (planner); 0 pt (independent) |
| Anisotropy | 0.0002 % (backend fit); 0.0012 % (independent fit) |
| Checks | 35/35; revalidation passed; independent cross-check clean |
| Status | CANDIDATE, SIMULATED approvals, DEMO ONLY. Not an engineering correction. Becomes a reference only after independent validation and the user's approval |

`MANIFEST.json` and `before_after.png` are next to it.

## 9. Automated tests added (`tests/test_uniform_replacement.py`)

- Policy: configured values, copy-on-load, invalid policies refused, size-class bands, scale decisions (same class, one grid unit, beyond tolerance, compact vs standard both ways, compact without approved tolerance), compact mechanism only with a configured tolerance.
- Geometry: similarity exact on ports, uniform, never mirrored (5 angles × 4 scales); end strokes in any orientation; refusals (missing, interrupted at the axis, gap, unequal lengths); collinear pieces merged; the uniform placement keeps template proportions where the two-axis fit stretches.
- Connections and collisions: pipes at both ports, missing pipe, pipe ending off the stroke, two pipes ambiguous, closed two-point pipe is one connection, parity-offset pipe accepted, shifted target refused; pipe contacts allowed, new path contact refused, word box and visible annotation refused, invisible annotation reported only.
- Verification fit: detects anisotropy and reflection.
- Real drawing (in-memory, fixture store, nothing saved): 4303 → butterfly uniform at s = 1; 4304 → gate at s = 142/141; compact source refused for every target; missing pipeline refused; planner and editor agree exactly; a refusal leaves the document unchanged.
- Synthetic envelope: the collision layout refused; clear marks preserved end to end.

## 10. Application integration (Step 7)

- `BackendSession.preview` → `simulated_demo.preview` → `vector_replace.plan_uniform`; `apply_requests` → `apply_vector` → `edit_document` → `plan_uniform`, then `verify` with the 35 checks. One mechanism, used by both, with no valve-specific logic.
- `target_insertion.uniform_plan` (preview) and the edit record's `uniform_plan` expose scale, rotation, class, port and pipe-end errors, contacts, clearance, all templates considered and the policy id. The Correction Studio can show these without its own geometry.
- Production correction stays disabled; the simulated gate, binding and transaction rollback are unchanged. The engine fingerprint now includes the planner, verifier and policy, so any change to them invalidates previews and bindings.
- No UI change.

## 11. Remaining limitations and unresolved cases

1. **Policy is provisional and drawing-derived.** Bands and the 0.12 pt tolerance come from 36 valves on one drawing; Tenova must confirm them (or the CAD export settings) before production use.
2. **Compact valves are all refused.** No qualified compact template, no approved compact tolerance (D3).
3. **Sources refused before the planner** (source ownership, the existing removal gate, or the backend's valve-number precondition) are not replaced; the matrix's planner-only diagnostic shows the planner's view of them, for information only.
4. **Invisible SHX annotation boxes are not collisions** (§4.4). An assumption to verify.
5. **Template handedness is the legend's.** A mirrored source butterfly is replaced by the legend-handed target; mirroring is never applied. Whether handedness carries engineering meaning is unconfirmed.
6. **Coordinate precision.** The existing emitter writes 3 decimals of user units (0.00012 pt); measured anisotropy of correct outputs is 0.0002 % (internal fit) to 0.0016 % (independent get_drawings-based fit). The 0.01 % limit is set well above this and well below the Phase 2 distortions (0.35–1.78 %).
7. **One drawing.** Generality is shown by orientation, type and size coverage on PSO-3005 and by synthetic tests; no second customer drawing was available.
8. **C-01** remains CRITICAL and open; nothing here closes it.
