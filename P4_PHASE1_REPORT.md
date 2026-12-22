# P4 Phase 1: integration baseline report

**Date:** 2026-12-18.

**Branch and worktree:** `p4-integrated-engineering-correctness`, at `/home/chetana/Projects/Tenova/tenova_valve_poc-p4`.

**Development port:** 8504. Live correction is unset.

**Scope:** Phase 1 only (branch comparison, integration, baseline regression). No Phase 2 work has started.

## 1. Protected references (unchanged)

| Reference | Commit | Before | After Phase 1 |
|---|---|---|---|
| tag `internal-demo-v2` | a72515d55c1857339a529ac2b32dc17db0f3a031 | ✓ | ✓ unchanged |
| tag `internal-demo-ready` | 33b83d443013fe786b4180a46d8bd860a83105eb | ✓ | ✓ unchanged |
| **branch** `internal-demo-stable` (corrected: it is a branch, not a tag; see §11) | 33b83d443013fe786b4180a46d8bd860a83105eb | ✓ | ✓ unchanged |
| branch `p3a-correctness-hardening` | 2723c43be4da8524c5022541d3d6db00e3066ddd | ✓ | ✓ unchanged |
| branch `feature/demo-workbench-ui` | a72515d55c1857339a529ac2b32dc17db0f3a031 | ✓ | ✓ unchanged |
| worktree `../tenova_valve_poc-ui` | HEAD a72515d, clean | ✓ | ✓ clean, untouched |

**Untouched:**
- The qualified demo server on 8503 (pid 2356423), and the user's servers on 8501 and 8502.
- The frozen checkpoint was compared from a `git archive internal-demo-v2` export in scratch space, never from the
  qualified worktree.

**Not done:** no tag was created, moved or deleted; nothing was pushed; no history was rewritten.

## 2. Branch comparison (Phase 1.1)

`merge-base(internal-demo-v2, p3a-correctness-hardening)` = 33b83d4, which is `internal-demo-ready`.

| Category | Files | Side |
|---|---|---|
| UI only | `.streamlit/config.toml`, `app.py`, `pages/1_Engineering_validation.py`, `pages/2_Recognition_benchmark.py` (new), `ui_shell.py` (new), `workbench.py` (`render_png` layer hiding, labels), `demo_mode.py` (notice text), `tests/test_ui_shell.py`, `DEMO_SCRIPT.md`, `UI_WORKBENCH_CHANGES.md` | demo-v2 |
| Layer attribution | `recognition/primitives.py`, `recognition/pipeline.py`, `tests/test_recognition.py` | **both sides, byte-identical**: the attribution fix fa00522 was ported to the UI branch as 8a64220 |
| Association | `association/associate.py`, `association/network.py`, `tests/test_association.py` | P3A only |
| Transactions / workflow | `review.py`, `tests/test_workflow.py` | P3A only |
| Ownership, content stream, optional content | `replacement/ownership.py`, `replacement/contentstream.py`, `tests/test_ownership.py` | P3A only |
| Validation | `tests/test_validation.py` | P3A only |
| PSM extraction | none | unchanged on both sides |
| Documentation | `DEVELOPMENT_STATUS.md`, `P3A_REMEDIATION_REPORT.md`, `docs/ARCHITECTURE.md` | P3A only |

**Textual conflicts:** none. The only file overlap is the three identical attribution files.

**Semantic check across the two sides:**
- The UI pages call `review.apply_corrections`, `review.batch` and `workbench.*`. The P3A signatures of these are
  unchanged.
- **One semantic incompatibility was found and fixed.**
  - P3A added a publication-stage failure record, `{'stage': 'publication', 'valve_number': None, …}`.
  - The redesigned validation page formatted `f"valve {failure['valve_number']}"`. It would have shown "valve None"
    (and a `KeyError` would have occurred had the key been absent).
  - Fixed in 8f7e6b5: the page shows "the publication stage" instead. This path is reachable only with live
    correction enabled, so it is not visible in the read-only demo.

**Missing tests:**
- No UI test exercises a transaction failure at the publication stage. The fix was checked by reading the code.
- It is reachable only under live correction. A test belongs in Phase 2.4 with the transaction work.

## 3. Integration (Phase 1.2)

| Commit | Content |
|---|---|
| 457929d | `git merge --no-ff p3a-correctness-hardening` into `internal-demo-v2`. No conflicts. Each changed file was compared with its side of origin: every file equals exactly one parent's version, or both where they agree. No hybrid files. |
| 8f7e6b5 | Validation page: wording for publication-stage failures (see §2). |
| (this commit) | `ISSUE_REGISTER.md`, this report, and `evaluation/baseline_dump.py` / `baseline_compare.py` (reproduction tools; their output is kept outside the repository). |

