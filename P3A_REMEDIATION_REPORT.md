# P3A remediation report: correctness and integrity hardening

Branch `p3a-correctness-hardening`, from `p2-integrated` 1511cca (tagged `p2-integrated-reviewed`, the reviewed
baseline). Date 2026-12-17. Internal PoC, **not production software**.

This report answers `CODEX_INDEPENDENT_REVIEW.md` (unchanged; SHA-256 `413abef7…b6c0d`), which returned NO-GO with
1 CRITICAL, 7 HIGH and 6 MEDIUM findings. It records what was reproduced, what was changed and what the tests show.
**It does not certify that the findings are closed.** The status column is the developer's assessment; a second
independent review decides whether the fixes are adequate.

## 1. How the work was done

- Each defect was reproduced first: Codex's probe scripts, re-run against the reviewed baseline (a read-only git
  worktree of `p2-integrated-reviewed`) and against this branch, plus new synthetic regression tests.
- Codex's evidence from `/tmp/tenova_codex_p3/` was copied to `local_evidence/codex_p3_review/`. The probes were
  re-run against the fixed code with output redirected to `local_evidence/p3a_after_probes/`, so the original
  evidence was not overwritten. `local_evidence/` is git-ignored: it contains customer-derived material.
- No customer documents or generated customer evidence were committed. No history rewrite, no push. The review
  report was not modified.
- No new features, dependencies, models, Autodesk integration or external processing.

## 2. Traceability matrix

Status: **FIXED** (the defect as reported is addressed and tested), **PARTIALLY_FIXED** (addressed with a stated
gap), **OPEN**. All statuses are pending the independent review.

