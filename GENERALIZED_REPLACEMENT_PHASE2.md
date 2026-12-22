# Generalized valve replacement: Phase 2 controlled individual replacement tests

**Date:** 22 December 2026.
**Status:** Phase 2 complete, including the native geometry extension (§5A) and the provisional Phase 3 decisions (§9A). This report and the Codex handover (`CODEX_PHASE2_HANDOVER.md`) are documentation-only commits on the verification branch; nothing is merged or pushed. Production correction stays disabled. **C-01 stays CRITICAL and open.** Phase 3 has not started.

| Item | Value |
|---|---|
| Code baseline | `ea08af5` (branch `implementation/generalized-valve-phase1`). It contains bc2fe41, d773e8b, the D-1 raster fix d7448c8 (tag `p4-controlled-4300-verified`) and the C4300-R1 continuous check 69ce510 |
| Verification branch / worktree | `verification/generalized-valve-phase2`, worktree `local_evidence/generalized_replacement_phase2_20261222/worktree`. Documentation-only commits on top of `ea08af5`: `8e0be87` (this report), `978d05f` (§5A), `fafef26` (§9A decisions and status correction), `0c7e690` (Codex handover), then a final commit recording these hashes. Phase 3 implementation is on a separate branch (`implementation/generalized-valve-phase3`) |
| Who did what | **Codex** ran the five controlled replacements, its own independent audit, the visuals and a first draft of this report. It ran out of usage while reviewing the rendered PDF version of that draft. **Claude** recovered the checkpoint, ran a second independent verification with separate code, and completed this report. Codex's draft is kept unchanged as `codex_draft/GENERALIZED_REPLACEMENT_PHASE2.codex_draft.md` (SHA-256 `7956720d…`) |

---

## 1. Executive summary

All four requested replacements ran to completion on fresh copies of the original drawing. Each one passed all 24 existing backend checks (23 mandatory, 1 advisory). Two independent audits, written separately by Codex and by Claude, agree on these points:

- **Only the intended valve geometry was removed.** The removed paths are exactly the source symbol's own paths: 9 for a butterfly, 3 for a ball. They are one contiguous block in the "I15P FITTINGS" layer, and no symbol ink remains inside the old symbol's outline.
- **Nothing else changed.**
  - All other 22,072–22,078 native paths are identical and in the same order.
  - All 152 pipeline-layer paths are unchanged.
  - All 19 layers, all 1,202 annotations and all 49 original words survive.
  - The connection ports did not move.
  - There are no changed pixels outside the symbol and the DEMO ONLY stamp.
  - The saved PDF reopens without repair.
- **The inserted symbol keeps the legend's proportions in only one of the four cases.**

| Valve | Change | Backend (24 checks) | Independent preservation checks | Legend proportions | **Classification** |
|---|---|---|---|---|---|
| 4081 | butterfly → ball | ACCEPTED | PASS | **FAIL**: 1.78 % anisotropy | **Not qualified**: distorted symbol |
| 4303 | ball → butterfly | ACCEPTED | PASS | **PASS**: uniform within PDF encoding precision | **Geometrically verified** (controlled simulation only) |
| 4304 | ball → gate | ACCEPTED | PASS | **FAIL**: 0.35 % anisotropy | **Not qualified**: distorted symbol |
| 4305 | butterfly → globe | ACCEPTED | PASS | **FAIL**: 0.71 % anisotropy | **Not qualified**: distorted symbol |
| 4300 (reference) | butterfly → ball | ACCEPTED | PASS; identical to the frozen artifact | **FAIL**: 0.71 % anisotropy, already present in the frozen artifact | **Reference reproduced; not proportion-qualified** |

