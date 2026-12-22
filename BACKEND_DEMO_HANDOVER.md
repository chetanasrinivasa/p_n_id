# Backend delivery for the six-tab workbench

Branch: `implementation/p4-demo-backend`, isolated from `integration/p4-application-workflow` at f7875ea.
Contract milestone: **92849a6**. Backend implementation/tests: **05c46db**.
The implementation worktree is `<main>/local_evidence/p4_backend_demo_20261220/worktree`.
No frontend files are changed. Claude should consume `backend_workbench.BackendSession` and the v1 contract in
`BACKEND_INTERFACE_CONTRACT.md`; the v1 contract is accepted by Claude in the shared handover file.

## Backend calls

Start the frontend/demo process with **TENOVA_LIVE_CORRECTION unset** and, for the controlled simulation only,
`TENOVA_SIMULATED_DEMO=enabled`. No production flag or template-store environment is required.

```python
from pathlib import Path
from backend_workbench import BackendSession

pdf = Path('inputs/214THP1-DOINA-PSO-3005-001-02.pdf')
session = BackendSession((pdf.name, pdf.read_bytes()), simulated=True)
legend = session.legend_inventory()       # components include PNG bytes; do not JSON-encode the bytes
instances = session.instances()           # all candidates, including explicit unknown/rejected/ambiguous status
layers, pages = session.layers(), session.pages()
tags = session.pipelines()
attached = next(t for t in tags if t['attachment_status'] == 'attached')
line = session.pipeline(attached['pipeline_id'])
view = session.render(scale=.7, pipeline_id=attached['pipeline_id'])
# view['png']; actual affine transform view['page_to_pixel'], inverse view['pixel_to_page']

source = next(c for c in instances if c['valve_number'] == '4300')
preview = session.preview(source['instance_id'], 'globe')
if preview['eligible']:
    result = session.apply_requests([{'instance_id': source['instance_id'], 'target_type': 'globe',
                                      'source_sha256': preview['source_sha256']}],
                                    confirm=True, reviewer='Demo operator')
    if result['status'] == 'APPLIED':
        checks = session.revalidate()
        verified_bytes = session.corrected_pdf_bytes()
        report = session.change_report()
session.close()
```

For a batch, preview each source/target pair on the same current PDF and pass the resulting requests together.
Sources must have classified recognition and a unique established valve number. Preview bindings are cleared after
publication; IDs belong to a particular document/configuration and must be refreshed. Every batch is all-or-nothing.
Requests are **manual geometry simulations**, not inferred customer requirements or engineer decisions. Existing
engineering review/approval remains unchanged in `review.py`. Optional constructor arguments `spec=(name,bytes)`
and `psm=(name,bytes)` enable `session.engineering_analysis()` over the supplied documents; manual target choices
are never injected into its findings. Engineering results retain their uncertainty and existing validation limits.

## Verified data and supported types

On the actual PSO-3005 / PSO-0100 inputs:

| Type ID | Classified valve candidates | Recognition support | Compatible legend target capability |
|---|---:|---|---|
| ball | 23 | yes | yes |
| butterfly | 12 | yes | yes |
| gate | 1 | yes | yes |
| globe | 0 | yes | yes |
| check | 0 | negative reference only | no |
| plug | 0 | negative reference only | no |

There are **115 total candidates**, **36 classified valve candidates**, **19 PDF layers** and **23 line-tag
annotations**. These are measured inventory figures, not accuracy or complete engineering compliance claims.
All six actual configured legend crops are exposed even at zero count. The inventory reports observed unextracted
labels: 3-way, 4-way, angle, pressure safety, condensate trap, slide gate, solids diverter and pressure/vacuum relief
(the last appears as two SHX label lines). Generic and actuator panels are also unextracted. Complete legend
recognition is explicitly false.

## Drawing synchronization and connectivity

All instance boxes, centers, ports and pipeline segments are in unrotated PyMuPDF page points (top-left, y down).
For `[a,b,c,d,e,f]`, map to actual image pixels with `x'=a*x+c*y+e`, `y'=b*x+d*y+f`.
Returned transforms include rotation and clip rounding; apply any additional CSS image scaling separately.
Layer controls use OCG xref IDs. Visibility changes, highlights and duplicate-name disambiguation occur only in a
disposable rendering copy; they cannot modify source PDFs or corrected output.

Pipeline extents traverse actual network adjacency, never boxes/proximity. Crossings remain disconnected.
Reducers, unclassified links, competing line tags, uncertain junctions and ambiguous contacts bound the extent.
Tee branches are explicitly provisional. Each segment has `kind` and `is_pdf_pipe_geometry`; inline connectivity
links are not literal pipe vectors and are not painted as pipeline strokes. Raw tag attachment, component
association states, boundaries and uncertainty remain available to the frontend.

## Simulation and replacement limits

- Targets: butterfly, ball, globe, gate, subject to actual template isolation and existing port/proportion checks.
  A target need not appear in the drawing; **4300→globe** has a passing independent-source preview and an actual
  development batch test, despite globe count zero before replacement.
