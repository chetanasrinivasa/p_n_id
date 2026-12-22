# Development status: TENOVA P&ID engineering intelligence PoC

Status date 2026-12-17. Internal PoC for the demonstration on 2026-12-18. **Not production software.**

| Label | Meaning |
|---|---|
| **Measured** | Produced by a test or evaluation run on this machine |
| **Synthetic** | Generated test data, not customer data |
| **Proposed** | A suggestion, not done |
| **Assumption** | Not verified |

## 1. Phase summary

| Phase | Status | Branch / tag / commit | Tests added (cumulative suite) | Verification |
|---|---|---|---|---|
| P1 review workbench | Complete (before this session) | `p1-review-workbench`, tag `poc-p1-verified`, c1ecd80 | (P1 + P2A: 43) | README |
| P2A generalized recognition | Complete | `p2a-symbol-recognition`, tag `p2a-complete`, 590c5b4 | 43 | VERIFICATION_P2A.md |
| P2D layer-preserving vector replacement | Complete | `p2d-vector-replacement`, tag `p2d-complete`, 7cc2ec8 | +14 (57) | VERIFICATION_P2D.md |
| P2B pipeline network and association | Complete | `p2b-pipeline-association`, tag `p2b-complete`, bb422e4 | +30 (87) | VERIFICATION_P2B.md |
| P2C configurable specification validation | Complete | `p2c-spec-validation`, tag `p2c-complete`, c359abf | +23 (110) | VERIFICATION_P2C.md |
| P2E integrated workflow | Complete | `p2e-integrated-workflow`, tag `p2e-complete`, 05814bd | +4 (114) | VERIFICATION_P2E.md |
| P2F robustness benchmark and recognizer interface | Complete | `p2f-robustness-benchmark`, tag `p2f-complete` | +8 (122) | VERIFICATION_P2F.md |
| Integrated regression | See section 4 | `p2-integrated` (fast-forwarded to the final commit) | 122 | this file |
| Independent review (Codex) of `p2-integrated` 1511cca | NO-GO: 1 critical, 7 high, 6 medium | tag `p2-integrated-reviewed` | | CODEX_INDEPENDENT_REVIEW.md |
| P3A demonstration checkpoint (read-only) | Verified | tag `internal-demo-ready`, branch `internal-demo-stable`, 33b83d4 | 183 | INTERNAL_DEMO_READY.md |
| P3A correctness and integrity hardening | Remediation done; **awaiting independent re-verification (P3B)** | `p3a-correctness-hardening` | 203 | P3A_REMEDIATION_REPORT.md |

**Branches are sequential:** P2A → P2D → P2B → P2C → P2E → P2F, each created from the previous phase's commit.
`p2-integrated` contains all of them. There are no merges and no history rewriting; nothing was pushed.

## 2. Per phase

### P2A: generalized symbol recognition

- **Functionality:**
  - legend-driven vector recognition (butterfly, ball, globe, gate; check and plug as negatives);
  - feature signatures;
  - statuses classified / ambiguous / rejected / unknown;
  - OCR tags with conflict guard;
  - optional detector in the workbench.
- **Acceptance (measured):** see VERIFICATION_P2A.md, which reports region-level ground truth on PSO-3005 and the
  baseline reproduced.
- **Limitations:** one drawing; parameters tuned on it; region ground truth only.

### P2D: layer-preserving vector replacement

- **Functionality:**
  - content-stream edit of the symbol in its own optional-content group (OCG);
  - original stroke state preserved;
  - legend or drawing-block replacement geometry;
  - 21 independent verification checks;
  - refusal instead of overlay fallback.
- **Acceptance (measured):**
  - 4300: 21/21 checks;
  - 35 attempts: 32 verified, 3 refused, 0 failed;
  - sequential edits verified.
- **Limitations:** symbols with interleaved other-layer content are refused (3 cases); one-page drawings only.

### P2B: pipeline network and association

- **Functionality:**
  - configurable layer roles; signals excluded;
  - network with junctions, crossings, flow-arrow bridging and terminal classes;
  - Annex 1 line-number parser (raw text kept; pluggable);
  - association states, and engineer verification in the UI.
- **Acceptance (measured):**
  - 23/23 line tags attached;
  - against the AI-made annotation (not SME-verified): 13 correct, 2 acceptably ambiguous, 11 correctly
    unresolved, **0 wrong**.
- **Limitations:**
  - the annotation is not independent;
  - 29 valves unresolved (equipment nozzles, tables, off-network symbols);
  - one drawing.

### P2C: configurable specification validation

- **Functionality:**
  - rule model with provenance;
  - extraction separate from deterministic execution;
  - PSM reader (classes, fluids, size ranges with provenance);
  - five outcomes;
  - multi-finding page with independent decisions.
- **Acceptance (measured):** changing the uploaded specification (rev A → rev B) changes the findings with no code
  change. No uncertain case gives MISMATCH.