| ID | Root cause | Reproduction (before) | Change | Test evidence (after) | Remaining limitations | Status | Demo impact |
|---|---|---|---|---|---|---|---|
| **C-01** | The editor deleted every path of the symbol's layer inside an envelope, and verification checked the editor's own deletion set: a foreign stroke in the envelope was deleted and approved. | Codex marker drawing: 10 paths removed (marker included), verification 21/21 PASS. | Stages separated: localisation, classification, **ownership resolution** (`replacement/ownership.py`: every path matched against the normalised legend template of the type and its drawing variants; split paths and alternative primitives accepted, no fixed path count), planning, editing, **independent verification** (ownership manifest re-derived from the original; every unrelated path must still be present; removed ink audited against the template; rendered difference limited to the removed + inserted ink mask). Ambiguous ownership, hidden fills, foreign paths crossing the body, and unsupported structures are refused (Form XObjects, inline images, paths open across streams, unbalanced q/Q or marked content, nested/OCMD OC, dashes, Pattern colour, unsafe ExtGState, non-uniform CTM, non-rectangular clips). Colour and graphics state are written explicitly for inserted geometry. No overlay fallback. | Same marker: 9 removed, marker preserved, 24/24 PASS (23 mandatory). `tests/test_ownership.py` (39 tests, synthetic unless noted): clean symbol, Codex stroke, strokes near each boundary, along-end strokes, ticks, stem touch, multiple unrelated paths (end to end), extra fills (disjoint, on body, touching), intersecting geometry, crossing the body, second stem, ball/gate templates; refusals for inline images, Form XObjects, dashes, non-rectangular clips, paths across streams, unbalanced q/Q, unclosed marked content, nested OC, direct-dictionary OC, OCMDs, transparent / soft-mask / blend-mode / unresolved ExtGState, Pattern colour and non-uniform transforms; indirect /Properties and ExtGState resolved; duplicated OCG names; editor tampering detected by the independent verifier; acceptance policy; real-drawing ownership and the Codex 4300 marker. Shared content streams: `test_replacement.SharedStreamTest`. `test_replacement`, `test_workflow`: real 4300 / batch / sequential / rollback. Real drawing: 32 of the 33 previously replaceable symbols resolve with identical counts; (1321, 815) is now refused (an adjacent fitting shares its end-stroke line). | Templates cover ball, globe, gate and butterfly in the two block variants of the one available drawing; other blocks are refused, not guessed. The raster re-recognition check remains non-mandatory (inconclusive on cluttered regions). Structures outside the supported subset are refused, which may refuse valid drawings from other exporters. | FIXED (not independently re-verified) | Live correction stays disabled (read-only demo, section 6) until independent re-verification. |
| **H-01** | Port snapping preferred the nearest degree-1 endpoint, so a disconnected parallel line 2 pt away won over the exact pipe contact. | Codex `wrong_line`: ports snapped to y=98, `algorithmically_supported` on the wrong line QCR-…3511. | `association/network.py::_attach_valves`: exact contacts (≤ 0.5 pt) and direction compatibility (cos ≥ 0.8) first; competing contacts (several compatible gap contacts, or two distinct exact ones) are marked ambiguous, and an ambiguous port makes the valve ambiguous even when a pipe-gap pairing produced its in-line edge; per-port evidence (exact / gap / ambiguous / none). Collinear crossings split by the exporter are recorded as uncertain junctions and crossing them downgrades the result. | Same probe: ports on y=100, line QCW-…3695, provisional (a tee is crossed). `IndependentReviewAssociationTest` (8 tests): wrong-pipeline fixture, exact contact vs nearby free end, competing gap contacts, two competing exact contacts with a gap pairing, perpendicular contact, split-crossing invariance. **Note:** these tests were missing from the first P3A checkpoint (bf35367) and were added after the demo checkpoint; writing them exposed the two competing-contact gaps above, now fixed. Real drawing: no line assignment changed; 0 wrong lines. | Gap contacts (symbol not touching the pipe) still rely on proximity thresholds; piping-class breaks are not recognised as symbols. | FIXED | None. |
| **H-02** | "Both directions reach the same line number" was counted as two independent observations even when both walks reached one tag annotation or crossed reducers. | Codex `nonindependent_sides` loop: `algorithmically_supported`. | Physical connectivity is separated from attribute propagation. Observations record tag identity, tag edge and walked edges; independence requires different tags, different edges, disjoint walks, and no reducer, unclassified component or uncertain junction crossed. | Same loop: provisional, "both directions reach the same tag annotation: one observation, not two". Tests: shared tag around a loop, distinct tags beyond a reducer (provisional) with a tee-only control (supported). Association evaluation on PSO-3005: 6 supported (6 correct), 6 provisional (6 correct), 0 wrong lines. | Valves 4300, 4302 and 4305 move from supported to **provisional**: the right-hand tag is reached only beyond a reducer. The task asked to verify that 4300 stays supported or justify a more conservative result: P3A's own rule ("do not promote context across reducers") makes it provisional. An engineer confirms the line explicitly (M-05). | FIXED | 4300 needs an explicit line confirmation before it can be corrected (section 6). |
| **H-03** | A provisional non-match excluded a higher-priority rule; an unknown valve ID bypassed an ID exception. | Appendix C: `COMPLIANT ['LOW']`; unknown-ID exception `MISMATCH`. | `validation/execute.py`: three-valued selectors; a provisional match or non-match is unknown; a potentially applicable higher-priority rule blocks an authoritative result; an unknown/uncertain ID neither matches nor escapes an ID exception; valve-ID rules apply only within an established drawing scope (H-05). Evidence categories: certain, engineer_resolved, uncertain, conflicting, unknown. | Both cases now REVIEW_REQUIRED (governing rule HIGH). `IndependentReviewValidationTest`. | Rule semantics are this PoC's model for a synthetic format; no customer specification exists to validate them. | FIXED | 4081 and 4078 move from COMPLIANT to REVIEW_REQUIRED. |
| **H-04** | `_size` split on the first `-`, misread mixed fractions and accepted inverted ranges, zero and invalid values. | `1-1/2` → (1.0, 0.5); `24-18` → (24, 18); `0` accepted; `1/0` crashed; `2 1/2` → 10.5. | `validation/rules.py::parse_size` (strict): integers, decimals, fractions, mixed fractions (`1-1/2`, `1 1/2`), ranges (`to`, `-`, `–`, `—`) and mixed endpoints; inverted ranges, zero denominators, non-positive and invalid values are refused with a reason, and the row is kept as a failed row (never dropped). `association/linenumber.size_value` returns None on invalid values. | `1-1/2` → 1.5; `2 1/2` → 2.5; `24-18`, `0`, `1/0`, `abc` refused. Codex `fraction_rule.pdf` with scope: MISMATCH at 1-1/2", not applicable at 2". Tests in `IndependentReviewValidationTest`. | Only the forms listed are understood; anything else is refused and reported rather than interpreted. | FIXED | None. |
| **H-05** | A specification row that failed extraction was dropped; the remaining rules gave COMPLIANT. Drawing scope was not checked. | Codex `bad_rules.pdf`: COMPLIANT. | Failed rows are kept with provenance (`issues[].partial_rule`); an unrecognised table layout (requirement words, no recognised table) is an issue; a failed row that may apply (same or unknown priority) blocks COMPLIANT / MISMATCH / CONFLICTING (REVIEW_REQUIRED, `incomplete_specification` lists the rows). The stated drawing scope is resolved explicitly: drawing text, engineer confirmation, or not established. A matching valve number does not prove applicability, and a sheet reference "X (F1)" is not self-identification. | Same PDF: REVIEW_REQUIRED, citing row 2. Scope tests (drawing text, reference only, file name only, engineer-confirmed). On PSO-3005 the scope is established from the drawing's title-block annotation text. | Layout detection is heuristic (requirement words); a spec in an unanticipated format still needs a format adapter. | FIXED | None. |
| **H-06** | The label text restored certainty to an OCR conflict; low-confidence OCR was certain; duplicate IDs were not flagged. | Codex `ocr_conflict`: identity certain, MISMATCH. | `execute.valve_identity` reconciles label and OCR: disagreement is conflicting, an OCR conflict with an agreeing label is uncertain, OCR alone is certain only when read with confidence ≥ 85; multiple numbers in one label region are conflicting; duplicates are flagged; raw evidence and provenance are kept. | Same input: uncertain, REVIEW_REQUIRED. On PSO-3005, 4083's label region holds 4083 and 4084 (conflicting; engineer resolution available); 4072 is uncertain (OCR crops disagree). | OCR confidence threshold (85) is a PoC setting, not validated. | FIXED | None. |
| **H-07** | A PSM whose index could not be extracted was treated as prohibiting every fluid/class. | Codex `unrecognised_psm.docx`: 21 lines MISMATCH. | `validation/psm.py`: index completeness (complete / incomplete / unrecognised); unrecognised → NOT_EVALUATED; a negative conclusion only from a complete index, otherwise REVIEW_REQUIRED; positive conclusions need extracted evidence. | Same file: 0 MISMATCH (all NOT_EVALUATED). Actual PSM: completeness `incomplete` (4 index blocks without a unique class); line results unchanged (DR-3" MISMATCH on the explicit 1/2"–2" range, VT-4" REVIEW, 19 compliant). | Operating conditions are not evaluated; the incomplete blocks need an engineer. | FIXED | None. |
| **M-01** | An inconclusive raster check had `passed=True` and was counted. | 4071: 21/21 "passed" with one inconclusive. | PASS / FAIL / INCONCLUSIVE per check, `mandatory` flag; acceptance = no FAIL and every mandatory check PASS; tally and policy exported; the UI shows "N pass / total (k inconclusive, not counted)". | `AcceptancePolicyTest` (inconclusive is not counted as a pass; a mandatory inconclusive blocks acceptance); workflow tests assert every applied correction passed all counted checks. | Only the raster re-recognition check is non-mandatory. | FIXED | Not shown in the read-only demo. |
| **M-02** | `analysis_id` and caches used upload hashes and version labels; apply did not hash the PSM; revalidate hashed only the output. | Codex: changing spec/PSM on disk after approval kept `check_current` satisfied. | `fingerprint.py` hashes the content of every configuration file, the legend, the fixture registry and the engine source. `analysis_id` = on-disk input hashes + engine fingerprint + resolutions in force. `check_current` re-hashes every input on disk (including the PSM) and runs at decide, resolve, apply and revalidate. Workbench caches key on content fingerprints. | `test_resolutions_freshness_and_scope` (PSM changed on disk, engine fingerprint changed, resolutions change the id); `FreshnessFingerprintTest` (same label, changed tolerance → new hash; detection cache miss on changed fingerprint); existing tamper tests. | Hashing is per session; there is no durable, signed audit store. | FIXED | None. |
| **M-03** | Revalidation compared only (status, symbol type) and did not keep the new findings. | Codex predicate probe: changed ID, line and rules still "as expected". | `review.revalidate` keeps the complete revised findings with hashes and the engine fingerprint, carries engineer resolutions to the same symbol by position, and compares valve number and certainty, line and certainty, association state, fluid, class, size, governing rules, required type(s), PSM status, drawing scope, status and symbol type; new findings or lost resolutions fail it. Reports state which document each table describes. | `TransactionTest`: normal revalidation passes; altered line, governing rule or PSM result with the same status/type is flagged with the changed fact. | Matching is still by symbol centre (±1 pt). PASS means "only the intended facts changed", not engineering equivalence. | FIXED | Not shown in the read-only demo. |
| **M-04** | Missing synthetic keywords were promoted to "customer document". | Codex `synthetic_missing_banners.pdf`: synthetic False, labelled customer document. | Provenance defaults to **unverified**; supplied synthetic fixtures are recognised by SHA-256 (`specs/synthetic/REGISTRY.json`); self-declared synthetic text is recognised; nothing asserts customer provenance. The page shows "UNVERIFIED provenance". | Same PDF: provenance `unverified`, never "customer document". Tests for registry, self-declared and unmarked documents. | There is no way to assert customer provenance (none is needed in this PoC). | FIXED | None. |
| **M-05** | Approval of a REVIEW_REQUIRED finding authorised a correction; the conflict choice was preselected and the rationale optional. | Codex `uncertain_approval`: approve recorded "vector replacement proposed" to gate. | Decisions are separated: **resolve** a specific uncertainty (drawing scope, pipeline line, valve number: attributed, with a note, re-evaluates the findings and drops decisions made on other evidence); **acknowledge** or **reject** (no correction); **authorise** a correction only for an authoritative MISMATCH, or for CONFLICTING_RULES with a deliberate type (UI `index=None`) and a written rationale. `_check_correctable` re-checks status, established identity and decision status. | Same probe: refused ("cannot be authorised while applicability is unresolved"). Workflow tests: 4300 refused while provisional, MISMATCH after line resolution, then corrected; conflict without rationale refused; page shows no "Authorise correction" on REVIEW_REQUIRED. | The reviewer name is self-entered, not an authenticated identity. The main page (original single-rule demo) keeps its four-item engineer checklist (drawing, number, type and line), which is its explicit resolution. | FIXED | The demo resolves 4300's line explicitly; authorisation is recorded only (read-only). |
| **M-06** | Recognition accepted every page, but association and evidence covered page one. | Inspection; replacement refused later. | `validation/run.check_drawing` refuses multi-page drawings at upload (page error, Run disabled) and in `analyze`. | `test_multipage_drawing_refused`. | Multi-sheet support is not provided. | FIXED | None. |

