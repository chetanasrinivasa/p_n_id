# TENOVA P&ID Engineering Workbench (SIMULATED demonstration)

A redesigned engineering workbench for the valve recognition, validation and simulated correction proof of concept.
It is a separate entry point. No production module imports it, and it reaches the geometry, ownership and correction
engines only through the v1 backend interface (`backend_workbench.BackendSession`, see `BACKEND_INTERFACE_CONTRACT.md`)
and the existing simulated-demo workflow (`review`, `simulated_demo`).

**Not for engineering use.** Approvals are SIMULATED, production correction is disabled, and independent review C-01
remains open.

## Start

```bash
cd tenova_valve_poc-workbench
workbench_ui/run.sh            # http://localhost:8507  (optional port argument)
TENOVA_WORKBENCH_AUTOLOAD=1 workbench_ui/run.sh   # load the development documents automatically
```

`run.sh` refuses to start if `TENOVA_LIVE_CORRECTION` is set. It enables the simulated-approval flag for this process
only, unsets `TENOVA_OWNERSHIP_STORE`, and applies the workbench theme through command-line flags, so the repository's
`.streamlit/config.toml` is untouched. The interpreter defaults to `../tenova_valve_poc/.venv/bin/python`; override it
with `TENOVA_PYTHON`.

In the sidebar, choose the development drawing (PSO-3005), or upload a drawing with an optional specification and PSM,
then press **Load and analyse**. The first analysis takes about one minute. After that, switching workspaces is
immediate and selections are kept. Reloading the browser tab starts a new session; use autoload for unattended demos.

## Workspaces

All six workspaces share one frame (`views/workspace.py`, `workspace_theme.py`, and the refreshed design in `design.py`, below):
a compact heading with the drawing name and a **Demo mode** indicator in place of the former banner (it opens the status: simulated, production correction disabled, C-01 open, the approval mode, and the limitations); a fixed-height drawing card of about two-thirds of the width, with the viewer controls; and a side panel whose primary actions stay visible without scrolling. Pages fit 1920×1080 and 1366×768 with no page scrolling. In the demonstration (`TENOVA_WORKBENCH_AUTOLOAD=1`) the sidebar starts collapsed, and the document hashes always sit in *Document details*.

| Workspace | What it shows |
|---|---|
| **Symbol Library** (landing) | Legend symbols as drawn on PSO-0100 rev 02, with instance counts in the drawing (absent types show 0), support status, and the unextracted legend entries as legend-sheet crops. *View instances* opens Component Recognition. |
| **Drawing Explorer** | The full drawing with its real OCG layer names: per-layer visibility, show one layer only, and *Show all* / *Hide all* at the foot of the panel. Fit, zoom buttons, mouse-wheel zoom, drag to pan, Shift+drag or *Region* for region zoom, double-click to zoom in, full screen. |
| **Component Recognition** | Type selector, highlighted instances with IDs, and the IDs / Highlights / Ports switches in the drawing heading, ambiguous and rejected look-alikes styled separately. Clicking a table row focuses the drawing; clicking a symbol selects its table row. |
| **Pipeline Explorer** | Searchable line-tag selector; traced pipe segments, tag occurrences and boundaries on the drawing; service, size, class, unit, PSM check; components on the line; uncertain connectivity shown as provisional, with the reasons. |
| **Engineering Validation** | Summary tiles; component-specification findings and piping-class (PSM) checks in separate views; status filters; current value, required value, rule source with the rule text, suggested action; clicking a finding focuses it; *Open in Correction Studio*. |
| **Correction Studio** (`views/studio_visual.py`, styles in `studio_theme.py`) | A fixed-height workspace that fits the window at 1920×1080 and 1366×768, with no page scrolling. The drawing takes about two-thirds of the width, with Original / Corrected / Side-by-side views and the viewer controls. The sidebar starts collapsed and the document hashes sit in *Document details*. The header has a compact **Demo mode** indicator (it opens the status — production correction disabled, C-01 open — and the limitations) in place of the banner, plus **Save PDF**, which is enabled only for a verified working copy and disabled while a correction runs. **Replace Component** panel: component type → component ID (located, highlighted, zoomed) → *Replace with* (legend symbols, including types absent from the drawing) → **Preview replacement** (owned geometry in red, replacement in green on the drawing) → simulated approval → **Apply correction** → progress panel with the observed backend stages and elapsed time → *Correction successful* with original/corrected symbols, the verification grouped into document integrity, geometry preservation, replacement correctness and visual verification (mandatory and supplementary counted separately; the full table is collapsed), *Replace another component* (keeps the working copy, type and target) and *View change report*. Refusals and failures are explained in place. Components already corrected are blocked. |