- **Limitations:**
  - **synthetic** specifications only;
  - duty unknown on P&IDs;
  - PSM reader tuned to this PSM's tables (4 extraction notes);
  - operating conditions not checked.

### P2E: integrated workflow

- **Functionality:**
  - approved corrections applied sequentially or as a batch, as one transaction;
  - rollback on any failure;
  - duplicate and stale protection;
  - revalidation;
  - corrected PDF and change report;
  - audit log.
- **Acceptance (measured):**
  - 3 corrections applied, 21/21 checks each;
  - revalidation: MISMATCH 2 → 0, every other finding unchanged;
  - injected failure → no change recorded;
  - original drawing unchanged.
- **Limitations:**
  - about 40 s per replacement;
  - in-memory session state;
  - conflict resolutions are not written back to the specification;
  - valve codes not updated.

### P2F: robustness benchmark and recognizer interface

- **Functionality:**
  - **synthetic** benchmark of 784 objects across 15 suites;
  - detection and classification scored separately;
  - heatmap;
  - common recognizer protocol and exchange formats for an external YOLO recognizer;
  - collinear-piece merging.
- **Acceptance (measured, synthetic):**
  - precision 1.000, recall 0.926;
  - 288/288 at 5° steps; 0 false accepts on 80 negatives;
  - real drawing unchanged by the improvement.
- **Limitations:**
  - legend geometry only;
  - the size and aspect envelope is set by configuration (scale > 3.5× or ratio outside 1.3–2.2 is missed, never
    misclassified).

### P3A: correctness and integrity hardening (after the independent review)

Correctness remediation only; no new features. Full traceability, before/after evidence and changed test
expectations: `P3A_REMEDIATION_REPORT.md`. Summary:

- **C-01 (critical):** vector replacement now removes only paths that match the legend symbol template (ownership
  manifest), preserves unrelated paths or refuses, refuses unsupported PDF structures, and verifies independently
  from the original. Codex's same-layer marker is now preserved.
- **H-01/H-02:** exact, direction-compatible port contacts; two walks to one tag, shared edges or boundary crossings
  are not independent. 4300, 4302 and 4305 become *provisional*; the engineer confirms the line explicitly.
- **H-03–H-07:** three-valued rule evaluation with evidence certainty; strict size parsing; failed specification
  rows and incomplete PSM indexes block authoritative results; drawing scope must be established; OCR conflicts
  and low confidence are not certain.
- **M-01–M-06:** PASS/FAIL/INCONCLUSIVE acceptance policy; content-hash freshness binding; fact-by-fact
  revalidation with complete revised findings; unverified provenance by default; resolution separated from
  correction authorisation; multi-page drawings refused.
- After the demonstration checkpoint: the review's broader concerns (one PDF interpretation for layers,
  transaction robustness, optional-content identity, resource resolution) and the regression tests that were
  missing from the first checkpoint (H-01/H-02 association fixtures, several fail-closed structure checks); writing
  them exposed two competing-contact gaps in H-01, now fixed (report section 2).
- Live correction stays disabled by default (read-only demonstration mode) until independent re-verification.
- Statuses in the report are the developer's assessment. **The findings are not claimed closed**; a second
  independent review decides.

## 3. Blockers and decisions needed from you

1. **Customer documents in git history (needs your decision).** These are tracked in the repository:
   - from the baseline commit b72f306 (before this work): `inputs/214THP1-DOINA-PSO-0100-001-02-ISO.pdf`,
     `inputs/214THP1-DOINA-PSO-3005-001-02.pdf`, `inputs/214THP1-SPINM-PSM-1000-001-7P00.docx` and
     `inputs/TENOVA P&ID Development Process.pdf`;
   - from P2A commit ee41b31: `evaluation/results/annotated_region_A.png`, `annotated_region_B.png` and
     `real_pso3005_results.json`.

   The README says no Tenova drawings are bundled, which contradicts this. History was **not** rewritten, as
   instructed. Removing them requires a history rewrite, or a fresh repository, and your approval. Everything
   generated in this session is git-ignored (`evaluation/results/p2b/`, `p2d/`, `p2e/`, `association_results.json`,
   `replacement_results.json`, `validation_results.json`, the P2F benchmark PDF, manifest and predictions,
   `outputs/`, `recognition_report.json`).
2. **Customer-derived test fixtures (please review).**
   - `evaluation/ground_truth_association_pso3005.json` (P2B) contains line numbers and valve numbers read from
     PSO-3005. It is committed as a test fixture, like the existing `ground_truth_pso3005.json`.
   - The synthetic specifications reference real valve and line numbers from PSO-3005, so that the demo works.
3. **Real valve specification needed.** The specification format is unknown; P2C uses a synthetic format.
   **Proposed:** add a format adapter once a sample is available.
4. **SME-verified ground truth needed.** The P2B association annotation was made by the AI from the drawing, not by
   an engineer, and is not blind.

