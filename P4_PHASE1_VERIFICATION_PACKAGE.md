# P4 Phase 1: independent verification package

> **Correction (2026-12-18, after verification):** `internal-demo-stable` is a branch, not a tag. See
> `P4_PHASE1_REPORT.md` §11 for this and the other corrections arising from `CODEX_P4_PHASE1_VERIFICATION.md`.

**For:** the independent verifier (Codex). The verifier works independently of the developer. It trusts no claim in
this package without reproducing it.

**Prepared:** 2026-12-18.

**Subject:** branch `p4-integrated-engineering-correctness`, worktree `/home/chetana/Projects/Tenova/tenova_valve_poc-p4`.
The head commit is the one that adds this file. Confirm it with `git log -1`.

**Not in scope:** Phase 2 (C-01 ownership redesign and the other remediation). It has not started. No engineering
defect has been fixed in Phase 1, apart from the one integration-level page fix (8f7e6b5).

## 1. Rules for the verifier

The verifier must not:
- **Modify, move or recreate tags.** `internal-demo-v2` = a72515d, `internal-demo-ready` = `internal-demo-stable` = 33b83d4.
- **Touch the qualified demonstration.** This means the worktree `../tenova_valve_poc-ui` (branch
  `feature/demo-workbench-ui`) and the application on port 8503. Ports 8501 and 8502 belong to the user and must also
  be left alone.
- **Enable live correction.** Leave `TENOVA_LIVE_CORRECTION` unset in every command.
- **Modify the original inputs.** Record their hashes before and after (§4).
- **Configure a remote or push.** The repository is strictly local (`REPOSITORY_CONFIDENTIALITY.md`), and a pre-push
  hook refuses pushes. Do not bypass it.
- **Commit to any branch.** Write outputs, screenshots and reports outside the repository, for example in a new scratch
  directory, because they contain customer-derived content.

The verifier may:
- run tests and evaluations in the p4 worktree;
- start the p4 application on a free development port, for example 8504 or 8505;
- export any tag with `git archive` into scratch space.

## 2. Claims to verify

| # | Claim | Where it is stated | How to verify |
|---|---|---|---|
| V1 | The protected references are unchanged | report §1 | `git rev-parse internal-demo-v2^{commit} internal-demo-ready^{commit} internal-demo-stable^{commit} p3a-correctness-hardening feature/demo-workbench-ui`; `git -C ../tenova_valve_poc-ui status --short` is empty |
| V2 | p4 = merge of p3a (2723c43) into internal-demo-v2 (a72515d) with no hybrid files, plus one page fix and documents/tools | report §2–3 | `git log --graph --oneline -6`. For every file in `git diff --name-only internal-demo-v2 HEAD`, confirm it equals the p3a version, or that it is the 8f7e6b5 page or a Phase 1 document/tool/hook/.gitignore. For every file in `git diff --name-only p3a-correctness-hardening HEAD`, confirm it equals the internal-demo-v2 version or is in that same list. |
| V3 | The publication-failure fix is necessary and correct | report §2 | Read `review.py` (P3A transaction: failure record with `stage='publication'`, `valve_number=None`) and `pages/1_Engineering_validation.py` (the `b['failure']` branch). Judge whether other callers or UI paths consume the failure record or other P3A result fields in a way that is still incompatible. **This was checked only by reading; there is no test.** |
| V4 | The full suite is 207/207 | report §4 | `env -u TENOVA_LIVE_CORRECTION <venv>/bin/python -m unittest discover -s tests -v` (about 20 min). Confirm that no test was deleted, skipped or weakened: 0 test names from the internal-demo-v2 export are missing; compare assertions in changed tests with `git diff internal-demo-v2 HEAD -- tests/`. |
| V5 | 0 differences between frozen and integrated on the actual inputs | report §5 | `git archive internal-demo-v2` into scratch; run `evaluation/baseline_dump.py` on both trees; `evaluation/baseline_compare.py`. **Also judge whether the dump covers the claimed checks adequately**: recognition, legend, PSM, revisions A and B, association, inventory and search, pipeline view, layer isolation, read-only safeguards. Name any check that is missing or too weak. |
| V6 | Benchmark scores are identical to the stored benchmark | report §5 | `python -m evaluation.benchmark --out <scratch>`; compare with `evaluation/results/p2f/benchmark_results_tenova-vector-signature.json` (sha d9854e9f…). Expect only `time` and `dataset.pdf_sha256` to differ. |
| V7 | The benchmark PDF hash difference is only the trailer `/ID` | register P4-B1; report §10 | Compare two regenerations with each other, and with the stored `evaluation/results/p2f/benchmark_s11.pdf` in the **main checkout** (read-only, gitignored): bytes, object dictionaries, streams, metadata. |
| V8 | The association evaluation is identical to frozen | report §5 | `python -m evaluation.association_eval` in both trees. It writes a gitignored results file inside the tree, so in the frozen case use the scratch export. |
| V9 | Read-only in the integrated application | report §5 | Start p4 on a development port with live correction unset. On all three pages confirm: READ-ONLY banner, the C-01 notice, no Approve or Apply control, no corrected-PDF download. Run recognition on PSO-3005 and validation with rev A and the PSM. Also try `TENOVA_LIVE_CORRECTION` values other than exactly `enabled` in `tests/test_demo_mode.py`-style unit checks; never in the running application. |
| V10 | Input integrity | report §6 | Compare hashes before and after your runs against §4. |
| V11 | Hooks installed and effective | `REPOSITORY_CONFIDENTIALITY.md` §3 | `cmp tools/git-hooks/pre-push "$(git rev-parse --git-common-dir)/hooks/pre-push"` (same for pre-commit). Push to an empty scratch bare repository: expect refusal and 0 objects. Run the pre-commit hook against staged scratch files, then restore the index. **Do not commit.** |
| V12 | Customer-material inventory is complete | `REPOSITORY_CONFIDENTIALITY.md` §2 | List tracked files: binaries, and text containing customer identifiers. Report anything that is missing from the inventory or wrongly classified. |
| V13 | Issue register is complete and faithful | `ISSUE_REGISTER.md` | Reconcile against `CODEX_INDEPENDENT_REVIEW.md`, `CODEX_P3B_REVERIFICATION.md`, `INTERNAL_DEMO_QUALIFICATION.md` and `P3A_REMEDIATION_REPORT.md` §2a. The last three, apart from P3A, are untracked in the main checkout. Check Codex ID preservation, statuses (no P3B PARTIAL/REGRESSION/open item marked closed), severities, and the confirmed/suspected/unimplemented classification. Check that the file and line references point to the right code on this branch. |

