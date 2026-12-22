# P4 Phase 2.0: verification infrastructure hardening

**Date:** 2026-12-18.

**Branch and worktree:** `p4-integrated-engineering-correctness`, at `/home/chetana/Projects/Tenova/tenova_valve_poc-p4`.

**Starting point:** the independently verified baseline `61833c59d11e32abb01b223dfd2f65978724ab96`
(`CODEX_P4_PHASE1_VERIFICATION.md`, CONDITIONAL GO).

**Scope:** IV-01, IV-02, IV-03 registration, the P4-B1 disposition and the Phase 1 documentation corrections.
No engine, recognition, validation, replacement or UI code was changed in this phase.

**Constraints kept:**
- Live correction was never enabled.
- No PDF was edited.
- No customer document was changed.
- No remote, and no push.
- No tag or protected branch was touched.
- The demonstration worktree and the 8503 application were not touched.

## 1. Summary

| Item | Result |
|---|---|
| IV-01 comparison tooling | Remediated. Typed lossless serialization; complete engine outputs; strict comparator; 24 regression tests including the 3 Codex counterexamples. |
| Expanded comparison, frozen `internal-demo-v2` vs `61833c5` | **0 differences in any engine, UI or render output.** 6 differences, all source-file hashes, each attributable to the P3A merge or the 8f7e6b5 page fix. |
| IV-02 confidentiality guard | Remediated. Python pre-commit guard; 21 isolated-repository tests, including the 4 Codex counterexamples, all passing. The same tests fail in 16 cases against the Phase 1 hook. Installed copy equals the source. |
| IV-03 publication-display test | Registered with acceptance criteria and variants; scheduled for Phase 2D. |
| P4-B1 | Codex disposition recorded: trailer `/ID` only; low priority; generator unchanged; not generalised. |
| Phase 1 documentation | Corrected: the stable branch, the strengthened test, developer vs independent test evidence (`P4_PHASE1_REPORT.md` §11). |
| Read-only regression (guarded) | **166/166 passed**, no guard trips. 121 existing plus 45 new tests. The other 86 existing tests were not executed under the correction-disabled constraint (§5). |
| Inputs and protected references | Unchanged (§6). |

## 2. IV-01: complete baseline comparison

### Design

| Component | What it does |
|---|---|
| `evaluation/typed_json.py` | Lossless typed encoding: JSON-native values unchanged; floats in shortest round-trip form; tagged tuples, sets, non-string-keyed maps, `$`-key escapes, numpy scalars and arrays (with dtype), dataclasses (with qualified name), paths, bytes (length + SHA-256) and non-finite floats. Unknown types raise `TypeError`. No string fallback, no rounding. |
| `evaluation/baseline_dump.py` | Complete engine-returned objects (list below), assets and code hashes. The source root is normalised to `<ROOT>`, and the normalisation is recorded in `meta.normalisations`. A process guard refuses the enabling flag. |
| `evaluation/baseline_compare.py` | Exact type comparison: `type(a) is type(b)`, so bool ≠ int ≠ float, and null is a value. Reports missing keys as `missing_key`. On list-length changes it also compares the common prefix. Floats are compared exactly. Each difference is categorised as geometry, evidence or result. Exclusions are listed with reasons, and excluded paths are counted and reported. |

**Engine outputs captured by the dump:**
- generalized recognition of PSO-3005 (every candidate with frame, centre, angle, ports, unrounded bbox, OCR
  readings and evidence, signature and template scores, stats with layer attribution);
- recognition of the legend PSO-0100 (every candidate) and the loaded symbol library (config, frames, reference
  segments, fills, masks);
- the complete PSM model (classes, memberships, application ranges with source rows, issues, index issues,
  fluid→class mapping);
- the complete pipeline context (graph, traces, port evidence, line tags, association states);
- `analyze()` for revisions A and B with the actual PSM, and for revision A without a PSM (findings, applicability,
  scope evidence, facts, PSM checks);
- render hashes: pipeline view, original view, **each of the 19 layers in isolation**, and the 5× 4300 crop;
- AppTest UI values: every inventory and validation table cell, the metrics, all validation-page Markdown, search and
  filter row counts, buttons, downloads and the read-only notice;
