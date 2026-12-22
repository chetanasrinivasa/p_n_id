# Phase P2F: synthetic robustness benchmark and recognizer interface, verification report

Internal PoC. Run on 2026-12-17; everything ran locally.

> **All benchmark numbers are SYNTHETIC.** The benchmark draws the legend reference symbols (PSO-0100 legend
> geometry) under controlled transformations on generated drawing regions. It measures how invariant a
> recognizer is to those factors. It is **not** an accuracy estimate for real drawings, and the vector recognizer
> was built from the same legend geometry. The only real-drawing evidence remains the PSO-3005 region evaluation
> (P2A) and the regression check in section 5.

## 1. Summary

| Item | Result |
|---|---|
| Benchmark | 784 objects on 12 generated pages. 704 valve positives, 56 lookalike/unknown negatives, 24 actuated-valve bodies (out of manual-valve scope). Fifteen suites. |
| Detection vs classification | Scored separately: detection recall, then correct / wrong / ambiguous / rejected / unknown / missed per object. |
| Vector recognizer (after improvement) | **Precision 1.000** (0 wrong types, 0 false accepts). Recall 0.926 (652/704). Detection recall 0.955. Accuracy of detected 0.970. Ambiguity 2.0%. Rejection 0.9%. Misses 4.5%. |
| Rotation | **288/288** correct at every 5° from 0 to 355° for all four types; **80/80** at random angles |
| Time | 3.1–4.1 s for 12 pages, about 4–5 ms per object (recognition only, no OCR) |
| Improvement made | Collinear stroke pieces are merged in candidate generation. Split end strokes go from 0/8 to 8/8. No change to any classified or ambiguous valve on PSO-3005. |
| Common interface | `recognition/interface.py`: a `Recognizer` protocol, the `tenova-valve-predictions/1` exchange format with validator, `VectorRecognizer` adapter, `PredictionFile` for external (e.g. YOLO) predictions. Ground-truth manifest format `tenova-valve-benchmark/1`; optional page PNGs for raster recognizers. |
| Tests | `tests/test_benchmark.py`, 8 tests (section 6) |

## 2. Benchmark design (`evaluation/benchmark.py`)

**Full regions:** every symbol is connected to pipes at its ports and placed in its own 150 pt cell (10 × 7 per
page), with a seeded random position jitter. The density suite puts four valves on one continuous pipe.

| Suite | Factor values | n |
|---|---|---|
| rotation_5deg | 4 types × 0, 5, …, 355° | 288 |
| random_angle | 4 types × 20 uniform random angles (seeded) | 80 |
| scale | 0.4, 0.6, 0.8, 1, 1.5, 2, 3, 4 × (0°, 37°) | 64 |
| mirror | none, across the pipe axis, along it × (0°, 90°, 210°) | 36 |
| non_uniform_scale | (end-length, port-spacing) factors (0.6, 1), (0.75, 1), (1.25, 1), (1, 0.8), (1, 1.25), (0.75, 0.75) × (0°, 60°) | 48 |
| stroke_width | 0.1, 0.25, 0.5, 1, 2 pt × (0°, 45°) | 40 |
| primitives | split (3 collinear pieces), compound (one path object), duplicated strokes, reversed direction × (0°, 30°) | 32 |
| fills | solid body triangles (an out-of-legend "closed" convention) on ball, globe, gate × 4 angles | 12 |
| annotations | real text tag, PDF FreeText annotation over the symbol, leader line with a filled arrowhead touching the body | 24 |
| density | 4 different valves on one pipe at 1.25 / 1.6 / 2.2 × port spacing × 3 angles | 36 |
| overlap | unrelated pipe through the body, stroked text over the body, hatching across the symbol | 24 |
| lookalikes (negatives) | check, plug, reducer, flange pair, bubble on line, orifice, in-line box, box with X, diamond, flow arrow, spectacle blind × 3 angles; valve symbols with no pipe connection (as in legend and table cells) | 41 |
| unknown_symbols (negatives) | hexagon, star, zigzag, trapezoid, open pentagon × 3 angles | 15 |
| layer_names | symbols in optional-content layers named `0`, `VALVES`, `I15P FITTINGS`, `P-VALV-MANUAL`, `Layer 7` | 20 |
| actuation | 4 bodies × actuator heads (box, motor circle, diaphragm) × 2 angles; expected *not a manual valve* | 24 |