## 3. Expected values (developer's results, to be reproduced, not trusted)

| Quantity | Value |
|---|---|
| PSO-3005 raw candidates | 115: 36 classified (23 ball, 12 butterfly, 1 gate), 1 ambiguous, 13 rejected lookalike, 65 unknown |
| OCR status | 22 read, 2 fallback crop, 1 conflict, 12 unread, 78 not attempted |
| Layer attribution | 13,725 agree / 8,311 corrected / 39 unmatched / 6 ambiguous |
| PSO-0100 legend candidates | 92: 5 classified (ball, globe, 2 gate, butterfly), 1 ambiguous, 10 rejected, 76 unknown |
| PSM | 53 classes, 77 fluids, 183 ranges, `incomplete`, 4 index issues |
| Rev A with PSM (M/C/R/Comp/NE) | 1 / 1 / 13 / 13 / 9; scope `drawing_text` |
| Rev B with PSM | 2 / 0 / 13 / 14 / 8; scope `drawing_text` |
| Associations | 6 supported, 7 provisional, 2 ambiguous, 22 unresolved, 0 engineer-verified |
| Line tags | 23 instances, 21 distinct |
| Inventory (UI) | 37 candidates; 24/37 IDs; 21 pipelines; 13 uncertain; search "4300" gives 1 row; uncertain filter gives 13, then 37 again |
| Benchmark | 704 positives, 652 correct, 0 wrong, 32 missed |
| Association evaluation | 26 annotated; 6/6 supported correct; 6/6 provisional correct; 0 wrong line |
| Full suite | 207 tests, OK |

## 4. Original input hashes (SHA-256)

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

The PSM in the main checkout has a LibreOffice lock file next to it, so it is open in an editor. If its hash differs,
first check whether that editor saved it before attributing the change to any test.

## 5. Environment

- **Interpreter:** `/home/chetana/Projects/Tenova/tenova_valve_poc/.venv/bin/python` (Python 3.12.3, PyMuPDF 1.26.7,
  Streamlit 1.68, Tesseract 5.3.4). The p4 worktree has no venv of its own.
- **Run from the p4 worktree root.** Evaluation scripts are modules: `python -m evaluation.benchmark`, not
  `python evaluation/benchmark.py`.
- **Prior Codex evidence:** `/tmp/tenova_codex_p3b/` (adversarial and probe scripts, fixture PDFs) is still on the
  machine and can be reused for regression probes against p4.
- **Developer evidence** (local only, may be cleared):
  - `/tmp/claude-1000/s/282971328120/scratchpad/p4/`: `baseline_frozen.json`, `baseline_p4.json`,
    `full_regression.log`, `hashes_before.txt`, `hashes_after_final.txt`, `shots/`.
  - Regenerate the evidence rather than relying on it.

## 6. Known limitations and open items the verifier should keep in mind

- **Untested fix:** the 8f7e6b5 page fix has no automated test (V3).
- **Partial browser coverage:** the browser smoke test on 8504 covered page load, read-only state and the headline
  numbers. It did not cover the UI-Q01 filter-restoration scenario, which is a known open defect.
- **Dump coverage:**
  - `baseline_dump.py` compares rendered images by hash at 0.5× only.
  - It does not compare the evidence crops or the PSM panel contents in the UI.
  - Layer isolation is checked for one layer only (`I15P FITTINGS`).
- **Inherited P3B defects:** every open or partial P3B finding (C-01, H-01, H-03, H-04, the scope finding, the bow-tie
  clip, M-02, the shared `/Contents` array, ungated low-level mutators) is **present and unchanged** on p4, by design.
  A finding still reproducing on p4 is expected. A finding reproducing differently from P3B would be an integration
  regression.

## 7. Requested output

For each of V1–V13, report:
- verdict: CONFIRMED, NOT CONFIRMED or PARTIALLY;
- the commands run, with raw results;
- any discrepancy, with a reproduction.

Then add:
- a statement of whether the Phase 1 baseline is acceptable as the starting point for Phase 2;
- any blocker that must be resolved first.

Do not fix anything on the p4 branch. Report only.
