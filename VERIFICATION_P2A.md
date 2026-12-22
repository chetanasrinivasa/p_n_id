# Phase P2A: generalized symbol recognition, verification report

Internal PoC. DEMO ONLY. Run on 2026-12-17: Python 3.12.3, PyMuPDF 1.26.7, Tesseract 5.3.4, local machine only.

> **Only one representative P&ID (PSO-3005) is available.** Every real-drawing number below comes from that one
> drawing. The candidate ratio range and the feature bands were tuned on it, so the numbers are **not held-out**.
> They say nothing yet about generalization to other Tenova drawings. Synthetic results measure how well the
> method copes with controlled transformations. They are **not** real-drawing accuracy.

## 1. What was built

| Stage | Module | Notes |
|---|---|---|
| Capability detection, adapters | `recognition/documents.py` | layered vector / flattened vector supported; raster, empty and DEMO-output PDFs raise `UnsupportedDocument` with a diagnostic (raster/YOLO adapter deferred: Tenova P&IDs are layered vector PDFs from Autodesk Intelligent P&ID) |
| Primitive extraction | `recognition/primitives.py` | strokes vs. filled paths, source layer kept per primitive; text / frame / hatch layers excluded by config |
| Candidate generation | `recognition/candidates.py` | (a) pairs of equal, parallel, facing port-end strokes; (b) facing pipe endpoints (gap generator, Rajath's finding); both give a canonical frame (position, axis, port spacing, end length) |
| Symbol library | `recognition/symbol_library.json`, `library.py` | built from legend PSO-0100 at manually configured legend regions: butterfly, ball (P1), globe, gate (P2), plus check and plug as reference negatives; type, legend reference, reference geometry and rendered image, normalized dimensions, ports, orientations, distinguishing features, feature signature |
| Classification | `recognition/features.py` (primary), `classify.py` (secondary) | topological feature signature with uncertain bands: `classified` / `ambiguous` / `rejected_lookalike` / `unknown`, never forced; the rendered template F1 is reported alongside as evidence |
| Duplicate removal, PDF mapping | `recognition/pipeline.py` | output keeps the `engine.recognize()` keys plus score, features, template, scale, angle, source layers, generators and connection-port PDF coordinates |
| OCR | `recognition/ocr.py` | engine's strict rule (exact 4-digit last line); vertical tags; fallback crops; Tesseract confidence; text region; every raw attempt kept; disagreeing crops give `ocr_conflict` |
| Rendered re-recognition | `recognition/rendered.py` | classifies a region from pixels only; used to verify the corrected PDF |
| Evaluation | `evaluation/` | ground truth for 2 regions, real-drawing evaluation, synthetic dataset |
| App | `workbench.py`, `app.py` | detector selection (baseline default), type filter, counts, crops, evidence, library preview |

Classification never uses the valve ID or pipeline association. OCR runs only after classification, and only for
valve classes.

**Method choice, by evidence.** The first classifier was a rendered template in the canonical frame, a
one-channel F1. It could not separate ball from globe (0.966). A two-channel version (stroke + solid) separated the
legend symbols, but it failed on the project's own block variants:
- compact 1-1/2" balls came out "plug, ambiguous";
- compact butterflies came out unknown;
- compact checks came out as gate (0.807).

Topological signatures do generalize to those variants: bowtie vs. single disc line, hollow ring vs. filled
centre, end arrowhead, residual ink, actuator stem, port connection. Sections 3 and 5 have the comparison.

## 2. Baseline detector (regression reference, `engine.py`, unchanged)

| | Result |
|---|---|
| Candidates on PSO-3005 | 6 butterflies, 5 IDs read; 4077 unread (raw `407]`, not corrected) |
| Finding for spec DEMO-V-001 | 4300 butterfly vs. required ball → provisional MISMATCH |
| Region A (GT 4 butterflies, 4 balls) | butterfly P 1.00 / R 0.75 (misses compact 4307); balls out of scope |
| Region B (GT 5 butterflies, 8 balls) | butterfly P 1.00 / R 0.20 (only 4077, ID unread); balls out of scope |
| Time, full drawing | 1.2 s |

Assumptions: horizontal only, one block size, layer I15P FITTINGS, butterfly only.

## 3. Generalized detector on the real P&ID (annotated regions)

Ground truth: `evaluation/ground_truth_pso3005.json`.
- Two regions, 11 + 18 annotated objects.
- Positives: 9 butterflies and 12 balls. Negatives: control/solenoid bodies, checks and strainers.
- Match tolerance: 4 pt.
- Annotated by the developer from rendered crops; SME review pending.

Regenerate with `python -m evaluation.evaluate_real`. Overlays: `evaluation/results/annotated_region_{A,B}.png`.

| Region | Class | GT | Feature signature (P2A) TP / FP / ambiguous | P / R | Template only TP / FP / ambiguous | Baseline TP |
|---|---|---|---|---|---|---|
| A | butterfly | 4 | 4 / 0 / 0 | 1.00 / 1.00 | 3 / 0 / 0 | 3 |
| A | ball | 4 | 4 / 0 / 0 | 1.00 / 1.00 | 2 / 0 / 2 | n/a |
| B | butterfly | 5 | 5 / 0 / 0 | 1.00 / 1.00 | 1 / 0 / 0 | 1 |
| B | ball | 8 | 8 / 0 / 0 | 1.00 / 1.00 | 0 / 0 / 8 | n/a |

- **Classification accuracy, classified valves in the regions:** 21/21 correct. There are no wrong-class results;
  uncertain symbols would show as ambiguous.
- **Negatives in the regions (8):**
  - feature signature: 0 classified as a valve; 4 actuated bodies rejected (`actuated_valve_body`); checks 4087/4093
    and strainers 4085/4091 left `unknown`;
  - template only: classifies both compact checks as **gate**, i.e. 2 false positives.
- **ID extraction, correctly classified tagged valves:**
  - region A: 8/8;
  - region B: 5/9 (4077, 4083, 4092 and 4090 unread);
  - **0 wrong IDs**. Untagged instrument-root balls are excluded.
- **Processing time, full drawing:** 6.9 s recognition + 9.7 s OCR = 17.4 s. In the app, results are cached per
  drawing content.

**Whole drawing, no ground truth (counts only, not accuracy):**
- 1,864 end-stroke pairs plus 50 pipe gaps, giving 253 candidates after de-duplication.
- Classified: 12 butterflies, 23 balls, 1 gate (1086).
- Ambiguous 8: the three-way valve at (378, 1022) as gate?, and 7 hatched ENERGIRON title-block letters as ball?.
- Rejected lookalikes 14: 11 actuated/control valve bodies and 3 checks, including 4308.
- Unknown 195. These are never shown as valves.

**Pipe-endpoint generator (investigated as requested):**
- It found 50 facing-pipe gaps, and 34 of the final candidates came from both generators.
- No valve was classified from a gap-only candidate. On this drawing every valve also has a clean end-stroke pair,
  so the gap generator corroborates candidates but adds none.
- It is kept as provenance (`candidate_generators`). It would matter for blocks whose end strokes are missing or
  merged into pipe geometry.
- No pipeline graph is reconstructed.

**Baseline regression:**
- All 6 baseline butterflies are reproduced as `classified butterfly`, with **identical bboxes** and identical valve
  numbers.
- Raw OCR text differs for one tag, 4078: the line before the ID reads `20 AFOS11—-` (baseline) vs. `20 AFOS11—`
  (P2A). The crop and zoom are the same. The only runtime difference is that P2A runs Tesseract single-threaded
  (`OMP_THREAD_LIMIT=1`). The accepted ID is the same.
- 4300 is found with source layers `I09PRIMARY LINE, I15P FITTINGS` and both ports connected.

## 4. Synthetic rotation / scale / robustness tests (SYNTHETIC)

**Dataset** (`python -m evaluation.synthetic`; results in `evaluation/results/synthetic_results.json`):
- 149 objects on 2 flattened-vector pages: 131 valve positives and 18 negatives.
- Built from the legend geometry, with connected pipes on every symbol.

**Factors:**
- rotation 0/90/180/270/30/45/135°;
- scale 0.6/1/1.5/2;
- mirror (none / across axis / along axis);
- aspect (legend, or "squeezed" to the compact ratio 2.0 by anisotropic scaling);
- stroke width 0.25/0.7. This is a no-op for vector extraction, which reads centre-lines.
- clutter: none, a crossing pipe 0.25 to 0.5 W beyond a port, stroked-text fragments, a neighbouring valve on the
  same pipe, a nearby instrument bubble, a line drawn through the body.

**Results:**

| | n | classified correct | ambiguous | wrong class | missed |
|---|---|---|---|---|---|
| All positives | 131 | 105 (80 %) | 26 | **0** | 0 |
| Legend proportions | 57 | 57 (100 %) | 0 | 0 | 0 |
| Squeezed aspect | 74 | 48 | 26 | 0 | 0 |
| butterfly / ball / globe / gate | 28 / 47 / 28 / 28 | 27 / 23 / 28 / 27 | 1 / 24 / 0 / 1 | 0 | 0 |

- Every rotation, scale and mirror gave 14 to 17 correct out of 18 to 19, with **zero wrong class**.
- All 26 ambiguous results are squeezed symbols with clutter:
  - 24 balls, whose circle becomes an ellipse (a harder case than the real compact blocks, which keep round circles);
  - plus one butterfly and one gate with a line through the body.
- No false positives at locations without ground truth.

**Why these numbers are not accuracy:** the template-only decision gets 127/131 here but fails on the real drawing
(section 3). The synthetic symbols are the legend templates themselves, so they cannot show real block variation.

## 5. Negative and ambiguous cases

| Case | Where | Result |
|---|---|---|
| Control valves F.C./F.O./F.L., solenoid | real | `rejected_lookalike: actuated_valve_body` (bowtie + stem rule) |
| Check valve, legend style (4308) | real | `rejected_lookalike: check` |
| Compact check valves 4087/4093 | real | `unknown` (template-only: wrongly gate) |
| Strainers 4085/4091 (AY, not in library) | real | `unknown` |
| Three-way valve (378, 1022) | real | `ambiguous gate` (shown for review, not a mismatch) |
| ENERGIRON hatched title-block letters | real | 7 × `ambiguous ball`, not tightened further to avoid overfitting |
| Reducers, flange pairs, plug, bubble on line, actuated body, check | synthetic (3 each) | 0 classified as valve |

An ambiguous symbol can never produce a MISMATCH. If the rule's valve is ambiguous, validation returns `UNCERTAIN`
and the app shows "Review required: symbol type uncertain".

## 6. OCR (Task 5)

- The engine's acceptance rule is unchanged: only an exact four-digit last line, nothing corrected. The result
  keeps the raw text, parsed ID, Tesseract confidence, text-region coordinates, method and every crop attempt.
- Vertical tags are read through a 90° rotated crop.
- One fallback crop is tried for horizontal tags and two for vertical tags.
- If two crops parse **different** numbers, the result is `ocr_conflict` with no ID. On PSO-3005 this occurs once:
  4072 read as 4072 / 4079. Without the check the first crop would have won silently.
- Symbols that are rotated but not axis-aligned are reported as `not_attempted_rotated_symbol`.
- Whole drawing: 24 of 36 classified valves have an ID. The rest are untagged instrument-root valves, 4077 `407]`,
  4083, 4069, the 4092/4090 vertical tags with trailing junk, and the 4072 conflict.

## 7. Correction workflow and rendered re-recognition

- The 4300 workflow works in both detector modes. In generalized mode, `engine.apply` re-detects with the baseline
  and requires an identical bbox.
- Correction is offered only for the baseline-calibrated butterfly block (`correction_geometry`). A compact variant
  such as 4307 is reported as "recognised, but not correctable by the PoC".
- Integrity check 8 (new) is **independent rendered re-recognition** of the corrected region:
  - it reads pixels only, never the vectors of the corrected PDF, whose butterfly vectors remain beneath the overlay;
  - the original renders as `butterfly (classified)` and the corrected copy as `ball (classified, 0.51)`;
  - the template agrees for the original and is "unknown" for the overlay ball, whose geometry is not the legend
    block.
- Check of the raster classifier against vector decisions on the original drawing:
  - 46/58 symbols agree;
  - in every disagreement, the raster result is unknown, ambiguous or rejected. None became a different classified
    valve.
- Integrity on approval: 8/8 pass in both modes.

## 8. Tests executed

`python -m unittest discover -s tests`: **43 tests, OK, 100.8 s**.
- 20 P1 workbench tests, unchanged.
- 23 P2A tests:
  - library self-consistency (each legend reference classifies as itself; check → rejected, plug → unknown);
  - capability diagnostics (layered, flattened, raster refused, DEMO output refused);
  - rotation/scale/mirror invariance;
  - synthetic dataset (0 wrong class, 0 false positives, legend proportions 100 %);
  - real drawing (6 baseline butterflies reproduced with identical bbox/ID; 4300; output contract with ports and
    layers; negatives; region P/R; OCR provenance and strict parser);
  - rendered recheck;
  - workbench (baseline default, generalized 4300 approval with 8/8 integrity, detector change discards results,
    ambiguous symbol never MISMATCH, uncalibrated variant not correctable);
  - AppTest of generalized mode.

Browser check (headless Chrome against `streamlit run app.py`):
- generalized mode → run → symbol crops → library preview → confirm → approve;
- 0 exceptions; integrity PASS 8/8.

## 9. Known limitations

1. One representative drawing; parameters tuned on it; region ground truth annotated by the developer (SME review
   pending). No whole-drawing ground truth exists.
2. Compact block variants (ratio ~2.0) are not in the legend. They are covered by the widened ratio range and by
   topology, not by references.
3. Only inline two-port valves that close with equal end strokes are proposed. Angle, three-way and other symbol
   families are out of scope (the three-way valve shows as ambiguous).
4. Title-block hatched lettering gives 7 ambiguous "ball" proposals (visible, never classified).
5. OCR region geometry is calibrated on this drawing's tag placement. Tags of rotated (non-axis-aligned) symbols
   are not read. Vertical tags with adjacent note text can stay unread.
6. Raster input is detected and refused (adapter deferred by decision).
7. Correction is still a graphical overlay for the baseline butterfly block only. Generalized replacement and
   pipeline association were not started (out of P2A scope).