**Root cause (exact, confirmed from code and from the drawing's dimensions).** The engine maps the legend symbol into the old symbol's frame with **two independent scale factors**:
- the old symbol's port spacing sets the scale along the pipe;
- the old symbol's end-stroke length sets the scale across the pipe.

It accepts this whenever the two width-to-height ratios differ by no more than 5 %. In this project the legend and drawing symbols differ by exactly one 0.12 pt CAD grid step:
- the legend draws ball, globe and gate 141 grid units long, while every drawing valve and the legend butterfly are 142;
- gate end strokes are 94 units, while the others are 95;
- valve 4081 has 94-unit end strokes.

Those one-unit differences become non-uniform scaling. The measured anisotropy of every case equals the value predicted from these dimensions alone (§4).

**How large is the distortion?** Small. The largest deviation from a correctly proportioned symbol is about 0.2 pt (0.07 mm, 4081), invisible at normal viewing. But it is a real, systematic distortion that no existing check detects. No engineering tolerance for distortion has been specified, so these outputs are **not** approved. 4303 is the only distortion-free case. For the three distorted ones the root cause is fully explained, and the correction is an architectural change, not a tolerance change (§8).

**Native geometry across all 36 classified valves (§5A, added after the first commit of this report).** The same conventions hold everywhere:
- every valve body is on `I15P FITTINGS`;
- every connected pipe ends exactly on the valve's end-stroke line and never continues underneath;
- the gap between facing pipe ends always equals the port spacing;
- port spacing is always 141 or 142 grid units, and end-stroke length is always 94/95 units (standard) or 70/71 units (compact).

The rounding pattern is consistent with one nominal footprint per symbol rounded to the drawing's 0.12 pt grid, but that cause is inferred, not proven.

Simulating the proposed uniform, port-anchored placement for all 108 instance/target pairs gives:
- zero anisotropy, with every port in its exact position;
- no pipeline change in any pair;
- a scale factor that only ever differs from 1 by one grid unit (141/142, 1 or 142/141);
- no new contact with other drawing content in any standard-size case, except the four valves at tower walls (already refused at source).

Compact sources would grow by about 1.4 pt per side. That is a change of symbol size class and needs its own decision.

The backend accepting a replacement is not the same as it being correct. Three of the four outputs that passed every backend check are distorted. **No output in this study is an engineering release, and no engineer has approved any template.** All approvals were simulated in memory.

---

## 2. Checkpoint recovery: what Codex completed and what was missing

| Step | State found | Evidence |
|---|---|---|
| Fresh source copies (one per case) | Complete. All five hash to the original `d3fd8106…eef41`. The original input is unchanged | `*/original_PSO3005.pdf` |
| Hand-inspected source/legend path fixtures | Complete | `prepare_reference.py`, `independent_path_reference.json`, `independent_source_path_ledger.csv` |
| Five controlled replacements (individual, not batch) | Complete. All APPLIED, 151–164 s each, no exceptions, no overrides | `run_phase2.py`, `phase2_runs.log/json`, per-case `run_result.json`, `transaction.json`, `backend_verification.json`, `backend_revalidation.json` |
| Codex's independent audit of saved PDFs | Complete for all five. The first run covered four cases; `independent_audit_final.log` re-ran 4304 and added 4305 | `audit_saved.py`, `independent_results.json`, per-case `independent_audit.json` |
| Visual evidence | Complete (5 cases) | per-case `before_after_1920x1080.png`, `ownership_1920x1080.png`, `before/after_I15P_FITTINGS.png`, `source_path_overlay.svg` |
| Fresh 4300 vs frozen reference | Complete | `4300_regression_comparison.json` |
| Per-case reports, results table, draft report, PDF report | Complete as drafts | per-case `VERIFICATION_REPORT.md`, `PHASE2_REPLACEMENT_RESULTS.csv`, `PHASE2_RESULTS.json`, `codex_draft/` |
| Review of the rendered PDF report | **Interrupted.** Two page renders exist in `tmp/pdfs/report_review/` | Codex's usage ended here |
| Second independent verification and final report | **Missing; completed now** | `completion/` (§3), this report |

None of the replacements were re-run. Codex's evidence is complete and reproducible, and re-running would only produce new trailer IDs. All Codex files are untouched; the only additions are `completion/`, `codex_draft/` and this report, which replaces Codex's draft at the same path.

---

## 3. How the results were verified independently

There are three layers of evidence, deliberately built from different code.

| Layer | Written by | Method |
|---|---|---|
| Backend (24 checks) | TENOVA engine | Its own ownership manifest, content-stream parser, re-recognition, raster checks |
| Audit 1 | Codex (`audit_saved.py`) | Hand-inspected path fixtures; the repository's content-stream parser (double precision); affine and uniform fits against legend paths; re-recognition and association re-extraction with repository code |
| Audit 2 | Claude (`completion/verify_independent.py`) | **Imports no repository code.** Removed and inserted paths found automatically by aligning the original and saved vector sequences (PyMuPDF `get_drawings` + difflib), with no fixture indices. Every PDF object and stream compared byte for byte. Layer membership resolved from the raw content-stream bytes. Proportions measured two ways and predicted from dimensions alone. A new collision check (Shapely). Full-page raster difference at 2 px/pt |

**Agreement between the audits:**
- Audit 2's automatically found removed paths are **identical, index for index, to Codex's hand-inspected fixtures** in all five cases.
- Every count matches.
- Anisotropy values agree to within 0.0015 percentage points. The small difference comes from PyMuPDF's single-precision coordinates (about 1e-4 pt at this page size); Codex's double-precision figures are the primary values below.

Command to reproduce Audit 2 (read-only, about 2½ minutes):

```bash
cd local_evidence/generalized_replacement_phase2_20261222/completion
env -u TENOVA_LIVE_CORRECTION -u TENOVA_OWNERSHIP_STORE PYTHONDONTWRITEBYTECODE=1 \
  /home/chetana/Projects/Tenova/tenova_valve_poc/.venv/bin/python -I verify_independent.py
```

---

## 4. Per-valve verification matrix

Coordinates are page points (72 pt per inch), origin top-left, y downward. The page is 2384 × 1684 pt with rotation 0. "Orientation 90°" means a vertical valve, not a rotated page.

### 4.1 Preservation and integrity

| Check | 4081 → ball | 4303 → butterfly | 4304 → gate | 4305 → globe | 4300 → ball (ref.) |
|---|---|---|---|---|---|
| Orientation (source = target) | 0° = 0° | 90° = 90° | 90° = 90° | 0° = 0° | 0° = 0° |
| Removed paths (native index) | 9 (782–790) | 3 (2387–2389) | 3 (1303–1305) | 9 (1308–1316) | 9 (2339–2347) |
| Removed paths = hand-inspected fixture | yes | yes | yes | yes | yes |
| Inserted paths | 3 | 9 | 2 | 8 | 3 |
| Changes in the vector sequence | 1 block | 1 block | 1 block | 1 block | 1 block |
| Unrelated native paths unchanged, same order | 22,072 | 22,078 | 22,078 | 22,072 | 22,072 |
| Symbol-layer ink left inside the old outline | 0 | 0 | 0 | 0 | 0 |
| Removed and inserted layer, from content-stream bytes | `/oc5` → OCG 110 "I15P FITTINGS", both | same | same | same | same |
| Stream 1091 bytes removed → inserted (paint operators) | 805 → 403 (9 → 3) | 272 → 880 (3 → 9) | 272 → 166 (3 → 2) | 805 → 1024 (9 → 8) | 805 → 376 (9 → 3) |
| Connection port 1 / 2 (pt) | (518.16, 1183.00) / (535.20, 1183.00) | (581.46, 554.08) / (581.46, 571.12) | (724.14, 554.68) / (724.14, 571.72) | (764.28, 535.18) / (781.32, 535.18) | (334.08, 535.18) / (351.12, 535.18) |
| Largest port movement (Codex, double precision) | 0.000030 pt | 0.000069 pt | 0.000000 pt | 0.000036 pt | 0.000023 pt |
| Pipe end relative to the port, along / across the pipe, before = after | 0 / 0 pt | 0 / 0.06 pt | 0 / 0.06 pt | 0 / 0.06 pt | 0 / 0.06 pt |
| Pipeline-layer paths (I09, I10, I17) identical, same order | 152 / 152 | 152 / 152 | 152 / 152 | 152 / 152 | 152 / 152 |
| Existing line association (unchanged by the edit) | ambiguous | unresolved | unresolved | provisional | provisional |
| New contacts of inserted ink with other paths, words or annotation boxes | 0 | 0 | 0 | 0 | 0 |
| Layers (19), layer UI configs | identical | identical | identical | identical | identical |
| Annotations (1,202): type, rectangle, content, flags | identical | identical | identical | identical | identical |
| Original words (49) all present; only new text is the DEMO ONLY stamp | yes | yes | yes | yes | yes |
| Changed PDF objects | stream 1091, page 1249, Info 1254; added font 1255 and stamp streams 1256–1258 | same | same | same | same |
| Reopen: repaired / warnings / unreadable objects | no / none / 0 | no / none / 0 | no / none / 0 | no / none / 0 | no / none / 0 |
| Changed pixels at 2 px/pt: total / outside symbol and stamp | 5,210 / **0** | 5,205 / **0** | 5,031 / **0** | 5,136 / **0** | 5,179 / **0** |
| Backend checks | 24/24 PASS | 24/24 PASS | 24/24 PASS | 24/24 PASS | 24/24 PASS |

"Pipeline connectivity" here means **geometric** connectivity: the pipe paths are byte-identical, and their ends sit the same distance from the symbol ports before and after. Every pipe ends exactly on the end-stroke line (0 along the pipe). The 0.06 pt across the pipe is a half-grid offset between the pipe and the stroke midpoint, and it exists in the original drawing whenever the stroke length is an odd number of grid units (§5A.4). It is not a gap. An earlier version of this report called it a gap; that wording was wrong.

The line associations remain ambiguous, unresolved or provisional. A geometrically intact connection does not establish which engineering line the valve sits on.

### 4.2 Proportions (legend → saved geometry)

W = port spacing (end-stroke separation), H = end-stroke length; grid units of 0.12 pt in brackets.

| | 4081 → ball | 4303 → butterfly | 4304 → gate | 4305 → globe | 4300 → ball |
|---|---|---|---|---|---|
| Source W × H (pt) | 17.04 [142] × **11.28 [94]** | 17.04 [142] × 11.40 [95] | 17.04 [142] × 11.40 [95] | 17.04 [142] × 11.40 [95] | 17.04 [142] × 11.40 [95] |
| Legend target W × H (pt) | **16.92 [141]** × 11.40 [95] | 17.04 [142] × 11.40 [95] | **16.92 [141]** × **11.28 [94]** | **16.92 [141]** × 11.40 [95] | **16.92 [141]** × 11.40 [95] |
| Scale along the pipe | 1.0070946 | 0.9999932 | 1.0070922 | 1.0070924 | 1.0070946 |
| Scale across the pipe | **0.9894555** | 1.0000000 | **1.0106383** | 1.0000000 | 0.9999825 |
| **Anisotropy (Codex, double precision)** | **1.7827 %** | 0.0007 % | **0.3521 %** | **0.7092 %** | **0.7112 %** |
| Anisotropy (Claude, affine fit / end strokes) | 1.7840 / 1.7842 % | 0.0007 / 0.0009 % | 0.3519 / 0.3519 % | 0.7087 / 0.7096 % | 0.7127 / 0.7126 % |
| **Predicted from the dimensions alone** | 1.7820 % | 0.0002 % | 0.3519 % | 0.7096 % | 0.7105 % |
| Largest uniform-fit residual (pt); pass limit 0.00017 | 0.1084 | **0.0000968** | 0.0222 | 0.0417 | 0.0437 |
| Height across the pipe: actual vs uniform port-aligned | 11.28 vs 11.48 (−0.20 pt) | 11.40 vs 11.40 (0.00) | 11.40 vs 11.36 (+0.04 pt) | 11.40 vs 11.48 (−0.08 pt) | 11.40 vs 11.48 (−0.08 pt) |
| Mirror image / rotation error | none / 0° | none / 0° | none / 0° | none / 0° | none / 0° |
| **Result** | **FAIL** | **PASS** | **FAIL** | **FAIL** | **FAIL** (pre-existing) |

**Pass limit.** The engine writes coordinates rounded to 0.001 user units, and here one user unit is 0.12 pt. The resulting rounding bound is 8.5e-5 pt per point, and the uniform-fit limit is twice that (0.00017 pt). This limit measures encoding precision only; it is not an engineering allowance. Only 4303 is below it. The other residuals are 130 to 640 times larger.

**Pictures.** `completion/<case>_uniform_vs_saved_40x.png` overlays, at 40 px/pt:
- the saved symbol (blue);
- the correctly proportioned, port-aligned legend symbol (red), drawn over the saved rendering.

The offset is visible at the 4081 bowtie corners and is absent for 4303.

---

## 5. Root cause of each proportion failure

**The mechanism (code at `ea08af5`, read only, not changed):**

1. `recognition/candidates.py:49–55` (`Frame.to_canonical` / `to_page`):
   - along the pipe, coordinates are divided by the frame's `width` (port spacing);
   - across the pipe, they are divided by its `height` (end-stroke length);
   - the two axes are normalized separately.
2. `replacement/vector_replace.py:189` (`_map_paths`) maps each legend point legend frame → canonical → source frame. The result scales along the pipe by W_source / W_legend and across it by H_source / H_legend. These are equal only if the two ratios are identical.
3. `replacement/vector_replace.py:230` uses the legend symbol whenever the ratios differ by ≤ `ASPECT_TOL = 0.05` (line 51). The docstring says "geometry is never stretched to fit", but inside that 5 % band the geometry **is** stretched. Phase 1 had already shown this with a synthetic 4 % probe.
4. `replacement/apply.py:413` checks that the saved geometry equals the engine's own plan to 0.0001 pt. A faithfully saved stretched plan passes.
5. `apply.py:420` re-recognizes from vectors, normalizing both axes in the same way, so it also cannot see the stretch.

**Per case:**

| Valve | Exact cause |
|---|---|
| 4081 → ball | Two one-grid-step differences that add up. The legend ball is 141 units between ports while the source is 142, so the ball is stretched 0.71 % along the pipe. The source end strokes are 94 units (unusually short; other drawing valves are 95) while the legend ball is 95, so the ball is squeezed 1.06 % across the pipe. Net 1.78 %; the ball is 0.20 pt flatter than a correctly proportioned copy |
| 4304 → gate | Legend gate 141 × 94 units, source ball 142 × 95: stretched 0.71 % along and 1.06 % across. Net 0.35 %; the gate is 0.04 pt taller than correct |
| 4305 → globe | Legend globe 141 × 95, source butterfly 142 × 95: stretched 0.71 % along only. The globe is 0.08 pt flatter than correct |
| 4300 → ball | Same as 4305 with a ball. **This distortion is already in the frozen controlled artifact**, which was qualified in December for ownership and preservation, not proportions |
| 4303 → butterfly | Legend butterfly 142 × 95 equals the source ball's 142 × 95, so both scales are 1 and the symbol is undistorted. This passes because the dimensions happen to match, not because the engine enforces uniform scaling |

**Consequence across the 15 combinations that passed Phase 1 preflight.** This is predicted from the dimensions above; only five were executed.

| Combination | Predicted anisotropy |
|---|---|
| ball → butterfly (4303, 4304) | 0 % |
| butterfly → ball or globe (4300, 4305) | 0.71 % |
| butterfly → gate (4300, 4305) | 0.35 % |
| 4081 → ball or globe | 1.78 % |
| 4081 → gate | 0.71 % |
| ball → globe | 0.71 % |
| ball → gate | 0.35 % |

**Only 2 of the 15 combinations would come out undistorted with the current engine.**

**What did not cause anything.** No ownership, removal, layer, stream-isolation or rollback problem occurred. The source/target shared-geometry concern from Phase 1 (`apply.py:390–394`) did not trigger: the check compares whole paths, and no target path was byte-identical to a source path. It is still an open design question, not an observed defect.

## 5A. Native valve and pipeline geometry across the 36 classified valves (Phase 2 extension)

**Scope and method.** All 36 valve instances that the engine classifies (23 ball, 12 butterfly, 1 gate) were examined. The Phase 1 engine list was used **only to locate** each instance; every measurement comes from the PDF's own content-stream operands.

A separate interpreter was written for this (`completion/native_pdf.py`):
- it tracks the transformation matrix (CTM), the graphics-state stack and the `/OC BDC … EMC` layer nesting;
- it imports no repository code;
- it reproduces PyMuPDF's painted-path counts exactly (22,081 in PSO-3005, 27,606 in PSO-0100).

Layers come from the content stream, not from PyMuPDF's attribution, which is known to be wrong for part of this drawing.

**Ports** are the midpoints of the two native end strokes: the pair of parallel, equal-length segments perpendicular to the pipe axis. They are not taken from bounding boxes.

**Pipe ends** are the endpoints of any path that is not owned by the valve and that meets a port along the axis.

Script: `completion/investigate_geometry.py`. Data: `completion/geometry_investigation/geometry_investigation.json`.

### 5A.1 Check of the supplied findings

| Supplied finding | Result | Native evidence |
|---|---|---|
| 1. Valve geometry is on `I15P FITTINGS` | **Confirmed for all 36** | Every path inside each valve's end-stroke envelope is on OCG 110 "I15P FITTINGS" |
| 2. Adjoining primary pipelines are on `I09PRIMARY LINE` | **Confirmed for the horizontal primary-line valves; not true in general** | Of the 64 connected port contacts: `I09PRIMARY LINE` 30, `I17TABLAS` 14, `I19LINEA INSTRUMENTOS` 12, `I10SECONDARY LINE` 8. Vertical ball valves mostly connect to `I17TABLAS`, which also holds table/border geometry |
| 3. Pipes end at the ports rather than continuing under the valve | **Confirmed for all 32 piped instances (64 ports); nothing runs under any of the 36** | Axial offset of every pipe end from its port = 0.000 units. No collinear path of any layer runs between the ports. The four valves at tower walls (4070, 4071, p1-g055, p1-g058) have no pipe at either port; their ports touch `I05EQUIPOS` wall/nozzle geometry at right angles |
| 4. Gaps: 4300 17.04, 4302 16.92, 4305 17.04 pt | **Confirmed exactly** | 4300: pipe ends (334.08, 535.12) and (351.12, 535.12). 4302: (540.96, 535.12) and (557.88, 535.12). 4305: (764.28, 535.12) and (781.32, 535.12). In all 32 piped instances the facing pipe-end gap equals the port spacing |
| 5. Legend: ball 16.92 × 11.40, globe 16.92 × 11.40, butterfly 17.04 × 11.40, gate 16.92 × 11.40 pt | **Confirmed except the gate: 16.92 × 11.28 pt** (141 × 94 units) | Legend gate end strokes run from y 1258.84 to 1270.12 = 11.28 pt. In the legend, every symbol's adjoining pipe stubs are on `I09PRIMARY LINE` and end at the ports |

### 5A.2 Measured facts

| Fact | Evidence |
|---|---|
| Drawing unit | 21,912 of 22,081 drawing paths, and 27,520 of 27,606 legend paths, are drawn under CTM `0.12 0 0 0.12 0 0`. **One user unit = 0.12 pt = 1/600 inch** |
| Coordinates as written | Pipeline layers: 644 of 644 operands are integer units. Valve symbols: of 1,835 on-curve points, 1,690 are integer units, 145 are exact half-units, **0 are anything else**. All 232 Bézier control points (ring curves) are non-integer, as expected for circle approximations |
| Port spacing (all 36) | **only 141 or 142 units** (16.92 or 17.04 pt): 23 × 142, 13 × 141 |
| End-stroke length | standard symbols **only 94 or 95 units** (11.28 or 11.40 pt): 7 × 95, 5 × 94. Compact symbols **only 70 or 71 units** (8.40 or 8.52 pt): 20 × 71, 4 × 70 |
| Same family, different sizes | Both sizes occur within one family, for example butterfly 4300 is 142 × 95, 4302 is 141 × 95 and 4081 is 142 × 94 |
| Shape consistency | Allowing for mirroring, every instance of a family variant matches every other within **≤ 1.6 units (0.19 pt)** at every vertex. Standard butterflies ≤ 1.12, standard balls ≤ 1.12, compact balls ≤ 1.41, compact butterflies ≤ 1.58 units |
| Handedness (butterflies only; ball, gate and globe bodies are symmetric) | Standard butterflies 4300, 4081 and p1-g075 share one handedness; 4302, 4305 and 4078 are mirror images of it (stem diagonal reversed). Compact butterflies: 4307 and 4082 one way; 4088, 4094, 4089 and p1-g091 the other |
| Pipe position across the pipe (parity test) | At all 64 connected ports, without exception: when the end-stroke length is **odd** (71, 95 units) the pipe lies **exactly 0.5 unit (0.06 pt)** off the stroke midpoint; when it is **even** (70, 94) it lies **exactly on** it |
| Legend | Same unit, same lattice (of 125 on-curve points in the four legend symbols: 120 integer units, 5 exact half-units on the ball ring, 0 other), and the same two sizes (butterfly 142 × 95; ball and globe 141 × 95; gate 141 × 94). The parity rule also holds: the `I09PRIMARY LINE` stubs lie 0.06 pt off the stroke midpoint for butterfly, ball and globe (95, odd) and exactly on it for the gate (94, even) |

Representative native coordinates (page points, y down; raw user units in brackets):

| Valve | Ports | Pipe ends | Layer |
|---|---|---|---|
| 4300 | (334.08, 535.18) [2784, 9573.5]; (351.12, 535.18) [2926, 9573.5] | (334.08, 535.12); (351.12, 535.12) [y 9574] | I09PRIMARY LINE |
| 4302 | (540.96, 535.18) [4508, 9573.5]; (557.88, 535.18) [4649, 9573.5] | (540.96, 535.12); (557.88, 535.12) | I09PRIMARY LINE |
| 4305 | (764.28, 535.18) [6369, 9573.5]; (781.32, 535.18) [6511, 9573.5] | (764.28, 535.12); (781.32, 535.12) | I09PRIMARY LINE |
| 4081 | (518.16, 1183.00) [4318, 4175]; (535.20, 1183.00) [4460, 4175] | (518.16, 1183.00); (535.20, 1183.00) | I09PRIMARY LINE |
| 4303 | (581.46, 554.08) [4845.5, 9416]; (581.46, 571.12) [4845.5, 9274] | (581.52, 554.08); (581.52, 571.12) | I17TABLAS |
| 4304 | (724.14, 554.68) [6034.5, 9411]; (724.14, 571.72) [6034.5, 9269] | (724.08, 554.68); (724.08, 571.72) | I17TABLAS |

### 5A.3 Inferences: consistent with the evidence, but not proven

1. **One nominal footprint per symbol variant, rounded to the 0.12 pt grid.** Three measured facts point this way:
   - only two adjacent integer sizes ever occur;
   - shapes agree within the effect of rounding each vertex;
   - the parity rule holds without exception.

   Taking the frequencies of 142 and 141 at face value (and assuming random grid phase), the nominal sizes would be about **141.6 × 94.6 units (standard)** and **141.6 × 70.8 units (compact)**. That is about 17.00 × 11.35 pt and 17.00 × 8.50 pt, close to 6.0 × 4.0 mm and 6.0 × 3.0 mm on the A1 sheet.

   The sample is small (36 instances), and the 6 × 4 mm reading is an interpretation, not a measurement.
2. **Where the rounding happens is not determined.** The PDF shows coordinates written at 1/600 inch (0.12 pt), with occasional half-units. That is consistent with an export resolution of 600 dpi. But it could equally be CAD-side snapping of block insertion points, or a mixture. The PDF alone cannot tell these apart. The DWG source, or the Autodesk export settings, would.
3. **Mirroring is a drafting choice per instance**, not a defect.

None of these inferences is used as a rule in the recommendations. The recommendations depend only on the measured facts.

### 5A.4 Why the current implementation produces anisotropy (re-derived from the native data)

The current engine sets the target's along-pipe size from the source's port spacing, and its across-pipe size separately from the source's end-stroke length (§5).

Both source measurements come from the drawing's rounded coordinates, and so do the legend's. So whenever the source and the legend fall on different sides of a rounding boundary on one axis but not the other, the two scale factors differ by one grid unit's worth: 0.71 % (1/141) along, or 1.06 % (1/94) across. Their combinations give exactly the measured 0.35 %, 0.71 % and 1.78 %.

For the standard-size pairs the current engine accepts, the predicted anisotropies are:

| Anisotropy | Pairs |
|---|---|
| 0 % | 8 |
| 0.352 % | 6 |
| 0.709 % | 11 |
| 1.064 % | 6 |
| 1.781 % | 5 |

**So the current mapping turns rounding noise into shape distortion.**

A uniform scale fixed by the ports has no second, independent axis that rounding could disagree with. The target keeps its legend proportions and scales by at most one grid unit over the port spacing.

### 5A.5 Consequences for the architecture (detailed in §8)

- **Fixed anchors.** The source's end-stroke midpoints are reliable anchors: they coincide with the pipe ends along the pipe at every connected port, and they lie exactly on, or exactly half a unit off, the pipe line across it.
- **No pipeline change is needed for a uniform, port-anchored target.**
- **Layer handling.** Pipe-end preservation must cover all four pipe layers, not only `I09PRIMARY LINE`. `I17TABLAS` mixes pipes with table geometry, so a layer name alone must not decide what counts as a pipe.
- **Mirroring needs an explicit policy.** Today, as in the simulation, the legend's handedness is used. Where it matters (for example a butterfly stem, or a target with an actuator side), the source's handedness should be preserved or the replacement refused.
- **Valves without connected pipes are refused** (the four tower-wall valves), as is any pair with unequal end strokes.

**Visual evidence** (drawn from parsed native geometry onto new canvases; no PDF edited):
- `completion/geometry_investigation/all_36_instances_native_layers.png`, with a vector copy as `.pdf`: all 36 instances coloured by layer, with ports, pipe ends, sizes in units and offsets;
- `completion/geometry_investigation/representative_ports_and_pipes.png`: ten representative cases with coordinates;
- `completion/geometry_investigation/uniform_port_anchored_vs_current.png`: the uniform placement (green) against the current saved output (blue dashed) for 4081, 4304, 4305 and 4300. The difference is under 0.1 pt, so `completion/<case>_uniform_vs_saved_40x.png` shows it magnified.

---

## 6. Comparison with the frozen 4300 reference

| Property | Frozen artifact (`corrected_4300_ball_SIMULATED.pdf`, SHA-256 `dfa3942e…`) | Fresh replay at `ea08af5` |
|---|---|---|
| Native vectors | 22,075 | 22,075, **identical in order** (both audits) |
| PDF objects and streams | | **0 differing objects** (byte comparison of every xref) |
| Layers, annotations, words, metadata | | identical |
| File hash | `dfa3942e…` | `ab8a3248…`; only the trailer `/ID` differs |
| Proportions | 0.7127 % anisotropy | 0.7127 % anisotropy (same geometry) |

The fresh replay ran on a baseline that contains the D-1 raster fix and the C4300-R1 continuous check, and it reproduces the frozen artifact exactly. **The regression reference is stable.** It also has the same 0.71 % distortion as the new cases: the December qualification checked ownership, preservation and integrity, but did not check legend proportions. The frozen artifact and tag were not modified.

**Provisional decision (§9A, D1).** Once a proportion check is mandatory, the frozen 4300 output will **fail** it.
- The frozen reference and all its evidence are preserved unchanged; it is not overwritten or invalidated.
- A **separate**, undistorted 4300 reference will be established only after the uniform approach is implemented and independently verified.
- Historical regression references keep their original meaning. A new proportion check must report the frozen artifact's known 0.71 % rather than redefine it.

---

## 7. Limitations of the existing 24 backend checks

1. **They check the engine against its own plan.** Check "geometry placed at the symbol frame" (`apply.py:413`) compares the saved PDF with the engine's own intended geometry. It cannot detect a wrong plan, and a stretched symbol passes at 0.0001 pt.
2. **No legend-proportion check.** `ASPECT_TOL` is a planning gate, not a verification, and it allows a ratio difference of up to 5 %.
3. **Re-recognition tolerates distortion.** Both recognition checks normalize each axis separately. The 4305 globe was accepted at confidence 0.68.
4. **The raster checks only bound where changes happen.** "No rendered change outside the symbol ink" says nothing about what happens inside it.
5. **No collision check for the new symbol.** The checks verify that unrelated paths *survive*, not that the new ink avoids foreign geometry, text or annotation boxes. With today's port-aligned mapping the new symbol never extends beyond the old outline, so this has not mattered yet. It will matter as soon as a uniformly scaled symbol can be taller than the one it replaces (§8.1).
6. **The shared-geometry check works at whole-path level** (`apply.py:393`). It can miss or wrongly refuse cases where source and target share strokes but group them differently. This needs an exact, independently rebuilt expected target (Phase 1 finding 8).
7. **Templates and approvals are simulated** (for example the `butterfly-p1-g016-demo-reference` template). Passing the checks says nothing about engineering approval.
8. **Line identity is outside the checks.** Ports and pipe geometry are verified; the engineering line each valve sits on is not.

---

## 8. Proposed architecture for generalized replacement (not implemented)

### 8.1 Uniform scaling of target symbols

**Proposal:** replace the two-axis frame mapping with one **similarity transform**: uniform scale *s*, rotation, translation, no mirroring.
- It is fitted from the target symbol's two legend ports to the two source ports, so the ports stay exactly where they are, as today.
- *s* = W_source / W_legend; the height across the pipe follows as H_legend × *s*, instead of being forced to the old end-stroke length.

| Case | Uniform scale *s* | Height across: actual / uniform |
|---|---|---|
| 4081 → ball | 1.0071 | 11.28 / 11.48 pt (+0.10 pt each side) |
| 4304 → gate | 1.0071 | 11.40 / 11.36 pt (−0.02 pt each side) |
| 4305 → globe | 1.0071 | 11.40 / 11.48 pt (+0.04 pt each side) |
| 4300 → ball | 1.0071 | 11.40 / 11.48 pt (+0.04 pt each side) |
| 4303 → butterfly | 1.0000 | 11.40 / 11.40 pt (unchanged) |

- The symbol is then 0.71 % larger than the legend in both directions (at most about 0.12 pt, one grid step), which is proportion-preserving.
- **Provisional decision (§9A, D2):** for standard-size valves, a port-spacing difference of up to one grid step (0.12 pt) between source and template is accepted provisionally. It is not a universal engineering tolerance or a confirmed customer standard. Existing tolerances are unchanged at this stage.
- The 5 % `ASPECT_TOL` should then become a **refusal-only** gate. It would no longer authorize stretching.

**Evaluation across all 108 instance/target pairs** (read-only simulation, `completion/geometry_investigation/`):
- Anisotropy is 0 by construction.
- Ports are placed to 6e-14 pt or better.
- No pipeline path is touched.
- *s* takes only three values: 142/141 = 1.007092 (55 pairs), 1 (43) and 141/142 = 0.992958 (10).
- **This resolves the proportion failures of 4081, 4304, 4305 and the 4300 reference.** None of the four gets a new contact with any other path, word or SHX annotation box, and the remaining clearance to the nearest other ink is 0.62, 0.95, 0.50 and 0.50 pt.
- **Standard-size sources (36 pairs):** 24 pairs are clear. All 12 pairs with a new contact belong to the four valves against tower walls (4070, 4071, p1-g055, p1-g058). They touch the tower wall, nozzle or hatch geometry and are already refused at source.
- **Compact sources (72 pairs):** the legend has no compact geometry, so a uniform legend symbol is about 1.4–1.5 pt taller per side than the compact symbol it replaces (+34 %). 66 of 72 pairs would still have no new contact. 6 would touch text (4089 and p1-g109). The current engine refuses all 72 (the ratio differs by more than 5 %).
  - Replacing a compact symbol with a standard-size one is a change of drawing convention. **Provisional decision (§9A, D3):** compact valves are not enlarged automatically. §9A shows that no standard legend template can keep both the compact footprint and the port alignment.

### 8.2 Independent legend-based proportion verification (mandatory, fail closed)

Add a saved-output check that does not use the engine's plan:
1. Rebuild the expected target from the qualified legend (or donor) geometry and the independently measured source ports.
2. Fit it to the saved native control points.
3. Require: matching topology and paint operators; no mirroring; uniform-fit residual within the PDF encoding bound (about 0.00017 pt here, derived from the actual CTM and writer precision); *s* within the approved range.

Report anisotropy as a number. A deliberately stretched but self-consistent edit must be refused. Every existing check stays.

### 8.3 Port alignment without distortion

Ports are aligned by the similarity transform alone. In addition:
- the port count must match (two-port inline symbols only for now);
- port directions must be opposite and on the pipe axis;
- port order and stem/actuator side must be preserved, with no mirroring unless the source itself is mirrored.

Angle, three-way, four-way and other multi-port or uncertain sources are **refused** until each has its own qualified port contract.

### 8.4 Differences between source and target port spacing

Three options, in order of preference:

| Option | What happens | Pipeline change | Recommendation |
|---|---|---|---|
| **A. Uniform, port-aligned** (8.1) | The symbol scales uniformly to the existing ports | none | **Recommended.** Removes all four distortions; needs the 8.5 collision check and an approved *s* range |
| B. Same-scale donor block | Use the drawing's own instance of the target type when its port spacing matches exactly (the existing `find_donor` path, extended to prefer exact spacing over a stretched legend) | none | Useful where such a block exists; there is no globe anywhere on this drawing, so it cannot be the only mechanism |
| C. True legend size (*s* = 1), centred | The symbol keeps exact legend size; its end strokes then sit 0.06 pt inside or outside the pipe ends at each port | none, but the ports no longer coincide with the pipe ends | Not recommended: every connected pipe in the drawing ends exactly on its valve's end-stroke line (§5A), and this would break that convention at every replaced valve |

### 8.5 Collision detection and surrounding geometry

Before saving, compute the new ink (stroke outlines at actual line width, plus fills) and refuse if it touches anything the old symbol did not already touch:
- any path not owned by the source;
- any word;
- any SHX annotation box;
- any hatch or text-layer geometry.

The two port contacts are the only exemptions. Audit 2 already does this read-only and finds 0 new contacts in all five saved outputs. The §5A simulation applies the same test to the proposed uniform placements (results in 8.1). The method is ready to be turned into a production check, and every existing preservation check remains.

A clearance margin (minimum distance to other ink) should also be reported. The smallest margin among the clear standard-size placements is 0.50 pt. Whether a minimum margin is required is an engineering decision.

### 8.6 Pipeline adjustment: an option requiring separate approval

Pipeline modification is **not** proposed for Phase 3, and nothing in this study needs it: option A keeps every port exactly in place.

If it were ever approved, it would mean trimming or extending one pipe path per port by at most a grid step. That changes customer line geometry in a different layer (I09/I10/I17) and turns a symbol edit into a two-layer edit. Each of the following would need its own design and independent verification:
- the pipeline-identity guarantees ("152 pipeline paths byte-identical");
- line association;
- the hatch and text-layer layouts;
- the shared-stream and rollback rules.

**Recommendation: do not authorize it now.**

### 8.7 Independent verification of the saved PDF geometry

Make the Audit 2 approach a standing, separate verifier, run after every save and kept outside the engine's code path:
- automatic alignment of the original and saved vector sequences;
- byte comparison of every object;
- layer membership from content-stream bytes;
- the proportion fit (8.2);
- the collision check (8.5);
- a full-page raster difference;
- reopening without repair.

It must not import the engine's planning modules. A disagreement between the engine and the verifier refuses publication.

### 8.8 Fail-closed behaviour

Refuse, with the exact reason shown to the user, when any of the following applies. Never fall back to a stretched symbol or to an overlay:
- *s* is outside the approved range;
- the uniform-fit residual exceeds the encoding bound;
- the port contract is incompatible;
- a new collision is found;
- the verifier disagrees with the engine;
- a source-ownership refusal occurs (existing);
- a port has no connected pipe, or a port touches equipment, walls or other perpendicular geometry (the four tower-wall valves);
- the two end strokes are not equal in length (for example p1-g055, where one "end stroke" is a 21.24 pt equipment wall);
- the replacement would change the symbol's size class (compact source to standard-size target) without an approved rule or a qualified compact template;
- the source's handedness (butterfly stem direction) would have to be preserved but cannot be (§5A.5).

The previous head stays byte-identical. All of this already holds for today's refusals; the new reasons are additions.

---

## 9. Recommended Phase 3 sequence and acceptance criteria (for approval; not started)

| Step | Work | Acceptance |
|---|---|---|
| **3.1** | Add the independent proportion verifier (8.2) and the collision check (8.5) **first, with the current mapping unchanged** | On the five Phase 2 outputs it reports exactly: 4303 PASS; 4081, 4304, 4305 and 4300 FAIL with the anisotropies in §4.2. A synthetic stretched-but-consistent edit and a foreign-ink collision are refused. No existing test is weakened |
| **3.2** | Confirm the provisional decisions in §9A (D1–D5) after Codex review. **User / engineering decisions** | Written confirmation recorded before 3.3 |
| **3.3** | Replace the two-axis mapping with the uniform, port-aligned similarity (8.1, 8.3); `ASPECT_TOL` becomes refusal-only | Exact uniform mapping at arbitrary rotations, scales and locations (neutral fixtures). Incompatible ports refused. Ownership, removal and stream code unchanged |
| **3.4** | Re-run the five cases from fresh copies; run both independent audits. Establish the **separate** undistorted 4300 reference (D1); the frozen one stays unchanged | All five: proportion PASS (residual ≤ encoding bound), 0 new collisions, the same removed paths, ports unchanged, 152 pipeline paths identical, 19 layers, 1,202 annotations, 49 words, reopen without repair, 0 pixels changed outside the symbol and stamp. 4303 unchanged byte-for-byte in geometry |
| **3.5** | Full regression on the committed checkpoint | 592 tests; only the 7 known failures; new tests pass; no test removed or weakened |
| **3.6** | Independent Codex verification of 3.1–3.5 | Codex GO before any further step |

After that, the Phase 1 plan continues: manual identity and provenance, then the numerical refusals (4077, 4302), then sequence/batch, then the full capability matrix.

Pipeline adjustment (8.6), production correction and C-01 remain outside Phase 3. Compact sources stay refused unless a qualified compact template is approved (§9A, D3).

---

## 9A. Provisional architectural decisions for Phase 3 (recorded 22 December 2026)

These decisions were given by the user. They are **provisional**: they guide Phase 3 design, but they are not engineering approvals, and they are subject to independent Codex verification and explicit approval before any implementation. No code, test, tolerance, tag or customer file has been changed.

| # | Decision | What it means for Phase 3 |
|---|---|---|
| **D1** | **Regression reference for 4300.** Preserve the frozen reference and all its evidence. Establish a separate undistorted reference only after the uniform approach is implemented and independently verified. Do not overwrite or invalidate historical references | The frozen artifact (`dfa3942e…`), the tag `p4-controlled-4300-verified` and the December evidence stay as they are. The new reference gets its own name, location and hashes. Tests that use the frozen reference keep doing so. The new proportion check reports the frozen artifact's 0.71 % as a documented, known property |
| **D2** | **Uniform scaling policy.** Verified connection ports are fixed anchors. Only translation, rotation and one uniform scale. The target legend symbol keeps its proportions. A port-spacing difference of up to 0.12 pt is accepted provisionally for standard-size valves. It is not a universal tolerance or a confirmed customer standard. Existing tolerances unchanged | See the size-aware policy below. `ASPECT_TOL` stays as it is until Phase 3 replaces the mapping; any change to it is a Phase 3 code change for approval, not a tolerance tweak |
| **D3** | **Compact valves.** Keep the original compact footprint. Evaluate uniform scaling of the standard template to the compact ports. Never enlarge automatically. Refuse if safe placement cannot be established | Evaluation below: no standard legend template can satisfy both requirements, so compact sources are **refused** unless a qualified compact template exists |
| **D4** | **Pipeline preservation.** Pipeline geometry stays unchanged: no extension, shortening or relocation. Refuse if both ports cannot be aligned safely | Pipeline adjustment (8.6) is out of scope. Port alignment is a hard precondition, verified on the saved PDF |
| **D5** | **Safety.** C-01 CRITICAL and open. Production correction disabled. All code, tests, tolerances, frozen tags and customer originals preserved | Unchanged by Phase 2 |

### Observed dimensional distributions (PSO-3005, 36 classified valves; legend PSO-0100)

Unit = 0.12 pt.

| Size class | Port spacing W | End-stroke length H | Count by (W × H) |
|---|---|---|---|
| Standard (12 instances) | 141 or 142 | 94 or 95 | 142 × 95: 5 · 142 × 94: 3 · 141 × 95: 2 · 141 × 94: 2 |
| Compact (24 instances) | 141 or 142 | 70 or 71 | 142 × 71: 14 · 141 × 71: 6 · 141 × 70: 3 · 142 × 70: 1 |
| Legend templates (all standard) | butterfly 142; ball, globe, gate 141 | butterfly, ball, globe 95; gate 94 | — |

**Proposed size-aware scaling policy** (evidence-based; for approval).

With *s* = W_source / W_template applied to both axes, replacement is allowed only if all of the following hold:
1. **Same size class.** Source and template belong to the same observed class (standard: H 94–95 units; compact: H 70–71 units), and the uniformly scaled template height H_template × *s* stays within that class's band, widened only by the effect of the one-step scale. The difference from the source's end-stroke length is then:
   - **standard sources** against all four legend templates: 0.00–1.67 units (≤ 0.20 pt). The largest is 4081 (142 × 94) with a 141 × 95 template, which gives 95.67 against 94;
   - **compact sources:** 23.0–25.7 units (2.8–3.1 pt in total), far outside the band.

   A fixed one-unit bound on height would wrongly refuse 4081, so the test is class membership, not a new height tolerance.
2. **Port spacing.** |W_source − W_template| ≤ 1 unit (D2, provisional, standard only).
3. **Ports and pipes.** Both ports align exactly with the existing pipe ends, and no pipeline path changes (D4).
4. **Clearance.** No new contact with any other path, word or SHX annotation box (8.5), and the clearance margin is reported.
5. **Handedness.** Mirroring follows an explicit policy (§5A.5).

Otherwise refuse, with the failed condition named.

Note (a): this policy is proposed from 36 instances on one drawing. The bands (W 141–142; H 94–95 standard, 70–71 compact) are observations, not customer standards. They must be confirmed by Tenova, or with the DWG/export settings, before being treated as rules.

### Compact valves: evaluation (D3)

Using the measured legend templates and the 24 compact sources:

| Approach | Result for a compact source (W 141–142, H 70–71) | Meets D3/D4? |
|---|---|---|
| Uniform scale to the ports (*s* = W_src / W_tpl ≈ 0.993–1.007) | Ports exact. The symbol becomes 11.28–11.48 pt tall instead of 8.40–8.52, **1.38–1.54 pt larger per side**: the compact footprint is lost | **No**: enlarges the valve |
| Uniform scale to the compact height (*s* = H_src / H_tpl ≈ 0.737–0.755) | Footprint kept, but the template's port spacing becomes 12.47–12.78 pt instead of 16.92–17.04. **The end strokes fall 2.07–2.29 pt short of each pipe end** | **No**: ports not aligned; closing the gap would need pipe changes (D4) or invented connecting geometry |
| Any other uniform scale | Lies between the two above, so it violates both | No |
| A qualified compact template of the target type (for example the drawing's own compact block of that type, via the existing donor mechanism), used at *s* within one grid step | Proportions, footprint and ports all preserved. Legibility as in the original drawing | **Possible**, but needs: a qualified, approved compact template per target type; independent source and template ownership; and saved-output verification. Not available today: there is no compact globe anywhere on this drawing, the compact butterflies are the ring variant that ownership already refuses, and the single compact gate (1086) is source-rejected |

**Conclusion:** with the current standard legend templates, compact valves **cannot** be replaced while keeping both the compact footprint and the port alignment. They must be **refused**.

The 17 compact balls pass source ownership, but they would need compact butterfly, gate or globe templates, and none is usable today. **No compact replacement is feasible on this drawing at present.** Enabling compact replacement requires qualified compact templates (from Tenova's block library or approved drawing instances), which is a separate, approvable work item after the standard-size Phase 3.

### Outstanding engineering assumptions (to be confirmed by Tenova)

1. The 0.12 pt port-spacing allowance and the size-class bands reflect this drawing only.
2. Whether the dimensional variation comes from export rounding or from CAD snapping is unknown; the DWG or the export settings would settle it.
3. The required minimum clearance to other ink (0.50 pt is the smallest observed for the proposed placements).
4. The handedness rule for asymmetric targets (butterfly stem, actuator side).
5. Whether ball↔butterfly↔gate↔globe substitutions are acceptable for the process. This is a separate engineering question from geometry.
6. Line identity for valves on `I17TABLAS`, `I19LINEA INSTRUMENTOS` and `I10SECONDARY LINE`, which the current association marks as ambiguous, unresolved or provisional.

---

## 10. Incomplete, inconclusive or out of scope

- **Engineering correctness is not established for any case.** No Tenova engineer has reviewed the outputs or approved a template; all approvals are simulated in memory.
  - "Geometrically verified" for 4303 means the drawing edit is faithful. It does not mean the ball → butterfly change is right for the process.
- **Line identity:** associations remain ambiguous (4081), unresolved (4303, 4304) or provisional (4305, 4300).
- **No engineering tolerance for distortion exists.** The strict encoding bound is used, so sub-millimetre distortions are classified FAIL. That is deliberate; a tolerance needs a separate engineering decision.
- **Coverage:**
  - one drawing (PSO-3005) and one legend (PSO-0100) only;
  - individual replacements only, with no sequences or batches;
  - two-port inline valves only;
  - the 15-combination proportion forecast in §5 is a prediction from dimensions, not executed.
- **Collision check:** Audit 2's check is geometric and approximate (stroke outlines, sampled curves, annotation *boxes*, not glyph outlines). A box overlap is reported, not proven to be an ink overlap; none occurred.
- **Precision:** Audit 2 reads single-precision coordinates (about 1e-4 pt). Proportion pass/fail is decided from Codex's double-precision fits, and both audits agree.
- **Instrumentation:** Codex's runs used an observational profiler to copy the pending PDF before cleanup. It does not alter results, and the pending and saved copies are byte-identical (same SHA-256) in all five cases.
- **Codex's rendered PDF report** (`output/pdf/…`, copy in `codex_draft/`) shows its draft's wording, including "GO" for 4303. This report supersedes it; the PDF was not regenerated.
- **Known open items unchanged:**
  - the 7 known regression failures (not re-run in Phase 2; no code changed since Phase 1's full regression);
  - C-01 (CRITICAL, open);
  - C4300-R1 (candidate fix in baseline, not independently closed).
- **Native geometry investigation (§5A):**
  - one drawing only;
  - the 36 instances are the engine's classified valves; the 12 enhanced-only bodies and unclassified symbols were not examined;
  - the nominal-footprint and export-resolution statements are inferences, and where the rounding happens is undetermined without the DWG or export settings;
  - the uniform placement is a simulation (no PDF produced), so its saved-output behaviour is untested until Phase 3;
  - the collision test uses stroke outlines and SHX annotation *boxes*, and treats every non-owned path as foreign, which is conservative.

---

## 11. Preservation and Git state

| Item | State |
|---|---|
| Main checkout | `p3a-correctness-hardening` 2723c43, unchanged (5 untracked Codex notes, not touched) |
| `verification/generalized-valve-phase2` | Documentation-only commits on `ea08af5`: `8e0be87`, `978d05f`, `fafef26`, `0c7e690`, then a final commit recording these hashes. No code, test or configuration change |
| `implementation/generalized-valve-phase1` | `ea08af5`, worktree clean |
| `feature/layered-inventory-app` | bc2fe41, unchanged |
| `implementation/generalized-manual-replacement` | f2aa8b9, untouched |
| Tags | `p4-controlled-4300-verified` → d7448c8 (unchanged); `internal-demo-ready`, `internal-demo-v2` unchanged |
| Remotes | none; nothing pushed or merged |
| Customer inputs | PSO-3005 `d3fd8106…eef41`, PSO-0100 `5256bd6e…c9f0`, unchanged |
| Frozen 4300 artifact | `dfa3942e…`, unchanged |
| Core code, tolerances, tests | unchanged (no Python or configuration change in any worktree) |
| `TENOVA_LIVE_CORRECTION` | never set; production correction disabled |

All customer-derived evidence stays in the Git-ignored `local_evidence/` and has not been published or transmitted.

---

## 12. Evidence locations and hashes

Root: `/home/chetana/Projects/Tenova/tenova_valve_poc/local_evidence/generalized_replacement_phase2_20261222/`

| Evidence | Path | SHA-256 (first 16) |
|---|---|---|
| Saved 4081 → ball | `4081_to_ball/BACKEND_SAVED_4081_TO_BALL_SIMULATED_AUDIT_ONLY.pdf` | `c8ce77a5012be907` |
| Saved 4303 → butterfly | `4303_to_butterfly/BACKEND_SAVED_4303_TO_BUTTERFLY_SIMULATED_AUDIT_ONLY.pdf` | `f19f2d154ac8bb69` |
| Saved 4304 → gate | `4304_to_gate/BACKEND_SAVED_4304_TO_GATE_SIMULATED_AUDIT_ONLY.pdf` | `e992b8d0391d5c2c` |
| Saved 4305 → globe | `4305_to_globe/BACKEND_SAVED_4305_TO_GLOBE_SIMULATED_AUDIT_ONLY.pdf` | `e0b8087223b5455a` |
| Saved 4300 → ball (replay) | `4300_to_ball/BACKEND_SAVED_4300_TO_BALL_SIMULATED_AUDIT_ONLY.pdf` | `ab8a3248f42ddfc0` |
| Audit 2 results / script | `completion/independent_verification.json` / `completion/verify_independent.py` | `a84807ceda62bef6` / `ff67af2b05d1902b` |
| Codex audit results | `independent_results.json`, `PHASE2_RESULTS.json` | `dca0db1872324438`, `53608e59bde297de` |
| Codex draft (unchanged) | `codex_draft/GENERALIZED_REPLACEMENT_PHASE2.codex_draft.md`, `codex_draft/PHASE2_CONTROLLED_REPLACEMENT_REPORT.pdf` | `7956720d7523b9b8`, `642992f109731107` |

Per case (`<case>/`):
- `VERIFICATION_REPORT.md`;
- `before_after_1920x1080.png`, `ownership_1920x1080.png`, `before/after_I15P_FITTINGS.png`;
- `source_path_overlay.svg`;
- `backend_verification.json`, `independent_audit.json`, `transaction.json`, `change_report.json`.

Proportion overlays: `completion/<case>_uniform_vs_saved_40x.png`. Results table: `PHASE2_REPLACEMENT_RESULTS.csv`. Evidence index: `PHASE2_EVIDENCE.html`.

Native geometry investigation (§5A):

| Evidence | Path | SHA-256 (first 16) |
|---|---|---|
| Content-stream interpreter | `completion/native_pdf.py` | `f0020e0b5f507483` |
| Investigation script | `completion/investigate_geometry.py` | `9bc1f833d19961d6` |
| Visuals script | `completion/visuals_geometry.py` | `7372c87e72017707` |
| All measurements (36 instances, parity, shape consistency, 108 simulations) | `completion/geometry_investigation/geometry_investigation.json` | `9eb119b64d931546` |
| All 36 instances by layer | `completion/geometry_investigation/all_36_instances_native_layers.png` / `.pdf` | `12e1594ff79805e2` / `16db6a4af5307038` |
| Representative ports and pipes | `completion/geometry_investigation/representative_ports_and_pipes.png` | `3cf97b128f37024e` |
| Uniform placement vs current output | `completion/geometry_investigation/uniform_port_anchored_vs_current.png` | `638b6394810aa606` |

Reproduce, read-only, about 1 minute:

```bash
cd local_evidence/generalized_replacement_phase2_20261222/completion
/home/chetana/Projects/Tenova/tenova_valve_poc/.venv/bin/python -I visuals_geometry.py
```

---

## 13. Handover for independent Codex verification

Please verify, without relying on this report's conclusions:

1. **Removal.** Each saved PDF differs from the original only in stream 1091 (one contiguous block), page 1249, Info 1254 and the added stamp objects 1255–1258. The removed block is exactly the source symbol's own paths.
2. **Proportions.** Reproduce the anisotropies in §4.2 from the legend sheet and the saved PDFs with your own fit, and confirm that each equals (W_s/W_l) ÷ (H_s/H_l) from the dimensions. Confirm that 4303 alone is within the encoding bound.
3. **Root cause.** Confirm that the per-axis normalization in `recognition/candidates.py:49–55` plus `vector_replace.py:189/230` produces it, and that `apply.py:413/420` cannot detect it.
4. **Reference.** Confirm that the fresh 4300 replay equals the frozen artifact (0 differing objects; only the trailer `/ID` differs) and carries the same 0.71 % distortion.
5. **Classification.** Challenge §1: 4303 geometrically verified; 4081, 4304, 4305 and the 4300 reference not proportion-qualified.
6. **Collision check.** Confirm that Audit 2's collision check is sound, or show a case it misses.
7. **Proposals.** Review §8–§9, in particular whether uniform port-aligned scaling (8.1) introduces any risk not covered by 8.5 and 8.8.
8. **Native geometry (§5A).** Using your own parser, confirm:
   - the CTM, and the integer/half-unit lattice;
   - the 141/142, 94/95 and 70/71 size sets;
   - pipe ends at the end-stroke line, with nothing running under any valve;
   - the parity rule at all 64 ports;
   - the layer distribution of the connecting pipes;
   - the legend gate at 141 × 94 units.

   Challenge the inferences in §5A.3, and check the 108-pair uniform simulation, especially the compact-source and tower-wall cases.
9. **State.** Confirm that only report commits exist on the verification branch; nothing is pushed or merged; no inputs, tags or frozen artifacts changed; C-01 remains open.

**Stopped after Phase 2.** Phase 3, any algorithm change and any commit await approval.
