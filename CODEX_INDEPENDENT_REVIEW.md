# TENOVA P&ID Engineering Intelligence — Independent P3 Review

**Reviewed:** 2026-12-17. **Demonstration assessed:** 2027-12-18.
**Branch:** `p2-integrated`. **Commit:** `1511ccad06d0184a779e3c7ecc9b3b3feaec8937`.
**Scope:** correctness review only. No application source, tests, dependencies, customer inputs or Git history were changed. No remote services, uploads, pushes or other review agents were used. This report is the only repository deliverable; experimental programs and document copies are local under `/tmp/tenova_codex_p3/`.

## 1. Executive summary

**Recommendation: NO-GO for the demonstration as scripted, particularly the claim of safely verified vector correction.** A read-only, explicitly limited internal walkthrough remains possible. This recommendation does not mean the demonstrated 4300 correction is itself known to be wrong.

The ordinary example works: drawing-derived context for 4300 was reproduced without consulting a specification; its vector replacement and fresh revalidation succeeded; an injected batch failure rolled back correctly. The synthetic recognition results also reproduced exactly.

However, an adversarial local copy of the real drawing demonstrated **unrelated same-layer geometry being deleted while all 21 integrity checks passed**. A second independent fixture assigned a valve to a disconnected neighbouring pipeline and marked the result **algorithmically_supported**. Specification tests exposed false compliance, missed requirements and authoritative mismatches based on uncertain evidence.

There are **1 CRITICAL, 7 HIGH and 6 MEDIUM findings** below. The passing regression suite is useful regression evidence, but it does not establish these safety properties. Several existing tests actually encode the problematic assumptions.

### Independently reproduced results

| Check | Result in this review | Interpretation |
|---|---|---|
| P2F synthetic benchmark, seed 11 | 652/704 correct; 288/288 five-degree rotations; 80/80 random angles; zero wrong types or false accepts | Confirms reported numbers on transformed legend geometry |
| Two existing real-drawing recognition regions | 21/21 target valves classified correctly; zero valve false positives on eight annotated negatives | Development-set consistency, not unseen-drawing accuracy |
| Real-drawing association against existing annotation | 13 correct assignments, two acceptable uncertain results, 11 unresolved, zero wrong | Annotation is AI-authored after seeing results; not independent engineering ground truth |
| Real drawing, specification rev A, actual PSM | 2 MISMATCH, 1 CONFLICTING_RULES, 9 REVIEW_REQUIRED, 16 COMPLIANT, 16 NOT_EVALUATED | Reproduces reported baseline |
| Actual PSM extraction | 53 classes; four extraction notes; AD01JR drain range 0.5–2 inches | Reproduces extraction and the 3-inch drain mismatch |
| Clean integrated correction of 4300 only | APPLIED; fresh revalidation PASS; 4300 COMPLIANT as ball; code inconsistency retained | Total mismatches become **1**, not zero, because 4307 was deliberately left unchanged |
| Actual first correction, injected second-step refusal | FAILED_NO_CHANGES; no applied ledger entries, no head, no transaction directory | Rollback works on this tested failure path |
| Unrelated stroke inside 4300 envelope | Ten paths removed instead of nine; unrelated stroke absent; **21/21 PASS** | Critical false assurance |
| Nearby disconnected pipe fixture | Both ports displaced 2 points onto the wrong run; association supported | Incorrect engineering context can become “certain” |
| Selected existing regression tests | **29 tests passed in 5.426 seconds** | Focused regression check only; full 122-test suite was not rerun |

## 2. Architecture and actual execution paths

Read `DEVELOPMENT_STATUS.md`, `DEMO_SCRIPT.md`, `docs/ARCHITECTURE.md`, all six `VERIFICATION_P2A.md`–`VERIFICATION_P2F.md` reports, and the relevant implementation, evaluations and tests.

The separation into recognition, association, rule extraction/execution, and replacement is reasonable for a PoC. The main architectural correctness problem is that certainty and geometry ownership are inferred heuristically and then treated as authoritative across module boundaries.

### Engineering validation page

1. `pages/1_Engineering_validation.py:141` calls `review.set_inputs`; content changes clear analysis, decisions, correction state and revalidation.
2. `review.py:103` calls `workbench._detect_generalized`, then `pipeline_context`; `validation.run.analyze` extracts rules and PSM data and evaluates drawing facts.
3. Recognition uses **PyMuPDF `get_drawings()`** through `recognition/primitives.py:47`. Association and replacement instead use the custom content-stream interpreter. Thus they do **not** share one completely consistent PDF interpretation.
4. `association.scene.build_scene` constructs a process network from configured layers, embedded text, ports, leaders and geometry. No specification is passed into this stage.
5. `validation/execute.py:56` constructs facts; `evaluate` selects governing rules and emits findings. Rejected/unknown recognition candidates do not become valve findings (`validation/run.py:36`).
6. `review.decide` records an individual approval/rejection. `review.apply_corrections` builds a single-rule replacement request for each approved finding and chains `replacement.apply.apply_vector` over temporary outputs.
7. `apply_vector` re-detects the original symbol, edits an in-memory document, saves a pending file, reopens it for verification, and renames it only after verification succeeds.
8. `review.revalidate` recognizes and associates the corrected copy and evaluates it again. Recognition caches are keyed by drawing hash; a new corrected hash obtains new results. Its comparison criterion is narrower than full engineering equivalence (M-03).

