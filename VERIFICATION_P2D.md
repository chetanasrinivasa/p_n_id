# Phase P2D: layer-preserving vector replacement, verification report

Internal PoC, DEMO ONLY. The run was on 2026-12-17 with Python 3.12.3, PyMuPDF 1.26.7 and Tesseract 5.3.4. Everything ran on the local machine; no external services were used.

> **Only one representative P&ID (PSO-3005) is available.** All results are from that one drawing and its 35
> butterfly/ball instances. They show how the editing method behaves on this drawing's structure (Autodesk
> Intelligent P&ID export). They do not establish that it works on other drawings.

## 1. Summary

The graphical overlay painted a white box and a ball over the butterfly and left the butterfly's vectors underneath.
Vector replacement edits the PDF content stream instead:
- it removes exactly the valve's own path objects;
- it writes the replacement symbol at the same position in the same stream;
- the replacement therefore lands in the same optional-content group (OCG) object, with the same transformation
  and stroke state.

The revised copy is saved only after an independent verification of the saved file. Every failure raises an error,
and no file is written. There is no fallback to the overlay. In the app, the overlay remains selectable only as an
explicitly labelled baseline demo option.

| Acceptance item | Result |
|---|---|
| Valve 4300 true vector replacement through the approval path | **Pass**: 21/21 independent checks on the saved file |
| Exact source paths removed; original geometry absent | **Pass**: 9 paths removed, none present again, no residual fill |
| Replacement in the exact same OCG *object* | **Pass**: OCG object 110 (`I15P FITTINGS`) via `/oc5`, before and after |
| Orientation, size, ports and stroke properties preserved | **Pass**: max deviation 0.0001 pt; ports identical; `4 w 1 J 1 j`, same colour |
| Unrelated geometry, text, layers, pipelines and shared resources unchanged | **Pass**: 22,082 paths in order, 1,251 objects byte-identical, 152 pipe paths, 49 words + 1,202 SHX annotations |
| Layer visibility | **Pass**: fittings OFF gives 0 differing pixels in the region; fittings ON shows the replacement |
| Independent re-recognition (vector) | **Pass**: butterfly 0.80 becomes ball 0.90; all 252 other candidates unchanged |
| Independent re-recognition (rendered image) | **Pass**: original renders as butterfly, revised as ball (1.00) |
| All 35 butterfly/ball symbols attempted | **32 verified, 3 refused, 0 failed** |
| 4071 verification failure | **Root cause found (verification over-strict); fixed, see section 6** |
| Unsafe replacements blocked | **Pass**: 3 valves drawn into equipment refused with reasons and images |
| Sequential replacements in one PDF | **Pass**: 3 steps, 21/21 each, earlier replacements intact |
| Original input unchanged; no misleading output on failure | **Pass**: SHA-256 checked; failures write nothing; no overlay fallback |
| Overlay | Kept only as the explicitly labelled baseline demo option |
| Regression suite | **57/57 pass** (43 existing P1/P2A + 14 P2D) |

Generated evidence (images, JSON) is written to `evaluation/results/p2d/` and
`evaluation/results/replacement_results.json`. **It is derived from the customer drawing and is not committed.**
Regenerate it with `python -m evaluation.p2d_evidence` and `python -m evaluation.replacement_eval`.

## 2. Architecture

```
replacement/
  contentstream.py   lexer + interpreter for page content streams (no PDF library edits)
  vector_replace.py  symbol path selection, replacement geometry, byte-span stream edit
  apply.py           approval guards, edit, stamp, save to temp, independent verification, rename
evaluation/
  replacement_eval.py  replace every classified butterfly/ball on PSO-3005 and verify each
  p2d_evidence.py      images, layer on/off renders, recognition before/after, refused cases, sequential edits
```

### 2.1 Why not redaction or overlay

- **Rectangle redaction** (`apply_redactions`) removes or clips every object that intersects the rectangle, and can
  re-encode content. Pipe ends, tag text and neighbouring fittings touch a valve's bounding box, which is what
  caused the earlier unintended rendering changes.
- **The overlay** keeps the old vectors, so vector consumers, layer toggling and search still see a butterfly.
- **Targeted editing** removes only path objects proven to belong to the symbol and touches no other byte of the
  page content.

### 2.2 How the drawing is structured (PSO-3005)

