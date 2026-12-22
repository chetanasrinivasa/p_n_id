# Phase P2B: pipeline recognition and valve association, verification report

Internal PoC, DEMO ONLY. Run on 2026-12-17 with Python 3.12.3, PyMuPDF 1.26.7 and Tesseract 5.3.4. Everything ran
locally; no external services.

> **One representative P&ID (PSO-3005).** The ground truth used for scoring was annotated by Claude (an AI
> assistant) from the rendered drawing, **after** seeing the algorithm's output. It is **not SME-verified and not a
> blind evaluation**. Treat the scores below as a consistency check, not as measured accuracy.

## 1. Summary

The pipeline identity of a valve is now derived **from the drawing itself**:
- the pipe geometry comes from the process layers;
- line numbers come from the drawing's embedded text;
- the connection runs through the P2A valve connection ports.

The customer specification is not used for this.

| Quality gate item | Result |
|---|---|
| Independently extracted pipeline context for valve 4300 | **Pass**: `QCW-24"-AD01JS-FA00.3695`, *algorithmically supported*. The same line number is reached independently in both directions along the header. Line size 24" matches the valve label 24" (`24"AF5316-4300`). |
| Additional valves where supported | 13 of the 26 annotated valves receive a line number. 9 are *supported* and 4 *provisional*. No line was assigned wrongly against the annotation. |
| Ambiguous cases explicit | 4078 and 4081 are **ambiguous**: the 20" header carries 3518 on one side and 3513 on the other, and the drawing does not show where the number changes. 11 drain and vent valves without a line tag are **unresolved**, with the reason. |
| No attributes propagated blindly | Line numbers never enter a branch from the header. Crossing a reducer, an unrecognised in-line item (check valve, blind, instrument) or a tee is recorded, and downgrades the result unless the same number is confirmed from the other side. |
| Engineer verified only by an engineer | `engineer_verified` is set only by `confirm_association` with a reviewer name. The automatic state is kept alongside. |
| Regression | **87/87 pass** (57 existing + 30 P2B) |

## 2. What is extracted

| Element | Source in the PDF | Notes |
|---|---|---|
| Process pipes | `I09PRIMARY LINE`, `I10SECONDARY LINE` | Layer roles are in `association/config.json`, not in code. |
| Conditional pipes | `I17TABLAS` | Holds tables *and* short drain stubs. It is kept only where it connects to the network or a valve port: 67 table edges were dropped. |
| Excluded signals | `I13PNEUMATIC SIGNAL`, `I16ELETTRICA`, `I11CONNSOFTWARE`, `I19LINEA INSTRUMENTOS`, `I12CAPILLARY TUBE` | Never part of process connectivity. |
| Leaders | `IDDIM` | Pieces are chained into polylines; each leader is owned by its nearest tag. |
| Flow arrows | small filled triangles in `IDDIM`, `Annotation` | A pipe stops at the arrow base and continues from its tip: straight on, round a corner, or into another pipe (T). |
| Off-page connectors | `I14CONNECTOR` | Terminal, with the connector's text (e.g. `214THP1-DOINA-PSO-3009 (E1)`). |
| Equipment / instruments | `I05EQUIPOS` / `I01INSTRUMENTOS` | Terminals. An in-line instrument between two collinear pipe ends (e.g. the flow element `M`) is bridged as an in-line item. |
| Valves and ports | P2A generalized detector | Only *classified* or *ambiguous* valve symbols, with their two connection ports. |
| Text | "AutoCAD SHX Text" annotations exported by Autodesk (string + box), plus page text | The exporter also emits a small fragment box per string; these are de-duplicated. |
| Line numbers | text matching the PSM Annex 1 format `FLUID-SIZE"-CLASS-UNIT.SEQ[-SUFFIX]` | 23 found; 23 valid format. |
| Valve labels | text in the valve's label region, e.g. `24"AF5316-` + `4300` | Size, valve ID code, number. The PSM valve-ID type letter is decoded (F = butterfly) but **not** used to classify the symbol. |
| Reducers | size labels such as `24"/XX`, `20"/18"` near an in-line gap | 17 identified. |

Geometry comes from the P2D content-stream interpreter, whose layer attribution is correct for these exports.
PyMuPDF `get_drawings()` misattributes marked content.

### Line-number parsing

`association/linenumber.py` follows the PSM `214THP1-SPINM-PSM-1000` Annex 1 format.
- **Raw text is kept verbatim.** Normalisation covers notation only, and every step is recorded: `''` is read as `"`,
  and typographic quotes are unified.
- `XX` (size not yet defined) parses as size *none*, with an explicit issue.
- Suffixes are checked against the Annex 1 list (HC, PP, ST, ET, SR). Unknown suffixes are reported, not dropped.
- **Nothing is corrected against the PSM.** Checking fluid and class validity is P2C's job.
- **The parser is pluggable** through `set_parser(parser)`, a `parse(raw) -> ParsedLine` contract, so the Milestone 1
  parser can replace it without duplicating business logic.

