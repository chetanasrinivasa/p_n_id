# Codex handover: generalized valve replacement, Phase 2

**Date:** 22 December 2026.

**Request:** independently verify Phase 2 and the provisional Phase 3 decisions. **Do not start Phase 3.** Phase 3 needs your verification and then explicit approval from the user.

**Full report:** `GENERALIZED_REPLACEMENT_PHASE2.md` (same branch); section references below point to it.

**Safety state:**
- C-01 is CRITICAL and open.
- Production correction is disabled (`TENOVA_LIVE_CORRECTION` was never set).
- No code, test, tolerance, tag or customer original has been changed.

## 1. Branch and commit state

| Item | State |
|---|---|
| Verification branch | `verification/generalized-valve-phase2`, worktree `local_evidence/generalized_replacement_phase2_20261222/worktree` |
| Commits on top of the code baseline | `8e0be87` report · `978d05f` §5A native geometry · `fafef26` status correction + §9A decisions · `0c7e690` this handover · then a final commit recording these hashes. **All documentation only** |
| Code baseline | `ea08af5` (`implementation/generalized-valve-phase1`). Includes bc2fe41, d773e8b, d7448c8 (tag `p4-controlled-4300-verified`) and 69ce510 |
| Unchanged | main checkout `p3a-correctness-hardening` 2723c43; `feature/layered-inventory-app` bc2fe41; `implementation/generalized-manual-replacement` f2aa8b9; all tags; no remotes, nothing pushed or merged |
| Customer originals | PSO-3005 `d3fd8106…`, PSO-0100 `5256bd6e…` (unchanged) |
| Frozen 4300 artifact | `dfa3942e…` (unchanged) |

## 2. Phase 2 findings

All four controlled individual replacements were run, each on a fresh copy of the original. All four pass the 24 backend checks. Two independent audits (Codex `audit_saved.py`; Claude `completion/verify_independent.py`, which imports no repository code) confirm:
- the exact source paths were removed;
- every other native path is unchanged and in order;
- 152 pipeline paths, 19 layers, 1,202 annotations and 49 original words are unchanged;
- the ports did not move;
- the PDF reopens without repair;
- 0 pixels changed outside the symbol and the DEMO ONLY stamp.

**Only 4303 keeps the legend's proportions.**

| Valve | Change | Backend | Preservation | Anisotropy | Classification |
|---|---|---|---|---|---|
| 4081 | butterfly → ball | 24/24 | PASS | 1.7827 % | not qualified (distorted) |
| 4303 | ball → butterfly | 24/24 | PASS | 0.0007 % (encoding precision) | geometrically verified, simulation only |
| 4304 | ball → gate | 24/24 | PASS | 0.3521 % | not qualified (distorted) |
| 4305 | butterfly → globe | 24/24 | PASS | 0.7092 % | not qualified (distorted) |
| 4300 (reference) | butterfly → ball | 24/24 | identical to the frozen artifact | 0.7112 % (pre-existing) | reference reproduced; not proportion-qualified |

**Root cause.**
- `recognition/candidates.py:49–55` normalizes the along-pipe and across-pipe axes separately.
- `replacement/vector_replace.py:189/230` maps the legend into the source frame with two scale factors, accepted within `ASPECT_TOL` 5 %.
- `apply.py:413/420` check against the engine's own plan, so they cannot detect the distortion (§5, §7).

## 3. Native geometry and layers (§5A; all 36 classified valves)

**Measured:**
- **Unit and lattice.** CTM `0.12 0 0 0.12 0 0`, so 1 unit = 0.12 pt = 1/600 inch. On-curve symbol points are integer or exact half units only.
- **Layers.**
  - Valve bodies are all on `I15P FITTINGS`.
  - Connecting pipes (64 ports): `I09PRIMARY LINE` 30, `I17TABLAS` 14, `I19LINEA INSTRUMENTOS` 12, `I10SECONDARY LINE` 8.
- **Pipe ends.** Pipes end exactly on the end-stroke line at all 64 ports, and nothing runs under any valve. The facing pipe-end gap equals the port spacing in all 32 piped valves. The four tower-wall valves have no pipes.
- **Sizes.** Port spacing is only 141 or 142 units. End strokes are only 94/95 (standard, 12 instances) or 70/71 (compact, 24 instances).
- **Legend.** Butterfly 142 × 95; ball and globe 141 × 95; gate **141 × 94**.
- **Parity.** At every port: an odd stroke length puts the pipe 0.5 unit off the stroke midpoint, an even one puts it exactly on it. Holds in the legend too.
- **Shape and mirroring.** Instances match within ≤ 1.6 units once mirroring is allowed. Butterfly handedness varies (4305 is the mirror of 4300).

**Inferred, not proven:**
- one nominal footprint per variant (about 6 × 4 mm standard, 6 × 3 mm compact) rounded to the grid;
- where the rounding happens (export or CAD) is undetermined.