- There are no Form XObjects. All geometry is inline in 5 page content streams, each referenced once.
- Each layer's content is wrapped in `/OC /ocN BDC … EMC`, where `/ocN` resolves through the page's `/Properties`
  to an OCG object. For example, `/oc5` resolves to object 110, `I15P FITTINGS`.
- User space is scaled by `0.12 0 0 0.12 0 0 cm`.
- Valve 4300 is 9 consecutive path objects in `/oc5`:
  - 2 end bars and 1 diagonal, stroked `S` (`4 w 1 J 1 j`);
  - 6 filled disc facets `b`, each inside its own `q 0 j 10 M 0 w … Q` wrapper.
- The 1,202 annotations are invisible "AutoCAD SHX Text" search helpers with no appearance streams.
- PyMuPDF's `get_drawings()` reports no layer for about 8,250 paths that really belong to `99FORMATO`. Its layer
  attribution is lost when a marked-content block spans `q/Q`. We verified this by hiding the layer: 40 of 40
  sampled paths disappeared. The interpreter in `contentstream.py` tracks marked content itself and is used for
  every layer decision in P2D.

### 2.3 Steps

1. **Interpretation** (`contentstream.page_paths`). Content is tokenized with byte offsets (strings, hex strings and
   inline images are kept opaque). It is then interpreted across all page streams as one logical stream. The
   interpreter tracks `q/Q`, `cm`, line width/cap/join/dash, colour spaces and colours, `gs`, and `BDC/BMC/EMC`.

   Each painted path is recorded with:
   - its stream index and byte span;
   - its paint operator and clip flag;
   - its exact page-space items, including Bézier control points;
   - its CTM, graphics state and innermost `/OC` property.

   Path count and order match PyMuPDF (22,081 painted paths on PSO-3005).
2. **Selection** (`vector_replace.select_symbol`). Candidate paths are the non-text paths lying entirely inside the
   symbol envelope: the canonical frame from recognition, ±0.54 of port spacing / end length. Selection is refused if:
   - a path from another object crosses the body interior (Liang–Barsky test against |x|,|y| < 0.45);
   - the selected paths span more than one content stream;
   - they belong to more than one `/OC`, or to none.
3. **Selection proof** (`check_selection`). The selected paths plus their surroundings must classify as the recognised
   type. The surroundings without the selection must not classify as any valve. For 4300 the results are butterfly
   and unknown respectively.
4. **Replacement geometry** (`replacement_paths`). If the target's port-spacing/end-length ratio is within 5 % of the
   legend symbol's, the source is the legend symbol from PSO-0100. Otherwise it is the drawing's own cleanly
   isolated, classified block of the target type with matching proportions (same orientation preferred). Geometry is
   never stretched to fit. The source paths are mapped through source frame → canonical → target frame. This affine
   map preserves the centre, axis, port spacing and end length, and so the ports. Bézier control points map exactly.
5. **Shared resources** (`_private_stream`). If the content stream is referenced more than once, it is copied to a new
   object and only this page's `/Contents` entry is pointed at the copy. This is tested with a synthetic two-page
   PDF; PSO-3005 has no shared streams.
6. **Stream edit** (`edit_document`). The selected byte spans are cut, together with any `q … Q` wrapper that held
   nothing but their state. The replacement is written at the position of the first stroked path, so it inherits
   the same marked-content block, CTM and colour.

   The replacement is emitted as `q <w J j of the removed strokes> … Q`:
   - coordinates are converted into that position's user space;
   - fill paths keep the source block's fill state (`0 w`, `0 j`).
7. **Save and verify** (`apply.apply_vector`). The edit is made on an in-memory copy of the input bytes. The DEMO
   ONLY stamp and metadata are added, unless an earlier vector-replacement copy already carries the stamp. The copy
   is saved to `*.pending.pdf` with `garbage=0`, so object numbers stay stable. It is then re-opened from disk and
   verified (section 3). Only a fully passing file is renamed to the output name.

## 3. Verification performed on every saved copy