## Safety properties

- Workspaces 1–5 always show the **original** drawing through a read-only (non-simulated) backend session.
- Corrections are applied only to a disposable working copy. The original file is never written; its SHA-256 is
  checked by the backend on every operation.
- Ineligible requests are refused with a plain-language reason, for example ring-family ownership, grid-sensitive
  geometry, a missing unique valve number, or a reference-negative target such as check or plug. There is no silent
  fallback to overlays.
- One working copy per browser session, kept until *Start again from the original drawing*.
- One correction at a time per working copy: a second submission while one runs is refused (`workbench_ui/jobs.py`),
  and the backend's own operation lock, stale-hash and preview-binding checks remain in force.

## How Apply Correction runs

The backend transaction (`BackendSession.apply_requests`, the same `replacement.apply.apply_vector` path as the
4300 checkpoint) takes one to two minutes. It runs in a worker thread that never calls Streamlit, so a click or a
navigation during the run cannot interrupt it or lose its outcome. The page polls the job once a second and shows the
stage the backend has actually reached, observed from its transaction files: checking, replacing, verifying,
re-detecting, preparing the document. There is no percentage and no timer-driven progress. Every outcome, including an
unexpected exception, is logged by the `tenova.workbench.correction` logger with a job ID shown on the page.

`TENOVA_WORKBENCH_FAULT_DEMO=1` adds an expander that raises a failure inside the transaction, before the first edit, to demonstrate
the rollback. It is off by default.

## Limitations

- SIMULATED approvals; production correction disabled; C-01 open; production status NO-GO.
- Symbol geometry only: valve codes, tags and the native CAD model are not changed.
- Supported cases are those the backend verifies (one-page drawings, the six legend valve types). Ring-family,
  grid-sensitive and equipment-joined symbols are refused.
- Pipeline extents are drawn from vector pipe geometry. Where junctions are uncertain the extent is marked
  provisional, not guessed.
- First load about one minute; one correction takes about two minutes (45–140 s measured).
- Stage display is limited to what the backend writes to disk; within a stage there is no finer progress.
- The 4300 butterfly → ball result is one verified case, not general qualification. Many valves are routed to
  engineer review and are refused in the Studio.

## Layer-aware inventory connection (read-only, steps 1 to 3)

`layered_adapter.py` runs the provisional layer-aware component inventory (`recognition/layered`) in a separate
background process on a private copy of the drawing, after the documents load (`state._start_layered`, `state.layered`).
Symbol Library, Drawing Explorer and Component Recognition show it. The inventory is provisional: no Tenova engineer has checked it and no recognition accuracy has
been measured.

- It cannot influence replacement eligibility, geometry ownership, correction execution or safety verification. No
  module on those paths imports it, directly or through other modules, and the tests compare the backend's decisions
  for valve 4300 and a refused valve, the ownership store and the repository before and after a run.
- The Correction Studio uses only the engine's instance IDs and the backend preview's eligibility decision.
  `studio_target` maps an inventory component to the engine instance at the same place only when the engine classifies
  it. Components found only by the layered passes never reach the Studio.
- A failure or timeout is reported by `status()` and never raises into a page.

Step 2 shows the inventory in Symbol Library (provisional counts on each card and a family table: in legend, detected,
replacement), Drawing Explorer (layer tree by layer role, component overlay, search and zoom) and Component Recognition
(category counters, filters, search, colour-coded highlights, zoom-to-instance, and an inspector with tag, confidence
grade and source layers). `inventory_view.py` builds the rows; it reads the inventory through `state` only. Engine
instances that no inventory component covers stay listed. Every screen keeps provisional recognition apart from
replacement eligibility, which only the engine decides. While the run is going a progress strip refreshes itself;
if the inventory is unavailable the pages show the engine's results as before.