**Simulation, no PDF edited.** Uniform port-anchored placement removes the distortion for 4081, 4304, 4305 and 4300:
- anisotropy 0, ports exact;
- no new contacts; clearance 0.62, 0.95, 0.50 and 0.50 pt;
- no pipeline change.

## 4. Provisional architectural decisions (§9A; the user's, subject to your verification)

| # | Decision |
|---|---|
| D1 | Keep the frozen 4300 reference and its evidence. Add a **separate** undistorted reference only after the new approach is implemented and verified. Never overwrite historical references |
| D2 | Ports are fixed anchors. Only translation, rotation and one uniform scale; legend proportions preserved. Up to 0.12 pt port-spacing difference accepted **provisionally for standard valves only**; not a universal tolerance or customer standard. No tolerance changed now |
| D3 | Compact valves are never enlarged automatically. **Evaluation:** no standard template can keep both the compact footprint and the ports (either +1.38–1.54 pt per side, or ports missed by 2.07–2.29 pt per side), so compact valves are refused. No compact replacement is feasible on this drawing today, because no qualified compact butterfly, gate or globe template exists |
| D4 | Pipelines are never extended, shortened or moved. Refuse unless both ports align |
| D5 | C-01 open; production correction disabled; code, tests, tolerances, tags and originals preserved |

**Proposed size-aware policy.** *s* = W_source / W_template. Allow only when all of these hold:
- source and template are in the same size class (standard sources: scaled-height difference 0–1.67 units; compact: 23–26 units, so refused);
- |ΔW| ≤ 1 unit;
- both ports are exact and no pipeline changes;
- no new contact;
- an explicit handedness policy is satisfied.

Otherwise refuse, naming the failed condition.

## 5. Outstanding engineering assumptions (need Tenova confirmation)

1. The 0.12 pt allowance and the size bands come from one drawing (36 valves).
2. The origin of the rounding (export or CAD); the DWG or export settings would settle it.
3. The minimum clearance margin to other ink.
4. The handedness rule for asymmetric targets.
5. Whether each valve-type substitution is acceptable for the process.
6. Line identity on `I17TABLAS`, `I19LINEA INSTRUMENTOS` and `I10SECONDARY LINE` (association is ambiguous, unresolved or provisional).

## 6. Please verify

1. **Saved outputs.** Recompute removal, preservation and anisotropy for the five saved PDFs with your own fit; 4303 alone should pass.
2. **Root cause.** Confirm it in the code lines above.
3. **Fresh 4300 replay.** Confirm it equals the frozen artifact (0 differing objects; trailer `/ID` only).
4. **Native facts.** Reproduce the §5A facts with your own parser: lattice, sizes, pipe ends, parity, layers, legend gate 141 × 94.
5. **Inferences.** Challenge §5A.3, the D3 evaluation and the size-aware policy.
6. **Uniform simulation.** Check it, especially the tower-wall and compact cases.
7. **State.** Confirm only documentation commits exist and no protected item changed.

## 7. Recommended Phase 3 sequence (after your GO and the user's approval)

| Step | Work |
|---|---|
| 3.1 | Independent proportion verifier and collision check first, with the current mapping unchanged. It must report the four known anisotropies exactly and refuse a synthetic stretched edit |
| 3.2 | Confirm D1–D5 and the size-aware policy in writing |
| 3.3 | Uniform port-anchored similarity mapping for **standard** valves. Compact and tower-wall sources refused. `ASPECT_TOL` becomes refusal-only (a code change for approval, not a tolerance tweak) |
| 3.4 | Re-run the five cases from fresh copies with both audits. Establish a **separate** undistorted 4300 reference; the frozen one stays unchanged |
| 3.5 | Full regression: 592 tests, only the 7 known failures |
| 3.6 | Codex verification |

Later and separate: qualified compact templates; manual identity/provenance; sequence and batch.

## 8. Evidence

Root: `/home/chetana/Projects/Tenova/tenova_valve_poc/local_evidence/generalized_replacement_phase2_20261222/` (Git-ignored; customer-derived; not to be transmitted).

| Evidence | Location |
|---|---|
| Per-case outputs and reports | `<case>/` for `4081_to_ball`, `4303_to_butterfly`, `4304_to_gate`, `4305_to_globe`, `4300_to_ball`: `BACKEND_SAVED_*_SIMULATED_AUDIT_ONLY.pdf`, `VERIFICATION_REPORT.md`, `before_after_1920x1080.png`, `backend_verification.json`, `independent_audit.json` |
| Codex audit | `audit_saved.py`, `independent_results.json`, `PHASE2_RESULTS.json`; Codex's draft in `codex_draft/` |
| Claude audit | `completion/verify_independent.py`, `completion/independent_verification.json`, `completion/<case>_uniform_vs_saved_40x.png` |
| Native geometry | `completion/native_pdf.py`, `completion/investigate_geometry.py`, `completion/visuals_geometry.py`; `completion/geometry_investigation/` holds `geometry_investigation.json`, `all_36_instances_native_layers.png`/`.pdf`, `representative_ports_and_pipes.png` and `uniform_port_anchored_vs_current.png` |
| Hashes | Report §12 |
