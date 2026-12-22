# Consolidated issue register (P4)

**Baseline:** branch `p4-integrated-engineering-correctness`, which merges `internal-demo-v2` (a72515d) and
`p3a-correctness-hardening` (2723c43). Line references are to this branch.

**Sources:**
- `CODEX_INDEPENDENT_REVIEW.md` (P3) and `CODEX_P3B_REVERIFICATION.md` (P3B). P3B is untracked in the main checkout
  and is authoritative for status.
- `P3A_REMEDIATION_REPORT.md` §2a.
- `INTERNAL_DEMO_QUALIFICATION.md` (untracked in the main checkout).
- Inspection of the integrated code (Phase 1).
- `CODEX_P4_PHASE1_VERIFICATION.md` (independent Phase 1 verification, untracked in the main checkout): IV-01…IV-03.
- `CODEX_P4_PHASE2B_VERIFICATION.md` (independent verification of Phase 2.0, 2A and 2B, untracked in the main
  checkout; decision NO-GO for Phase 2C): B2-01…B2-05.
- `P4_PHASE2B_R2_IMPLEMENTATION_REPORT.md` (internal verification of the 2B-R2 engine): R2-L1, R2-T1.

**ID scheme:**
- Codex IDs are preserved.
- Findings that P3B reported without an ID get `P3B-Nx`.
- Qualification findings keep their `UI-Qx` ID.
- Items from P3A §2a and this inspection get `P4-x`.
- Findings of the independent Phase 1 verification keep their `IV-0x` ID.
- Findings of the independent Phase 2B verification keep their `B2-0x` ID.

**Type:**
- **Defect (confirmed):** reproduced by an independent review, or visible in the code.
- **Suspected:** plausible from inspection, but not reproduced.
- **Unimplemented:** a missing capability, not a defect.

**Status values:**
- **Open:** not remediated.
- **Partial:** an earlier fix is incomplete.
- **Closed (P3B):** classified CLOSED by the independent review. It is not re-closed here.
- **Phase 2 / Phase 3–5:** the phase where the issue is planned.

## Summary