Preserved:
- the redesigned UI;
- the interpreter layer attribution;
- the P3A backend hardening (H-01/H-02 association, H-03…H-07 validation, M-01…M-06);
- the read-only gate and notice;
- PSM extraction;
- the stored benchmark and its provenance.

`demo_mode.LIVE_CORRECTION_ENV` and the read-only default are unchanged.

## 4. Regression (Phase 1.3)

```
cd tenova_valve_poc-p4
env -u TENOVA_LIVE_CORRECTION ../tenova_valve_poc/.venv/bin/python -m unittest discover -s tests -v
Ran 207 tests in 1158.429s
OK
```

| Module | Tests |
|---|---|
| test_association | 38 |
| test_benchmark | 8 |
| test_demo_mode | 5 |
| test_ownership | 39 |
| test_recognition | 25 |
| test_replacement | 14 |
| test_ui_shell | 4 |
| test_validation | 49 |
| test_workbench | 20 |
| test_workflow | 5 |
| **Total** | **207** |

The 189 test definitions in `internal-demo-v2` plus the 18 P3A tests not already on it give 207. No test definition
was removed: there are 0 test names in the frozen tree that are absent from p4. No test was skipped. *Corrected (§11):
one existing test, `IndependentReviewValidationTest.test_provenance_defaults_to_unverified`, was strengthened by
the merge (two added statements, from P3A); none was weakened.*

## 5. Actual-input verification against the frozen checkpoint

**Method:**
- `evaluation/baseline_dump.py` was run once on the frozen export (`git archive internal-demo-v2`) and once on p4.
- The two outputs were compared with `evaluation/baseline_compare.py`, element by element at every depth.
- Both runs used the same venv, inputs and environment, with live correction unset.

**Result: 0 differences.**

| Check | Frozen (internal-demo-v2) | p4 | Same |
|---|---|---|---|
| PSO-3005 recognition: raw candidates | 115: 36 classified (23 ball, 12 butterfly, 1 gate), 1 ambiguous, 13 rejected lookalike, 65 unknown | identical | ✓ |
| Each candidate's ID, type, status, valve number, bbox and OCR status (115 rows) | — | identical | ✓ |
| OCR | 22 read, 2 read from fallback crop, 1 conflict, 12 unread, 78 not attempted | identical | ✓ |
| Layer attribution | 13,725 agree / 8,311 corrected / 39 unmatched / 6 ambiguous | identical | ✓ |
| Project legend (PSO-0100) recognition | 92 candidates: 5 classified (ball, globe, 2 gate, butterfly), 1 ambiguous, 10 rejected, 76 unknown | identical | ✓ |
| PSM extraction | 53 classes, 77 fluids, 183 ranges, `incomplete`, 4 index issues (P4-PSM) | identical | ✓ |
| Rev A (with PSM): M / C / R / Comp / NE | 1 / 1 / 13 / 13 / 9; scope `drawing_text` | identical, per finding | ✓ |
| Rev B (with PSM) | 2 / 0 / 13 / 14 / 8; scope `drawing_text` | identical, per finding | ✓ |
| Association states | 6 supported, 7 provisional, 2 ambiguous, 22 unresolved, 0 engineer-verified | identical; per valve, identical | ✓ |
| Line tags | 23 instances, 21 distinct | identical | ✓ |
| Pipeline visualisation PNG (valve 4300, 0.5×) | sha 823119de… | identical | ✓ |
| Original render PNG | sha 51248f60… | identical | ✓ |
| Layer isolation PNG (only `I15P FITTINGS` visible) | sha 80b3d50b… | identical | ✓ |
| Inventory (AppTest): metrics | 37 / 24 of 37 / 21 / 13 uncertain; focus p1-g016 | identical | ✓ |
| Inventory search | "4300" → 1 row; cleared → 37 | identical | ✓ |
| Uncertainty filter | Uncertain only → 13; All → 37 | identical | ✓ |
| Read-only (AppTest) | READ-ONLY warning shown; no Approve/Apply button; downloads = Recognition report only | identical | ✓ |
| Input hashes before and after each run | unchanged | unchanged | ✓ |

**Other evaluations:**

| Evaluation | Frozen | p4 | Same |
|---|---|---|---|
| Synthetic benchmark (`python -m evaluation.benchmark --out <scratch>`) vs the stored `evaluation/results/p2f/benchmark_results_tenova-vector-signature.json` (sha d9854e9f…) | stored | every scored field identical (704 positives, 652 correct, 0 wrong, all breakdowns). The only differences are `time` and `dataset.pdf_sha256`. | ✓ scores |
| Association evaluation (`python -m evaluation.association_eval`) | 26 annotated; 6 supported (6 correct), 6 provisional (6 correct), 0 wrong line | identical apart from timings | ✓ |