### 2a. Broader concerns in the review (sections 2, 4, 7 and 8)

These are not numbered findings; they were addressed after the `internal-demo-ready` checkpoint.

| Review concern | Change | Test evidence | Status |
|---|---|---|---|
| §2: recognition reads layers through PyMuPDF `get_drawings()`, while association and replacement use the content-stream interpreter: two interpretations of one PDF. | Recognition keeps `get_drawings()` geometry but takes **layer membership from the interpreter**, matched path by path on the bounding box; unmatched paths keep the reported layer and are counted (`recognition/primitives.py`, detection `stats.layer_attribution`). | PSO-3005: 13,725 paths agree, 8,311 corrected (all were reported with no layer but are in the excluded 99FORMATO / ITTEXT layers), 39 unmatched, 6 ambiguous. All 36 classified symbols identical; 7 ambiguous "ball" candidates built from title-block lines disappear (findings 44 → 37); 131 unknown/rejected candidates disappear. Legend references unchanged; benchmark unchanged (652/704). | FIXED (layers); geometry extraction still differs from the interpreter (curve flattening) |
| §2: the command line and the main-page banner describe or run the old overlay path. | `engine.py --approve` refuses in read-only mode; banner corrected. | `test_demo_mode.CommandLineTest`. | FIXED |
| §7: the transaction's exception handler enclosed only the replacement call (progress callback, ledger record, final copy outside it). | Every per-step action is inside the guard; each step output is checked against its record; publication goes through a pending file, hash check and rename; the ledger is updated in one assignment after publication. Any failure gives FAILED_NO_CHANGES with an audit record and no files left. | `test_workflow.TransactionRobustnessTest`: failing progress callback, malformed change record, output not matching its record, failed publication (disk error), then a clean retry. | FIXED (in-process failures; a process crash mid-transaction leaves only temporary files in the session directory, and session state is not persisted) |
| §7: direct-dictionary OC, OCMDs, indirect/inherited resources, duplicated OCG names, only the innermost OCG recorded. | `/Properties` resolved through indirect objects (identical result on PSO-3005 and the legend); direct dictionaries and OCMDs do not resolve to an OCG and are refused; nested OC refused; a same-named second OCG is a different layer (identity by object number). | `test_ownership.OptionalContentIdentityTest` (4 tests), `UnsupportedStructureTest`. | FIXED (fail-closed); inherited page-tree resources are refused, not resolved |
| §7: Form XObjects, inline images, paths across streams, dash, pattern, ExtGState, clipping only partly interpreted. | Fail-closed structure and graphics-state checks (C-01). | `UnsupportedStructureTest`. | FIXED (fail-closed) |
| §4: at least one apparent port contact (possibly from other geometry) suffices for classification; suppression by centre distance; close or nested valves. | Not changed: classification is a recognition design matter. Its consequences are contained downstream: association requires exact, direction-compatible contacts (H-01); replacement requires template ownership (C-01). | Benchmark and region tests unchanged. | OPEN (recognition redesign; out of P3A correctness scope) |
| §4/§8: no independent whole-sheet recall; annotation not SME-made; one drawing. | None possible without engineer-annotated ground truth and more drawings. | n/a | OPEN (blocked on data) |
| §5/§8: piping-class break symbols are not recognised as boundaries. | Not changed: no class-break example exists on the available drawing to build and test a recogniser against. Reducers, unclassified inline components and uncertain junctions are boundaries (H-02). | n/a | OPEN (blocked on data) |
| §4: drawing-specific calibration (legend boxes, layer roles, OCR tag crops, stamp rectangle). | Not changed; configuration, not code paths keyed to targets. The stamp location is blank-checked and fails safe. | n/a | OPEN (documented limitation) |