**Matching:** each ground-truth object takes the nearest unused detection within 0.25 × port spacing (0.5× for
non-valves).

**Outcomes per object:** correct / wrong / ambiguous / rejected / unknown / missed.

**Metrics:**
- detection recall;
- recall;
- accuracy of detected;
- accuracy of committed decisions;
- ambiguity, rejection and miss rates;
- **precision** = correct / every *classified* prediction (positives, negatives, actuated, and detections with no
  ground truth).

## 3. Results (vector recognizer, seed 11)

`evaluation/results/p2f/benchmark_results_tenova-vector-signature.json` and `heatmap_tenova-vector-signature.png`
(outcome per type × 5° rotation, plus scale, stroke, aspect, primitive and density sweeps).

| Suite | n | correct | wrong | ambiguous | rejected/unknown | missed |
|---|---|---|---|---|---|---|
| rotation_5deg | 288 | **288** | 0 | 0 | 0 | 0 |
| random_angle | 80 | **80** | 0 | 0 | 0 | 0 |
| mirror | 36 | 36 | 0 | 0 | 0 | 0 |
| stroke_width | 40 | 40 | 0 | 0 | 0 | 0 |
| primitives | 32 | 32 | 0 | 0 | 0 | 0 |
| annotations | 24 | 24 | 0 | 0 | 0 | 0 |
| density | 36 | 36 | 0 | 0 | 0 | 0 |
| layer_names | 20 | 20 | 0 | 0 | 0 | 0 |
| scale | 64 | 56 | 0 | 0 | 0 | 8 (all at 4.0×) |
| non_uniform_scale | 48 | 24 | 0 | 0 | 0 | 24 |
| overlap | 24 | 12 | 0 | 6 | 6 | 0 |
| fills | 12 | 4 | 0 | 8 | 0 | 0 |
| **positives** | **704** | **652** | **0** | **14** | **6** | **32** |

**Negatives.** No lookalike, unknown symbol or actuated body was classified as a manual valve (0/80):

| Outcome | Symbols |
|---|---|
| Rejected as check lookalike | check |
| Rejected as actuated valve body | actuated ball, gate and globe |
| Unknown | actuated butterfly, plug, flange pair, in-line box, box with X, unconnected symbols |
| Never became a candidate | the rest |

**Why the remaining failures happen.** None of them is a wrong type:

| Failure | Cause | Behaviour |
|---|---|---|
| Scale 4.0 (8 missed) | End stroke 45.6 pt is above the configured `end_length` maximum (40 pt) | Configured envelope; deliberately not widened (see section 4) |
| Non-uniform (0.6, 1), (1, 0.8), (1.25, 1) (24 missed) | Spacing/end-length ratio 2.48, 1.19 and 1.19, outside the configured `end_ratio` [1.3, 2.2] | Configured envelope. The other three distortions (ratios 1.5–2.0) are 24/24 correct. |
| Overlap: text over body | Stroked text inside the body breaks the signature | 6 unknown, 2 ambiguous: refused, never wrong |
| Overlap: hatching | 4 ambiguous | Refused, never wrong |
| Fills (solid bowtie) | Not a legend symbol. Filled triangles resemble the check valve's filled end and the globe's solid centre. | 8 ambiguous, 4 correct: the safe outcome |

## 4. Improvements, and decisions not to change things