### Main page and command line

The main page is a separate workflow: `workbench.run_validation` defaults to the fixed-dimension baseline detector, and `workbench.approve` defaults to the **overlay** correction path (`workbench.py:262`, `workbench.py:458`). Generalized detection and true vector replacement are selectable. The generalized main-page single-rule decision still matches principally by valve number (`workbench.py:175`); automated context is shown separately and the engineer manually confirms association. `engine.py:119` CLI uses the original baseline/overlay workflow.

Consequently, opening the application or running `engine.py` does not automatically exercise the integrated validation/vector-replacement path. The main-page banner and scope text also retain overlay-era descriptions (`app.py:155`, `app.py:187`); demonstration narration must identify the active path accurately.

## 3. Findings

Severity reflects engineering consequence, including a false safety verification. “Before demo” refers to the current live validation/correction script, not a read-only review of evidence. A deferral requires explicitly excluding the affected behaviour and claims.

### C-01 — CRITICAL — Envelope selection deletes unrelated same-layer geometry and verification approves it

**Sources:** `replacement/vector_replace.py:131`–`170`, `replacement/vector_replace.py:343`–`362`; `replacement/apply.py:190`–`204`, `replacement/apply.py:277`–`293`.

**Reproduction and evidence:** On a temporary copy of PSO-3005, locate 4300 by its recognized number. Insert a separate stroked line in the existing fittings content stream, with the same graphics state and OCG, between canonical coordinates `(0.12, 0.47)` and `(0.31, 0.47)` in the valve frame. This is an independently defined unrelated fixture stroke, approximately 3.24 points long. Run the real `apply_vector` API with confirmation, with no mocked detection or verification. Result:

```text
marker before: 1 path
paths removed: 10 (ordinary 4300 has 9)
marker after: 0 paths
verification: passed=True, 21/21 checks passed
original customer drawing: unchanged
```

The selection includes every eligible path wholly inside the envelope. Classification of the selection plus surroundings proves that a valve is present; it does not prove every selected path belongs to that valve. Verification obtains its removal whitelist from that same selection, and the rendered comparison exempts the entire envelope. Both therefore accept the extra deletion. Same-OCG checks do not establish semantic ownership.

**Engineering impact:** A correction can erase an unrelated fitting detail, stroked note or other vector mark in the body region and export an apparently verified document. This reproduction establishes the defect, not that such damage occurred in the unmodified demo drawing.

**Minimal fix:** Refuse replacement unless selected paths can be accounted for as the source symbol, including residual/extraneous geometry. Carry a separately established ownership set into verification; unexplained paths must remain byte-identical or cause refusal. Do not simply whitelist every envelope path or mask arbitrary changes throughout the envelope.

**Missing test:** Same-layer independent stroke wholly inside the envelope, including around its edge. Assert either preservation or refusal, and no “all checks passed” output when it disappears.

**Before demo: YES** for live correction presented as safely verified. The present “21 independent checks” assurance is disproved.

### H-01 — HIGH — Valve ports can attach to a farther disconnected line instead of exact pipe contacts

**Sources:** `association/network.py:208`–`228`; `association/associate.py:197`–`225`; `validation/execute.py:25`, `validation/execute.py:38`–`50`.

**Reproduction:** Give a horizontal valve ports `(91.5,100)` and `(108.5,100)`. The correct QCW pipe touches each port exactly and has a branch there, giving each contact degree two before inserting the valve. A disconnected QCR line has degree-one endpoints at `(91.5,98)` and `(108.5,98)` and bends away to its own clearly tagged run at y=60. Both line tags attach unambiguously. The algorithm chooses the QCR free ends 2 points away in preference to the exact contacts. Observed result: `algorithmically_supported`, QCR/AD01JR instead of QCW/AD01JS. Appendix B gives the complete scene.

**Cause/impact:** `(free or cands or [None])[0]` ranks free ends above geometric distance and does not validate pipe direction or competing contact ownership. The wrong fluid/class can become a “certain” rule selector and authorize an unsuitable symbol replacement.

**Minimal fix:** Prefer exact, direction-compatible contacts; retain competing viable snaps as ambiguous. Validate both port attachments against the valve axis and actual local geometry before creating an authoritative inline edge.

**Missing test:** Exact degree-two contact versus nearby degree-one endpoint, including a different fluid/class and matching nominal size.

**Before demo: YES** for claims that supported associations cannot be wrong; otherwise restrict the demonstration to individually reviewed fixture associations and disclose this counterexample.

### H-02 — HIGH — Two walks reaching one tag are called independent corroboration across reducers

**Sources:** `association/associate.py:170`, `association/associate.py:197`–`219`; `association/network.py:399`–`431`.

**Reproduction:** Make a rectangular pipe loop with a valve in the bottom edge, one tagged top edge, and a reducer gap on each vertical side. Both valve walks reach the **same tag `L01` on edge 0**, after crossing different reducers. The result is `algorithmically_supported`, with the reason “same line number reached independently in both directions.” This was executed as `nonindependent_sides` in `more_probes.py`.

**Engineering impact:** One remote observation beyond engineering boundaries can be promoted into certain local line context. The two traversals are not two independent line-number observations; missing local tags or class changes can be concealed by the loop.

**Minimal fix:** Track evidence identity and path overlap; reaching the same tag/edge is one observation. Keep a boundary-crossing result provisional unless there is independent local evidence resolving those boundaries.

