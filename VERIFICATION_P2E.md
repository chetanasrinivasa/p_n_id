# Phase P2E: integrated engineering workflow, verification report

Internal PoC, DEMO ONLY. Run on 2026-12-17; everything ran locally.

> **Data provenance.**
> - **Actual:** the drawing PSO-3005 and the PSM.
> - **Synthetic:** the specification `SYN-VSS-001` rev A, not a customer requirement.
> - **Customer-derived evidence** (corrected PDF, change report, images) is written to `evaluation/results/p2e/`.
>   It is git-ignored and not committed.

## 1. Workflow and quality gate

Page **Engineering validation** (`streamlit run app.py`, then the sidebar page). The steps, with the code for each:

| # | Step | Implementation | Verified by |
|---|---|---|---|
| 1 | Upload the P&ID, the specification and the optional PSM | `review.set_inputs`: content-hashed; any change discards analysis, decisions and corrections | test_guards, P2C tests |
| 2 | Recognise valves, derive pipelines, validate | `review.analyze`: P2A + P2B + P2C | P2C tests |
| 3 | Review multiple findings; approve or reject each independently | `review.decide`: reviewer required; conflicts need an engineer-chosen type; no overwrite | P2C tests, page test |
| 4 | Apply approved replacements, sequentially or in a batch | `review.apply_corrections`: each step is the verified P2D vector replacement on the previous step's output; one transaction | TransactionTest |
| 5 | Download the corrected PDF and the change report | `corrected_pdf_bytes` (SHA-checked), `change_report_json` | TransactionTest, page test |
| 6 | Revalidate the corrected drawing | `review.revalidate`: fresh recognition + pipeline + validation on the corrected copy, compared with the original findings | TransactionTest, page test |

**Safeguards:**

| Safeguard | Mechanism |
|---|---|
| Stale approvals | Decisions carry the `analysis_id` (input hashes + recognizer + association versions). `check_current` refuses on mismatch. Changed inputs discard everything. The working drawing and specification are re-hashed before each transaction. |
| Duplicate corrections | An applied finding is refused, as is the same finding or symbol twice in one request. Independently, the P2D engine re-detects the symbol and refuses if it is no longer the reviewed type (shown in the earlier probe: 4305 → globe, then → gate, is refused as "Stale or ambiguous detection"). |
| No failure recorded as success | Any refusal, failed verification or exception aborts the whole transaction. Intermediate files are deleted; the current corrected PDF is unchanged and no finding is marked applied. Every requested finding gets an outcome: *verified in this transaction, rolled back* / *refused or failed verification* / *not attempted*. |
| No silent overlay fallback | Only `replacement.apply.apply_vector` is used; there is no overlay path in P2E. |
| Original never modified | Uploaded bytes are copied to a temporary working folder. Edits use in-memory copies, and outputs are new files. Every test's tearDown asserts the repository input's SHA-256 is unchanged. |
| Native attributes | `OUTPUT_NOTICE` appears on the page, in the change report and in the validation report: valve codes, tags and native attributes are **not** updated, and the PDF is **not** an updated native Autodesk Intelligent P&ID project. Revalidation shows the consequence: corrected valves report a valve-code / symbol inconsistency. |

**Audit log:** structured events kept for the session:
- `inputs_loaded`, `inputs_changed`, `inputs_removed`;
- `analysis`, `analysis_failed`;
- `decision`;
- `correction_started`, `correction_applied`, `correction_failed`;
- `revalidation`.

Each event records the actor, hashes and outcomes. The log is included in both reports and shown on the page.

## 2. End-to-end result on PSO-3005 (`python -m evaluation.workflow_eval`)

Engineer decisions:
- approve 4300 (MISMATCH, ball required) and 4307 (MISMATCH, gate required);
- approve conflict 4305 resolved to gate;
- reject 1179 (duty not shown).

4300 was applied as a sequential step, then 4307 and 4305 as one batch on top of it.