- assets: hashes of every input and synthetic specification, and the full content of `symbol_library.json`,
  `association/config.json`, `REGISTRY.json` and `.streamlit/config.toml`;
- code: hashes of every Python file of the engine and the UI.

### Excluded fields (complete list)

| Pattern | Reason | Paths matched in the run below |
|---|---|---|
| `…timings…` | wall-clock runtime measurements | 9: `recognition.timings`, `legend.recognition.timings`, `association.timings`, `validation.{A_with_psm,B_with_psm,A_without_psm}.timings` and `.pipeline.timings` |
| `…time…` | wall-clock runtime measurements | 0 |
| `meta.created` | time the dump was written | 1 |
| `meta.source_root` | location of the compared tree | 1 |
| `meta.runtime_s` | total dump runtime | 1 |

No other field is excluded, rounded or normalised. The only value normalisation is the source-root prefix in
strings.

### Regression tests (`tests/test_baseline_compare.py`, 24 tests)

**The Codex counterexamples:** `{}` vs `{'x': None}`, `True` vs `1`, and `1` vs `1.0`. Each now gives one typed
difference, and still does after serialization.

**Comparator behaviour:**
- identical data gives zero differences;
- nested value changes, list-length changes (with the common prefix compared) and list order are detected;
- a 1e-9 pt bbox change is reported as **geometry**;
- centre, ports and angle changes are geometry;
- OCR, layer, provenance, source-row, result-basis and trace changes are **evidence**;
- an engineering status change is a **result** difference;
- dict vs list, null vs 0 and null vs `'None'` are distinguished;
- floats are compared exactly;
- exclusions are limited to the listed fields: a lookalike key is still compared;
- every exclusion has a reason;
- the CLI exit status is correct.

**Typed serialization:**
- tuple ≠ list;
- set, map, path and bytes encodings;
- numpy dtypes are preserved: `np.float64(2.0)` ≠ `2.0`;
- no float rounding;
- non-finite floats are tagged;
- dataclass fields are kept;
- `$` keys cannot forge tags;
- unknown objects raise.

### Expanded comparison run

Both trees are fresh `git archive` exports under the gitignored `local_evidence/p4_phase2_20261218/`.
`PYTHONDONTWRITEBYTECODE=1`, with `TENOVA_LIVE_CORRECTION` unset.

| Run | Result |
|---|---|
| `full_frozen.json` (internal-demo-v2, a72515d) | 16.3 MB; inputs unchanged; live correction disabled |
| `full_baseline61833c5.json` (61833c5) | same |
| `compare_frozen_vs_61833c5.json` | **6 differences, all `code.*` hashes:** `association/associate.py`, `association/network.py`, `replacement/contentstream.py`, `replacement/ownership.py`, `review.py` (P3A merge 457929d), and `pages/1_Engineering_validation.py` (8f7e6b5). These are exactly the engine and UI files changed between a72515d and 61833c5 (`git diff --stat a72515d 61833c5`). **Zero differences** in recognition, legend, library, PSM, association, validation, render or UI values. |

**Unexplained differences: none.** The outputs are kept outside the tracked repository.

## 3. IV-02: confidentiality guard

**The new `tools/git-hooks/pre-commit`** (Python standard library) refuses a commit when any staged change does one
of these:
1. touches a path whose first directory is `inputs` (any case, any status);
2. stores content identical to a file tracked under `inputs/` in HEAD, under any path;
3. adds or modifies a `local_evidence` path (any case, any depth), or a file whose name contains
   `recognition_report`;
4. adds, modifies or deletes a document, image, drawing or archive file (case-insensitive extension). The only
   exemption is adding or modifying such a file exactly under `specs/synthetic/`.

**How staged changes are read:**
- NUL-delimited raw diff with `--no-renames`, so there is no quoting, and rename and copy sources are checked as
  deletions.
- Names are compared after NFC normalisation and casefolding.

**Superset check against the Phase 1 hook:**
- Every Phase 1 refusal is kept.
- One regression was caught before installation and fixed: the Phase 1 hook matched `recognition_report` anywhere in
  a name, and the first draft matched only the prefix.