**Missing test:** Bypass/loop with shared terminal tag and reducers or unknown inline components on both paths.

**Before demo: YES** for unrestricted “both directions proves context” claims. 4300 itself reaches distinct tags L11 and L07, so this particular duplicate-evidence defect was not observed for 4300.

### H-03 — HIGH — Uncertain evidence can exclude rules or exceptions and yield authoritative results

**Sources:** `validation/execute.py:80`–`90`, `validation/execute.py:115`–`123`, `validation/execute.py:142`–`180`; `tests/test_validation.py:118`–`122`.

**Reproduction A:** A butterfly has certain number 4300 but a **provisional** QCW association. Rule LOW (priority 1) requires butterfly for 4300. Rule HIGH (priority 100) requires gate for QCR. HIGH is excluded as “no” on the provisional fluid non-match; the final result is **COMPLIANT** under LOW. The real fluid has not been established, so HIGH cannot safely be excluded. Changing LOW to require ball similarly permits an authoritative MISMATCH.

**Reproduction B:** A valve has unknown number, certain QCW fluid and classified butterfly geometry. A QCW gate rule lists 4300 as an exception. The exception is ignored because the number is unread, and the result is **MISMATCH**, although this could be the excepted valve.

**Engineering impact:** Both false compliance and false violations. This contradicts the broad claim that uncertain applicability never gives an authoritative mismatch. The existing provisional-non-match test explicitly expects exclusion, so passing it does not establish correctness.

**Minimal fix:** An untrusted non-match remains unknown unless independent evidence excludes the alternative. Unknown identity makes an ID-based exception unresolved. Propagate those unknowns through priority selection.

**Missing tests:** Lower definite rule plus higher uncertain contradictory rule; unknown identity with exceptions; both COMPLIANT and MISMATCH cases.

**Before demo: YES** for the advertised uncertainty guarantee; the fixed rev A example alone does not exercise these cases.

### H-04 — HIGH — Mixed-fraction nominal size is misparsed as an inverted range

**Sources:** `validation/rules.py:24`, `validation/rules.py:89`–`102`, `validation/rules.py:160`–`174`.

**Reproduction:** Put `1-1/2` in the Size (in) column of an otherwise valid generated rule requiring gate for 4300. Extraction returns `size_min=1.0`, `size_max=0.5`, with **no extraction issues**. Evaluate a 1.5-inch butterfly against it: **NOT_EVALUATED**, “no rule applies.” The nominal size should be 1.5 inches, making this rule applicable.

**Engineering impact:** Requirements for common small-bore sizes silently disappear. Inverted ranges such as `24-18` are also accepted. Arbitrary malformed numeric cells can instead raise exceptions and stop analysis.

**Minimal fix:** Parse a complete nominal size before trying a range grammar, distinguish mixed fractions from range separators, validate positive bounds and `min <= max`, and report row-level parse failures.

**Missing tests:** Exact `1-1/2`, `2-1/2`, mixed-fraction range endpoints, inverted ranges, zero denominators and invalid cells.

**Before demo: NO** if only the inspected supplied rev A/B tables are used and size-format coverage is explicitly limited; **YES** before demonstrating arbitrary uploaded size rules.

### H-05 — HIGH — Incomplete specification extraction still permits COMPLIANT decisions

**Sources:** `validation/rules.py:133`–`177`; `validation/run.py:31`–`39`; `validation/execute.py:126`–`180`.

**Reproduction:** Generate two rules for 4300: LOW requires butterfly at priority 1; HIGH requires gate but has an unparseable priority `high`. HIGH is reported as an extraction issue and removed. Execution ignores the issue and returns **COMPLIANT** under LOW. Unrecognized table headers can also be skipped without an issue for that table.

**Engineering impact:** A missing conflicting or overriding requirement is presented as proof of compliance. A visible extraction warning does not make the individual COMPLIANT finding valid.

**Minimal fix:** Treat extraction completeness as a prerequisite for authoritative compliance/correction. Conservatively return REVIEW_REQUIRED for potentially affected scopes, or block rule execution until the incomplete extraction is resolved. Keep failed rows with provenance.

**Missing test:** Valid applicable rule plus failed potentially applicable row, including duplicate IDs and a second table with an unrecognized header.

**Before demo: NO** for the supplied tables independently checked to have zero extraction issues; **YES** before claiming malformed or partially supported specifications remain safely validated.

### H-06 — HIGH — OCR conflicts and very low confidence can become certain valve identities

**Sources:** `recognition/ocr.py:54`–`62`, `recognition/ocr.py:111`–`119`; `validation/execute.py:56`–`65`; `association/linenumber.py:112`–`128`.

**Reproduction:** Supply a candidate with `ocr.status='ocr_conflict'`, conflicting readings 4300 and 4309, and `valve_number=None`. Give its embedded label number as 4300. `valve_facts` returns `(4300, certain, valve label (drawing text))`, and a per-ID rule produces MISMATCH. The explicit conflict was discarded when the candidate number became None. Separately, `_parse('4300', ... confidence='0')` accepts 4300 with confidence 0.0; OCR-only identities are still treated as certain. Multiple nearby embedded label numbers are not reconciled as a set either.

**Engineering impact:** Findings can be attached to an uncertain or incorrect valve identity. The later replacement OCR guard may refuse a conflict, which is useful, but it does not repair the incorrect validation result; a repeatable wrong OCR number can still agree with itself.