## 3. Before and after on the reproduction probes

"Before" = Codex's recorded results (`local_evidence/codex_p3_review/*.json`) or the reviewed baseline worktree.
"After" = this branch (`local_evidence/p3a_after_probes/`).

| Probe | Before | After |
|---|---|---|
| C-01 marker in envelope | 10 removed (marker deleted), 21/21 PASS | 9 removed, marker preserved, 24/24 PASS |
| H-01 `wrong_line` | ports y=98, supported, QCR-…3511 | ports y=100, provisional, QCW-…3695 |
| H-01 `port_hijack` | intended port, supported | intended port, supported (unchanged, correct) |
| H-01 split crossing | junctions 0 → 1 depending on segmentation | split recorded as uncertain junction; unresolved in both |
| H-02 `nonindependent_sides` | supported | provisional (one observation) |
| H-03 `provisional_nonmatch` | COMPLIANT ['LOW'] | REVIEW_REQUIRED ['HIGH'] |
| H-03 `unknown_exception` | MISMATCH | REVIEW_REQUIRED |
| H-04 `1-1/2`, `24-18`, `0`, `1/0` | (1.0, 0.5), (24, 18), (0, 0), crash | 1.5, refused, refused, refused |
| H-04 `mixed_fraction` rule | NOT_EVALUATED (rule mis-sized) | rule 1.5–1.5; MISMATCH at 1-1/2" with scope |
| H-05 `bad_rule_ignored` | COMPLIANT | REVIEW_REQUIRED (failed row 2 may apply) |
| H-06 `ocr_conflict` | certain, MISMATCH | uncertain, REVIEW_REQUIRED |
| H-07 `empty_psm` / integration | MISMATCH / 21 MISMATCH | NOT_EVALUATED / 0 MISMATCH |
| M-01 4071 verification | 21/21 counted | inconclusive not counted (policy test) |
| M-04 banners removed | customer document | unverified |
| M-05 `uncertain_approval` | correction proposed | refused |