| ID | Title | Severity | Subsystem | Type | Status | Plan |
|---|---|---|---|---|---|---|
| C-01 | Replacement ownership absorbs an unrelated filled mark; verifier agrees | CRITICAL | replacement | Defect (confirmed) | **Open.** 2B NO-GO (B2-01…B2-03). 2B-R2: approved Approach C engine implemented, 0 known unsafe acceptances internally; awaiting independent verification. Not closed | Independent verification of 2B-R2; 2C (independent saved-output verifier); separately authorized mutation testing |
| B2-01 | Candidate-controlled radius and representation-dependent ownership: foreign geometry gains deletion authority | CRITICAL | replacement (ownership) | Defect (confirmed by Codex; reproduced in R1) | Open; C-01 family. Production path replaced in 2B-R2 (template-derived geometry, canonical encodings); pending independent verification | Independent verification of 2B-R2 |
| B2-02 | Incorrect PDF fill semantics: hole (`f*`) filled in the coverage mask; invalid body certified | HIGH | replacement (ownership) | Defect (confirmed by Codex; reproduced in R1) | Open; C-01 family. Production path uses exact fill regions (2B-R2); pending independent verification | Independent verification of 2B-R2 |
| B2-03 | Fully overlaid thin geometry accepted: erosion and the `core.sum() < 4` shortcut skip it | HIGH | replacement (ownership) | Defect (confirmed by Codex; reproduced in R1) | Open; C-01 family. Production path uses exact overlap areas (2B-R2); pending independent verification | Independent verification of 2B-R2 |
| B2-04 | Comparator exclusions too broad: any `time`/`timings` field hidden; dotted literal keys | MEDIUM | evaluation / verification | Defect (confirmed by Codex) | Remediated in cd4b480; pending independent verification | 2B-R1 (infrastructure, separate commit) |
| B2-05 | Archive guard omits TAR and compressed TAR containers | MEDIUM | repository / confidentiality | Defect (confirmed by Codex) | Remediated in cd4b480; pending independent verification | 2B-R1 (infrastructure, separate commit) |
| R2-L1 | Review proposals may include foreign geometry within ε_line of the template ink (aligned sub-tolerance bands, identical substitution) | MEDIUM | replacement (ownership, Approach D) | Limitation (contract §6.2; measured in 2B-R2) | Open; disclosed in every structure-mismatch review reason; never automatic; authorizations not applied | Phase 2C verifier; decision before any authorization is applied |
| R2-T1 | Editor/apply tests not executed under the read-only constraint now also need an approved template store | LOW | tests | Test maintenance (2B-R2) | Open; documented in `tools/run_readonly_tests.py` NOT_EXECUTED | Phase 2C (with separately authorized mutation testing) |
| H-01 | Gap pairing attaches a valve whose ports touch no pipe, and reports it supported | HIGH | association | Defect (confirmed) | Partial | Phase 2E |
| H-02 | Non-independent traversal reported as corroboration | HIGH | association | Defect | Closed (P3B) | Regression only |
| H-03 | Uncertain identity excluded because the same number exists elsewhere | HIGH | validation | Defect (confirmed) | Partial | Phase 2E |
| H-04 | Unicode mixed fractions (`2½`) misparsed as 21/2 = 10.5 | HIGH | validation (spec parsing) | Defect (confirmed regression) | Open | Phase 2E |
| H-05 | Incomplete specification extraction permits COMPLIANT | HIGH | validation | Defect | Closed (P3B) | Regression only |
| H-06 | OCR uncertainty becomes certain identity | HIGH | validation / OCR | Defect | Closed (P3B) | Regression only |
| H-07 | Failed PSM extraction treated as prohibition | HIGH | PSM | Defect | Closed (P3B) | Regression only; see P4-PSM |
| P3B-N1 | Drawing scope falsely established from a text mention; scope not enforced on service rules | HIGH | validation (scope) | Defect (confirmed) | Open | Phase 2E |
| P3B-N2 | Self-intersecting (bow-tie) clip accepted as a rectangle; replacement accepted | HIGH | replacement / PDF structure | Defect (confirmed) | Open in `ownership.check_owned_state`; the 2B-R2 production path adds a strict clip check (bow-tie refused); pending independent verification | Phase 2E |
| M-01 | Inconclusive raster check counted as pass | MEDIUM | replacement verification | Defect | Closed (P3B) | Regression only |
| M-02 | Legend and library caches not bound to asset content; engine fingerprint incomplete | MEDIUM | caching / freshness | Defect (confirmed) | Partial | Phase 2E |
| M-03 | Shallow revalidation | MEDIUM | workflow | Defect | Closed (P3B) | Regression only |
| M-04 | Synthetic specification promoted to customer provenance | MEDIUM | validation | Defect | Closed (P3B) | Regression only |
| M-05 | Uncertain approval; preselected conflict type | MEDIUM | workflow / UI | Defect | Closed (P3B) | Regression only |
| M-06 | Multi-page partial validation | MEDIUM | workflow | Defect | Closed (P3B) | Regression only |
| P3B-N3 | Indirect shared `/Contents` array not isolated by the stream editor | MEDIUM (contained by one-page scope) | replacement | Defect (confirmed, low-level API) | Open | Phase 2E |
| P3B-N4 | Low-level mutators (`apply_vector`, `edit_document`, `engine.apply`) do not enforce read-only mode | MEDIUM | safety boundary | Defect (confirmed by inspection) | Open | Phase 2E |
| UI-Q01 | Browser filter popover does not restore the inventory after row selection (AppTest passes) | LOW | UI | Defect (confirmed in browser) | Open | Outside Phase 2 scope; recorded |
| P4-PSM | Four PSM extraction notes: fluid-index blocks without a unique class | MEDIUM | PSM extraction | Suspected parser deficiency, or genuine source ambiguity | Open | Phase 2F |
| P4-R1 | Classification accepts a port contact from nearby geometry; suppression by centre distance | MEDIUM | recognition | Suspected | Open | Phase 3 (plan only) |
| P4-R2 | 52 unsuccessful synthetic positives (32 missed, 14 ambiguous, 6 unknown) without root cause | MEDIUM | recognition | Unanalysed failures | Open | Phase 3 (plan only) |
| P4-R3 | Layer attribution matches paths by rounded bbox; unmatched or ambiguous paths fall back | LOW | recognition | Limitation (confirmed) | Open | Phase 3 |
| P4-A1 | 22 unresolved, 2 ambiguous and 7 provisional associations on PSO-3005; 0 engineer-verified | MEDIUM | association | Coverage gap | Open | Phase 4 (plan only) |
| P4-A2 | Piping-class break symbols not recognised as boundaries | MEDIUM | association | Unimplemented (blocked on data) | Open | Phase 4 |
| P4-D1 | One drawing; AI-authored association annotation; no whole-sheet recall | HIGH (for acceptance) | evaluation | Unimplemented (blocked on data) | Open | Phases 3–4, needs engineers |
| P4-D2 | Drawing-specific configuration (OCR tag crops, stamp rectangle, layer roles) | LOW | configuration | Limitation | Open | Phase 3–4 |
| P4-T1 | Transactions are in-process only: no durable ledger, crash recovery or concurrency control | MEDIUM | workflow | Unimplemented | Open | Phase 2D |
| P4-Y1 | YOLO detector integration | — | recognition | Unimplemented (detector not available) | Open | Phase 5 (plan only) |
| P4-B1 | Regenerated benchmark PDF is not byte-reproducible: random trailer `/ID`; drawing content identical | LOW | evaluation | Defect (confirmed; cause attributed) | Accepted, low priority; generator unchanged | Documented; no change now |
| P4-S1 | Customer documents and drawing crops are tracked in the local Git history (all branches and tags) | HIGH (if ever pushed) | repository / confidentiality | Condition (confirmed, pre-existing) | Decided 2026-12-18: strictly local; push-refusing hook installed; sanitized-repository plan prepared, not executed | `REPOSITORY_CONFIDENTIALITY.md` |
| IV-01 | Baseline comparison tooling incomplete: rounded projection; comparator conflated missing/null, bool/int, int/float | MEDIUM | evaluation / verification | Defect (confirmed by Codex) | Partial per independent verification (remaining gap B2-04, remediated in cd4b480); pending verification | Phase 2.0, 2B-R1 |
| IV-02 | Pre-commit guard bypasses: mixed-case extension, quoted Unicode path, rename sources | MEDIUM | repository / confidentiality | Defect (confirmed by Codex) | Four bypasses repaired (confirmed by Codex); remaining archive gap B2-05, remediated in cd4b480; pending verification | Phase 2.0, 2B-R1 |
| IV-03 | Publication-stage failure display (8f7e6b5) has no regression test | LOW | UI / workflow | Missing test (confirmed by Codex) | Open; scheduled | Phase 2D |