**Minimal fix:** Preserve identity conflicts as explicit facts, reconcile all credible readings and label candidates, and require corroboration or engineer resolution before promoting poor/conflicting OCR into certainty.

**Missing tests:** OCR crop conflict with one matching embedded label; competing embedded labels; OCR-only zero-confidence ID; duplicate IDs.

**Before demo: YES** for “uncertain OCR never produces an authoritative finding.” The known 4072 crop conflict must not be described as resolved solely because embedded text supplies a number. 4300's tested readings agree.

### H-07 — HIGH — Failed PSM extraction is treated as evidence that fluids/classes are prohibited

**Sources:** `validation/psm.py:82`–`93`, `validation/psm.py:99`–`105`, `validation/psm.py:173`–`193`; `validation/run.py:31`–`47`.

**Reproduction:** Load a locally generated Word XML fixture with no recognized fluid-index table. The loader returns an empty PSM model plus “no PIPING CLASS AND FLUID INDEX table recognised.” Run validation with the already extracted real-drawing facts: **all 21 distinct line tags receive PSM MISMATCH**, rather than an extraction-related REVIEW_REQUIRED/NOT_EVALUATED. No document was processed externally.

The supplied actual PSM also has four incomplete-block notes; skipped rows cannot establish a complete negative index for affected classes/services.

**Engineering impact:** A parser/layout failure becomes an engineering prohibition. Missing index data and a complete index that omits a fluid are different evidence states.

**Minimal fix:** Require extraction coverage before asserting a negative. An empty/unrecognized or affected incomplete index should block authoritative “unknown class/fluid” and “not permitted” outcomes. Retain the existing explicit/class-level/ambiguous size provenance.

**Missing tests:** Empty supported container, unfamiliar table layout, partially missing fluid block, and positive versus negative claims under incomplete extraction.

**Before demo: NO** if restricted to the supplied PSM and independently checked rows, with the four extraction notes disclosed; **YES** before demonstrating arbitrary PSM uploads as engineering validation.

### M-01 — MEDIUM — An inconclusive raster check is counted as a passed integrity check

**Sources:** `replacement/apply.py:294`–`307`; `review.py:344`–`345`; `pages/1_Engineering_validation.py:90`–`94`.

**Evidence:** A real 4071 ball-to-butterfly replacement returned overall PASS and **21/21 counted as passed**, while its raster check had `status='inconclusive'`: both original and corrected rendered regions classified as unknown. The detail says “not counted,” but `passed=True` causes the ledger/UI to count it. This is independent of C-01.

**Impact/fix/test:** The check total overstates evidence. Use explicit pass/fail/inconclusive states and report 20 passes plus one inconclusive in this case; make overall acceptance policy explicit. Test the displayed/exported count, not merely the detail string. Correct this claim before showing 4071 or saying all replacements pass 21 substantive checks.

### M-02 — MEDIUM — Freshness guards do not cover all files or the actual execution configuration

**Sources:** `review.py:92`–`94`, `review.py:166`–`175`, `review.py:305`–`311`, `review.py:396`–`406`; `workbench.py:165`–`205`; `recognition/library.py:112`–`126`.

**Evidence:** After approval, changing the temporary spec and PSM left `check_current` satisfied. Revalidation reached its analysis call with those changed files; this call was intercepted to isolate the freshness guard, not claimed as successful independent revalidation. Restoring the spec but leaving the PSM invalid allowed a pending correction to reach the replacement function, where a test sentinel refused it. Apply hashes drawing and spec, but not PSM; revalidate hashes only corrected output. `analysis_id` includes stored upload hashes and two version strings, not rule-engine/PSM/parser versions or configuration content. Caches similarly rely on version labels; changing tolerances without bumping the label can reuse old context.

**Impact/fix/test:** Results and audit input hashes can disagree after out-of-band changes. Hash every active input and relevant configuration at decision/apply/revalidate boundaries; use an execution fingerprint for caches. Test changed PSM/spec/legend/config and engine-version changes. **Normal UI reuploads do clear state correctly**; no stale approval through that ordinary path was demonstrated. This is not a fixed-fixture demo blocker.

### M-03 — MEDIUM — Revalidation PASS does not establish unchanged engineering context or persist the full new findings

**Sources:** `review.py:410`–`440`; `review.py:200`–`217`; `pages/1_Engineering_validation.py:110`–`127`.

**Evidence:** Matching is by centre within one point. Uncorrected results compare only `(status, symbol_type)`; corrected results compare expected type/status. Valve identity, line, fluid, class, rule IDs, required type, PSM results and certainty are not compared. Mutating those fields while retaining status/type satisfies the comparison predicate. The saved revalidation record contains summary/comparison rows, not the complete freshly computed findings/ruleset. The regular validation report/table retain original findings with revalidation attached separately.

**Impact/fix/test:** “As expected” can conceal changed context or a new PSM violation, and displayed baseline findings can be confused with current output findings. Persist the complete new result with its hashes; compare relevant engineering facts and PSM checks, and identify the document revision described by each table/export. Test same status/type with changed ID, line, governing rule, certainty or PSM result. Do not present PASS as a full engineering-equivalence certificate.

### M-04 — MEDIUM — Missing synthetic keywords are promoted to “customer document” provenance

**Sources:** `validation/rules.py:124`–`129`, `validation/rules.py:169`–`177`; `pages/1_Engineering_validation.py:177`–`180`.