## 4. Integrated regression

### P3A (`p3a-correctness-hardening`), measured 2026-12-17

| Check | Result |
|---|---|
| Full test suite (`python -m unittest discover -s tests`), final P3A commit 6a478a0 | **Ran 203 tests in 812 s, OK** (122 before P3A; changed expectations are listed in `P3A_REMEDIATION_REPORT.md` section 5) |
| Demonstration checkpoint `internal-demo-ready` (33b83d4) | Full suite 183 tests OK in 858 s; Streamlit health / main page / validation page 200 |
| Streamlit on the final commit | `streamlit run app.py --server.port 8597 --server.headless true`: health, main page and `/Engineering_validation` 200, read-only mode; then stopped |
| Recognition benchmark (synthetic, seed 11) | 652/704 correct, 0 wrong, precision 1.0 (unchanged) |
| Association evaluation (PSO-3005, AI-annotated) | 6 supported (6 correct), 6 provisional (6 correct), 0 wrong lines (unchanged by the post-demo changes) |
| Real-drawing validation after interpreter layer attribution | 37 findings (44 at the demo checkpoint: 7 spurious title-block candidates removed); rev A 1 / 1 / 13 / 13 / 9, rev B 2 / 0 / 13 / 14 / 8 (MISMATCH / CONFLICT / REVIEW / COMPLIANT / NOT_EVALUATED) |
| Normal correction and batch rollback (live correction enabled in tests only) | `test_workflow`: 4300 line resolution → authorisation → verified correction → fact-by-fact revalidation; sequential and batch; injected failure rolls back the whole transaction |
| Read-only demonstration mode | `test_demo_mode`: both pages and the CLI refuse to write a corrected PDF by default |
| Input documents | Unchanged: every workflow test asserts the input SHA-256 |

### Before P3A (`p2-integrated`, cf8faa9)

Full suite 122 tests OK in 698 s; both pages served by Streamlit; inputs unchanged.

## 5. Risks

- **Generalisation is untested.** Only one representative P&ID (PSO-3005) exists, and recognition and association
  parameters were tuned on it. Other Tenova drawings may use different blocks, layers or export settings.
- **Correction is demo-only.** It changes only PDF vector graphics. Valve codes, tags, native attributes and the
  Autodesk model are not updated, so a corrected PDF disagrees with its own valve code (this is reported).
- **Specification semantics are assumed.** Rule semantics (priority, exceptions, size ranges) are a proposed model
  for the synthetic format, not Tenova's actual specification logic.
- **Performance:** about 35 s for analysis, about 40 s per verified replacement, about 30 s for revalidation, on
  one A1 sheet.
- **Session state** is in memory only: no persistence, no multi-user locking, no authentication beyond localhost
  binding.

## 6. Launch commands

```
cd ~/Projects/Tenova/tenova_valve_poc
git checkout p3a-correctness-hardening
source .venv/bin/activate
streamlit run app.py                         # main page (default, original demo) + page "Engineering validation"
python -m unittest discover -s tests         # full suite, about 12 minutes; needs inputs/ and tesseract
python -m evaluation.validation_eval         # P2C rev A/B findings (local output)
python -m evaluation.workflow_eval           # P2E end-to-end evidence (local output)
python -m evaluation.benchmark               # P2F synthetic benchmark + heatmap
python -m evaluation.association_eval        # P2B association evidence (local output)
python -m evaluation.p2d_evidence            # P2D replacement evidence (local output)
```

The five-minute demo is in `DEMO_SCRIPT.md` and the architecture in `docs/ARCHITECTURE.md`.

## 7. High-risk files for the independent re-verification (P3B)

Ordered by consequence of a defect. The P3A changes to each are traced in `P3A_REMEDIATION_REPORT.md`.

1. `replacement/ownership.py`, `replacement/vector_replace.py`, `replacement/apply.py`,
   `replacement/contentstream.py`: symbol ownership, fail-closed structure checks, independent verification and
   the PASS/FAIL/INCONCLUSIVE acceptance policy (C-01, M-01).
2. `demo_mode.py` and its call sites (`workbench.approve`, `review.apply_corrections`, `engine.py` CLI): the
   read-only gate.
3. `review.py`: resolutions vs authorisation (M-05), freshness binding (M-02), the transaction and publication
   (section 7 of the review), fact-by-fact revalidation (M-03).
4. `validation/execute.py`, `validation/rules.py`, `validation/psm.py`, `validation/run.py`: three-valued
   evaluation, identity certainty, sizes, extraction completeness, drawing scope (H-03 to H-07, M-04, M-06).
5. `association/network.py`, `association/associate.py`: port contacts and evidence independence (H-01, H-02).
6. `recognition/primitives.py`: layer attribution from the content-stream interpreter.
7. `pages/1_Engineering_validation.py`, `app.py`: safety controls (no preselection, read-only notices).