## Details of open and partial items

### C-01: ownership absorbs unrelated geometry (CRITICAL, Open)

**Code:**
- `replacement/ownership.py`: the body-fill envelope and disc fit;
- `replacement/apply.py`: verification re-runs `establish_ownership`, and its raster audit uses the radius from the
  same manifest.

**Reproduction:** P3B Appendix A. A filled rectangle at canonical (0.165…0.175, ±0.035) on the synthetic butterfly
fixture gives 10 owned paths, 24/24 PASS, and the mark is deleted in the output (PyMuPDF counts 1 → 0). At x = 0.155,
0.160, 0.170, 0.175 and 0.180 the replacement is refused.

**Tests:** `tests/test_ownership.py` (39 tests) covers the original stroke case and the structure refusals. It has no
filled-mark case. The verifier tests use the same resolver.

**Phase 2A (2026-12-18): reproduced and root-caused without mutation.** See `P4_PHASE2A_C01_ROOT_CAUSE.md`.
- Root cause, in `ownership.resolve` at 76c2c71:
  - any wholly-inside fill within radius 0.32·W + tol is classified as a body fill, with no shape, layer or stream
    test (lines 348–350);
  - the disc radius is the maximum radius over those candidates (line 376);
  - disc coverage is then judged against that inflated disc (lines 435–441), so the check confirms itself.
- The verifier is common-mode. `apply.verify` re-runs `establish_ownership`, and `_raster_audit` passes the wrong
  manifest because its disc uses the same inflated `body_radius_pt`.
- Regression test: `tests/test_ownership_c01.py`, with neutral fixtures (`tests/fixtures_ownership.py`, 55
  fixtures) and the Appendix A configuration. It fails with 8 failures before the fix.
- Neighbouring modes, as classified in that report:
  - confirmed: ring misclassification of outlined marks, and content-stream provenance not consulted;
  - suspected: cross-layer and unlayered marks are absorbed by `resolve` and are stopped only downstream by
    `check_owned_state`.

**Phase 2B (2026-12-18): ownership redesigned. Ready for independent verification; NOT closed.** See
`P4_PHASE2B_OWNERSHIP_DESIGN.md` and `P4_PHASE2B_VERIFICATION_PACKAGE.md`.
- Every examined path ends in one state: Established, Protected, Ambiguous, Shared or Unsupported. Each Established
  path carries a justification record.
- A body fill is owned only if all of the following hold:
  - it is in the symbol layer;
  - the fills form one vertex-connected partition;
  - every vertex lies within 0.10 pt of a robustly fitted disc that is concentric with the symbol;
  - the fills cover at least 95% of that disc.
- Owned paths must form one contiguous run in the content stream. A ring must span the full angle.
- Neutral battery, 65 fixtures, old (3f55b12) → new:
  - protected-path deletions: 7 → 0;
  - 6 disjoint marks are now resolved with the mark preserved; before, they were refused only by accident;
  - 2 fixtures are refused by the new stream-contiguity rule.
- `tests/test_ownership_c01.py` passes.
- Ownership-stage equivalence on 47 cases (36 drawing candidates, 4 legend symbols, 7 synthetic fixtures used by the
  correction-enabled tests): identical decisions and owned sets. Only `body_radius_pt` changes, by at most
  0.094 pt, because it is now fitted rather than the maximum.
- Remaining before closure:
  - independent ownership verification;
  - an independent saved-document verifier (Phase 2C; `apply.verify` still re-runs the same resolver);
  - separately authorized adversarial correction testing.
- Stated residual: a foreign sliver within 0.10 pt of the disc edge that shares a disc vertex and is contiguous in
  the stream. The test for it is marked as an expected failure.

**Independent verification of 2B (2026-12-18): NO-GO for Phase 2C.** See `CODEX_P4_PHASE2B_VERIFICATION.md`.
- 50 independent adversarial cases built from bytes, expectations fixed by construction: 27 unsafe ownership
  acceptances and 1 invalid-template acceptance; 6 correct manifests; 16 conservative refusals.
- New findings B2-01 (CRITICAL), B2-02 and B2-03 (HIGH) are surviving forms of C-01, not unrelated defects: they
  share its architectural cause (deletion authority derived from candidate geometry, with representation-dependent
  and incorrectly computed evidence). C-01 is therefore reopened as Open, CRITICAL.