**Evidence:** On a temporary copy of SYN-VSS-001, remove the two visible keyword phrases `SYNTHETIC` and `DEMONSTRATION ONLY`. The document still identifies itself as SYN-VSS-001, retains the invented-rules explanation and synthetic PDF metadata, and extracts all eight rules, but receives `synthetic=False`. The UI then labels it **customer document**. The supplied original PDFs are correctly labelled synthetic.

**Impact/fix/test:** Absence of a keyword is not affirmative customer provenance. Use unknown/unverified provenance by default and explicit fixture provenance for the supplied synthetic specs; require an affirmative source assertion to label a customer requirement. Test lower-case/missing banners and metadata-only provenance. Use only unchanged supplied synthetic files for the demo.

### M-05 — MEDIUM — Approval does not explicitly resolve uncertain applicability; conflict choice is preselected

**Sources:** `review.py:130`–`163`, `review.py:262`–`287`, `review.py:325`–`329`; `pages/1_Engineering_validation.py:260`–`271`.

**Evidence:** A classified butterfly with unresolved pipeline context and a fluid-scoped gate rule is REVIEW_REQUIRED. `decide(..., 'approve', 'QA')`, with no note/context resolution, records a vector correction proposal to gate. `_check_correctable` checks classification/number but not resolution of the uncertain applicability. The integrated replacement request then describes it as MISMATCH. For genuine conflicts, the API correctly requires a `resolved_type` from the competing types; the UI, however, preselects the first type and allows a blank rationale. A name is self-entered, not an authenticated engineering identity.

**Impact/fix/test:** Generic approval can be mistaken for confirmation of missing duty, pipeline or rule applicability. Require an explicit recorded override/resolution of the specific uncertainty and conflict rationale; start conflict selection with no choice. Keep acceptance of an uncertain finding distinct from authorization to replace it. Test duty unknown plus a definite lower rule, conflict selection without deliberate choice, and an unresolved association approval. For the demo, approve only 4300's certain mismatch; omit the optional conflict/uncertain correction scenario until authorization is made explicit.

### M-06 — MEDIUM — Multi-page recognition is accepted while integrated association and evidence cover page one

**Sources:** `recognition/documents.py:82`–`83`; `recognition/pipeline.py:84`; `association/associate.py:256`–`262`; `association/scene.py:154`–`157`; `validation/run.py:29`–`38`; `pages/1_Engineering_validation.py:35`.

**Evidence by execution-path inspection:** Recognition iterates every page. The integrated association call does not supply page numbers and builds only page zero. Validation nevertheless evaluates candidates from every page, giving later-page valves missing context; evidence rendering also uses page zero. Replacement eventually refuses documents with more than one page (`replacement/apply.py:79`). This is inconsistent acceptance rather than complete multi-sheet support.

**Impact/fix/test:** Later-page valves can be omitted from useful findings or shown with the wrong page crop. Minimally reject multi-page engineering validation at ingestion and state the scope. Test a two-page drawing with a valve on page two. The existing shared-stream test checks a lower-level edit, not this integrated path. The supplied single-page demo is unaffected.

## 4. Recognition robustness assessment

### What the numerical claims actually measure

| Metric, seed 11 | Independent result |
|---|---:|
| Positive objects | 704 |
| Correct classification | 652 / 704 = 92.61% |
| Detected positives, including abstentions | 672 / 704 = 95.45% |
| Correct among detected positives | 652 / 672 = 97.02% |
| Correct among committed positive decisions | 652 / 652 = 100% |
| Ambiguous positives | 14 / 704 = 1.99% |
| Unknown positives | 6 / 704 = 0.85% |
| Undetected positives | 32 / 704 = 4.55% |
| Rejected positives | 0 |
| Five-degree rotation suite | 288 / 288 correct |
| Random-angle suite | 80 / 80 correct |
| Classified false accepts on 80 negative/out-of-scope objects | 0 |

These agree with the committed P2F results and verification report. “Precision 1.000” is precision of committed class predictions under this benchmark's scoring definition (`evaluation/benchmark.py:391`–`407`). It is not 100% detection recall, OCR accuracy, association accuracy or end-to-end engineering correctness. Abstention includes ambiguous/unknown outcomes; missed objects never enter the candidate inventory at all.

The generation/scoring code is transparent, but **favourable to this recognizer**: `evaluation/benchmark.py:224`–`227` derives synthetic symbols from the same `Library` used by recognition, via `evaluation/synthetic.py:39`. The rotation and random-angle results test these shapes under transformations, not unseen CAD symbol variants. Most factors are separate suites rather than difficult joint combinations. Vector centre-line extraction discards stroke width and rasterizes at a fixed width (`recognition/classify.py:22`, `recognition/classify.py:33`–`53`), so the stroke-width sweep is a substantially easier test for this vector implementation than for a raster recognizer. The documentation mostly discloses these limitations; the results should retain those qualifications in the demo.

### Candidate grouping, normalization and blind spots

