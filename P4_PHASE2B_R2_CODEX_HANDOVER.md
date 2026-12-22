# P4 Phase 2B-R2 — Independent verification handover (for Codex)

**Purpose:** independent adversarial verification of the R2 ownership engine using previously unseen fixtures, before Phase 2C is considered.
- C-01 remains Open / CRITICAL.
- Do not enable live correction, modify customer originals, push, or change protected branches or tags.

## 1. What to verify

| Claim | Where |
|---|---|
| Approach C is the only automatic ownership path; the 2B resolver is not reachable from production code | `replacement/vector_replace.py` (`establish_ownership` calls `ownership_engine.establish`; `establish_ownership_legacy_2b` is retained for tests); `tests/test_ownership_review.py::LegacyResolverNotUsedTest` |
| Expected geometry comes from an approved template, never from the candidate | `replacement/ownership_engine.py` (`pose`, `evaluate`, `_expected_geometry_pt`) |
| Templates are versioned, validated, never auto-approved; approval binds the content hash and needs a named human | `replacement/template_library.py`, `tools/templates.py` |
| Representation invariance and exact fill semantics | `replacement/geometry_exact.py`, `template_library.subpaths_of` |
| Ambiguous ownership is refused or routed to review; the removal set is never expanded | `ownership_engine.evaluate`/`verify`; contract §8 |
| Engineer approval cannot override refusals or add paths; authorizations are bound to the document and re-verified | `replacement/ownership_review.py` |
| Downstream integrity checks are unchanged and still apply | `replacement/apply.py` (`verify` re-derives through `establish_ownership`; `_raster_audit` uses the template geometry) |

## 2. Setup (local only)

```bash
cd <checkout of p4-integrated-engineering-correctness at the R2 commit>
export PY=<python 3.12 with PyMuPDF 1.26.7, numpy, Pillow, streamlit 1.68, reportlab>
env -u TENOVA_LIVE_CORRECTION PYTHONDONTWRITEBYTECODE=1 $PY tools/run_readonly_tests.py /tmp/r2_readonly   # 281 run, 0 fail, 1 expected failure
```

Approved templates for a run come from `TENOVA_OWNERSHIP_STORE=<dir>`, which must contain `<dir>/templates/*.json`. Build a store with simulated approval:

```bash
$PY -m evaluation.ownership_r2.stores --kind dev|legend|enrolled --out <dir>
$PY -m evaluation.ownership_r2.stores --kind codex --codex-clean <clean.pdf> --out <dir>
```

Or with the production CLI (named approver required):

```bash
TENOVA_OWNERSHIP_STORE=<dir> $PY tools/templates.py enrol FIXTURE.pdf --type butterfly --id my-tpl --variant v \
    --frame CX CY ANGLE W H --spans S:START:END ...
TENOVA_OWNERSHIP_STORE=<dir> $PY tools/templates.py approve my-tpl --version 1 --approver "Full Name"
```

Run your own fixtures against the production entry point:

```python
from types import SimpleNamespace
from replacement import vector_replace as vr, template_library as TL, ownership_engine as E, ownership as ow
lib = SimpleNamespace(config={'drawing': {'exclude_layers': []}}, template_store=TL.TemplateStore('<dir>/templates'))
try:
    m = vr.establish_ownership(doc, doc[0], frame, vtype, lib)   # automatic: m['owned'], m['ledger'], m['template']
except E.ReviewRequired as r:                                   # r.proposals[i]['owned'], ['reasons']
    ...
except ow.OwnershipError as e:                                  # e.state, e.paths, e.ledger
    ...
```

Your earlier script runs unchanged, through the ROOT/OUT substitution:

```bash
$PY -m evaluation.ownership_r1.codex_cases --script tests/independent/codex_p4_phase2b/tenova_p42_adversarial.py \
    --code-root . --out /tmp/c_legacy --engine legacy2b          # reproduces your 27 + 1 unsafe (superseded resolver)
TENOVA_OWNERSHIP_STORE=<dir> $PY -m evaluation.ownership_r1.codex_cases --script ... --code-root . \
    --out /tmp/c_prod --engine production
```

Full report: `$PY -m evaluation.ownership_r2.report --out <dir>`. It takes about 7 minutes and includes the real drawing; `--no-drawing` skips it.

## 3. Suggested adversarial directions (not exhaustive)

- **Unseen symbol geometries and proportions.** Approve a template made from your own clean construction, then attack instances.
- **Foreign geometry inside ε_line of template ink:**
  - with the same structure (expected: at most Review; contract §6.2);
  - with a different structure (expected: Review or refusal).
- **Encodings:** curves versus polylines; repeated, collinear and zero-length vertices; subpath start and direction; `re` versus `m/l/h`; open-returning versus closed; CTM scale and rotation; mirror on templates with `mirror_allowed` false.
- **Fill rules:** nonzero versus even-odd, holes, adjacent subpaths, degenerate contours, near-tangent holes, near-self-intersections.
- **Templates:**
  - malformed, stray, unanchored, out-of-height, overlapping or duplicated geometry;
  - tampering with an approved file;
  - a competing approved variant;
  - calibration beyond ×2.
- **Arbitration:** two approved templates explaining a candidate differently.
- **Approach D:**
  - authorizing a refused candidate;
  - adding an interleaved or protected path;
  - dropping a path;
  - replaying an authorization on a modified document or with an altered record.
- **Clips:** non-rectangular, rotated-rectangle or partially containing clips (P3B-N2 in the production path).

## 4. Known results and limitations to confirm or refute

See `P4_PHASE2B_R2_IMPLEMENTATION_REPORT.md` §4–§5. In particular:
- **Codex 50 (production):** 0 unsafe / 0 invalid with developer, Codex-clean and legend stores. The automatic cases are `clean` plus five scales; `interleaved_foreign` goes to Review; `valid_split_streams` is refused (a conservative false rejection).
- **Aligned bands:** 0.005 and 0.01 pt bands and the identical-mesh substitution are Review proposals that include protected paths (§5.2). They are disclosed, never automatic.
- **Real drawing:** 20/36 automatic with simulated legend and drawing-instance templates (3 circular); `p1-g047` template rejected.

## 5. Evidence locations

Customer-derived evidence stays local and is never committed: `local_evidence/p4_phase2b_r2_<date>/` in the p4 worktree (report, Codex runs, stores, read-only test log).