## 4. Effect on the real drawing (PSO-3005, synthetic specification)

| Revision | Before: MISMATCH / CONFLICT / REVIEW / COMPLIANT / NOT_EVALUATED | After |
|---|---|---|
| rev A | 2 / 1 / 9 / 16 / 16 | 1 / 1 / 13 / 13 / 16 |
| rev B | 2 / 0 / 9 / 18 / 15 | 2 / 0 / 13 / 14 / 15 |

After the interpreter layer attribution (section 2a, after the demo checkpoint), seven spurious "ambiguous ball"
candidates built from title-block lines are gone: 37 findings instead of 44; rev A 1 / 1 / 13 / 13 / **9**, rev B
2 / 0 / 13 / 14 / **8**. No other status changes; association results unchanged (6 supported, 6 provisional, 0 wrong).
The `internal-demo-ready` checkpoint predates this change and shows the 44-finding counts.

Changes (rev A):
- 4300: MISMATCH → REVIEW_REQUIRED, would not comply (H-02 provisional line). After the engineer confirms the line:
  MISMATCH.
- 4302: COMPLIANT → REVIEW_REQUIRED, would comply (H-02).
- 4081, 4078: COMPLIANT → REVIEW_REQUIRED (H-03: provisional line non-match on SYN-R02).
- 4083: identity conflicting (two numbers in the label region; H-06).
- 4072: unchanged status; identity now uncertain (OCR crops disagree).
- 4307 MISMATCH and 4305 CONFLICTING_RULES are unchanged. 4305's conflict is authoritative: both conflicting rules
  are ID rules in an established scope.