- The residual "sub-tolerance sliver" of 2B is not accepted as an ownership contract.

**Phase 2B-R1 (2026-12-18): architecture reassessment, non-mutating.** See `P4_PHASE2B_R1_ARCHITECTURE_OPTIONS.md`,
`P4_PHASE2B_R1_FEASIBILITY_RESULTS.md` and `P4_PHASE2B_R1_OWNERSHIP_CONTRACT.md`.
- Codex's 50 cases reproduced unmodified at 1ab9f71: identical verdicts and fields (0 differences).
- Root causes, by architectural cause: AC1 no independent reference geometry; AC2 inclusion by consistency
  (anything explainable is owned; no exclusivity or competing-explanation test); AC3 representation-dependent
  evidence (vertex statistics, absolute point tolerances, pixel thresholds); AC4 incorrect painting semantics.
- Research prototypes only (`evaluation/ownership_r1/`); the production resolver is unchanged. No production engine
  is implemented before architectural approval.

**Phase 2B-R2 (2026-12-18): approved Approach C engine implemented; internal verification only; NOT closed.** See
`P4_PHASE2B_R2_IMPLEMENTATION_REPORT.md`, `P4_PHASE2B_R2_CODEX_HANDOVER.md` and contract §8.
- `vector_replace.establish_ownership` now runs `replacement/ownership_engine.py` against approved templates
  (`replacement/template_library.py`). The 2B resolver is retained only as `establish_ownership_legacy_2b` and is
  not called by production code (tested).
- Codex's 50 cases (vendored unmodified, expectations pinned): 0 unsafe / 0 invalid-template acceptances with
  developer, Codex-clean and legend template stores. The superseded resolver still reproduces 27 + 1 (kept as a
  regression record).
- Neutral battery 65, R1 probes 16, R2 adversarial 52: 0 unsafe acceptances. Review is used for structure mismatch
  and interleaving; aligned sub-tolerance bands give Review proposals that include the protected bands (§6.2
  residual, disclosed).
- Real drawing (simulated template approvals): 1/36 automatic with legend templates; 20/36 with legend plus three
  drawing-instance templates (3 circular).
- Read-only suite: 281 run, 0 failures, 1 expected failure (legacy).
- Remaining before closure:
  - independent adversarial verification of 2B-R2 with unseen fixtures;
  - an independent saved-document verifier (Phase 2C; `_raster_audit` uses the manifest's template geometry and is
    not independent);
  - separately authorized mutation testing.

**Remediation (original plan, superseded by 2B-R1/R2):** see Phase 2.2–2.3.
- Ownership comes from exact primitive correspondence with a legend template whose dimensions are fixed in advance,
  not inferred from candidate fills.
- Any unexplained fill or partition refuses.
- The verifier derives expected removals from the original plus the template, independently of the editor manifest,
  and compares every source path object by identity and geometry.

**Acceptance:**
- the Appendix A fixture and a sweep of mark positions either preserve the mark or refuse;
- an independent PyMuPDF path count matches the expected change;
- the normal 4300 fixture still verifies.

**Dependencies:** P3B-N2 (clipping), P3B-N3 (shared streams).

### B2-01: candidate-controlled radius and representation-dependent ownership (CRITICAL, Open; C-01 family)

**Source:** `CODEX_P4_PHASE2B_VERIFICATION.md` §6 (B2-01); `replacement/ownership.py` (disc fit, partition and
refit) at 1ab9f71.

**Defect:**
- The reference circle is fitted from the candidate's own vertices, so foreign geometry that shares the disc's
  vertices, layer and stream neighbourhood moves the fitted radius and is then certified by it.
- Annular quadrants from 3.2 pt to 6 pt (80.9 pt² of foreign ink against a 32.2 pt² disc) were owned. One foreign
  path still gave a 5 pt radius.
- Repeating each outer vertex 8 or 32 times as zero-length segments turns a refusal into ownership, although the
  painted ink is identical (same render hash).
- The pure raster audit accepts these wrong manifests (common-mode).

**R1 grouping of the 27 unsafe cases:**
- self-referenced radius (8): annular partitions at R 3.28, 3.5, 4, 5 and 6; the single foreign path; vertex
  repetition 8 and 32;
- absolute-tolerance sliver family (7): the sliver at rotations 30, 90 and 173 and at cm scales 0.1, 0.25 and 0.5;
- corner triangles (5);
- thin overlaid triangles (2, B2-03);
- foreign rings (5).
The invalid-template case is B2-02.

**Acceptance (contract):** `P4_PHASE2B_R1_OWNERSHIP_CONTRACT.md`. Deletion authority must not depend on vertex
count, vertex repetition or candidate-derived dimensions. All 50 independent cases are maintained regressions, with
no expected-failure exemptions. Equivalent encodings must give identical decisions.

### B2-02: incorrect PDF fill semantics (HIGH, Open; C-01 family)

