# End-to-end correction workflow: simulated-approval demonstration

**This is a development demonstration, not for engineering use.** Approvals and reference templates are simulated
and held in memory. The outputs are DEMO-stamped copies. Production correction stays disabled. C-01 remains open.

## Start

Run from the repository root (or this worktree):

```bash
env -u TENOVA_LIVE_CORRECTION -u TENOVA_OWNERSHIP_STORE TENOVA_SIMULATED_DEMO=enabled \
    .venv/bin/streamlit run demo_correction/app.py --server.port 8505
```

Then open http://localhost:8505.

The page refuses to run without `TENOVA_SIMULATED_DEMO=enabled`. It also refuses whenever
`TENOVA_LIVE_CORRECTION` is set. It is a separate Streamlit entry point: the production application (`app.py`,
`pages/`) neither shows it nor imports it.

## Workflow (every step runs the existing backend; nothing is hard-coded)

| Step | What happens | Backend |
|---|---|---|
| 1 | Load the P&ID: local PSO-3005, the synthetic demo specification and the PSM, or uploads. An in-memory SIMULATED reference registry is built from the drawing. | `review.set_inputs` / `analyze`; `simulated_demo.ReferenceRegistry.build` |
| 2 | Show the findings. Optional read-only screening of correction support for every actionable finding. | `review.rows`; `simulated_demo.preview` |
| 3–4 | Select a finding and show the proposed correction. A REVIEW_REQUIRED line is resolved, and a rule conflict is resolved by an explicit type choice; both are recorded as SIMULATED. | `review.resolve_line`, `review.decide` |
| 5 | Highlight the exact paths proposed for removal and the continuous plus raster removal gate. | `ownership_review.review_package`, `ownership_viz.render`, `apply._raster_audit` |
| 6 | Show the replacement geometry that would be inserted. | `vector_replace.replacement_paths` |
| 7 | Record the SIMULATED approval: an explicit acknowledgement is required, and the reviewer label always starts with "SIMULATED". | `review.decide` |
| 8 | Run a single or batch transaction on a disposable working copy, all or nothing; optional fault injection. | `review.apply_corrections(..., simulated=ctx)` → `apply.apply_vector` |
| 9 | Show the per-step verification checks and an independent saved-file accounting of paths removed, inserted and retained, layers, and reopen. | `apply.verify`; `demo_correction/evidence.native_accounting` |
| 10 | Revalidate the corrected copy. | `review.revalidate` |
| 11 | Show identical-zoom before/after crops and a full-page difference. | `demo_correction/evidence` |
| 12 | Download the corrected layered vector PDF and the change report. | `review.corrected_pdf_bytes`, `change_report_json` |

Demonstrated cases on PSO-3005 with the synthetic demo specification:
- 4300 butterfly → ball (after the SIMULATED line resolution);
- 4305 butterfly → gate (rule conflict resolved to gate);
- 4304 ball → butterfly (invented rule SYN-D01);
- 4307, a ring-family butterfly, is routed to review. Approving it anyway shows that the backend refuses it, and a
  transaction that contains it is rolled back after 4300 was verified.

## Isolation

- **Production gate:** `review.apply_corrections` without `simulated=` keeps the production gate unchanged
  (`demo_mode.require_live_correction`).
- **Simulated context:** `simulated_demo.DemoContext` exists only with `TENOVA_SIMULATED_DEMO=enabled`, only over
  its own in-memory `ReferenceRegistry`, and only for SIMULATED reviewer labels.
- **Library and store:** the registry reaches the engine only through a private copy of the recognition library.
  The cached library and the production `TemplateStore` are never used or modified, and nothing is written.
- **Leave-one-out references:** during every ownership verification, references taken from the verified instance
  are excluded, so no symbol is verified against its own geometry. This is the construction used by
  `tests/test_supported_transactions.py` and the overnight shared-registry evaluation.
- **Algorithms:** geometry, ownership, raster and continuous-support algorithms are unchanged.

## Limitations

- Coverage is limited to what the backend supports: the drawing references currently support 22 of 36 candidates
  under simulated approvals, and the others are routed to review.
- Corrections are vector symbol replacements in a PDF copy. Valve codes, tags and the native Autodesk model are
  not changed.
- The synthetic specification is not a Tenova or customer requirement.
- A full correction batch of three valves takes about 2–3 minutes, because every step is re-detected and
  independently verified.

Tests: `python -m unittest tests.test_simulated_demo`. About 7 minutes; the workflow part needs the local drawing.