Recognition benchmark (synthetic, seed 11): 652/704 correct, 0 wrong, precision 1.0, unchanged.

## 5. Test expectations changed

Each change is marked in the test with a `P3A` comment. No test was removed or weakened to pass.

| Test | Old expectation | New expectation | Justification |
|---|---|---|---|
| `test_association` RealDrawingTest (4300) | supported | provisional | H-02: right-hand tag only beyond a reducer |
| `test_association` WorkbenchPipelineTest | "automated: Supported" | "automated: Provisional" | same |
| `test_validation` provisional QCR case | NOT_EVALUATED | REVIEW_REQUIRED | H-03: provisional non-match is unknown, not "no" |
| `test_validation` ambiguous line non-match | NOT_EVALUATED | REVIEW_REQUIRED | H-03 |
| `test_validation` PSM ZZZ / AX99QQ / fluid not in class | MISMATCH | REVIEW_REQUIRED | H-07: the actual PSM index is incomplete, so absence is not a prohibition |
| `test_validation` WorkflowTest rev A 4300, 4302 | MISMATCH, COMPLIANT | REVIEW_REQUIRED (would not / would comply) | H-02 |
| `test_validation` WorkflowTest rev B 4300 | COMPLIANT | REVIEW_REQUIRED, would comply | H-02 |
| `test_validation` legacy spec 4300 | MISMATCH | REVIEW_REQUIRED | H-02 (line-based rule) |
| `test_validation` page metric Mismatch | 2 | 1 | H-02 |
| `test_validation` decisions | approve 4300 directly; conflict without rationale | resolve line first; rationale required | M-05 |
| `test_workflow` guards, transaction, rollback | approve 4300 directly; approve 4083 "no correction" | resolve 4300 line first; acknowledge 4302 | M-05; 4083's number is now conflicting (H-06) |
| `test_workflow` PageTest | first row MISMATCH, button "Approve" | filter to MISMATCH, button "Authorise correction"; REVIEW_REQUIRED shows no authorise button | M-05 safety gate |