**Source:** `CODEX_P4_PHASE2B_VERIFICATION.md` §6 (B2-02); `_raster_fills` and the coverage calculation.

**Defect:** `_raster_fills` unions filled subpaths regardless of the fill rule, so an `f*` hole is painted in the
coverage mask. A body covering 60.9% of the disc reported coverage 1.0 and was accepted.

**Acceptance:** filled-area evidence honours nonzero and even-odd semantics exactly, or the path is refused as
unsupported. It is never approximated by a union. Insufficient raster resolution is never evidence.

### B2-03: fully overlaid thin geometry accepted (HIGH, Open; C-01 family)

**Source:** `CODEX_P4_PHASE2B_VERIFICATION.md` §6 (B2-03); `_hidden_fills` (erosion; `core.sum() < 4`).

**Defect:** protected triangles 0.02 pt and 0.08 pt high, lying entirely inside the disc, were owned and reported
not overlaid, because erosion removed their cores and the small-core branch skipped the test.

**Acceptance:** overlap is decided by exact geometry, not by eroded rasters. Any overlap between owned fills beyond
a stated numerical bound refuses.

### B2-04: overly broad comparator exclusions (MEDIUM; remediated in cd4b480, pending independent verification)

**Source:** `CODEX_P4_PHASE2B_VERIFICATION.md` §6 (B2-04).

**Defect:**
- Any field named `time` or `timings` at any depth was excluded, including the configuration field
  `assets.config.time` and the evidence field `evidence.time`.
- A literal key `a.time` matched the dotted-path pattern.
- The serializer conflates set/frozenset and bytes/bytearray. Root normalisation could merge literal `<ROOT>` text.

**Remediation (cd4b480, separate from the ownership work):**
- Exclusions are exact anchored schema locations of `baseline_dump.py`, each with a required runtime value shape.
- Keys containing path syntax are quoted.
- `normalise` fails closed on literal `<ROOT>`.
- `typed_json` documents its two supported equivalences instead of claiming to be lossless.
- On the stored real dumps the excluded set is unchanged: 9 timing records and 3 metadata fields.
- 29 tests.

### B2-05: archive guard gaps (MEDIUM; remediated in cd4b480, pending independent verification)

**Source:** `CODEX_P4_PHASE2B_VERIFICATION.md` §6 (B2-05).

**Defect:** valid `bundle.tar` and `bundle.tar.gz` were accepted by the pre-commit guard.

**Remediation (cd4b480):**
- TAR, compressed-TAR and compression extensions are added.
- Archive or compressed-stream content signatures are refused under any name outside `specs/synthetic/`.
- 24 hook tests; the installed copy equals `tools/git-hooks/pre-commit`.
- `pre-push` is unchanged and refuses unconditionally.

**Residual:** unchanged from IV-02. The hook is a secondary safeguard, not a content-classification boundary.

### H-01: gap pairing bypasses failed port attachment (HIGH, Partial)

**Code:** `association/network.py` `_gap_contents` (l. 431) inserts any unassigned valve whose centre lies in the
gap, without checking its axis or ports. `association/associate.py` rejects ambiguous ports but not `none`.

**Reproduction:** P3B Appendix B. A vertical valve between horizontal pipe pieces has port contacts none/none, and the
association is reported `algorithmically_supported`.

**Tests:** `IndependentReviewAssociationTest` (8 tests) covers competing contacts; it has no orthogonal-valve case.

**Remediation:** every mechanism that creates an inline valve edge enforces the same port, axis and contact
invariants; `none` or incompatible contacts stay unresolved.

**Acceptance:**
- the orthogonal valve is not supported;
- the horizontal exact/exact control stays supported;
- the association evaluation shows no new wrong lines, and every change in supported count is explained.

### H-03: uncertain identity excluded by an established duplicate (HIGH, Partial)

**Code:** `validation/execute.py:171`. An ID-scoped rule is excluded with "identified elsewhere".

**Reproduction:** P3B §4.3. One symbol has a certain 4300; a second has label 4300 and crop readings 4300/4309. Under
rules LOW (priority 1) and HIGH (priority 100, valve 4300) the second is COMPLIANT under LOW.

**Tests:** none covers this case.

**Remediation:**
- Keep the set of possible IDs per symbol.
- Exclude an ID-scoped rule only when the evidence establishes that the symbol is not in scope; otherwise the finding
  is REVIEW_REQUIRED.
- Treat exceptions the same way.

**Acceptance:** the P3B case gives REVIEW_REQUIRED; the existing H-03 and H-06 controls are unchanged.

### H-04: Unicode fractions (HIGH, regression)

**Code:** `validation/rules.py:146` substitutes `½` with `1/2` inside the token, so `2½` becomes `21/2`.

**Reproduction:** `parse_size('2½')` returns (10.5, 10.5); `1¾` returns 3.25. A real PDF table with `2½` extracts
10.5" with no issue recorded.

**Tests:** ASCII forms only.

**Remediation:** parse whole number plus vulgar fraction as a sum, or reject it with a retained extraction issue.

