# Backend workbench interface — v1 (accepted; additive queries)

Backend owner: Codex. Frontend owner: Claude. Baseline: `f7875eacd332e5841a35459d9d7131b21d70c32c`.
Backend branch: `implementation/p4-demo-backend`. No UI changes are included.

This is an additive Python API in `backend_workbench.py`, with no HTTP server or new dependencies.
Claude accepted v1 in the shared handover. Existing names and return fields stay stable; the structured query
methods below are optional, backwards-compatible additions. No frontend files are modified by this delivery.

```python
from backend_workbench import BackendSession
session = BackendSession((drawing_name, drawing_bytes), simulated=False)
# Optional existing engineering workflow remains review.set_inputs/analyze(state), not replaced here.
legend = session.legend_inventory()     # dict: components, coverage, source
instances = session.instances()         # list of component records
pages = session.pages()                 # list of page metadata / transforms
layers = session.layers()               # list: id (OCG xref), name, visible
image = session.render(page=0, scale=1.0, clip=None, hidden_layer_ids=(), instance_ids=(), pipeline_id=None)
# image: png bytes, width_px, height_px, page_to_pixel [a,b,c,d,e,f], pixel_to_page, clip, page
pipelines = session.pipelines()         # list of actual tag attachment records + extent qualification
line = session.pipeline(pipeline_id)    # tags, segments, component associations, uncertainty, boundaries
preview = session.preview(instance_id, target_type)  # exact removal + insertion preview / eligibility
request = {"instance_id": instance_id, "target_type": "globe", "source_sha256": preview["source_sha256"]}
result = session.apply_requests([request], confirm=True, reviewer="Operator")
revalidation = session.revalidate()     # geometric re-detection / association comparison, not engineering compliance
pdf_bytes = session.corrected_pdf_bytes()
report = session.change_report()        # dict: requests, steps/checks, revalidation, simulated notice
session.close()                        # delete session temporary files
```

## Coordinates and identity

All geometry is in PyMuPDF **unrotated page space**, points (1/72 inch), origin top left, y down; pages are 0-based.
`bbox` is [x0,y0,x1,y1]; `center` and `ports` are [x,y] in the same space. Rendering returns the actual pixel
transform (including rotation, clip rounding and scale), and its inverse; the frontend must use it for overlays.
Instance IDs are recognition IDs, stable for a fixed document/configuration; not persistent CAD object IDs.
After correction, `instances()` describes the current saved document; do not reuse old IDs without refreshing.
Pipeline IDs identify actual tag annotations within a page (page prefix + tag id), not globally unique line assets.
An optional `source_sha256` on each request binds it explicitly to the displayed document. Every requested pair
must also have a successful preview in this session on the current hash; publication clears these bindings.

## Legend and instances

`legend_inventory()` includes all six configured actual legend references, even if count is zero:
`butterfly`, `ball`, `globe`, `gate`, `check`, `plug`. Each record exposes `type_id`, `display_name`,
`legend_source`, `legend_region`, `preview_png`, `recognized_instance_count`, `recognition_supported`,
`replacement_target_supported`, and `support_note`. Check/plug are negative references, not supported targets.
Only four manual valve types are supported; this is **not** extraction of the complete legend. Unextracted panel
categories and observed legend labels are reported separately, with source evidence and explicit limitations.

Instance records expose `instance_id`, `page`, `type_id`, `bbox`, `center`, `ports`, `angle_deg`,
`recognition_status`, `recognition_ambiguous`, `valve_number`, `source_layers`, and `pipeline_association`.
Ambiguous/unknown/rejected candidates stay explicit; candidate counts are not confirmed detection accuracy.

## Pipeline extent

`pipeline()` exposes graph-derived segments (`edge_id`, `p0`, `p1`, `kind`, `layer`) connected to the selected
attached tag. Traversal stops at competing line tags, reducer/unclassified inline components, uncertain junctions
and ambiguous contacts. Tee branches are included only with explicit uncertainty; no box-based inferred pipe is
invented. Raw attachment/association states and boundary reasons are retained. Unattached/ambiguous tags do not
receive an asserted connected extent. Pipeline display uses only these actual vector graph segments.
Segments expose `is_pdf_pipe_geometry`: inline graph links across recognized components are explicit links,
not native pipe strokes, and are not painted as pipeline vectors by `render()`.

## Preview, requests and isolation

A source must be a classified, uniquely identified valve on a supported one-page drawing. A target must have a
supported compatible insertion template; it need not occur in the drawing. `preview()` returns `eligible`,
`reason`, `source_ownership` (decision, reference, owned spans, continuous/raster gate), `target_insertion`
(source, mapped vector paths, ports, path count, `uniform_plan`), `removal_png`, `replacement_png` and source hash.
Read-only sessions can report disabled simulation without creating approvals or accessing a production store.

Phase 3 (generalized replacement): preview and apply use the same planner, `vector_replace.plan_uniform`. The target
template (the qualified legend symbol, or a qualified block of the target type in the drawing) is placed by
translation, rotation and one uniform scale on the source's measured end-stroke ports; width and height are never
fitted separately. `target_insertion.uniform_plan` reports the scale, rotation, size class, port-spacing difference,
port and pipe-end alignment, collision contacts and clearance, every template considered with its decision, and the
policy id. The policy (`replacement/scale_policy.json`, provisional) refuses other size classes (compact valves are
never enlarged), port-spacing differences beyond the class tolerance (none approved for compact valves), sources
without exactly one pipeline segment ending on each end stroke, and any new contact. A refusal names the condition
in `reason`. No valve-specific logic: the same rules apply to every source and target type. `apply_vector` adds
eleven saved-file checks (replacement/uniform_verify.py) to the existing ones; none is removed or relaxed.