## 6. Demo safety gate: read-only demonstration mode

- **Live correction is disabled by default** (`demo_mode.py`). Every workflow that writes a corrected PDF (main page
  overlay and vector approval; Engineering validation correction transactions) refuses in the backend before doing
  any work unless `TENOVA_LIVE_CORRECTION=enabled` is set. The UI shows the mode on both pages and replaces the
  apply controls with a notice. Tests: `tests/test_demo_mode.py`.
- **Live correction is not declared safe.** The C-01 remediation passes its regression tests, but it stays disabled
  until the independent re-verification is complete.
- Uncertain results are labelled: each finding has a *Result basis* (authoritative, or UNCERTAIN with the reason
  and the provisional result).
- Even with live correction enabled (development only), corrections are offered only for an authoritative
  MISMATCH or a deliberately resolved conflict with a rationale; REVIEW_REQUIRED findings offer acknowledge /
  reject and the specific resolution actions only. Failures roll back; there is no overlay fallback.
- The demonstration checkpoint is tag `internal-demo-ready` (branch `internal-demo-stable`); launch, supported
  features and limitations are in `INTERNAL_DEMO_READY.md`; the read-only script is `DEMO_SCRIPT.md`.
- Statements the review found unsupported are removed from `DEMO_SCRIPT.md`: "21 independent checks", "no wrong
  association", and "uncertainty never becomes authoritative" as a blanket guarantee.

## 7. Regression

| Point | Result |
|---|---|
| Before P3A (`p2-integrated`) | 122 tests OK |
| `internal-demo-ready` (33b83d4) | 183 tests OK in 858 s |
| Final P3A commit (6a478a0) | **203 tests OK in 812 s** |
| Recognition benchmark (seed 11) | 652/704 correct, 0 wrong, precision 1.0 (unchanged) |
| Association evaluation (PSO-3005) | 0 wrong lines; 6 supported, 6 provisional (unchanged) |
| Normal correction and batch rollback | `test_workflow` (live correction enabled in the test module only) |

Details: `DEVELOPMENT_STATUS.md` section 4.

## 8. Remaining limitations (not addressed by P3A)

- One development drawing; templates, tolerances and association parameters were tuned on it.
- Synthetic specification semantics; no customer specification to validate them against.
- The association ground truth is AI-annotated after observing results, not SME-verified.
- Session-only state and audit; self-entered reviewer names; no access control.
- Corrected PDFs change vector graphics only: valve codes, tags and native Autodesk attributes are unchanged.
- No production-readiness claim is made.