**Acceptance:**
- `2½`→2.5, `1¾`→1.75, `2 ½`→2.5, a standalone `½`→0.5;
- range and comparator combinations parse correctly or are refused;
- the generated-PDF case reports MISMATCH.

### P3B-N1: drawing scope (HIGH, Open)

**Code:** `validation/run.py:45-70` (a regex that accepts any mention not followed by `(`) and `validation/execute.py`
(scope gates only ID selectors and exceptions).

**Reproduction:** P3B §4.5.
- Case 1: the text "See drawing DWG-A for upstream connection" establishes scope DWG-A.
- Case 2: with scope not established, a fluid rule still gives an authoritative MISMATCH.

**Remediation:**
- Establish identity only from a title-block or drawing-number field, or from engineer confirmation.
- Enforce the declared ruleset scope on every rule; findings stay reviewable while scope is missing or uncertain.

**Acceptance:** both P3B cases are fixed, and the PSO-3005 title-block case is unchanged (scope `drawing_text`).

### P3B-N2: non-rectangular clip accepted (HIGH, Open)

**Code:** `replacement/contentstream.py:279` `_is_rect` counts distinct x and y values only.

**Reproduction:** P3B §4.6. A bow-tie clip `880 585 m 920 615 l 880 615 l 920 585 l h W n` is accepted: 23 PASS + 1
INCONCLUSIVE.

**Remediation:**
- Require a closed axis-aligned rectangle in perimeter order, or refuse.
- Recognition should account for clipping, or refuse clipped candidates for correction.

**Acceptance:** the bow-tie and other non-rectangular clips are refused; a true rectangular clip is still accepted or
refused according to the documented support.

**P4 Phase 2A/2B:** reproduced without mutation as the neutral fixture `clip_bowtie`. The probe verdict is
DEFECT-ACCEPTED both before and after Phase 2B. It is not a protected-path deletion. `tests/test_ownership_2b.py`
(`KNOWN_OPEN`) keeps the item visible until Phase 2E fixes it.

### M-02: caches and fingerprint (MEDIUM, Partial)

**Code:**
- `recognition/library.py:112` `_load` is keyed by the config file's modification time, not the legend's content;
- `vector_replace._legend_paths` is cached by path;
- `fingerprint.py` omits `recognition/rendered.py`, `recognition/documents.py` and `review.py`.

**Reproduction:** P3B §4.7. Replacing the legend at the same path gives the old geometry (39 segments vs 40).

**Remediation:** key the caches by the asset's content hash, and complete the fingerprint file lists.

**Acceptance:** a changed legend at the same path changes the loaded geometry, and the fingerprint changes when any
listed engine file changes.

### P3B-N3: indirect shared `/Contents` array (MEDIUM, Open)

**Code:** `replacement/vector_replace.py:320` `_private_stream` counts stream references, not references along the
page→array→stream chain.

**Reproduction:** P3B §4.8 (`pdf_variations.py`). Two pages reference one indirect array, and editing page 1 changes
page 2. This happens at the low-level API only; the public path refuses multi-page documents.

**Remediation:** always give the edited page a private stream and a private array, or refuse.

**Acceptance:** the two-page indirect-array fixture leaves page 2 byte-identical, or is refused.

### P3B-N4: low-level mutators are not gated (MEDIUM, Open)

**Code:** the gate is called in `workbench.py:454`, `review.py:463` and `engine.py:123`. `replacement.apply.apply_vector`
and `edit_document` do not call it.

**Remediation:** gate inside `apply_vector` too, with an explicit test-only override that is never exposed in the UI.
Original inputs are opened read-only, and output may only be written to a new path that is not an input.

**Acceptance:** calling `apply_vector` without the flag refuses before reading or writing anything.

### P4-PSM: four PSM extraction notes (MEDIUM, Open)

`index_issues` on the actual PSM is "block without a unique class" for:
- `['CW','CWR','KW','KWR']` (table 6);
- `['DR','VT']` (table 6);
- `['PGS']` (table 8);
- `['']` (table 165).

**Phase 2.7 will determine:**
- whether each block is ambiguous in the source, or the parser is deficient;
- whether parser defects can be fixed while keeping genuine ambiguity;
- that an incomplete index can never turn absence into prohibition (H-07 control).

### UI-Q01: browser filter restoration (LOW, Open)

Chrome only: after inventory-row selection and a search reset, "Uncertain only" and then "All" do not restore 13 and
37 rows. AppTest passes. A suspected cause is that the inventory key changes with the filter signature while the
`focus_id` options are rebuilt. This is not engineering correctness, and it is recorded here for a later UI fix.

### IV-01: comparison tooling could not establish complete engineering equivalence (MEDIUM; remediated in Phase 2.0, pending independent verification)

**Source:** `CODEX_P4_PHASE1_VERIFICATION.md` §6.

**Defect:**
- The Phase 1 `baseline_dump.py` rounded bounding boxes to 0.1 pt and projected only selected fields. It omitted
  centres, ports, OCR evidence, most legend candidates, PSM mappings, ranges and source rows, pipeline traces,
  finding facts, inventory cells and most assets.