### OCR provenance

Values come from the embedded drawing text. OCR (Tesseract, rendered crop rotated for vertical text) is an
**independent cross-check only**. Its raw output is stored separately and is never used to change a value.

| | Tags | Exact | Similarity ≥ 0.9 | Minimum similarity |
|---|---|---|---|---|
| OCR vs embedded text | 23 | 6 | 21 | 0.864 |

The usual differences are `O`/`0` confusion in `AD01` and a stray character at the end of the string. This is why
embedded text is the primary source.

## 3. Connectivity graph

`association/network.py` is pure geometry: synthetic scenes use it directly.
- **Nodes:** pipe endpoints, snapped within 0.75 pt.
- **T-junctions:** an endpoint on another segment's interior splits that segment there.
- **Crossings:** interiors crossing without an endpoint are **not connected**; they are recorded as crossings
  (9 on PSO-3005).
- **In-line edges:**
  - a valve between its two ports;
  - a gap between two collinear, facing pipe ends (≤ 90 pt), classified as valve(s), reducer (size label nearby) or
    *unclassified* (in-line item not recognised: check valves, blinds, strainers, instruments);
  - a flow arrow.
- **Terminals:** off-page connector, equipment, instrument, open end.

PSO-3005 network:

| Item | Count |
|---|---|
| Pipe edges | 130 |
| In-line edges | 78 (26 valves, 17 reducers, 11 unclassified, 20 flow-arrow links) |
| Junctions | 27 |
| Crossings (not connected) | 9 |
| Terminals | 5 off-page connectors, 6 equipment, 9 instruments, 17 open ends |

## 4. Association

### 4.1 Tag to pipe

1. **Leader:** the tag owns a leader whose far end lies within 12 pt of a pipe.
2. **Alignment:** horizontal or vertical text parallel to a pipe, within −4…12 pt of it, overlapping at least 50% of
   the text length.

If two different runs are equally plausible (within 3 pt), the tag is **ambiguous** and is not attached.

On PSO-3005, all 23 tags attached, 11 of them by leader.

### 4.2 Valve to line

From each valve port the trace follows the line away from the valve:
- it continues through elbows and straight-through tees;
- it **never turns into a branch**;
- it records every tee, reducer and unclassified item it crosses;
- it stops at the first attached line tag, or at a terminal.

| State | Rule |
|---|---|
| algorithmically_supported | One line number, found either on the valve's own run (nothing crossed), or independently from both directions; size consistent where both are known. If the other direction reaches a different number only beyond a tee, reducer or item, it is recorded as a line break, not a conflict. |
| provisional | One line number, from one direction only, across a tee, reducer or unclassified item; or a size inconsistency. |
| ambiguous | Different line numbers reached, with no clean own-run evidence. |
| unresolved | No line number reachable (untagged branches), or the valve's ports are not on the network. |
| engineer_verified | Engineer action only. |

### 4.3 Results on PSO-3005

Results per annotated valve (`python -m evaluation.association_eval`):

