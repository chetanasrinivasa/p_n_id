# Engineering workbench — internal source handover

**Confidential. Authorized internal teammate use only. This archive is not cleared for GitHub or other remote publication.**

This is a source snapshot of `feature/correction-studio-visual-review` at `f2aa8b9dacb3d3fb5506b3896dfb316e8ebc6803`. The source worktree was clean when exported.
Implementation and test files copied from that commit are byte-for-byte unchanged. This archive has no Git history.
See `SOURCE_MANIFEST.json` for individual source hashes and `EXCLUDED_FILES.json` for the omissions.

Customer PDFs, the material-specification Word document, drawing images, annotated crops, result datasets,
ground-truth annotations, project-derived synthetic PDFs, local evidence, ownership/approval stores,
credentials and the Python environment are not included. The runtime configuration and source examples do still
contain project identifiers, legend-region coordinates, layer roles and drawing-specific calibration.
They are deliberately retained to preserve the implementation. **This is source-only packaging, not complete
customer-data anonymization.** Do not treat a private GitHub repository as clearance to publish this archive.

## Setup

Tested source environment: Linux, Python 3.12.3. Create a new virtual environment on the recipient machine:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-handover.txt
chmod +x start_workbench.sh run_handover_checks.sh
./run_handover_checks.sh
./start_workbench.sh 8510
```

Open `http://localhost:8510`. The default launcher is read-only: simulated approvals are off and production
correction remains disabled. The document-free shell is usable, but drawing analysis needs the separately
authorized inputs and the configured project legend. For an authorized, disposable simulation, use:

```bash
./start_workbench.sh 8510 --simulate
```

Simulation is not engineering approval. C-01 remains open. Production correction is **NO-GO**.
Never set `TENOVA_LIVE_CORRECTION`, copy production approval stores, or overwrite source documents.
All existing ownership, port-compatibility, raster, saved-document and rollback checks remain unchanged.

The original `workbench_ui/run.sh` is retained for source fidelity but expects a Git worktree and the original
environment layout. Use the ZIP-compatible `start_workbench.sh` above instead. It binds to localhost, refuses
the production flag, clears the ownership store and disables autoload.

OCR additionally requires the system `tesseract` executable (English data). It is not bundled. Missing OCR
must not be interpreted as a confirmed component identity. No package download or fresh dependency installation
was performed while preparing this handover; the pins describe the installed source environment.

## Required project inputs — supplied separately

The sender must authorize and transfer the drawing, project legend and optional PSM through the approved company
channel. Their bytes and hashes are intentionally absent from this archive. Create a local `inputs/` directory.
The expected original filenames are referenced in `workbench_ui/state.py`; the legend filename and regions are in
`recognition/symbol_library.json`. Supplying only a drawing PDF is insufficient: the recognition library also
requires its configured legend. For a different project, a reviewed legend/layer configuration is necessary.

The synthetic specification generator is included as source (`evaluation/make_synthetic_specs.py`), but its PDFs
and hash registry are omitted. Its example rules and identifiers are project-specific and invented, not customer
requirements. Any generated files remain confidential. The application can build its self-declared simulated
specification locally; this is not evidence of actual engineering compliance.

Do not fabricate missing inputs, substitute blank customer documents, or interpret missing-input tests as passing.
The full historical suite includes tests requiring omitted drawings, the legend and prior local evidence. Do not
run it as a standalone package smoke test. The focused `run_handover_checks.sh` exercises document-independent
geometry, data interfaces, pipeline boundaries and Studio acceptance gates; it does not qualify a real correction.

## Where to start

- `workbench_ui/app.py`: six-workspace application entry point.
- `backend_workbench.py`, `backend_queries.py`: session API and read-only structured data projections.
- `BACKEND_INTERFACE_CONTRACT.md`: API contract and examples (contains project-specific examples).
- `recognition/`, `association/`, `validation/`: recognition, connectivity and engineering evidence.
- `replacement/`: ownership, template geometry, vector edits and independent verification.
- `demo_correction/requests.py`, `simulated_demo.py`: controlled simulated requests and isolation.
- `tests/`: original test sources; real-project tests need separately supplied restricted fixtures.
- `docs/ARCHITECTURE.md`: original architecture notes; historical wording is not current qualification.
- `HANDOVER_STATUS.md`, `PACKAGING_CHECKS.json`: scope, checks and remaining limitations of this delivery.

## Sharing and future GitHub use

No remote was configured and no repository content was uploaded. Keep this snapshot and the original repository
local. Hooks in `tools/git-hooks/` are reference source, not automatically installed by a ZIP.
Before remote collaboration, prepare a separate sanitized tree: remove/neutralize identifiers and calibration in
code, configs, tests and documents; use neutral fixtures; scan credentials and embedded data; have a named reviewer
approve the scope; verify functionality; then initialize fresh history. Never push the original history or frozen
demo tags. This handover does not grant an open-source license or permission to redistribute customer material.

The initial packaging smoke selection also tried `test_backend_workbench.DisplayTest`. Its four test methods
(seven error records because rotation uses subtests) require the excluded project legend even for synthetic pages.
That attempt is retained in `checks/initial_missing_legend.log`. These tests are not counted as passing. Their source
is unchanged; restore the separately authorized legend before running them. The final documented smoke selection
uses the fixture-independent `PipelineExtentTest` class from that module.