| Check | What it proves |
|---|---|
| Original drawing SHA-256 unchanged | input is never written |
| Separate file; page count/size | no in-place edit |
| OCGs identical (names, objects, default state) | layer structure untouched |
| Annotations identical | SHX text helpers untouched |
| No other PDF object modified (byte-for-byte, 1,251 objects) | fonts, ExtGState, OCGs, other content streams, shared resources untouched; only the edited stream, the page dictionary (stamp) and document info change |
| All other paths identical and in the same drawing order | every unrelated path keeps geometry, layer, stroke/fill state and z-order |
| Pipeline segments and endpoints unchanged | I09/I10/I17 paths identical |
| Text unchanged (page text and SHX annotations) apart from the stamp | tags and labels untouched |
| Original geometry absent | none of the removed paths' geometry is present again; no fill remains in the envelope (for a hollow target) |
| Same OCG **object** | removed and inserted paths resolve to the same OCG object number (110), not just the same name |
| Same layer and stroke properties | inserted strokes have the removed strokes' `w`, `J`, `j`, colour and colour space |
| Geometry at the symbol frame | inserted control points within 0.02 pt of the planned geometry |
| Re-recognised from vectors | `recognition.pipeline.detect` on the saved copy classifies the new type at the location |
| Ports unchanged | port coordinates within 0.05 pt and the same connection state as the original |
| Valve tag still read identically | OCR of the tag before = after |
| All other recognised symbols unchanged | the other 252 candidates are identical in type, status and bbox |
| No rendered change outside the envelope and stamp | 2× render diff |
| Layer visibility | with the fittings layer hidden, original and revised render identically (stamp excepted); a control confirms hiding the layer removes the original symbol |
| Raster re-recognition | the rendered region classifies as the new type from pixels only. A control is required: if the original does not render as its own type at that location, the result is reported INCONCLUSIVE and not counted |

## 4. Valve 4300 through the full approval path

Run with `apply_vector`, the same path the workbench uses. Evidence: `evaluation/results/p2d/p2d_evidence.json`.

**Edit:**
- 9 path objects removed (3 stroked, 6 filled disc facets) from content stream object 1091.
- 3 inserted, taken from the PSO-0100 legend ball.
- Layer `I15P FITTINGS` through `/oc5`, OCG object 110 before and after.
- Stroke `4 w 1 J 1 j`, colour black (`0 0 0 RG`). The stream was not shared, so no copy was needed.

**Independent checks:** all 21 pass. The 4300-specific detail:
- **Original geometry absent:** none of the 9 removed geometries is present again, and no fill remains in the envelope.
- **Same OCG object:** removed and inserted paths both resolve to OCG object 110.
- **Everything else unchanged:**
  - 22,082 of 22,091 original paths are identical, in the same order;
  - the 152 pipeline paths are unchanged;
  - 49 page words and 1,202 SHX annotations are unchanged;
  - 1,251 PDF objects compared byte-for-byte; only content stream 1091, the page dictionary (stamp) and the document info differ.
- **Ports:** (334.08, 535.18) and (351.12, 535.18), both connected before and after.
- **Rendering:** changed pixels appear only inside the symbol envelope and the stamp. The raster check reads the original as butterfly and the revised copy as ball.

**Independent vector recognition of the saved copy** (`recognition.pipeline.detect`, no shared state):

| at (342.6, 535.2) | type | status | score | source layers | ports |
|---|---|---|---|---|---|
| original | butterfly | classified | 0.80 | I09PRIMARY LINE, I15P FITTINGS | both connected |
| revised | **ball** | classified | 0.90 | I09PRIMARY LINE, I15P FITTINGS | both connected, same coordinates |

- Whole-drawing counts change from butterfly 12 / ball 30 to butterfly 11 / ball 31.
- The only differences across all 253 candidates are the two rows above.
- The revised copy is detected as `layered_vector`. Its keywords mark it as a vector-replacement DEMO copy. Overlay
  outputs are still refused for vector recognition.

**Layer visibility** (`layer_visibility_4300.png`, `layer_on_region_A_revised.png`,
`layer_off_region_A_revised.png`):
- With fittings ON, the original shows the butterfly and the revised copy the ball (1,592 differing pixels in the
  crop).
- With fittings OFF, both show only pipes, tag and note, with 0 differing pixels. The replacement therefore toggles
  with the layer exactly as the original symbol did.
- The full-page check, with the fittings layer hidden, finds no difference outside the stamp.

Before/after images: `before_after_4300.png`, `before_after_4303.png` (vertical, legend source),
`before_after_4307.png` (compact, drawing-block source), `before_after_4301.png` (vertical compact) and
`before_after_4071.png`.

## 5. All 35 replacement attempts

`python -m evaluation.replacement_eval` replaces every classified butterfly with a ball, and every classified ball with
a butterfly, on PSO-3005. Each saved copy is verified with the same checks. The DEMO stamp check is excluded because
the evaluation doesn't stamp, and the tag check is skipped for untagged valves.
Results: `evaluation/results/replacement_results.json`.