- `baseline_compare.py` treated a missing key and an explicit null as equal, and compared by Python equality, so
  `True == 1` and `1 == 1.0`.

**Remediation (Phase 2.0):**
- `evaluation/typed_json.py`: lossless typed encoding. Tuples, sets, numpy scalars and arrays, dataclasses,
  non-string keys, paths, bytes and non-finite floats are tagged; unknown types raise; there is no string fallback
  and no rounding.
- `evaluation/baseline_dump.py`: complete engine-returned objects for recognition, legend recognition plus the
  symbol library, the PSM model with its mapping, the association pipeline context, and validation of revision A
  and revision B with the PSM and of revision A without it. It also records hashes of every single-layer render and
  the 5× crop, every inventory and validation-table cell, the Markdown text, assets and configuration content, and
  code hashes. The only normalisation, the source root, is recorded in the output.
- `evaluation/baseline_compare.py`: compares types exactly, distinguishes a missing key from a null, compares list
  lengths and common prefixes, and categorises each difference as geometry, evidence or result. The exclusion list
  is explicit (timings, the dump time, the source root, the runtime), each entry has a reason, and every excluded
  path is reported.
- `tests/test_baseline_compare.py`: 24 tests, including the three Codex counterexamples.

**Acceptance criteria:**
- The Codex counterexamples give one typed difference each.
- A 1e-9 pt geometry change, nested value changes, list-length changes, dict-versus-list and null-versus-value are
  all detected.
- Unknown types raise.
- Frozen versus `61833c5` gives zero unexplained differences. Code-hash differences must be attributable to commits.

**Verification responsibility:**
- Developer: tests and comparison run (`P4_PHASE2_0_REPORT.md`).
- Independent (Codex): review the completeness of the schema and the exclusions, and re-run the comparison.

### IV-02: pre-commit confidentiality guard bypasses (MEDIUM; remediated in Phase 2.0, pending independent verification)

**Source:** `CODEX_P4_PHASE1_VERIFICATION.md` §6. The guard accepted:
- a mixed-case extension (`customer.Pdf`);
- a Git-quoted Unicode path (`inputs/é.txt`);
- protected input renames, whose source path was lost under `--name-only`.

**Remediation (Phase 2.0):** `tools/git-hooks/pre-commit` was rewritten in Python (standard library).
- It reads staged changes NUL-delimited with `--no-renames`, so rename and copy sources appear as deletions and
  are checked.
- Directory names and extensions are compared case-insensitively (casefold, NFC).
- Content identical to any file tracked under `inputs/` is refused under any path, including the exempt
  `specs/synthetic/`.
- Deletions of documents and images are refused.
- The exemption is the exact path `specs/synthetic/` only.
- The new hook is a strict superset of the previous one.
- `pre-push` is unchanged: it refuses unconditionally.
- `tests/test_git_hooks.py`: 21 tests in isolated temporary repositories with neutral fixture bytes. They include
  the four Codex counterexamples, copy-by-content, `commit -a`, an unborn HEAD, quotes, newlines and non-ASCII
  names, and legitimate source and synthetic-fixture commits. The same tests run against the previous hook fail in
  16 cases.

**Acceptance criteria:**
- All four counterexamples are refused, HEAD is unchanged, and legitimate code and neutral synthetic fixtures
  remain committable.
- The installed copy in the shared hook directory is identical to `tools/git-hooks/`.
- No real push is executed.

**Verification responsibility:**
- Developer: tests and installation record.
- Independent (Codex): re-run the tests in isolated repositories, and probe further bypasses.

**Residual:** the guard checks paths and content identity, not the meaning of text files. `--no-verify`, deleting
hooks and `core.hooksPath` all bypass it. It is a secondary safeguard; manual inspection of staged changes is
required.

### IV-03: publication-display regression test missing from the register (LOW; scheduled Phase 2D)

**Source:** `CODEX_P4_PHASE1_VERIFICATION.md` §6.

**Background:** the integration fix 8f7e6b5 (`pages/1_Engineering_validation.py`, the `b['failure']` branch) shows
"the publication stage" for P3A publication-stage failures (`stage='publication'`, `valve_number=None`). Codex
executed the display block successfully for null and absent valve numbers, a valve-step failure and an unknown
stage. No maintained regression test exists.

**Scheduled:** Phase 2D (transaction safety). Not executed in Phase 2.0/2A/2B.

**Acceptance criteria:** a committed test that renders the transaction-failure message for each of these cases and
asserts a correct, non-misleading label and "No correction was applied":
- `valve_number` null, with `stage='publication'`;
- `valve_number` absent (missing key);
- `valve_number` malformed (empty string, non-string);
- a failure with a valve number;
- an unknown or missing `stage`;
- a missing or malformed `failure` record (no exception; generic wording).

The test must run without enabling live correction, for example by rendering the display function directly.

**Verification responsibility:** developer (Phase 2D), then the independent verifier.

### P4-B1: benchmark PDF bytes not reproducible (LOW; accepted, low priority)