| Valve | Change | Transaction | Input → output SHA-256 | Layer (OCG object) | Replacement source | Verification checks |
|---|---|---|---|---|---|---|
| 4300 | butterfly → ball | 1 | `d3fd81063fec` → `0b9806855f8d` | I15P FITTINGS (110) | legend | 21/21 |
| 4307 | butterfly → gate | 2 | `0b9806855f8d` → `41015fe44a8a` | I15P FITTINGS (110) | drawing block | 21/21 |
| 4305 | butterfly → gate | 2 | `41015fe44a8a` → `0e6d53781dad` | I15P FITTINGS (110) | legend | 21/21 |

- **Original drawing unchanged:** yes, sha `d3fd8106…`.
- **Before/after crops** (`evaluation/results/p2e/before_after.png`, local): the three bodies are replaced; tags,
  pipes, flanges and the neighbouring tee are untouched.

**Revalidation of the corrected copy** (fresh recognition, association and validation with the same spec and PSM):

| | MISMATCH | CONFLICTING | REVIEW | COMPLIANT | NOT_EVALUATED |
|---|---|---|---|---|---|
| Before | 2 | 1 | 9 | 16 | 16 |
| After | **0** | 1 | 9 | **18** | 16 |

- 4300 is now COMPLIANT (ball) and 4307 is COMPLIANT (gate).
- 4305 is a gate but stays **CONFLICTING_RULES**. The specification conflict (two priority-90 rules) is a property of
  the specification. The engineer's resolution is recorded, not written back into the rules, so it is correctly
  not reported as compliant.
- All 41 other findings are identical before and after.
- The valve code `AF5316` (F = butterfly in the PSM key) is unchanged, so corrected valves report a code
  *inconsistency*. This is expected and stated.

**Timings** (this machine, while the test suite ran in parallel):

| Step | Time |
|---|---|
| Analysis | 35 s |
| Sequential step | 52 s |
| Batch of 2 | 92 s |
| Revalidation | 30 s |

Each step is dominated by the P2D verification (independent re-detection, renders, layer checks): about 38 s per
replacement when run alone.

## 3. Tests (`tests/test_workflow.py`, 4 tests, 272 s)

| Test | Type | What it shows |
|---|---|---|
| `test_guards` | negative | Each of these is refused: no confirmation; no reviewer; empty selection; rejected or undecided finding; approved with nothing to correct (provisional "would comply"); duplicate in one request; working copy tampered with; stale decision (another `analysis_id`). Also: revalidation before any correction is refused; nothing is written; a changed specification discards pending corrections. |
| `test_sequential_batch_duplicate_revalidate_report` | positive | Sequential, then batch on top. The input/output hash chain is consistent. All checks pass. The duplicate is refused. The PDF is stamped DEMO ONLY exactly once. Revalidation passes: 4300 and 4307 COMPLIANT, 4305 still CONFLICTING with gate, codes inconsistent, others unchanged. The change report has the notices, corrections and audit events. |
| `test_failure_rolls_back_whole_transaction` | failure path | Step 1 verifies, step 2 fails verification (injected). Result: FAILED_NO_CHANGES with per-finding outcomes; no applied record; no output or intermediate file; corrections still pending; audit has `correction_failed`. A *real* engine refusal (reviewed type no longer re-detected) is also a failed transaction, not success. |
| `test_page_approve_apply_revalidate_download` | UI (Streamlit AppTest) | Upload, Run validation, approve the first mismatch from the page. Apply is disabled until confirmed. Apply 1 correction gives "applied and verified"; Revalidate gives "as expected". |

## 4. Regression

`python -m unittest discover -s tests` gives **Ran 114 tests in 683 s, OK**: 110 earlier tests plus 4 P2E tests. The run was in parallel with the evidence run.

## 5. Limitations

1. Transactions apply replacements one after another. Each step re-verifies the whole page, so a batch of n takes
   about n × 40 s. No parallel edit is attempted.
2. Only valve body symbols that P2D can replace (classified, with a valve number read by OCR at the symbol, and a
   replaceable vector selection) can be corrected. The three P2D refusal cases remain refusals.
3. An engineer's conflict resolution or acceptance is recorded in the audit and report. It does not change the
   specification, so revalidation still reports the conflict.
4. Session state is in memory (Streamlit session). Reports must be downloaded; there is no persistent store or
   multi-user locking.
5. Revalidation compares findings by symbol position (within 1 pt). It is a check of this workflow's own edits, not a
   general drawing-comparison tool.