- Source ownership and target insertion evidence are separate fields. Mapped target vectors, connection ports,
  exact proposed removal spans, continuous/raster gate details and rendered previews are exposed.
- Every edit reuses unchanged `replacement.apply.apply_vector` and all mandatory saved-document verification.
  Native cumulative accounting, reopening and saved-copy recognition/connectivity revalidation gate publication.
- Simulated references/approvals are in memory, labelled SIMULATED, with source-instance leave-one-out exclusion.
  Production `TemplateStore` is not opened; cached production recognition library is not modified.
- Supported source geometry is limited. Six ring-family butterflies, three grid-sensitive butterflies,
  equipment-joined geometry, singleton source references, nonunique/unread IDs and incompatible target proportions
  refuse. These limitations were not remediated in this assignment. No arbitrary component replacement is offered.
- Original valve codes/tags are preserved, not revised to match a different symbol. Geometry revalidation does not
  assert engineering compliance. C-01 remains open; no production qualification or real approvals are claimed.

## Tests and evidence

Development focused tests: **10 interface/graph/display**, **6 transaction failure-injection**, and **1 actual-drawing
manual batch** pass. The actual-drawing test includes globe absent initially, source-independent preview, a verified
first step rolled back on failure, three supported replacements, reopening, layers/ports, revalidation and duplicates.
Publication tests stub geometry only to reach failure states; they are not geometric safety evidence.

Independent retained three-valve artifact check passed: **21 removed / 14 inserted / 22,060 retained native paths**,
19 layers, annotations, exact unrelated parsed vector order/state preserved, matching saved-file hash and intended
replacement geometry. This is a scoped controlled-artifact check, not production qualification.

Final-commit runs and readiness decisions are recorded after execution in the local shared handover and
`<main>/local_evidence/p4_backend_demo_20261220/FINAL_BACKEND_VERIFICATION.md`. The final run must include the
existing `test_simulated_demo.WorkflowTest.test_end_to_end` (after the f7875ea review.py hardening) and the new
backend tests. No complete regression rerun is required for this focused assignment.

Local-only evidence directory: `<main>/local_evidence/p4_backend_demo_20261220/`:
- `capabilities/capabilities.json` and actual legend/preview PNGs: exact example return data and inventory.
- `existing_batch_independent.json`: independent retained artifact verification.
- `final_manual_evidence/`: final-commit new manual batch PDF, reports, rollback, crops and full-page difference.
- `final_tests/`: final toolkit results and logs. The shared handover gives their exact final commit hash.

Customer-derived evidence is Git-ignored and must remain local. Preserve all frozen demo refs and customer originals.

## Additive structured data extension

The v1 contract was accepted by Claude in the shared handover. Existing method names and fields are retained.
New read-only calls:

```python
session.search(component_id='4300')
session.search(type_id='ball', pipeline_tag='QCW')
session.component_inventory(group_by='type')       # zero-count legend types retained
session.component_inventory(group_by='pipeline')   # page/tag groups; uncertainty retained
session.component_counts()
session.quality_findings()
session.pipeline_relationships('p1:L20')
```

Counts are **36 classified, 1 ambiguous, 65 unknown, 13 rejected = 115 candidates**. Search can find observed
OCR/embedded label numbers and ambiguous pipeline candidates without resolving their identity. Inventory groups
retain association-state counts and each observation appears once; provisional line membership is not upgraded.

Quality output normalizes **37 existing valve-validation results** and **21 actual-PSM line results** when the
specification/PSM are supplied. These are not 58 defects. Existing statuses and full rule/evidence provenance stay
unchanged. `severity` is null where the source has none; rule priority is never converted to engineering severity.
Missing assets have null locations. Diagnostics reuse established-identity duplicate checking and the existing
PSM-format line parser. Both passed focused positive/negative tests before inclusion in the committed interface.
No duplicate identity or invalid extracted pipeline-tag format was found in this actual-drawing check. The tag
candidate filter can omit malformed text, so a complete invalid-tag scan is not claimed.

Graph projection exposes 27 distinct branch nodes in the examined tag extents (64 overlapping per-tag observations),
with provisional/uncertain labels. One unique supported unbranched relationship is exposed: p1-g078 ↔ p1-g082
(existing graph path [205,150,207], exact ports). It is algorithmic connectivity, not engineer certification.
Relationships across tees, uncertain contacts, reducers, unclassified geometry and multiple possible paths are not
silently inferred. Ambiguous alternative paths are returned separately.

Claude's requested P0 additions: eligible previews expose exact `source_ownership.paths` in page space (commands,
bboxes, spans, paint); target paths and unextracted legend bboxes remain available. Transaction step `checks` expose
name/passed/mandatory/detail/status without text parsing. These are copies of existing evidence, not new acceptance
logic. The original 6d1339e P0 verification remains recorded; extension final-commit tests/evidence are retained in
`<main>/local_evidence/p4_backend_demo_20261220/extension_20261220/` and the shared handover.

Future development: engineer-defined severity policy; native persistent asset IDs; full document-wide malformed-tag
scanning; cross-branch engineering attribution; general equipment checks; and precomputed detection injection with
proper document/configuration binding. These are deferred to preserve tomorrow's controlled demonstration.