The `dataset.pdf_sha256` difference is explained, not assumed harmless:
- two regenerations from the same p4 code also differ from each other (077264… vs 9a5889…);
- the hash of their concatenated content streams is identical (df7c12…).

The generated PDF file is therefore not byte-reproducible, but its drawing content is. This is pre-existing, and it is
recorded as P4-B1 (LOW). The stored benchmark file was not overwritten. Its cause was attributed at Phase 1 closure
(§10): PyMuPDF's random trailer `/ID`.

**Browser smoke test of the p4 app on 8504** (headless Chrome, 1920×1080; screenshots in scratch only, because they
contain the customer drawing):
- All three pages render with no exception, with the READ-ONLY banner and the C-01 notice.
- No Approve or Apply button on any page.
- Drawing review on PSO-3005 (generalized recognition): 37 candidates, IDs 24 / 37, 21 pipelines, 13 uncertain.
- Engineering validation (rev A + PSM): 36 recognized components, 21 pipelines, 37 findings; Mismatch 1, Review
  required 13, Rule conflict 1, Compliant 13, Not evaluated 9; PSM "index incomplete".

These match the qualification figures.

**Material differences from the frozen checkpoint:** none in any measured output. The P3A backend changes (H-01
exact-contact association, H-02 corroboration, competing contacts, transaction robustness, OC identity checks,
structure refusals) do not change any result on the actual drawing or the synthetic specifications. This agrees with
the P3A report, which found that these fixes changed only adversarial fixtures.

## 6. Original input integrity

SHA-256 values were recorded before testing (2026-12-18T14:48:50+05:30) and after all Phase 1 runs
(2026-12-18T15:09:59+05:30). Each was checked in the main checkout, the UI worktree and the p4 worktree, and each was
identical in all three locations at both times.

| File | SHA-256 |
|---|---|
| inputs/214THP1-DOINA-PSO-3005-001-02.pdf | d3fd81063fec627b5790ea79e552a00063e7429e2d33ec39cdf50f67468eef41 |
| inputs/214THP1-DOINA-PSO-0100-001-02-ISO.pdf | 5256bd6ec567f1c3bda2402194e5641e08c3385dc0b3f187f3b2d25830c9c9f0 |
| inputs/214THP1-SPINM-PSM-1000-001-7P00.docx | dbdc79bcd49e74983d1d33c1a3ab21b1cd59ca506726bb76df82aee883adf531 |
| inputs/TENOVA P&ID Development Process.pdf | 528077745a7408ab1598c19676c82c870739da755d09c95ed84a2dd47f655762 |
| demo_customer_spec.pdf | 444e68a2200fc168f6c83a29b244ca485c4ede3a9b309a1f9abfd3c9ed928f2f |
| specs/synthetic/SYN-VSS-001_revA.pdf | a7526f667d27d9cabd28611d87be8e3a01346445b362c81f7eceaf0ba09e9730 |
| specs/synthetic/SYN-VSS-001_revB.pdf | b159bdd8680ff710dbcb1553dea21a2d5b2819b8e8be4dbde88acdea0c8f136b |
| specs/synthetic/REGISTRY.json | fa719e13d063ddce50571c7c08ea58a7e715d0b94a4d8a195d14ec332ad07417 |

The main checkout has a LibreOffice lock file next to the PSM (`inputs/.~lock.…docx#`), which means the PSM is open
in an editor on this machine. The PSM hash was unchanged at both checks. If that editor saves the file, the hash will
change; this is outside the PoC's control.

### Pre-existing confidentiality condition (P4-S1)

The customer input documents, and three PNG crops of PSO-3005, have been tracked in this local repository since
b72f306 (the baseline spike) and ee41b31 (P2A). They are present in every branch and tag, including the protected demo tags.
- Phase 1 added none of them, and `local_evidence/` and the recognition reports remain ignored.
- No remote exists, so nothing has been pushed.
- Removing them from history would require rewriting history and re-tagging, which is prohibited here.
- It does not block the technical baseline. **It does block pushing any existing ref to a remote.**
- The user's decision and its implementation are in §10.

## 7. Exit criteria