**Result: 32 verified, 3 refused, 0 failed verification.**
- 9 butterfly → ball and 23 ball → butterfly were verified.
- Replacement sources: 9 from the PSO-0100 legend, 23 from a matching block in the same drawing. Compact symbols
  (ratio about 2.0) are not legend-shaped, so the legend is never stretched to fit them.
- Every verified copy passed all applicable checks: original absent, same OCG object, no other path, text, pipeline
  or object changed, re-recognised as the target type, ports unchanged, other symbols unchanged, rendered and
  layer-off diffs confined to the envelope.
- Path counts differ by source. Compact butterflies in this drawing are drawn as 34 path objects, and a drawing-block
  donor copies exactly the paths of its block.
- Mean time per symbol: 41 s.

| # | From → to | Centre | Orientation | Tag | Outcome | Replacement source | Removed / inserted paths |
|---|---|---|---|---|---|---|---|
| 1 | ball → butterfly | (1347.8, 247.3) | horizontal | – | verified | block at (715.3, 613.8) | 3 / 34 |
| 2 | butterfly → ball | (342.6, 535.2) | horizontal | 4300 | verified | legend | 9 / 3 |
| 3 | butterfly → ball | (549.4, 535.2) | horizontal | 4302 | verified | legend | 9 / 3 |
| 4 | butterfly → ball | (772.8, 535.2) | horizontal | 4305 | verified | legend | 9 / 3 |
| 5 | ball → butterfly | (838.9, 556.7) | vertical | 4306 | verified | block at (715.3, 613.8) | 3 / 34 |
| 6 | ball → butterfly | (375.1, 562.7) | vertical | 4301 | verified | block at (1227.7, 1300.2) | 3 / 34 |
| 7 | ball → butterfly | (581.5, 562.6) | vertical | 4303 | verified | legend | 3 / 9 |
| 8 | ball → butterfly | (724.1, 563.2) | vertical | 4304 | verified | legend | 3 / 9 |
| 9 | butterfly → ball | (715.3, 613.8) | horizontal | 4307 | verified | block at (1347.8, 247.3) | 34 / 3 |
| 10 | ball → butterfly | (1051.3, 786.0) | vertical | 0217 | verified | block at (715.3, 613.8) | 3 / 34 |
| 11 | ball → butterfly | (1320.5, 815.1) | horizontal | 4071 | verified | legend | 3 / 9 |
| 12 | ball → butterfly | (1196.9, 819.3) | horizontal | – | refused | – | – / – |
| 13 | ball → butterfly | (1197.5, 884.7) | horizontal | 4070 | refused | – | – / – |
| 14 | ball → butterfly | (1319.9, 884.7) | horizontal | – | refused | – | – / – |
| 15 | butterfly → ball | (526.7, 1183.0) | horizontal | 4081 | verified | legend | 9 / 3 |
| 16 | butterfly → ball | (749.9, 1183.0) | horizontal | 4078 | verified | legend | 9 / 3 |
| 17 | butterfly → ball | (1037.0, 1183.0) | horizontal | – | verified | legend | 9 / 3 |
| 18 | ball → butterfly | (577.7, 1210.2) | vertical | 4080 | verified | block at (715.3, 613.8) | 3 / 34 |
| 19 | ball → butterfly | (709.7, 1210.2) | vertical | 4079 | verified | block at (715.3, 613.8) | 3 / 34 |
| 20 | ball → butterfly | (1317.7, 1214.9) | vertical | 1179 | verified | block at (715.3, 613.8) | 3 / 34 |
| 21 | butterfly → ball | (649.9, 1253.1) | horizontal | 4082 | verified | block at (1347.8, 247.3) | 34 / 3 |
| 22 | ball → butterfly | (1317.7, 1253.1) | vertical | 1180 | verified | block at (715.3, 613.8) | 3 / 34 |
| 23 | ball → butterfly | (953.6, 1271.9) | vertical | – | verified | block at (715.3, 613.8) | 3 / 34 |
| 24 | ball → butterfly | (1202.7, 1283.1) | vertical | – | verified | block at (715.3, 613.8) | 3 / 34 |
| 25 | butterfly → ball | (871.4, 1289.0) | horizontal | 4088 | verified | block at (1347.8, 247.3) | 34 / 3 |
| 26 | butterfly → ball | (1227.7, 1300.2) | horizontal | – | verified | block at (1347.8, 247.3) | 34 / 3 |
| 27 | ball → butterfly | (969.5, 1320.2) | vertical | 4086 | verified | block at (715.3, 613.8) | 3 / 34 |
| 28 | ball → butterfly | (1193.8, 1327.1) | vertical | 4084 | verified | block at (1227.7, 1300.2) | 3 / 34 |
| 29 | ball → butterfly | (953.6, 1427.4) | vertical | – | verified | block at (715.3, 613.8) | 3 / 34 |
| 30 | ball → butterfly | (1202.7, 1438.7) | vertical | – | verified | block at (715.3, 613.8) | 3 / 34 |
| 31 | butterfly → ball | (871.4, 1444.5) | horizontal | 4094 | verified | block at (1347.8, 247.3) | 34 / 3 |
| 32 | butterfly → ball | (1224.7, 1455.7) | horizontal | 4089 | verified | block at (1347.8, 247.3) | 35 / 3 |
| 33 | ball → butterfly | (974.5, 1472.4) | vertical | – | verified | block at (715.3, 613.8) | 3 / 34 |
| 34 | ball → butterfly | (1193.8, 1479.9) | vertical | – | verified | block at (1227.7, 1300.2) | 3 / 34 |
| 35 | ball → butterfly | (711.1, 1503.4) | vertical | – | verified | block at (715.3, 613.8) | 3 / 34 |