- End-pair grouping is rotation/scale normalized through a canonical frame, with signature ambiguity/rejection. It is not based on one primitive count. **The baseline still is:** horizontal fixed dimensions, at least five fills and expected end strokes (`engine.py:37`–`50`).
- Generalized proposals still require configured absolute end lengths 4–40 points, spacing/length ratio 1.3–2.2, approximately equal end strokes, and strict parallel/perpendicular tolerances (`recognition/candidates.py:115`–`172`). Gap proposals require 8–40 point gaps and suitable pipe strokes (`recognition/candidates.py:176`). These explain 4× scale misses and many distorted-aspect misses.
- Primitive subsets use a local envelope; suppression uses centre distance rather than independently established object identity (`recognition/pipeline.py:59`–`68`). Close/nested valves, combined paths and extra ink need stronger adversarial coverage. Split-stroke merging is useful but does not establish ownership of the merged pieces.
- At least one apparent port contact is enough for classification; that contact can come from other nearby geometry (`recognition/features.py:63`–`83`). It is not a reconstructed process connection.
- Unknown/rejected candidates are excluded from engineering findings. In this run the full inventory had 253 candidates, including 192 unknown and 17 rejected; only 44 classified/ambiguous target-type candidates became findings. Unproposed objects are absent from all those totals. A clean findings table is not evidence of whole-sheet coverage.
- No hidden generalized detector coordinate keyed specifically to target 4300 was found. Drawing-specific calibration is still extensive: configured legend boxes, exclusions/layer roles, fixed tag crops (`recognition/ocr.py:30`–`39`), geometric tolerances, and the fixed stamp rectangle (`replacement/apply.py:23`). The stamp location is blank-checked and fails safely on incompatible sheets.
- OCR does not normalize a noisy value against a desired spec value. Line parsing keeps raw text and records notation normalization; the main conflict defects are loss of certainty information (H-06), not silent PSM-based value correction.

The two real regions reproduce nine butterflies and 12 balls correctly, with 13/17 tagged target detections read correctly and four unread. The annotations and tuning come from the same sole customer P&ID. There is no independent whole-sheet recall denominator, no unseen-drawing test and no evidence establishing production robustness.

## 5. Connectivity and valve 4300

**4300's association is drawing-derived in the implementation.** This review's reproduced record has centre `(342.60,535.18)`, ports on network nodes 27/28, valve inline edge 191, 24-inch embedded label, and line `QCW-24"-AD01JS-FA00.3695`. Its left walk reaches L11 via edges 33/32; the right reaches distinct tag L07 through the header. Tees and reducer-labelled gaps are recorded. Both tags have the same normalized line text and the label size agrees. No spec parameter is available to `associate.analyze`; drawing facts are constructed before rule execution. Synthetic fixture requirements were deliberately chosen to match these drawing identities, which is evaluation dependence, not runtime leakage into association.

The graph has sensible safeguards: signal layers are excluded; ordinary interior/interior crossings do not join; branch-entry walks stop; reducers/unknown gaps are recorded; conflicting clean tags can yield ambiguity. Existing tests cover simple crossings, tees, bypasses, remote leaders, missing/conflicting tags and reducers.

These do not establish general correctness. H-01 and H-02 are concrete counterexamples. Endpoint-to-interior contact is always interpreted as a junction; splitting an otherwise identical crossing line at that point changes graph topology (`association/network.py:112`–`141`). The probe changed junction count from zero to one without changing rendered line geometry; that fixture still remained unresolved, so no wrong line was claimed from that probe. Piping-class break symbols are not explicitly recognized. Gap pairing and reducer identification use proximity thresholds, and tag/leader attachment remains heuristic. Unknown inline geometry is traversed with a confidence downgrade rather than an independently established engineering boundary interpretation.

The reproduced 13/26 assigned annotated valves (nine supported, four provisional), two ambiguous and 11 unresolved are useful demonstration evidence. Across all 44 considered valves, 29 are unresolved. The annotation was made by the developer AI **after observing results**. These results substantiate that the software traces several useful runs on this drawing; they do not substantiate a reliable general pipeline/valve association capability or “zero wrong associations.”

## 6. Specification validation and approval assessment

The supplied actual PSM is really read from local DOCX XML. It is not a hardcoded replacement table. The actual AD01JR drain entry and range were recovered, and explicit/class-level/ambiguous range provenance is represented. Fluid-to-class applicability is separate from valve-selection rules. Operating conditions are explicitly unevaluated, duty is unknown, and size/range evidence must not be described as complete engineering suitability.

Priorities and equal-priority conflicts work on the exercised certain facts; the rev A conflict for 4305 is correctly present. An engineer's chosen replacement does not resolve the underlying specification conflict, and the implementation preserves that conflict on revalidation. Exceptions, incomplete extraction and provisional exclusion are less conservative than the advertised semantics (H-03–H-07).

The current eight synthetic rules are visibly labelled and normally retain provenance. There is no actual customer valve-selection specification to validate the proposed rule semantics against. In addition to M-04, the displayed “Drawing scope” in the synthetic specification is not represented in the RuleSet or checked against an extracted drawing identity (`validation/rules.py:69`–`78`, `validation/rules.py:124`). Identical valve numbers on another drawing are not sufficient evidence of applicability. Restrict the demo to the intended input pair and do not claim automatic drawing-scope validation.

## 7. PDF modification, verification, transactions and state

### Positive findings