| Criterion | Status |
|---|---|
| Integration branch established in a separate worktree | ✓ `p4-integrated-engineering-correctness` at `../tenova_valve_poc-p4` |
| Demonstration tags and qualified worktree unchanged | ✓ (§1) |
| Complete regression recorded | ✓ 207/207 (§4); log kept locally. *Developer-executed evidence, audited by Codex; 103 tests independently executed (§11).* |
| Integration regressions resolved or documented | ✓ one semantic incompatibility found and fixed (§2); none outstanding |
| No unauthorized document changes | ✓ (§6) |
| Issue register available | ✓ `ISSUE_REGISTER.md` |

**Blockers:** none. The baseline is reproducible:
- `evaluation/baseline_dump.py` with `evaluation/baseline_compare.py`;
- the benchmark scores (with the P4-B1 caveat on PDF bytes);
- the association evaluation;
- the full suite.

## 8. Reproduction

```bash
cd /home/chetana/Projects/Tenova/tenova_valve_poc-p4
PY=../tenova_valve_poc/.venv/bin/python
OUT=/some/scratch/dir                      # outside the repository
git archive internal-demo-v2 | (mkdir -p $OUT/frozen && tar -x -C $OUT/frozen)
env -u TENOVA_LIVE_CORRECTION $PY evaluation/baseline_dump.py $OUT/frozen $OUT/frozen.json
env -u TENOVA_LIVE_CORRECTION $PY evaluation/baseline_dump.py . $OUT/p4.json
$PY evaluation/baseline_compare.py $OUT/frozen.json $OUT/p4.json                  # expect: 0 difference(s)
env -u TENOVA_LIVE_CORRECTION $PY -m unittest discover -s tests                   # expect: 207 OK
# NOTE (§11): four test modules set TENOVA_LIVE_CORRECTION=enabled in their fixtures and the ownership tests call the
# editor. Under the current correction-disabled constraint use tools/run_readonly_tests.py instead (Phase 2).
env -u TENOVA_LIVE_CORRECTION $PY -m evaluation.benchmark --out $OUT/bench        # compare with evaluation/results/p2f/
env -u TENOVA_LIVE_CORRECTION $PY -m evaluation.association_eval                  # writes the gitignored results file
env -u TENOVA_LIVE_CORRECTION ../tenova_valve_poc/.venv/bin/streamlit run app.py --server.port 8504
```

## 9. Independent verification checklist (Phase 1)

- [ ] Tags `internal-demo-v2` and `internal-demo-ready`, and the branch `internal-demo-stable`, resolve to the commits in §1.
- [ ] `git diff internal-demo-v2 p4-integrated-engineering-correctness --stat` lists only P3A files, the 8f7e6b5 page
      change and the Phase 1 documents, tools, hook sources (`tools/git-hooks/`) and `.gitignore`.
- [ ] For each file in that diff, `git diff p3a-correctness-hardening p4-integrated-engineering-correctness -- <file>`
      is empty, except for the UI-side files and the Phase 1 documents, tools, hook sources and `.gitignore`.
- [ ] The full suite passes with `TENOVA_LIVE_CORRECTION` unset.
- [ ] `baseline_compare` reports 0 differences between the frozen export and p4.
- [ ] Input hashes match §6.
- [ ] Phase 1 added no customer drawing, screenshot or recognition report:
      `git diff --name-only internal-demo-v2 p4-integrated-engineering-correctness` contains no `.png`, `.pdf`, `.docx`,
      `local_evidence` or `recognition_report`.
- [ ] Pre-existing tracked customer material (P4-S1) is unchanged, and no remote is configured (`git remote` is empty).
- [ ] The pre-push and pre-commit hooks in `$(git rev-parse --git-common-dir)/hooks` are identical to
      `tools/git-hooks/`, and a push to a scratch bare repository is refused (§10).

## 10. Phase 1 review decisions and closure (2026-12-18)

Phase 1 was provisionally accepted by the user on the evidence above. These decisions were recorded and implemented.

### P4-S1: repository confidentiality

**Decision:**
- keep the repository strictly local;
- no remote and no push;
- no history rewrite;
- no tag changes;
- a pre-push hook that refuses all pushes;
- the hook documented as a secondary safeguard;
- the tracked customer material inventoried;
- new customer material excluded from commits;
- a sanitized-repository plan, not executed.

**Implemented on the p4 branch (commit after bb255cc) and in the shared hook directory:**
- `REPOSITORY_CONFIDENTIALITY.md`: the policy, the inventory of tracked customer material (§2), how the hooks work and
  how they can be bypassed (§3), the exclusion rules (§4) and the sanitized-repository plan (§5).