Before the verification fixes in section 6, the previous run gave 31 verified, 3 refused and 1 failed (4071). The
replacement code did not change between the runs; only the two verification checks described in section 6 did.

## 6. Valve 4071: root cause of the earlier verification failure

- **What happened:** the first run reported two failed checks for ball → butterfly at 4071: "ports unchanged and
  connected" and "rendered region re-recognised as butterfly". No file was written.
- **Root cause, in the verification and not in the replacement:**
  1. **Ports.** The check required *both* ports to be connected after replacement. 4071 is mounted directly on
     equipment: its left port abuts the hatched equipment wall, with no pipe. The original is detected with left port
     open and right port connected, and the revised copy has exactly the same state. The check now requires the port
     positions **and connection state to be unchanged**. For every case that passed before, both states were already
     "connected", so their outcome is unchanged.
  2. **Raster check.** The raster classifier returns *unknown for the original ball* at this location: the axis outside
     the left port is equipment, not pipe, so its raster port test fails. A check without a control gave a false
     negative here. It now runs a control first. If the original is not recognised from its rendering, the raster
     result is reported **INCONCLUSIVE and not counted**. Vector re-recognition, the rendered diff and the layer check
     still apply. For all other verified cases the control passes, so their outcome is unchanged.
- **The edit itself was correct:**
  - removed 3 paths and inserted 9 (legend butterfly);
  - same OCG object;
  - all other paths, text and pipes unchanged;
  - vector re-recognition gives butterfly (classified);
  - tag reads 4071 before and after;
  - rendered differences only inside the envelope.

  Visually (`before_after_4071.png`), the butterfly's end bars land on the equipment edges exactly where the ball's
  did.

## 7. The three refused replacements

Tags were not OCR-read in the evidence run; the labels are read from the images. All three were refused **before** any file was written, and none fell back to the overlay. In the images, blue is
I15P FITTINGS paths inside the envelope and red is other-layer geometry inside or crossing it.

| Symbol | Reason | Geometry | Evidence |
|---|---|---|---|
| Ball labelled 4069 in the drawing, (1196.9, 819.3) | 4 I05EQUIPOS paths cross the body (in envelope: 3 fittings, 7 equipment) | an equipment outline (vertical edge and nozzle line) runs through the right half of the ball | `refused_1197_819.png` |
| Ball labelled 4070 in the drawing, (1197.5, 884.7) | symbol envelope contains paths of two layers (I05EQUIPOS + I15P FITTINGS) | 8 I05EQUIPOS paths (equipment nozzle) lie entirely inside the valve envelope at the right port, besides the 3 fittings paths | `refused_1197_885.png` |
| Ball at (1319.9, 884.7) | same as above | same nozzle geometry at the right port | `refused_1320_885.png` |

