# P4 geometry checkpoint integration

Implementation branch: `implementation/p4-geometry-corrections`, created from verified R2 commit
`e6fea361bac318c4f40fb2a4cdb9317e017db747`. The original P4, backend and UI worktrees were left in place.
Checkpoint SHA-256: `1fedf0f54bf1bf7fc2fa9fdbda8207058c16ea9a8e75eb58ab2c4cfbe6a5d10d`.
The archive was extracted outside the repository and compared before applying individual changes.

## Changes

- Ownership coverage and duplicate-line checks preserve disconnected subpaths and use transformed template coordinates.
- Template distance, sampling, coverage and expected geometry include the closing edge only for closed strokes.
- Six neutral regression methods cover disconnected paths, closure, an open-path control and the production compound-gate ownership entry point. The R2 baseline reproduces five assertion failures (including two subtests) and one ownership error; the open-path control passes.
- A generic, non-mutating renderer produces a hash-bound original/annotation/legend visualization. Four neutral tests cover source integrity, source/output separation, exact span roles and SVG subpath structure.
- Existing test files and tolerances are unchanged. The read-only runner adds the two new modules.

## Verification

Checkpoint verification on 2026-12-19 used fresh, uninterrupted runs with identical selection, environment and inputs.

| Run | Result |
|---|---|
| Full suite, R2 baseline (e6fea36) | 367 run: 14 failures, 15 errors, 1 expected failure |
| Full suite, this change | 377 run: the same 14 failures and 15 errors, 1 expected failure |
| Guarded read-only suite, final files | 291 run: 0 failures, 0 errors, 1 expected failure, 0 guard trips |

- All 29 full-suite failures and errors are pre-existing: each has the same status and an identical full traceback on the baseline. They are the legacy editor, apply and workflow tests that need an approved template store (issue R2-T1).
- There are no new regressions and no other status changes.
- All 10 new tests pass.
- The six checkpoint tests fail on the R2 code (5 failures, 1 error, 1 passing control), as intended.
- The detailed, customer-derived evidence is kept locally under `local_evidence/p4_geometry_implementation/claude_checkpoint_20261219/`.

Full-suite legacy fixtures may enable correction inside their isolated test process and edit temporary copies. They do not enable a running demo or edit customer originals. The guarded selection blocks both enabling correction and the PDF mutation entry points. Simulated template approval is confined to neutral test fixtures and is not engineer approval.

## Actual valve reference (local evidence only)

Evidence directory, relative to the original project checkout:
`local_evidence/p4_geometry_implementation/golden_4300/`.
Open `golden_reference.png` (1920 × 1080) or `golden_reference.svg`; inspect `path_inventory.csv`,
`reference.json`, `legend_comparison.json` and `geometry_checks.json` for the individual source paths.
These customer-derived files are Git-ignored and are not included in this commit.

The technical proposal identifies nine valve paint operations on `I15P FITTINGS`: two end strokes,
one diagonal stem and six body operations containing sixteen triangle subpaths. The adjacent two pipeline
operations on `I09PRIMARY LINE` remain separate and retained. All other inspected context paths remain
retained; no separate ambiguous foreign path was identified in this view. This is not a general guarantee
that all foreign geometry can be resolved.

Ownership annotation uses exact source stream spans and path structure, independently cross-checked against
native PyMuPDF paths and the actual PSO-0100 legend. The display crop does not establish ownership.
The end-stroke frame agrees with the actual legend at unit scale after translation; body vertices differ
by up to 0.12 PDF pt. The source's pipe contacts differ from end-stroke midpoints by 0.06 pt. Both differences
are recorded without changing production tolerances. Customer coordinates exist only in the local fixture.

Re-render from this worktree with correction disabled:

```bash
env -u TENOVA_LIVE_CORRECTION -u TENOVA_OWNERSHIP_STORE \
  /home/chetana/Projects/Tenova/tenova_valve_poc/.venv/bin/python \
  tools/render_golden_reference.py inputs/214THP1-DOINA-PSO-3005-001-02.pdf \
  ../golden_4300/reference.json ../golden_4300
```

The reference is a **technical proposal with engineer approval pending**, not an approved ownership template.
No real-drawing template was enrolled, no PDF was edited for the reference, and no corrected customer PDF
was generated. C-01 remains Open / CRITICAL; Phase 2C has not been started. The correction engine and
engineering validation are not qualified for production by this integration. No remotes were configured
and no repository content or customer evidence was published.