- **Versioned hook sources:** `tools/git-hooks/pre-push` and `tools/git-hooks/pre-commit`.
- **Installed copies:** in `.git/hooks/`, shared by all three worktrees. They are byte-identical to the sources.
  Installing them does not change any worktree's files, configuration, branch or tag.
- **Tests:**

| Test | Result |
|---|---|
| pre-push: dry run from p4 | refused |
| pre-push: real push from p4 | refused |
| pre-push: real push of `internal-demo-v2` from the main checkout | refused |
| pre-push: scratch target afterwards | 0 objects, 0 refs |
| pre-commit: markdown | allowed |
| pre-commit: new file under `inputs/` | refused |
| pre-commit: `.png` whose name contains a space | refused |
| pre-commit: PDF under `specs/synthetic/` | allowed |
| pre-commit: `local_evidence/` file | refused |
| pre-commit: index removal of a tracked input | refused |

  After the pre-commit tests the index was restored and the test files were deleted. The input hash was unchanged.
- **`.gitignore` (p4 branch):** new files under `inputs/`, editor lock files and screenshot folders are ignored. The 4
  tracked inputs stay tracked: `git ls-files inputs` still lists 4 files.
- **Not done:** no remote was added; no push succeeded; no history was rewritten; no tag, the demo worktree and the
  8503 application were not touched; no customer file was removed or modified.

### P4-B1: benchmark binary reproducibility

**Decision:** accepted as low priority; the cause was investigated; the generator is unchanged.

**Finding:**
- The stored dataset and two regenerations have the same size.
- 57–60 bytes differ, all inside the trailer `/ID` array.
- All 13,231 object dictionaries and all streams are identical. The metadata timestamps are empty.
- The cause is PyMuPDF's default `save()`, which writes a new random file identifier. A scratch experiment confirmed it:
  with `no_new_id=True` two saves are identical, but the file then has no `/ID`.
- The regenerated manifest is identical apart from `pdf_sha256`.
- The predictions are identical apart from the document hash and timings.

**Binary vs content reproducibility:**
- **Binary reproducibility** does not hold for regenerated benchmark PDFs.
- **Drawing-content reproducibility** holds: objects, streams, ground truth, detections and scores are all identical.
- The full analysis is in `ISSUE_REGISTER.md`, P4-B1.

### Closure status

| Item | Status |
|---|---|
| Phase 1 technical baseline | complete; provisionally accepted |
| Decisions on P4-S1 and P4-B1 | recorded and implemented |
| Independent verification package | `P4_PHASE1_VERIFICATION_PACKAGE.md`, ready for Codex; Codex has not been started |
| Integrated application | read-only: dev port 8504, `TENOVA_LIVE_CORRECTION` unset |
| Phase 2 | **not started**; waits for the independent baseline verification |

## 11. Corrections after independent verification (2026-12-18)

Codex verified Phase 1 (`CODEX_P4_PHASE1_VERIFICATION.md`, CONDITIONAL GO) and found these statements in this report
inaccurate or unqualified:

| Statement | Correction |
|---|---|
| `internal-demo-stable` listed as a tag (§1, §9) | It is a **branch** (`refs/heads/internal-demo-stable`) at 33b83d4. Its commit is correct and unchanged. The protected tags are `internal-demo-v2` and `internal-demo-ready`. |
| "No test was … modified" (§4) | One existing UI-parent test, `IndependentReviewValidationTest.test_provenance_defaults_to_unverified`, was **strengthened** by the merge. Its original five statements remain, and two more add the unregistered, self-declared synthetic case (P3A M-04). No test was weakened, removed or skipped. |
| "207/207" (§4, §7) | This is **developer-executed evidence**. Codex audited it: all 207 test IDs appear exactly once, with no skips, OK, 1158.429 s, log SHA-256 `82fa5687…`. |
| (missing) | Codex **independently executed 103 read-only tests**, all passing: test_association 38, test_benchmark 8, test_ui_shell 4, test_validation 49, and 4 test_demo_mode tests. |
| (missing) | The **remaining 104 tests were not independently executed**. Their fixtures set `TENOVA_LIVE_CORRECTION=enabled` (test_recognition, test_replacement, test_workbench, test_workflow, and the demo-mode predicate test), or they call the editor or `apply_vector` (test_ownership editor/apply tests). Running them would violate the correction-disabled constraint. |
| "0 differences" (§5) | This meant equality of the Phase 1 projection, not of every engine fact or type (IV-01). Codex's full typed comparison also found 0 differences. The tooling was completed in Phase 2.0 (`P4_PHASE2_0_REPORT.md`). |
| "no blockers / complete verification" (§7) | Qualified by IV-01, IV-02 and IV-03 (`ISSUE_REGISTER.md`). |