In all three cases the valve is drawn into a piece of equipment. Removing "everything inside the envelope" would
delete equipment geometry. Keeping only the fittings paths would leave equipment lines crossing the new symbol. The
PoC does not guess which outcome an engineer wants, so it refuses and gives the reason.

## 8. Sequential replacements in one PDF

The sequence 4300 → 4302 → 4307 was run, each step applied to the previous step's saved copy (`sequential_final.png`):

| Step | Valve | Input | Output | Source | Stamp | Checks |
|---|---|---|---|---|---|---|
| 1 | 4300 | original `d3fd8106…` | `fb2c1d31…` | legend | added | 21/21 |
| 2 | 4302 | step 1 | `ac8f5353…` | legend | kept (not re-stamped) | 21/21 |
| 3 | 4307 (compact) | step 2 | `7a9bd4e6…` | drawing block | kept | 21/21 |

- In the final copy, all three are re-recognised as ball (classified), with ports connected.
- Step 1's replacement geometry is identical in the final file.
- Each step's "all other paths identical" check covers the earlier replacements.
- The original input is unchanged after all operations, and the earlier copies are unchanged when used as inputs.

## 9. Original input and failed operations

- The input SHA-256 is checked before and after every operation. It was unchanged after the 35-symbol evaluation,
  the evidence run and the sequential run.
- The edit is made on an in-memory copy, and saved to `*.pending.pdf`. That file is removed whenever verification
  fails, and renamed only after every check passes.
- Tests force a verification failure, and check that no file is produced and that `engine.draw_ball_overlay` is never
  called.
- In the workbench, a refusal is shown as "Vector replacement not applied (no overlay fallback): <reason>". No
  decision is recorded and no output exists.

## 10. Workbench

- **Correction method:** the sidebar offers two choices:
  - "Vector replacement in layer (P2D)";
  - "Baseline demo only: graphical overlay (not a true replacement)".
- The overlay stays the default for tomorrow's demo stability. It is never used automatically.
- **Vector mode:**
  - the preview is an unsaved in-memory vector edit;
  - approval runs `apply_vector`;
  - the integrity panel lists all verification checks;
  - the change log records the method, the removed and inserted paths, the OCG and the replacement source.
- The choice is locked once a decision is recorded.

## 11. Regression tests

`python -m unittest discover -s tests` (2026-12-17): **Ran 57 tests in 410 s — OK**.

| File | Tests | Scope |
|---|---|---|
| tests/test_workbench.py | 20 | P1 workbench (unchanged, all pass) |
| tests/test_recognition.py | 23 | P2A generalized recognition (unchanged, all pass) |
| tests/test_replacement.py | 14 | P2D: tokenizer, interpreter vs drawing, 4300 apply (all checks), revised PDF reprocessed, sequential 4300 → 4302, overlay outputs refused, forced verification failure writes nothing and calls no overlay, inseparable symbol refused, compact symbol needs drawing donor, shared content stream copied, workbench overlay default + vector approval, workbench refusal surfaces with no output |

All 43 existing P1 and P2A tests pass. None were changed or removed.

## 12. Known limitations

1. One drawing. The structure assumptions (inline content, one stream per symbol, marked-content layers, no Form
   XObjects) hold for PSO-3005. A symbol inside a Form XObject would not be found by the interpreter, and would be
   refused as "no vector paths inside the envelope". Supporting it needs per-instance XObject cloning.
2. Replacement geometry comes from the legend, or from a block of the same proportions found in the same drawing. If
   neither exists, the replacement is refused. Picking a drawing block depends on that block being correctly
   classified; its location is recorded as provenance. Vertical butterflies have no same-orientation block in this
   drawing, so a horizontal block is rotated. The diagonal's handedness for vertical butterflies follows that rotation,
   and Tenova's convention should be confirmed.
3. Valves drawn into equipment (shared envelope or crossing geometry) are refused, not edited.
4. The valve identification code (e.g. `AF5316`, a butterfly code) and tag text are unchanged. Only the symbol is
   replaced; the code mismatch needs a data or CAD change.
5. The edited content stream is re-compressed and the page dictionary gains the stamp font and content. All other
   objects are byte-identical. Incremental save is not used.
6. One-page drawings only, as in the overlay baseline.
7. Approval takes about 35–40 s (fresh re-detection of original and revised copy, 4 full-page renders). Acceptable for
   a reviewed one-off correction; not optimised.
8. The raster re-recognition can be inconclusive next to equipment (section 6). Vector re-recognition is the primary
   evidence.