| Valve | State | Line (drawing-derived) | Against annotation |
|---|---|---|---|
| 4300 | supported | `QCW-24"-AD01JS-FA00.3695` | correct |
| 4302 | supported | `QCW-24"-AD01JS-FA00.3695` | correct |
| 4305 | supported | `QCW-24"-AD01JS-FA00.3695` | correct |
| 4307 | supported | `QCW-20"-AD01JS-FA00.3690` | correct (bypass leg) |
| 4077 | supported | `QCR-20"-AD01JR-FA00.3513` | correct (line break to 3518 beyond tee) |
| 4082 | supported | `QCR-18"-AD01JR-FA00.3514` | correct (bypass leg) |
| 4089 | supported | `QCR-24"-AD01JR-FA00.3517-HC` | correct |
| 1179, 1180 | supported | `DR-3"-AD01JR-FA00.3542` | correct (route turns at a flow arrow) |
| 4083 | provisional | `QCR-24"-AD01JR-FA00.3511-HC` | correct (across a drain tee) |
| 4088 | provisional | `QCR-18"-AD01JR-FA00.3515-HC` | correct (across unrecognised check valve 4087) |
| 4094 | provisional | `QCR-18"-AD01JR-FA00.3516-HC` | correct (across check valve 4093) |
| 1086 | provisional | `VT-4"-AD01PG-FA00.1031` | correct (across blind 4"AX1300-1087) |
| 4078, 4081 | ambiguous | — (3518 vs 3513) | acceptable: break location not drawn |
| 4301, 4303, 4304, 4306, 4079, 4080, 4084, 4086, 4090, 4092, 0217 | unresolved | — | correct: drain or vent branches without a line tag |

Detections not in the annotation (18 of 44):
- 4 valves drawn into equipment nozzles (4069–4072);
- 7 symbols on the notes table;
- 7 other unlabelled detections (P2A lookalikes, e.g. next to Y-strainers).

All 18 are *unresolved: ports not connected to the process pipe network*.

| Metric | Value |
|---|---|
| Annotated valves | 26 |
| Line assigned, correct / wrong | 13 / **0** |
| Supported (correct) | 9 (9) |
| Provisional (correct) | 4 (4) |
| Ambiguous where acceptable | 2 |
| Unresolved where no tag exists | 11 |
| Processing time | detection 6.3 s, scene extraction 4.9 s, network 0.33 s, association 0.02 s, OCR cross-check 3.0 s |

Evidence (local only; customer-derived, not committed), regenerated with `python -m evaluation.association_eval`:
- `evaluation/results/p2b/qcw_header.png`, `qcr_pumps.png`, `vent_relief.png`, `pg_inlets.png`: annotated
  overlays;
- `valve_4300_path.png`: the traced path;
- `pipes_only_layers.png`: layer visibility;
- `evaluation/results/association_results.json`.

## 5. Synthetic fixtures (`tests/test_association.py`)

| Fixture | Expected and verified |
|---|---|
| Straight line, tag on same run | supported, size consistent |
| Branch off a tagged header, branch untagged | unresolved (`branch point`); header tag not inherited |
| Crossing pipes | no junction; crossing recorded; valve on the crossing pipe unresolved |
| Bypass loop | bypass valve gets the bypass tag; header valve supported from both directions |
| Parallel lines, tag between | tag ambiguous (rival edge listed), not attached |
| Reducer between valve and tag | provisional, reducer on path |
| Different tags on each side, no boundary (specification break) | ambiguous, no line assigned |
| Different tag only beyond a tee | supported with the own-run tag; line break recorded |
| Missing tag | unresolved |
| Size mismatch without reducer | provisional |
| Remote tag with leader | attached by leader; supported |
| Flow arrow at a corner | bridged; tag reached |
| Conditional layer | table dropped, drain stub kept |
| Signal layers | not process connectivity; valve unconnected |
| Parser | full format, `''` normalisation, `XX`, invalid text, unknown suffix, valve label + PSM type letter, pluggable parser |
| Engineer verification | refused without reviewer; automatic state kept |

On the real drawing:
- 4300 found by its drawing label, with no coordinates or expected line in the test: supported, both directions,
  sizes match;
- tags extracted, parsed and attached;
- uncertainty explicit;
- no wrong line against the annotation;
- input unchanged.

## 6. Workbench

Available when the **Generalized** recognizer is selected. Baseline mode is unchanged.
- **Inventory column "Pipeline association":** automated state and line, e.g. `Supported (automated) ·
  QCW-24"-AD01JS-FA00.3695`. The rule's target valve still shows "Requires engineer confirmation · automated: …",
  because approval of the finding stays manual.
- **View "Pipeline context":** the drawing with the pipe network, reducers, unclassified items, tag boxes and their
  attachment, and valve frames coloured by state. The selected valve's traced path is in magenta.
  **Hide drawing layers** is display-only (the PDF is not changed).
- **Right panel "Pipeline context (drawing-derived)":** state, raw line text, parsed fields, attachment evidence,
  valve label, size check, the trace on each side with crossed items, reasons, candidates when ambiguous.
  **Confirm pipeline (engineer)** records `engineer_verified` with name and time. It is discarded when inputs change
  or validation reruns.
- **Expander "Line-tag inventory":** every line number with raw text, parsed fields, attachment and issues.
- **Change log:** the automated pipeline context of the finding, plus any engineer verifications.

## 7. Limitations

1. One drawing; the annotation is not SME-verified and not blind (see the top of this report).
2. The trace continues straight through tees. On PSO-3005 a 20" header changes number (3518 → 3513) between tees
   without a drawn break; such valves are reported ambiguous, not resolved.
3. In-line items other than recognised valves, reducers (by label) and flow arrows are *unclassified*: check valves,
   blinds, strainers, flow elements. They make the association provisional. Recognising them needs symbol-library
   entries.
4. Piping-class (specification) break symbols are not recognised as such. A class change shows up as different line
   numbers on each side, which gives *ambiguous*.
5. Valves drawn into equipment nozzles have no pipe network around their ports, so they are unresolved.
6. Off-page continuation is reported (connector text), not followed into other sheets.
7. Line numbers are read from embedded SHX text annotations. A PDF without them needs OCR as the primary source;
   only the cross-check is implemented here.
8. Tolerances (`association/config.json`) were set on this drawing's geometry.

## 8. Regression

`python -m unittest discover -s tests`: **Ran 87 tests in 358 s, OK**.

| File | Tests |
|---|---|
| tests/test_workbench.py (P1) | 20 |
| tests/test_recognition.py (P2A) | 23 |
| tests/test_replacement.py (P2D) | 14 |
| tests/test_association.py (P2B) | 30: 7 parser, 16 network/association fixtures, 5 real drawing, 3 workbench and app |

No existing test was changed or removed.