**Tests (`tests/test_git_hooks.py`, 21 tests):** each runs in its own temporary repository, with neutral fixture
bytes, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1` and a private `core.hooksPath`.

| Group | Cases |
|---|---|
| Codex | `customer.Pdf`; `inputs/é.txt`; `inputs/example.pdf` → `archive.bin`; `inputs/example.pdf` → `specs/synthetic/fixture.pdf` |
| Inputs | new, upper-case directory, modified, modified via `commit -a`, deleted, rename *into* `inputs/` |
| Content identity | a protected copy under a neutral name; a protected copy in `specs/synthetic/` |
| Names | `my figure.PNG`, `a"quote.jpeg`, `résumé.DOCX`, `scan.TiF`, `plan.Dwg`, a newline in the name, `Specs/Synthetic/…`, `specs/synthetic_extra/…`, `bundle.ZIP` |
| Evidence | `local_evidence/…`, `deep/Local_Evidence/…`, `recognition_report.json`, `Recognition_Report_v2.txt`, `my_recognition_report.json`; deletion of a tracked image |
| Mixed | one violation refuses the whole commit |
| Allowed | source, tests, Markdown and JSON; new and modified neutral synthetic fixtures; rename and delete of source files; an initial commit without HEAD |
| Pre-push | invoked directly with and without ref input; exit 1, with the refusal message; no push executed |

**Results:**
- All pass, and HEAD is unchanged on every refusal.
- Run against the Phase 1 hook, the same file fails in **16** cases, including all four Codex counterexamples.

**Installation (shared hook directory; affects every worktree of the repository):**

| Hook | Before | After |
|---|---|---|
| `pre-commit` | `abb90c4a…` | `caf81da1…`, equal to `tools/git-hooks/pre-commit` |
| `pre-push` | `cd6c4bf5…` | unchanged |

`core.hooksPath` is unset. Scope, effect and limitations are in `REPOSITORY_CONFIDENTIALITY.md` §3. The hooks are
secondary safeguards and can be bypassed. Staged changes were inspected manually before each commit of this phase
(§7).

**Confidentiality inventory updated (`REPOSITORY_CONFIDENTIALITY.md` §2.F–G):**
- `P4_PHASE1_VERIFICATION_PACKAGE.md`;
- customer identifiers in reports;
- synthetic benchmark results and the heat map, reclassified as **derived from customer legend geometry**;
- the benchmark generators, and the test fixtures built from the legend at run time.

## 4. IV-03, P4-B1 and the Phase 1 corrections

- **IV-03** is registered in `ISSUE_REGISTER.md` and scheduled for Phase 2D. The acceptance criteria cover these
  variants: valve number null, absent or malformed; a valid valve number; unknown or missing stage; missing or
  malformed failure record. All without enabling live correction.
- **P4-B1:** Codex's conclusion is recorded. The nondeterminism is confined to the trailer `/ID` in the tested
  generator and environment. It is accepted as a low-priority limitation, the generator is not modified, and the
  exception is not generalised to other PDF differences.
- **Phase 1 corrections** (`P4_PHASE1_REPORT.md` §11, with inline fixes in §1, §4, §7, §8 and §9, plus notes in the
  verification package and the confidentiality policy):
  - `internal-demo-stable` is a branch;
  - one test was strengthened;
  - 207 is developer-executed evidence audited by Codex;
  - 103 tests were independently executed;
  - 104 were not independently executed.

## 5. Read-only regression under guards

`tools/run_readonly_tests.py` runs an explicit selection with these process guards:
- setting `TENOVA_LIVE_CORRECTION=enabled` raises;
- the ungated mutators `edit_document`, `apply_vector` and `engine.apply` raise unconditionally;
- the gated entrypoints `review.apply_corrections` and `workbench.approve` may run only while live correction is
  disabled, so the demo-mode tests exercise their own refusal.

The first run used an over-broad guard that blocked the gated entrypoints, and three demo-mode refusal tests
tripped it. The guard was corrected as described above. It was not loosened for the mutators.