- Replacement is a real content-stream edit on the tested inline Autodesk export, not an overlay fallback. Old selected vectors are removed, new geometry is mapped through the frame/CTM, and OCG **object identity** is checked.
- The normal 4300 saved output was freshly recognized as ball, with its tag and ports retained. A fresh integrated revalidation made it compliant while leaving its native valve code inconsistent, as documented.
- Verification reads the pending saved file (`replacement/apply.py:98`–`109`). It includes hashes, object comparisons, path comparisons, text, OCG state, ports, full-page render differences and layer-off comparisons. These are valuable, but not 21 independent proofs: several share selection metadata, parser assumptions or the classifier. Planned-coordinate comparison is implementation consistency, not an independent specification of the correct geometry. The raster recognizer also shares the feature signatures and reviewed frame.
- The shared top-level content stream is copied before editing; the selected existing shared-stream test passed. Original customer input remained immutable. Output uses a separate path, existing output paths are refused and failed verification is normally removed before publication.
- Tested batch refusal after one actual verified step removed intermediate files, left the ledger/head unchanged and produced FAILED_NO_CHANGES. Hash-checked downloads use the latest committed head. New successful corrections clear prior revalidation. Normal upload changes clear decisions and outputs; duplicate findings/symbols are guarded.

### Limits of those protections

C-01 defeats the core ownership guarantee despite those checks. M-01 additionally inflates pass counts. The parser is a partial interpreter, not a general PDF correctness boundary: `Do` Form XObjects are not traversed or explicitly rejected; inline-image termination is heuristic (`replacement/contentstream.py:59`–`64`); path/operand construction is not carried between streams even though graphics state is (`replacement/contentstream.py:147`–`155`, `replacement/contentstream.py:250`–`261`); direct dictionary OCG/OCMD cases and inherited/indirect resource layouts are not comprehensively resolved. Only the innermost named OCG is recorded. Dash is omitted from `_signature`, while colour patterns/ExtGState and clipping semantics are only partly interpreted (`replacement/vector_replace.py:106`–`110`).

These cases need explicit fail-closed format checks before broader use. They are **coverage limitations**, not claims that a silent corruption was experimentally demonstrated for every listed PDF construct. The actual supplied export has no Form XObjects and uses a structure the implementation was tuned to handle. Shared Form instances, nested transformations, persistent clipping, patterns, hidden overlapping geometry, duplicated OCG names and paths crossing content-stream boundaries remain inadequately tested. A fixed-resolution render diff and default layer configuration cannot prove correctness in every alternative visibility state.

The transaction's exception handler encloses the replacement call, not every progress callback, ledger extraction and final-copy operation (`review.py:323`–`346`, `review.py:363`). Disk/write failures or malformed change records need cleanup/audit tests. This review observed correct rollback on an engine refusal, not exhaustive crash consistency. Session-only audit and self-entered reviewer names are useful PoC records but are not durable engineering authorization.

## 8. Tests run, evidence and missing coverage

No new test files were added to the application. The following selected existing tests were run once:

```bash
PYTHONPATH=tests .venv/bin/python -m unittest \
  test_association.NetworkTest test_validation.ExecutionTest \
  test_replacement.TokenizerTest test_replacement.SharedStreamTest \
  test_benchmark.ScoringTest
# Ran 29 tests in 5.426s — OK
```

The prior 122-test full-suite result was treated as reported evidence, not independently re-certified. The benchmark was regenerated once from seed 11; the real drawing was analyzed, with its results reused for deterministic rule probes to avoid needless OCR repeats. Real editing was used for C-01, normal 4300, 4071, and the first step of the rollback test. Mocks were used only to inject the second-step failure and isolate state/freshness boundaries; they were **not** used for the critical false-success replacement, the wrong association, or the clean revalidation.

| Local evidence under `/tmp/tenova_codex_p3/` | Contents |
|---|---|
| `vector_probe.py`, `vector_probe.json`, `marker_input.pdf`, `marker_output.pdf` | C-01 reproduction, actual verification record and saved PDFs |
| `more_probes.py`, `more_probes.json` | Wrong port/run, non-independent loop, mixed fraction, uncertain approval |
| `probes.py`, `probes.json` | Provisional exclusion, partial rules, OCR conflict/confidence, PSM and size probes |
| `edge_probes.py`, `edge_probes.json` | Unknown exception and unrecognized PSM integration |
| `evidence.py`, `benchmark_results.json`, `analysis.json`, `region_check.json` | Regenerated benchmark and real-drawing evidence |
| `workflow_probe.py`, `workflow_probe.json`, `clean_corrected.pdf` | Real rollback/clean correction/revalidation and explicitly intercepted freshness tests |
| `verification_probe.py`, `verification_probe.json` | 4071 inconclusive raster check counted in 21/21 |

These temporary artifacts include customer-derived material and stay local; `/tmp` is not durable report storage. Reproduction detail for the highest-consequence findings is retained below. The missing tests attached to each finding are the priority follow-ups. Additional priorities are independently annotated full-sheet recall, detection outside candidate envelopes, crossing segmentation invariance, explicit class breaks, overlapping/shared PDF geometry, unusual graphics state, failed final publication, full input/config freshness, and revalidation changes that preserve status/type.

## 9. Demonstration and production readiness

### Tomorrow's demonstration

The fixed drawing, supplied rev A/B specs and normal 4300 path are reproducible. The demo must still clearly distinguish the original overlay workflow from vector correction and identify the specs as invented. The script's blanket assurances (“21 independent checks”, no wrong association, uncertainty never becoming authoritative, and safe unrelated-geometry preservation) are not supported.

