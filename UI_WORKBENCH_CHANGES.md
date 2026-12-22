# UI workbench redesign (branch `feature/demo-workbench-ui`)

Presentation and usability changes only, branched from the verified read-only checkpoint `internal-demo-ready`
(33b83d4). The recognition, association, validation and replacement algorithms are unchanged, and read-only mode is
still enforced in the backends (`demo_mode.py`).

## Launch

The branch is checked out in its own worktree, next to the main checkout. The main checkout cannot check it out
while that worktree exists.

```bash
cd ~/Projects/Tenova/tenova_valve_poc-ui      # worktree of feature/demo-workbench-ui
env -u TENOVA_LIVE_CORRECTION ../tenova_valve_poc/.venv/bin/streamlit run app.py --server.port 8503
# http://localhost:8503   (TENOVA_LIVE_CORRECTION must stay unset: read-only demonstration mode)
```

If the worktree has been removed, recreate it from the main checkout:
`git worktree add ../tenova_valve_poc-ui feature/demo-workbench-ui`.

Apps started from the main checkout, for example on 8501 or 8502, serve the older UI. Use 8503. On every page, confirm that the header chip reads
**READ-ONLY DEMONSTRATION MODE** and that the amber banner is shown.

- **Drawing review:** upload `inputs/214THP1-DOINA-PSO-3005-001-02.pdf` and `demo_customer_spec.pdf`. Choose
  *Generalized recognition*, then **Run recognition & validation**.
- **Engineering validation:** upload the drawing, `specs/synthetic/SYN-VSS-001_revA.pdf` (or rev B) and, optionally,
  `inputs/214THP1-SPINM-PSM-1000-001-7P00.docx`. Then **Run validation**.

**Counts on this branch (rev A, with or without the PSM):**
- 37 validation findings: 1 mismatch, 13 review required, 1 rule conflict, 13 compliant, 9 not evaluated;
- 36 recognized components and 21 identified pipelines.
- Rev B gives 37 findings: 2 mismatches, 0 rule conflicts, 13 review required, 14 compliant, 8 not evaluated.

These are the same as `p3a-correctness-hardening`, because this branch includes that branch's layer-attribution fix
(see below). The tag `internal-demo-ready` itself still gives 44 findings.

## What changed

**Shared shell**
- `ui_shell.py` holds the common theme for all pages: white and light grey with CREATIVE navy, and one status palette.
- Header: "TENOVA | P&ID Engineering Intelligence", subtitle "CREATIVE · Engineering Review Workbench", and a mode
  chip.
- Top navigation: Drawing review, Engineering validation, Recognition benchmark. The sidebar page list is hidden in
  `.streamlit/config.toml`.
- One status banner replaces the repeated warnings. It states that correction is disabled because independent
  re-verification found an unresolved replacement-integrity defect (C-01), and that valve specifications are synthetic.
  A *Limitations and open items* expander holds the P3B restrictions:
  - synthetic specifications and the incomplete PSM index;
  - one development drawing and the unmeasured whole-sheet recall;
  - the AI-authored association annotation;
  - "authoritative" is an internal state, not a certification.
- KPI strip: `st.metric` cards with tooltips that explain each count, and that separate detection counts from
  validation-finding counts.

**Drawing review (`app.py`)**
- Document panel replaces the sidebar. It shows each document with its actual file name and status:
  - P&ID drawing: uploaded, missing or unsupported;
  - project legend: configured from the library;
  - valve specification: synthetic;
  - PSM: shown as optional, because this view does not use it.
- Uploads sit in an expander. The panel also holds a visible *Recognition method* choice (generalized recognition,
  with the baseline detector kept for comparison) and a single **Run** button.
- In read-only mode the correction-method choice is hidden.
- Layers: the drawing's actual PDF layer names, labelled with their role from `association/config.json`. Hiding a layer
  now works in every view; it was available only in the pipeline view before. Display only: the PDF is never changed.
- Drawing workspace (about 65% of the width), with:
  - views: Original, Recognition overlay, Pipeline connectivity;
  - extent: Fit page, Zoom 2×/4×/8×, Focus;
  - a selected-valve chooser, and Streamlit's own full-screen icon on the image.
  - Selecting a valve in the inventory or the chooser switches *Fit page* to a 4× zoom on that valve.
  - There is no pan, because the viewer is a rendered image.
- Inspector (about 35%), in the requested order:
  1. component identity;
  2. engineering context, with provisional association shown in amber;
  3. actual symbol beside the required legend symbol;
  4. validation finding with its rule and source;
  5. collapsed evidence: recognition and OCR, pipeline association, specification;
  6. review decision;
  7. read-only reports.