1. **Collinear stroke pieces (implemented).** `candidates.merge_collinear` adds, *alongside* the original
   segments, one merged segment for each chain of pieces that are joined end to end and point in the same
   direction. Gapped, overlapping and cornered pieces are not merged. The primitives used for classification are
   unchanged. The option is `generate(merge_pieces=True)`.

   | Measure | Before | After |
   |---|---|---|
   | Benchmark positives correct | 644 | 652 |
   | Benchmark misses | 40 | 32 |
   | Split strokes | 0/8 | 8/8 |
   | Wrong types / false accepts | 0 | 0 |

   On PSO-3005, every classified and ambiguous valve is identical with and without merging. Four non-valve
   candidates change between non-valve outcomes: three instrument interlock diamonds go from *unknown* to
   *rejected (check lookalike)*, and one unknown is added. Checked visually. The full regression, including all P2A
   ground-truth tests, passes (section 6).
2. **Scale and aspect envelope (not widened).** Widening `end_length` or `end_ratio` would admit more pairs of
   parallel equal lines, the pattern of table cells in title blocks and legends. That is the main source of
   false candidates on real sheets. The envelope is configuration in `recognition/symbol_library.json`, not a
   special case. A project with larger symbols should change it and re-run this benchmark.
3. **Title-block and table false candidates.** Not changed in the recognizer in this phase. A grid or table
   detector would be a new heuristic tuned on one drawing.

   They are handled one layer up:
   - the benchmark shows unconnected symbols (as in tables) are never classified (8/8 unknown);
   - on PSO-3005 the 14 unlabelled off-network symbols are NOT_EVALUATED in P2C validation (P2B network evidence).

   This is recorded as an open item in DEVELOPMENT_STATUS.md.

## 5. Recognizer interface for the other team

- `python -m evaluation.benchmark --dataset-only --render-dpi 150` writes:
  - the benchmark PDF;
  - `benchmark_manifest.json` (ground truth, format `tenova-valve-benchmark/1`);
  - `pages/page_NN_150dpi.png` (page renderings; pt = px × 72 / dpi).
- A raster or YOLO recognizer writes `tenova-valve-predictions/1` JSON for that PDF. The format is documented in
  `recognition/interface.py`: page, centre, bbox in PDF points, type, status (classified / ambiguous / rejected /
  unknown), score.
- `python -m evaluation.benchmark --dataset DIR --predictions preds.json` scores it with exactly the same matching
  and metrics. The prediction file must name the PDF's SHA-256.

## 6. Tests and regression

`tests/test_benchmark.py`, 8 tests, about 36 s:

| Test | Type | What it shows |
|---|---|---|
| validate | positive / negative | Format validator accepts a valid document and rejects a wrong format, missing hash, bad status, classified without type, and a malformed centre |
| prediction file | failure path | Predictions for a different PDF are refused |
| vector adapter | positive | A 30° ball valve is reported as classified ball, in valid format |
| merge | unit | Joined collinear and reversed pieces are merged; gapped and cornered pieces are not |
| split strokes | positive | Gate and ball drawn with split strokes are classified |
| scoring | unit | Hand-built case: correct, wrong, ambiguous, missed, actuated false accept, extra detection; precision 0.25 |
| benchmark floors | regression guard | 288/288 rotation, 80/80 random, 32/32 primitives, 0 wrong, 0 false accepts, recall ≥ 0.92 |
| external prediction file | positive | Scored identically to the in-process recognizer |

`python -m unittest discover -s tests` gives **Ran 122 tests in 701 s, OK**: 114 earlier tests plus 8 P2F tests. All P2A real-drawing ground-truth tests pass with the collinear merge enabled.

## 7. Limitations

- The benchmark uses the legend's own geometry. Real CAD block variants (e.g. the compact blocks on PSO-3005) are
  represented only through the aspect and scale factors. A real-drawing benchmark needs more annotated customer
  drawings.
- One seed is reported. The generator is deterministic per seed; other seeds change positions and random angles.
- OCR, association and validation are not part of this benchmark (recognition only).