Before retaining the live correction section, address **C-01** and validate its fix against same-layer residuals. Address **H-01/H-02/H-03/H-06**, or explicitly exclude their affected workflows and stop making their contradicted guarantees. The individual findings specify which other HIGH defects can be deferred by using the checked fixture formats. Do not apply uncertain-context or default conflict resolutions as part of this demonstration. A read-only walkthrough can show the measured examples, the known limitations and the review findings without presenting generated corrections as safety-verified engineering deliverables.

### Production limitations

There is no basis for production readiness: one development drawing, synthetic valve-selection requirements, non-independent annotations, unresolved detection/association recall, heuristic line-boundary interpretation, incomplete PSM extraction, no validated customer rule semantics, restricted PDF parsing, no native Autodesk/code/attribute updates, and session-only audit/state. Corrected PDFs intentionally disagree with unchanged valve identification codes. Durable approvals, revision/config binding, crash-safe publication, access controls and independent engineering acceptance are also absent or unproven. Synthetic invariance scores and the successful 4300 example cannot substitute for these.

## Appendix A — Reproduce the critical vector-selection failure

Run locally from the repository with the existing virtual environment. All writes below go to a new temporary directory. This changes only a local experiment copy of the drawing.

```python
from pathlib import Path
import tempfile
import fitz
import numpy as np
import engine
from recognition import library
from replacement import contentstream as cs
from replacement.vector_replace import frame_from_candidate, select_symbol
from replacement.apply import apply_vector

drawing = Path('inputs/214THP1-DOINA-PSO-3005-001-02.pdf')
spec = Path('demo_customer_spec.pdf')
root = Path(tempfile.mkdtemp(prefix='tenova_p3_repro_'))
candidate = next(c for c in engine.recognize(drawing)
                 if c['valve_number'] == '4300')
frame = frame_from_candidate(candidate)
marker = frame.to_page(np.array([[.12, .47], [.31, .47]]))
with fitz.open(drawing) as doc:
    page = doc[0]
    paths = cs.page_paths(doc, page)
    selected = select_symbol(paths, cs.oc_layers(doc, page), frame)
    ref = next(o for o in selected if o.stroked and not o.filled)
    m = page.transformation_matrix
    pm = np.array([[m.a, m.b, 0], [m.c, m.d, 0], [m.e, m.f, 1]])
    user = np.column_stack([marker, np.ones(2)]) @ np.linalg.inv(ref.ctm @ pm)
    stroke = ('\n%.8f %.8f m %.8f %.8f l S\n'
              % tuple(user[:, :2].ravel())).encode()
    xref = page.get_contents()[ref.stream]
    data = doc.xref_stream(xref)
    doc.update_stream(xref, data[:ref.start] + stroke + data[ref.start:])
    doc.save(root / 'input.pdf')

report = engine.inspect(root / 'input.pdf', spec)
change = apply_vector(root / 'input.pdf', spec, report,
                      root / 'output.pdf', confirm=True)
print('removed:', len(change['edit']['removed']))  # 10
print('passed:', change['verification']['passed'])  # True
print('checks:', sum(c['passed'] for c in change['verification']['checks']))  # 21
for name in ('input.pdf', 'output.pdf'):
    with fitz.open(root / name) as doc:
        count = sum(len(o.points()) == 2 and
                    np.allclose(o.points(), marker, atol=.001)
                    for o in cs.page_paths(doc, doc[0]))
    print(name, 'marker paths:', count)  # input 1, output 0
print('local evidence:', root)
```

## Appendix B — Reproduce the wrong pipeline association

This uses only the existing synthetic scene helpers; no customer PDF is needed.

```python
import sys
sys.path.insert(0, 'tests')
from test_association import pipe, htext, valve, run
from association.network import Scene

scene = Scene([
    pipe(0,100,91.5,100), pipe(91.5,100,91.5,140),
    pipe(108.5,100,300,100), pipe(108.5,100,108.5,140),
    pipe(91.5,98,80,98), pipe(80,98,80,60), pipe(80,60,0,60),
    pipe(108.5,98,120,98), pipe(120,98,120,60), pipe(120,60,300,60)
], [
    htext('QCW-24"-AD01JS-FA00.3695',145,100),
    htext('QCR-24"-AD01JR-FA00.3511',145,60)
], valves=[valve('v',100,100,number='4300')])
result, valves = run(scene)
v = valves['v']
print([result['network'].nodes[n] for n in v['port_nodes']])
# [(91.5,98.0), (108.5,98.0)] — true ports are on y=100
print(v['state'], v['line_tag']['normalized'])
# algorithmically_supported QCR-24"-AD01JR-FA00.3511 — wrong run
```

## Appendix C — Minimal deterministic rule counterexamples

```python
import sys
sys.path.insert(0, 'tests')
from test_validation import facts, rule, RS
from validation import execute, rules

print(rules._size('1-1/2'))  # (1.0, 0.5), should be (1.5, 1.5)
f = facts(state='provisional')
out = execute.evaluate([f], RS([
    rule('LOW', 'butterfly', 1, valve_ids=['4300']),
    rule('HIGH', 'gate', 100, fluid='QCR')
]))[0]
print(out['status'], out['governing_rules'])  # COMPLIANT ['LOW']
f = facts(vid=None)
out = execute.evaluate([f], RS([
    rule(req='gate', fluid='QCW', exceptions=['4300'])
]))[0]
print(out['status'])  # MISMATCH despite unresolved exception membership
```

**Final recommendation: NO-GO for the currently scripted live validation/correction demonstration.**