Confidence is an evidence grade (A: two or more independent confirmations, B: one), computed as in the Phase 3 audit
package. It is not a measured recognition accuracy.

## Refreshed engineering workbench design (all six workspaces)

`design.py` holds the design tokens: colours (navy, teal, blue, purple, amber; green success, amber review, red errors
and safety restrictions only), component-category colours, spacing, type scale and icons. All six workspaces use it
(`W.header(..., refreshed=True)`; the Correction Studio calls `design.setup`):

- **Docked panels** around a canvas-centric drawing (`design.docked`). `docking.py` adds a drag handle on the inner
  edge of each panel and a button that collapses it to a narrow rail; double-click the handle to reset. Widths and
  collapsed state are kept per workspace in the browser. The Studio's panel works the same way.
- **One status bar** at the bottom of every workspace: what the page shows on the left; on the right the concise
  notices (*Provisional recognition* where the inventory is shown, *Simulated demo*, *Production correction off*,
  *C-01 open*). The Demo mode popover in the header keeps the full disclosure and limitations.
- **Engineering list** (`listview.py`): HTML lists at 15 px with a category marker, kept in step with the drawing,
  arrow-key navigation. It replaces the data grids in Recognition, Explorer, Pipelines and Validation. Inspector
  details and filter controls use 15 px.
- **Drawing viewer**: highlight strokes, dashes and selection padding keep a constant thickness on screen at any
  zoom. Tags are placed by priority (selection, then valves, then the rest); a tag that would overlap one already
  placed is hidden until zooming in makes room, and with all categories shown only valve tags appear at overview
  zoom. Automatic focusing stops at 1200 % so the surroundings stay readable. *Fit highlighted* (Recognition,
  Explorer) zooms to every component of the chosen category, family or search.
- **Symbol Library** is a compact catalogue: categories with counts, search, *Detected on this drawing* and
  *Replaceable only* filters; symbol tiles with the legend-sheet crop (a drawing crop for the 5 families without a
  legend region), name, detected count and replacement support; a symbol inspector that keeps *in the legend*,
  *detected on this drawing* (provisional) and *supported for replacement* apart, and opens Component Recognition
  filtered and fitted to the family.

### Counts: 48 versus 53 valves, 171 versus 176 components

The replacement engine reports 5 candidates that no inventory component links to: `p1-g012`, `p1-g061`, `p1-g065`
(pairs of ZZLH/ZZLL interlock diamonds) and `p1-g088`, `p1-g103` (concentric reducers with flanges at the pump
suctions). The engine itself rejects all five as check-valve look-alikes. Each is already in the inventory as
instruments (3) or piping items (2). They are therefore not counted: 48 valves, 171 components. Component
Recognition explains this beside the list and can show them (*Show engine look-alikes*), greyed, with the components
that cover them. Tested on the development drawing.

### Replacement status: recognition is not eligibility

The Recognition inspector shows three tiers: (1) what the replacement engine recognised (confirmed, ambiguous,
rejected); (2) whether the Correction Studio can open it (engine-confirmed only); (3) replacement eligibility for a
chosen symbol, *not checked* until requested. *Check* runs the Correction Studio's own read-only backend preview
(ownership and insertion, on its disposable working copy) and shows its decision unchanged; results are shared with
the Studio. The page decides nothing itself.

The guard test `tests/test_layered_families.py` (`IdentityRuleTest`) used to ban the text `recognition.layered` from
every file in `workbench_ui`. That also banned this approved connection, so on 2026-12-22 it was narrowed, with the
project owner's approval, to permit `layered_adapter.py` only. Its purpose, that the replacement gate does not use the
inventory, is now checked more strictly: the text ban elsewhere (now also over `demo_correction`), the direct importers
across all production code, and every chain of imports.

## Tests

```bash
python -m unittest tests.test_workbench_ui tests.test_workbench_studio   # the Studio test applies 4300 (about 2–3 min)
python -m unittest tests.test_workbench_layered tests.test_layered_families   # inventory connection (about 2 min)
```