```
env -u TENOVA_LIVE_CORRECTION PYTHONDONTWRITEBYTECODE=1 ../tenova_valve_poc/.venv/bin/python tools/run_readonly_tests.py <local_evidence>/readonly_2_0
Ran 166 tests in 197.240s — OK; guard trips 0; failures 0; errors 0; skips 0; flag at end: unset
log SHA-256 593a74fe30e27d10697729410cc45c356954bae1544c972aac7fdd95e19ae60b
```

| Group | Tests | Status |
|---|---:|---|
| Codex Phase 1 read-only set (association 38, benchmark 8, ui_shell 4, validation 49, demo_mode 4) | 103 | passed |
| test_ownership, non-mutating (LegendTemplate 2, SyntheticOwnership resolve-only 11, AcceptancePolicy 4, RealDrawingOwnership 1) | 18 | passed |
| New: test_baseline_compare 24, test_git_hooks 21 | 45 | passed |
| **Not executed** (constraint): test_recognition 25, test_replacement 14, test_workbench 20, test_workflow 5, demo-mode predicate 1, test_ownership editor/apply 21 | 86 | not executed; no claim |

The 86 tests that were not executed are unchanged. Their execution contracts were not modified.

## 6. Inputs and protected references

At 2026-12-18 after the Phase 2.0 runs, all eight input and registry files had their Phase 1 hashes in all three
worktrees (`local_evidence/p4_phase2_20261218/hashes_phase2_0.txt`):

| Reference | Commit |
|---|---|
| tag `internal-demo-v2` | a72515d |
| tag `internal-demo-ready` | 33b83d4 |
| branch `internal-demo-stable` | 33b83d4 |
| `p3a-correctness-hardening` | 2723c43 |
| `feature/demo-workbench-ui` | a72515d |

The demonstration worktree is clean, and no remote is configured.

## 7. Files and commit

**Phase 2.0 commit (this report's commit):**
- **New:** `evaluation/typed_json.py`, `tests/test_baseline_compare.py`, `tests/test_git_hooks.py`,
  `tools/run_readonly_tests.py`, `P4_PHASE2_0_REPORT.md`.
- **Changed:** `evaluation/baseline_dump.py`, `evaluation/baseline_compare.py`, `tools/git-hooks/pre-commit`,
  `ISSUE_REGISTER.md`, `P4_PHASE1_REPORT.md`, `P4_PHASE1_VERIFICATION_PACKAGE.md`, `REPOSITORY_CONFIDENTIALITY.md`.

The staged changes were inspected before committing: text files only, no paths under `inputs/` or `local_evidence/`,
no renames.

**Evidence (local, gitignored):** `local_evidence/p4_phase2_20261218/`:
- `full_frozen.json`, `full_baseline61833c5.json` and their logs;
- `compare_frozen_vs_61833c5.json`;
- `readonly_2_0/`;
- `hooks_install.txt`, `hashes_phase2_0.txt`;
- the `frozen/` and `baseline61833c5/` exports.

## 8. Limitations

- **AppTest is not a browser.** UI-Q01 (browser filter restoration) is not covered by the dump.
- **Display regressions below hash level are invisible.** Render equality is by PNG hash at the stated scales.
- **Inherited open defects:** C-01 and the other P3B findings are unchanged in Phase 2.0.
- **Hook limits:** the hooks are secondary safeguards that `--no-verify`, deleting the hooks or `core.hooksPath`
  bypasses. They do not interpret text content.
- **The 207-test figure remains developer evidence.** 86 existing tests were not executed under the current
  constraint.

## 9. Phase 2.0 exit criteria

| Criterion | Status |
|---|---|
| IV-01 remediated with comparator regression tests | ✓ (§2) |
| IV-02 remediated with isolated hook regression tests | ✓ (§3) |
| IV-03 explicitly registered | ✓ (§4) |
| Expanded baseline comparison completed | ✓ (§2) |
| No unexplained functional differences | ✓ 0 output differences; 6 attributable code hashes |
| Customer inputs and protected references unchanged | ✓ (§6) |
| Separate Phase 2.0 commit and evidence report | ✓ (§7) |
