# Phase P2C: configurable specification validation, verification report

Internal PoC, DEMO ONLY. Run on 2026-12-17; everything ran locally.

> **Data provenance.**
> - **Actual customer data:** the drawing PSO-3005 and the PSM `214THP1-SPINM-PSM-1000-001-7P00.docx`.
> - **Synthetic:** the valve selection specifications `specs/synthetic/SYN-VSS-001_revA.pdf` and `_revB.pdf`. They
>   are invented, carry a "SYNTHETIC … NOT A TENOVA OR CUSTOMER REQUIREMENT" banner, and are flagged synthetic in
>   every result.
> - **Not available:** the actual customer valve selection specification.

## 1. Summary

| Quality gate item | Result |
|---|---|
| Changing the uploaded specification changes the findings with no code change | **Pass.** Rev A gives MISMATCH 2, CONFLICTING 1, REVIEW 9, COMPLIANT 16, NOT_EVALUATED 16. Rev B gives MISMATCH 2, CONFLICTING 0, REVIEW 9, COMPLIANT 18, NOT_EVALUATED 15. 4300 changes from MISMATCH to COMPLIANT, 4305 from CONFLICTING to MISMATCH, 4089 from NOT_EVALUATED to COMPLIANT. Verified by test, uploading only the other PDF. |
| Rule extraction separate from execution | `validation/rules.py` (PDF → rules, with sources and extraction issues) and `validation/execute.py` (deterministic). |
| Unknown attributes stay unknown | Duty is never invented: duty rules stay REVIEW_REQUIRED. Unresolved pipelines give "fluid not known". Ambiguous associations use only the attributes every candidate line shares. |
| Uncertainty never gives an authoritative mismatch | Ambiguous symbols, provisional pipelines and unknown applicability give REVIEW_REQUIRED, with a *provisional result* ("would comply" / "would not comply"). |
| All five outcomes demonstrated | Yes, on the real drawing (section 4). |
| PSM: actual document parsed, modular | 53 classes; fluid → class index; size ranges with provenance; 4 extraction notes reported. |
| Multiple findings, filter, evidence, independent approve and reject | New page **Engineering validation** (section 6). |
| Existing workflows functional | The main page (single-rule demo, P1–P2D) is unchanged; regression in section 8. |

## 2. Rule model and extraction

Each `Rule` has:
- `rule_id`;
- selectors: `valve_ids`, `line` (normalised), `fluid`, `piping_class`, `size_min` / `size_max` (valve nominal size),
  `duty`;
- `exceptions` (valve IDs);
- `priority`, `required_type`;
- `source` (document, revision, page, section, table row, row text, row box);
- the `synthetic` flag.

**Specification format (PDF):** a table with header `Rule ID | Valve ID | Line number | Fluid | Piping class |
Size (in) | Duty | Required valve type | Priority | Exceptions`, under numbered section headings. `-` means any.
- It is read with PyMuPDF table detection.
- The section is the nearest numbered heading above the table.
- The document number and revision come from `Document:` / `Revision:`.

**The original single-rule demo specification** is still accepted: it is converted to one rule (priority 100) with
its line tag as a selector.

**Extraction issues** are reported and the row is **not executed**:

| Issue | Example |
|---|---|
| unknown required type | "Teleporter valve" |
| duplicate rule ID | second "T-1" |
| non-integer priority | "high" |
| line number not in PSM format | "NOT-A-LINE" |
| size not understood | |
| unrecognised document | |

All are covered by tests.

**Revision comparison:** `rules.diff(A, B)` gives
`{removed: [SYN-R06], changed: {SYN-R01: required_type ball → butterfly, SYN-R03: exceptions [4089] → []}}`.

## 3. Execution semantics

**Drawing facts per valve.** No value comes from the specification.

| Fact | Source | Certainty |
|---|---|---|
| Valve number | valve label in the embedded drawing text, cross-checked with P2A OCR | Disagreement makes it unknown. |
| Symbol type | P2A | Status `classified` / `ambiguous`. |
| Valve size, valve code | valve label | |
| Line, fluid, class, line size | P2B association | *Certain* only when supported or engineer-verified. *Uncertain* when provisional. When ambiguous, an attribute shared by all candidate lines is known; otherwise unknown. |
| Duty | not on P&IDs | Always unknown. |