Mutating requests require `simulated=True`, `TENOVA_SIMULATED_DEMO=enabled`, explicit confirmation and a named
operator; all approvals are labelled SIMULATED and held in memory. `TENOVA_LIVE_CORRECTION` must be unset.
Requests are manual geometry demonstration instructions, **not engineering requirements or engineer approvals**.
They do not alter uploaded specifications or pretend a compliant finding is a mismatch. Source ownership and target
insertion are separate checks. Unsupported source/target/proportions refuse; no tolerance changes or overlays.
Duplicate/empty/stale requests refuse. Every step uses `replacement.apply.apply_vector` and its complete mandatory
continuous/raster/saved-document checks. Batch publication is atomic, failures roll back, originals are immutable.

`apply_requests()` returns `status` (`APPLIED` or `FAILED_NO_CHANGES`), `requests`, `steps` (checks, ownership,
path accounting, layer/ports), failure details, original/current hashes, and simulation notice. Revalidation reruns
recognition and connectivity on the saved copy, checks all requested type changes and unchanged other components,
and reports engineering validation as **not asserted**. Existing specification/PSM validation remains available
unchanged through `review.py`; `session.engineering_analysis()` exposes actual supplied specification/PSM results
without inventing requirements from manual requests. Unsupported previews return `eligible=False`; invalid request
state raises `BackendError`. Document/parser errors retain their underlying diagnostic exceptions.

## Optional stage reporting (additive)

`preview(instance_id, target_type, stage=None)` and `apply_requests(..., progress=None, stage=None)` accept an
optional `stage` callback, called with a key from `replacement.progress_stages.STAGES` when the backend actually
reaches that stage: `prepare`, `source`, `align` (preview stops here), then `write`, `verify`, `revalidate`,
`finalize`. Omitting it changes nothing. The callback is reporting only: it is called in the backend's thread,
an exception it raises is logged and swallowed, and reaching `finalize` is not completion; only the returned
result (`status`) is. Existing callers and return values are unchanged.

## Additive structured query interfaces

```python
session.search(component_id='4300', type_id=None, pipeline_tag=None)
session.component_inventory(group_by='type')       # or 'pipeline'
session.component_counts()
session.quality_findings()
session.pipeline_relationships(pipeline_id)
```

All return `source_sha256` and are read-only. Search is literal, case-insensitive substring matching; component
filters combine with AND. Component IDs match recognition IDs or observed OCR/label numbers. Conflicting label
readings and ambiguous pipeline candidates can be found but are not resolved or promoted by search.

Inventory returns `groups` with `components`, `counts`, and `association_state_counts`. Type grouping includes zero
count legend types. Pipeline grouping is by page and associated normalized/raw tag, with separate ambiguous/unassigned
buckets. Provisional associations stay provisional. Every candidate occurs once per inventory grouping.
Counts separate `classified`, `ambiguous`, `unknown`, `rejected`, and any `other` status. These are candidate
observations, not confirmed assets or accuracy; a best type on an ambiguous/unknown candidate is not a detection.

Quality records have `finding_id`, `kind`, `rule`, `severity`, `severity_basis`, `location`, `locations`,
`component_ids`, `evidence`, and `status`. They preserve existing specification/PSM results (including COMPLIANT
and NOT_EVALUATED), governing rule provenance, uncertainty, and trace evidence. Missing components have null
locations. No engineering severity is invented: `severity` is null unless supplied by the source. Specification/PSM
results use the existing `engineering_analysis()` wrapper and require its supplied specification; without it only
the supported diagnostics run. A source result is not necessarily a defect, nor a complete compliance statement.

Duplicate identity checks reuse `validation.execute.flag_duplicate_identities` over reconciled established valve
identities; low-confidence/conflicting OCR is not upgraded. Duplicate observations are review evidence, not a
decision about which asset is wrong. Tag-format checks reuse `association.linenumber.parse_line` only on extracted
pipeline-tag candidates. The candidate filter can omit malformed text, so this is not a complete drawing-wide tag
audit. Notation normalization, undefined XX sizes and unknown suffix/fluid values are not newly declared invalid.

Pipeline relationships expose graph `branches`, supported `component_relationships`, and `uncertain_relationships`.
Supported pairs require exact ports, supported source associations and an existing unbranched graph walk without
uncertain/reducer/unclassified boundaries. Multiple paths remain ambiguous; no all-pairs/proximity links or engineer
verification are inferred. Relationships across branches and broader component classes remain future work.

Claude's optional P0 projections are also additive: eligible `preview().source_ownership.paths` contains exact
page-space owned path commands, bboxes, paint and spans; `target_insertion.paths` remains available. Applied/rolled-back
steps expose `checks=[{name,passed,mandatory,detail,status}]`, faithfully projected from their original verification
record. These display fields do not change approval, ownership, removal or acceptance decisions.

Deferred: engineering severity policy, native persistent asset identity, full PDF invalid-tag scanning, cross-branch
engineering line attribution and precomputed-detection injection (requires proper document/configuration binding).

## Frontend handover

Shared copy/pointer: `<main>/local_evidence/p4_backend_demo_20261220/BACKEND_INTERFACE_HANDOVER.md`.
Please record acknowledgement or requested adjustments there through the project owner. No messages are sent to
external services, no UI files changed, and no customer evidence is committed or published. Final handover will
supply exact commits, examples, supported targets, limitations and focused/end-to-end test results.