- No Approve button and no corrected-PDF download in read-only mode.
- Component inventory:
  - columns for pipeline, fluid and piping class; unknown values are shown as "unknown";
  - search, plus filters for valve type, validation status, recognition uncertainty and fluid service;
  - a bounded, scrollable table; selecting a row updates the drawing and the inspector.

**Engineering validation (`pages/1_Engineering_validation.py`)**
- Same shell, plus an eight-metric KPI strip.
- Findings table: status labels in colour, a status filter with counts, and *Result basis* next to *Status*. Below it,
  the selected valve and its pipeline-connectivity view.
- Tabs for the specification (provenance, extraction, drawing scope), the extracted rules, and **PSM line checks**. PSM
  checks are labelled as the actual PSM, separate from the synthetic valve rules.
- Inspector:
  - component identity;
  - engineering context;
  - actual vs required symbol, with conflicting requirements explained;
  - validation finding with rule sources and the PSM check;
  - collapsed evidence;
  - uncertainty resolution, then acknowledge, reject or authorise. Authorising records a decision only; in read-only
    mode it is never applied.
- *Corrections and reports* lists authorised corrections as "not applied (read-only mode)" and offers the validation
  report (JSON).
- No revision-comparison view was added, because the application does not support it. The page says to run the other
  revision instead.

**Recognition benchmark (`pages/2_Recognition_benchmark.py`, new)**
- Shows the committed results in `evaluation/results/p2f/` and the existing heatmap. Nothing is recomputed.
- Figures: 704 synthetic positives, 652 correct, 672 detected including abstentions, 32 missed, 0 wrong, 288/288
  rotation tests and 80/80 random-angle tests.
- Labelled as synthetic transformation benchmark results, not customer-drawing accuracy.

**Terminology**
- "Generalized recognition", "Layer-preserving vector replacement", "Recognition method", "Valve identification
  (OCR)" and "Technical evidence" replace P2A, P2D, "Recognizer", "OCR" and "Raw JSON/Technical details" in the UI.
- Blanket assurances removed from the visible text: "never forced into a class" and "never shown" now say what happens
  instead.
- The read-only notice in `demo_mode.py` now cites the independent re-verification result. Its prefix is unchanged.

**Not changed**
- Widget keys and the labels the tests rely on, so the existing UI tests run unmodified.
- The recognition, association, validation and replacement modules.
- The correction gate.
- Original input documents.
- The tag `internal-demo-ready` and branch `internal-demo-stable`.

## Tests

`tests/test_ui_shell.py` adds four tests:
- both pages load read-only with no Approve, Apply or download controls, and disclose C-01;
- the benchmark page shows the committed values and the synthetic label;
- layer hiding changes the view only and leaves the input file unchanged;
- the layer list is the PDF's own.

## Layer-attribution fix (ported from `p3a-correctness-hardening`)

Recognition now takes each path's layer from the content-stream interpreter, which association and replacement
already use, instead of from PyMuPDF `get_drawings()`. On Autodesk exports, `get_drawings()` reports about 8,300
sheet-frame and text paths with no layer. They are now recognised as belonging to excluded layers, which removes 7
spurious "ambiguous ball" candidates built from title-block lines.

**Files ported:** `recognition/primitives.py` and `recognition/pipeline.py` from commit fa00522, with its two
`LayerAttributionTest` tests in `tests/test_recognition.py`. They are additions only, and use the checkpoint's own
`replacement/contentstream.py` (`oc_layers`, `page_paths`).

**Not ported:** the rest of fa00522 and the later P3A commits:
- transaction robustness;
- indirect `/Properties` resolution and the optional-content identity refusals;
- the two H-01 association fixes;
- the additional tests for those changes.

The correction path is therefore the one reviewed at the checkpoint. It stays disabled in read-only mode.

**Verified on PSO-3005 with this branch's code:**
- attribution counts identical to the P3A branch: 13,725 agree, 8,311 corrected by the interpreter, 39 unmatched,
  6 ambiguous;
- the same 36 classified symbols;
- validation counts as listed above;
- 4300: review required with rev A and rev B. 4305: rule conflict with rev A, mismatch with rev B;
- synthetic benchmark unchanged: 652/704 correct, 0 wrong, 32 missed (written to a scratch folder, so the committed
  results were not rewritten);
- association evaluation unchanged: 6 supported and 6 provisional, all correct, 0 wrong lines.