**Selectors** evaluate to yes / no / unknown:
- **Provisional match:** unknown.
- **Provisional non-match:** no.
- **Ambiguous, rule line not among the candidates:** no.
- **Valve-ID rules on a valve whose number is unread:** no, if the rule's IDs are identified elsewhere on the drawing
  (valve numbers are unique); otherwise unknown.

A rule **applies** when all its selectors are yes, is **excluded** when any is no, and is **possibly applicable**
otherwise. The highest priority among applicable and possibly-applicable rules governs.

| Outcome | Condition |
|---|---|
| NOT_EVALUATED | No rule applies or may apply; or the symbol is neither on the process network nor labelled (legend or table symbols). |
| CONFLICTING_RULES | Governing rules all apply and require different types. |
| REVIEW_REQUIRED | A governing rule's applicability is unknown, or the symbol classification is not certain. A provisional result is given. |
| COMPLIANT / MISMATCH | Governing rules all apply, agree, and the symbol is classified. |

Overridden lower-priority rules and every rule's per-selector reasons are kept in the finding.

**Drawing-internal check (actual PSM evidence).** The PSM *valve ID reading key* encodes the valve type in the
second letter (F = butterfly, B = ball, G = gate, V = globe, …). Each finding reports whether the valve code printed
on the drawing (e.g. `AF5316`) agrees with the recognised symbol. On PSO-3005 every checkable valve is consistent.
After a P2E correction it becomes *inconsistent*, which shows why valve codes are not updated automatically.

## 4. Results on PSO-3005

`python -m evaluation.validation_eval`. Results are local and not committed.