**Decision (2026-12-18):** accepted as a low-priority issue. The cause has been investigated. The benchmark generation
mechanism is **not** changed merely to obtain identical file hashes.

**Investigation (Phase 1 closure):**
- **Files compared:** two regenerations from p4 code (`077264…`, `9a5889…`) and the stored dataset in the main
  checkout (`evaluation/results/p2f/benchmark_s11.pdf`, `3c6ae9…`, untracked and gitignored). The stored file was
  read, not modified.
- **What differs:**
  - All three files have the same size, 2,130,905 bytes.
  - 57–60 bytes differ, and every one is inside the trailer `/ID` array.
  - All 13,231 object dictionaries are identical, and so is every stream.
  - The metadata are identical: title only; creation and modification dates are empty.
- **Attribution:**
  - `evaluation/benchmark.py:247` calls `doc.save(pdf_path)` with PyMuPDF's defaults, which write a new random
    two-part file identifier (`/ID`) at every save.
  - A scratch experiment confirmed this: a minimal document saved twice with defaults gave different bytes; with
    `no_new_id=True` the bytes were identical, but the file then has no `/ID`.
  - The difference is not from timestamps, metadata, object numbering, serialization order or drawing content.
- **Effect on results:**
  - The regenerated manifest equals the stored one in every field except `pdf_sha256`.
  - The regenerated predictions match the stored ones in all detections; only `document_sha256` and the timings
    differ.
  - The scored results are identical (Phase 1 report §5).

**Two kinds of reproducibility:**
- **Binary reproducibility** (the same file SHA-256) **does not hold** for regenerated benchmark PDFs. The stored
  `pdf_sha256` identifies one specific file, the stored one, not the dataset definition.
- **Drawing-content reproducibility holds.** Every object and stream is identical, the ground-truth manifest is
  identical, the recognizer's detections are identical, and so are the scores.
- To show that a regenerated dataset is the benchmark, compare objects and streams (as above) or compare the
  manifest and the scores, not the file hash.
- The stored dataset remains the reference for the published numbers.

**Independent disposition (Codex, `CODEX_P4_PHASE1_VERIFICATION.md` §5):**
- PDF binary nondeterminism is confined to the trailer `/ID` for the tested generator and environment: all 13,231
  object dictionaries and 13,192 streams are identical.
- Accepted as a documented low-priority limitation. The generator is not modified.
- **This exception does not generalise.** A difference outside `/ID`, in this or any other PDF, must be investigated
  rather than ignored.

**Possible later options** (not adopted; any change to the generator needs its own review):
- a content-only hash, recorded alongside the file hash;
- or a deterministic `/ID` derived from the content.

**Acceptance (if ever remediated):**
- the stored results are unchanged;
- the content hash matches the stored dataset;
- the method is documented.

### P4-S1: customer material in Git history (HIGH if pushed; decided 2026-12-18)

**Found:** in Phase 1, customer documents, crops of the customer drawing and customer-derived data have been tracked
since b72f306, the baseline spike. They are in every branch and tag, including `internal-demo-stable`,
`internal-demo-ready` and `internal-demo-v2`. The full inventory is in `REPOSITORY_CONFIDENTIALITY.md` §2 and lists:
- 4 original documents;
- 3 PNG crops of PSO-3005;
- 4 derived data files;
- 3 synthetic documents that cite customer identifiers;
- code, configuration, tests and documents that contain identifiers or calibration.

**Exposure:** no remote is configured (`git remote` is empty), so nothing has been transmitted.

**Decision (2026-12-18), implemented the same day:**
1. The repository stays strictly local.
2. No remote is configured, and nothing is pushed.
3. History is not rewritten, and the tags are unchanged.
4. A pre-push hook refuses every push. Tested: dry run and real push from the p4 worktree and from the main checkout
   were all refused, and the target received 0 objects.
5. The hooks are documented as a secondary safeguard that `--no-verify` bypasses.
6. The inventory of customer material is recorded.
7. New customer inputs and evidence are excluded:
   - a pre-commit guard, shared by all worktrees and tested on 6 cases;
   - `.gitignore` rules for `inputs/`, lock files and screenshots on the p4 branch.
8. A plan exists for a separate sanitized repository. It has **not** been executed.

All existing customer documents, evidence and checkpoints are preserved unchanged.

**Residual risk:**
- The hooks can be bypassed and are not copied by `git clone`.
- The pre-commit guard checks paths and extensions, not content, so text files can still carry customer identifiers.
- The repository on disk still holds the material, so access to the machine means access to it.

**Acceptance:**
- the decision is documented;
- the hooks are installed and tested;
- no push of any ref.

The register entry stays open as a standing condition until a sanitized repository exists, if one is ever needed.

## Closed findings (regression coverage kept)

H-02, H-05, H-06, H-07, M-01, M-03, M-04, M-05 and M-06 were classified CLOSED by P3B. Their regression tests run in
the full suite (`test_association.IndependentReviewAssociationTest`, `test_validation`, `test_workflow`,
`test_ownership`, `test_demo_mode`). They are not re-verified independently here.
