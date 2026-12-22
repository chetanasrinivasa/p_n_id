# TENOVA valve PoC: Phase 3 performance and Studio code package

**Source:** local branch `implementation/phase3-performance-studio`, commit `d69f7d8`, built on the Phase 3
checkpoint `777fe0c`. Exported with `git archive`, so it holds committed files only.

**Status:** awaiting independent verification and not merged. Proof of concept, not for engineering use. Approvals are
SIMULATED and production correction is disabled (`TENOVA_LIVE_CORRECTION` must stay unset). Independent review item
C-01 is CRITICAL and open.

**Not included:** the customer documents (see `inputs/PLACE_CUSTOMER_FILES_HERE.md`), images rendered from the
customer drawing, generated evidence and benchmark data, and the git history.

## What changed since 777fe0c

- **Performance:** per-session geometry cache for the original drawing and the legend, linear-time annotation
  extraction, bounding-box pre-tests. Preview + apply averaged 69.3 s before and 52.9 s after on five valves; outputs
  are byte-identical apart from the PDF trailer /ID. All 35 verification checks are unchanged, and saved documents are
  still verified independently, never from the cache.
- **Studio:** seven named progress stages with elapsed time for Preview and Apply; Side-by-side view with
  "Original Drawing" / "Corrected Drawing" headings, panel borders and a grey divider.
- **Launcher:** `workbench_ui/run.sh` now passes `--runner.postScriptGC false`. Start the app through `run.sh`;
  started any other way, Streamlit's per-run garbage collection can stall a background Preview or Apply.

## Where to start

| Read | For |
|---|---|
| `PHASE3_PERFORMANCE_STUDIO.md` | Measured timings, cache design, progress design, regression results, limitations |
| `CODEX_PERF_STUDIO_HANDOVER.md` | Review priorities and how to reproduce |
| `GENERALIZED_REPLACEMENT_PHASE3.md` | Phase 3 design, scale policy, verification, results |
| `BACKEND_INTERFACE_CONTRACT.md` | The backend interface used by the application, including the optional `stage=` callback |

The new code is in `replacement/geometry_cache.py`, `replacement/progress_stages.py`, `workbench_ui/jobs.py`,
`workbench_ui/views/studio.py` and `workbench_ui/views/studio_visual.py`, with tests in `tests/test_geometry_cache.py`
and `tests/test_workbench_studio.py`.

## Running

Python 3.12 with PyMuPDF 1.26.7, numpy, shapely, Pillow and streamlit. Tests use `unittest`, for example
`python -m unittest tests.test_geometry_cache tests.test_uniform_replacement`. Workbench (simulated demo):
`workbench_ui/run.sh 8507`.