| Valve | Rev A | Rev B | Governing rule and explanation |
|---|---|---|---|
| 4300 | **MISMATCH** (ball required) | COMPLIANT | SYN-R01 (explicit ID, line `QCW-24"…3695` confirmed by the drawing-derived association); rev B requires butterfly |
| 4307 | **MISMATCH** (gate required) | MISMATCH | SYN-R02 (line `QCW-20"…3690`, 20"; association supported) |
| 4305 | **CONFLICTING_RULES** (gate vs globe) | MISMATCH (gate) | SYN-R05 / SYN-R06, both priority 90; R06 withdrawn in rev B |
| 4302 | COMPLIANT | COMPLIANT | SYN-R04 (QCW, AD01JS, 24") |
| 4077, 4082 | COMPLIANT | COMPLIANT | SYN-R03 (QCR, AD01JR, 18–24") |
| 4078, 4081 | COMPLIANT | COMPLIANT | SYN-R03; association ambiguous (3513 vs 3518), but fluid, class and size agree across the candidates, as the explanation states |
| 4089 | NOT_EVALUATED (exception) | COMPLIANT | SYN-R03 exception removed in rev B |
| 4083, 4088, 4094 | **REVIEW_REQUIRED** | same | SYN-R03 may apply: the pipeline is provisional. Provisional result: would comply. |
| 1179, 1180 | **REVIEW_REQUIRED** | same | SYN-R08 needs duty "Double block", which the drawing does not show |
| 4069–4072 | **REVIEW_REQUIRED** | same | SYN-R08: fluid and class unknown (valves at equipment nozzles, pipeline unresolved) |
| 11 drain/vent valves (1-1/2") | COMPLIANT | COMPLIANT | SYN-R07 (size ≤ 2", ball) |
| 1086 | NOT_EVALUATED | NOT_EVALUATED | no rule applies |
| 14 unlabelled symbols off the network | NOT_EVALUATED | NOT_EVALUATED | not evidenced as process valves |

**PSM line checks.** The actual PSM was checked against the 21 distinct drawing line numbers:

| Result | Lines |
|---|---|
| COMPLIANT | 19 (fluid known, class known, fluid listed in class, size within a stated range) |
| **MISMATCH** | `DR-3"-AD01JR-FA00.3542`: 3" is outside the **explicit** AD01JR drain range 1/2"–2" (PSM row `1/2" - 2" \| DR \| DRAINS`). This is a candidate finding for an engineer; it may reflect a PSM revision not yet applied to the drawing. |
| REVIEW_REQUIRED | `VT-4"-AD01PG-FA00.1031`: the PSM's VT row has no size; a drain sub-range precedes it, so the applicable range is ambiguous. |

`RV-XX` lines: size not defined in the drawing, so the size check is NOT_EVALUATED. Operating conditions are always
NOT_EVALUATED.

Timing: rule extraction plus PSM load about 3 s (PSM cached afterwards); execution 2 ms for 44 valves. Detection and
pipeline as in P2A/P2B.

## 5. PSM reader (`validation/psm.py`)

- **Source:** the Word XML is parsed with the standard library; no external service is used.
- **Tables read:**
  - *Piping class and fluid index*: rows are grouped into class blocks;
  - *Application range*: logical cell positions are used, because merged sub-tables use different grid spans.
- **Size provenance:**

  | Provenance | Meaning | Effect |
  |---|---|---|
  | `explicit` | on the fluid's row | can give MISMATCH |
  | `class_level` | only the class's first-row range precedes | outside gives REVIEW_REQUIRED, never MISMATCH |
  | `ambiguous` | an explicit sub-range precedes an empty row | REVIEW_REQUIRED |
  | `missing` | | REVIEW_REQUIRED |

  **A class is not assumed to apply at every diameter.**
- **Multiple permissible classes:** for example `classes_for('QCW')` gives AD01JR and AD01JS.
- **Not authoritative:** unknown fluid codes and invalid classes give MISMATCH as *PSM evidence*; they are not
  corrected.
- **Extraction notes (4)** are reported, for example a class block split by a blank row (`CW, CWR, KW, KWR` without a
  class label).
- **Interface:** `load(path)` gives a `PSM` object, and `check_line(psm, parsed_line)` gives the result. The other
  team's Milestone 1 class validation can replace `check_line` behind the same contract.

## 6. Workbench: "Engineering validation" page

`streamlit run app.py`, then the sidebar page **Engineering validation**. The original single-rule page stays the
default and is unchanged.
- **Uploads:** drawing, specification, optional PSM. Any change discards the analysis and every decision (stale
  protection by content hash; `analysis_id` also covers recognizer and association versions).
- **Summary:** metrics per status; specification identity, with the **SYNTHETIC** label, format, extraction issues,
  and PSM status; the extracted rules table.
- **Findings table:** filtered by status (default MISMATCH, CONFLICTING, REVIEW).
- **Selected finding:**
  - drawing crop and pipeline-context crop (traced path);
  - drawing facts, with certainty and source;
  - valve code vs symbol;
  - PSM checks of its line;
  - rule trace (applies / unknown, with reasons);
  - specification page image with the governing rule's row highlighted.
- **Engineer decision per finding:**
  - approve or reject, reviewer required, optional note;
  - a conflict can only be approved with an engineer-chosen type;
  - a decision is never silently overwritten;
  - compliant and not-evaluated findings need no decision.
- **Download:** validation report JSON (inputs and hashes, rules, findings, PSM results, decisions, log,
  limitations).

## 7. Limitations

1. The specifications are synthetic; the real customer valve specification format is unknown. Its extraction will
   need its own format adapter.
2. Duty is not available from P&IDs, so duty-dependent rules stay REVIEW_REQUIRED.
3. The PSM reader is tuned to this PSM's table layout. 4 extraction notes remain (blocks without a class label).
   Operating conditions are not checked.
4. Valve size for rules is the label size; a valve without a label has unknown size.
5. 14 unlabelled symbols off the network (legend and table symbols, P2A lookalikes) are NOT_EVALUATED rather than
   treated as valves.
6. One drawing.

## 8. Regression

`python -m unittest discover -s tests` gives **Ran 110 tests in 368 s, OK**:
- P1 and P2A: 43;
- P2D: 14;
- P2B: 30;
- P2C: 23.

P2C tests:

| Area | Tests |
|---|---|
| Extraction | Synthetic rev A/B rule fields and sources; rev diff; malformed rows are reported and not executed; the legacy single-rule format; a non-specification document is rejected. |
| Execution, synthetic facts | Priority override; equal-priority conflict; duty → REVIEW_REQUIRED; provisional → REVIEW_REQUIRED, never MISMATCH; ambiguous association with shared vs differing attributes; exceptions; ambiguous symbol; no applicable rule; valve-ID rule with an unread number. |
| PSM | Size parser; fluid/class index; explicit vs class-level vs ambiguous ranges; unknown fluid, invalid class and size checks; the actual PSM (skipped if not present). |
| Workflow | Quality gate (spec A → B changes findings with no code change); stale input reset; decision rules (reviewer required, conflict resolution, no overwrite, non-approvable statuses); the page renders (Streamlit AppTest). |
