# Tenova valve recognition & correction starter

Internal PoC only. All customer requirements in the sample are synthetic. Do not use the resulting PDFs for engineering. Keep inputs local and immutable. No drawing files supplied by Tenova are bundled; copy the actual PSO-3005 drawing from your approved environment.

## Run
Ubuntu: `sudo apt install tesseract-ocr` (if missing). Use Python 3.10+.
```
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python engine.py /path/to/214THP1-DOINA-PSO-3005-001-02.pdf demo_customer_spec.pdf --report report.json
# Only after reviewing drawing identity, valve number, valve type and line context:
python engine.py /path/to/214THP1-DOINA-PSO-3005-001-02.pdf demo_customer_spec.pdf --approve --output my_corrected.pdf --report approved.json
streamlit run app.py
```
Output must not exist when applying.

## Review workbench (Phase P1)
```
source .venv/bin/activate
streamlit run app.py          # opens http://localhost:8501 (bound to localhost; see .streamlit/config.toml)
python -m unittest discover -s tests -v   # ~50 s; needs inputs/214THP1-DOINA-PSO-3005-001-02.pdf and tesseract
```
Upload the drawing and specification in the sidebar, then **Run recognition & validation**. Valve 4300 is focused by default; select any inventory row (or the *Selected valve* box) to inspect it. Tick the confirmation to enable **Approve**; **Reject** never writes a PDF. Changing either upload, or rerunning validation, discards results, decisions and outputs. Files: `app.py` (layout), `workbench.py` (state, statuses, evidence, rendering, post-save integrity checks), `engine.py` (recognition/validation/correction, unchanged except `draw_ball_overlay` extracted for the unsaved preview). Overlays and previews are rendered from in-memory copies; uploads are written to a per-session temp directory and the corrected copy is a separate file there. The UI is a starter scaffold, syntax checked only; run and smoke-test it before the meeting. CLI engine tested on supplied drawing using PyMuPDF 1.26.7 and Tesseract; 6 geometric candidates, 5 OCR IDs, unique match to 4300. Saved PDF rendered diff verified outside valve + stamp; 278 changed pixels at 2x before stamp. Rule changes to butterfly, missing ID, duplicate ID, approval guard tested. No whole-drawing ground truth or measured recall. `tested_report.json` and `tested_before_after.png` are reference evidence; not substitutes for live processing.

Detector: calibrated same-size horizontal butterfly geometry from I15P FITTINGS; no general ball classifier yet. Specification: controlled one-page PDF format. Drawing identity, symbol and line association must be confirmed by engineer. Overlay retains original vector geometry; no native CAD or valve code update; do not run vector detector against corrected output. No LLM, no training, no cloud services. Stamp placement verified for sample. Current correction supports butterfly to ball only. See AGENT_TASKS.md for implementation plan.

## Generalized symbol recognition (Phase P2A)
```
source .venv/bin/activate
streamlit run app.py                     # sidebar "Recognizer": Baseline (default) or Generalized
python -m evaluation.evaluate_real       # region ground truth: baseline vs generalized vs template-only + annotated PNGs
python -m evaluation.synthetic           # SYNTHETIC robustness set from legend symbols (not real accuracy)
python -m unittest discover -s tests     # 43 tests, ~100 s; needs both PSO PDFs in inputs/ and tesseract
```
`recognition/` is a legend-driven detector, separate from `engine.py`, which remains the baseline and the only correction path.
- Pipeline: capability detection → vector primitives with source layers → candidates (equal facing port-end strokes, plus facing pipe endpoints) → canonical frame → feature-signature classification against `recognition/symbol_library.json` → duplicate removal → OCR → PDF coordinates.
- Library: butterfly, ball, globe, gate, plus check and plug as reference negatives, built from the PSO-0100 legend at configured legend regions.
- Results are `classified`, `ambiguous`, `rejected_lookalike` or `unknown`, and are never forced into a class.
- Output keeps the engine keys plus score, features, source layers, generators and connection-port coordinates.

In the app, Generalized mode adds:
- a type filter, counts by type, symbol crops, recognition evidence and a legend library preview;
- an 8th integrity check that re-classifies the corrected region from its rendering only.

Ambiguous symbols never produce a MISMATCH. Correction is offered only for the baseline-calibrated butterfly block.

Results, tests and limitations are in `VERIFICATION_P2A.md`. Only one representative P&ID was available, so the real-drawing numbers are for annotated regions of that drawing and are not held-out.

## Layer-preserving vector replacement (Phase P2D)
```
source .venv/bin/activate
streamlit run app.py                       # sidebar "Correction method": overlay (default, baseline reference) or vector
python -m evaluation.replacement_eval      # replace every classified butterfly/ball on PSO-3005 and verify each
python -m unittest tests.test_replacement  # P2D tests
```
`replacement/` edits the PDF content stream directly; no rectangle redaction is used.
- `contentstream.py` interprets every painted path with its byte span, page geometry, stroke state and optional-content layer.
- `vector_replace.py` selects the valve's own paths and refuses if:
  - a foreign path crosses the body;
  - the paths span several layers or streams;
  - the selection alone does not classify as the recognised symbol.
- It then removes exactly those byte spans and inserts the replacement at the same stream position, so it stays in the same `/OC` layer under the same CTM and stroke state.
- A content stream shared with another page or object is copied before editing.
- Replacement geometry comes from the PSO-0100 legend symbol, mapped to the valve's frame (scale, orientation, ports). Block variants the legend lacks use the drawing's own classified block of the target type with the same proportions. Geometry is never stretched.

`apply.py` writes the revised copy only after independent verification of the saved file:
- objects and resources byte-identical except the edited stream;
- all other paths identical and in order, and the original symbol's geometry absent;
- the replacement is in the same layer with the same stroke state;
- the revised PDF is re-recognised from vectors as the new type, with ports and the tag unchanged;
- rendered differences stay within the symbol envelope and stamp;
- with the layer hidden, both files render identically;
- the raster-only check re-recognises the new type.

Any failure raises `ReplacementError`, and nothing is written; there is no overlay fallback. See `VERIFICATION_P2D.md`.

## Pipeline recognition and valve association (Phase P2B)
```
source .venv/bin/activate
streamlit run app.py                      # sidebar Recognizer = Generalized; View "Pipeline context"; right panel "Pipeline context"
python -m evaluation.association_eval     # network, line tags and association on PSO-3005 (writes local, uncommitted evidence)
python -m unittest tests.test_association # P2B tests (synthetic fixtures + real drawing + workbench)
```
`association/` derives each valve's pipeline from the drawing itself:
- process-pipe layers (configurable in `association/config.json`);
- line numbers from the embedded drawing text, parsed per the PSM Annex 1 format (raw text kept; nothing corrected against the PSM; pluggable parser);
- leaders and flow arrows;
- the P2A valve connection ports.

Association states are:
- algorithmically supported;
- provisional;
- ambiguous;
- unresolved;
- engineer verified (engineer action only).

Line numbers are not propagated into branches. Reducers, unrecognised in-line items and tees crossed on the way are recorded. See `VERIFICATION_P2B.md`.

## Configurable specification validation (Phase P2C)
```
source .venv/bin/activate
python -m evaluation.make_synthetic_specs  # regenerate the SYNTHETIC demo specifications in specs/synthetic/
streamlit run app.py                       # sidebar page "Engineering validation": upload drawing + specification (+ optional PSM .docx)
python -m evaluation.validation_eval       # rev A vs rev B on PSO-3005 (writes local, uncommitted evidence)
python -m unittest tests.test_validation   # P2C tests
```
Data sources:
- `specs/synthetic/SYN-VSS-001_rev{A,B}.pdf` are **synthetic** multi-rule specifications. They are not Tenova or customer requirements.
- The original single-rule demo specification is still accepted.

How validation works:
- **Rule extraction:** `validation/rules.py`.
- **Rule execution:** `validation/execute.py`, deterministic, highest priority wins.
- **PSM fluid/class/size evidence:** `validation/psm.py`, read from the actual PSM .docx, with the provenance of each size range.

Outcomes:
- COMPLIANT;
- MISMATCH;
- REVIEW_REQUIRED (uncertain applicability or classification, with a provisional result);
- CONFLICTING_RULES;
- NOT_EVALUATED.

Every finding needs an independent engineer approval or rejection. See `VERIFICATION_P2C.md`.

## Integrated workflow: approved corrections and revalidation (Phase P2E)
```
source .venv/bin/activate
streamlit run app.py                  # page "Engineering validation"
python -m evaluation.workflow_eval    # end-to-end run on PSO-3005 (writes local, uncommitted evidence to evaluation/results/p2e/)
python -m unittest tests.test_workflow
```
On the page:
1. Approve or reject findings.
2. Under **Approved corrections**, select one finding (a sequential step) or several (a batch), confirm, and apply.

How corrections are applied:
- Each correction is the verified P2D layer-preserving vector replacement, applied to the previous step's output.
- The whole request is one transaction. Any refusal or failed verification discards all of it; there is no overlay fallback.
- Duplicate and stale approvals are refused.

Then:
- **Revalidate corrected PDF** re-runs recognition, association and validation on the new copy.
- Downloads: the corrected PDF and a change report (decisions, per-step verification, hash chain, revalidation, audit log).

The corrected PDF is a DEMO-stamped copy. Valve codes and native attributes are not updated, and it is not an updated Autodesk project. See `VERIFICATION_P2E.md`.

## Synthetic robustness benchmark and recognizer interface (Phase P2F)
```
source .venv/bin/activate
python -m evaluation.benchmark                                       # SYNTHETIC benchmark + heatmap -> evaluation/results/p2f/
python -m evaluation.benchmark --dataset-only --render-dpi 150       # dataset + page PNGs for a raster (e.g. YOLO) recognizer
python -m evaluation.benchmark --dataset evaluation/results/p2f --predictions preds.json   # score external predictions
python -m unittest tests.test_benchmark
```
The benchmark has 784 synthetic objects in 15 suites:
- rotation every 5°; random angles; scale; mirroring; non-uniform scale; stroke width;
- primitive encodings; fills; annotations; density; overlap;
- lookalikes; unknown symbols; layer names; actuated bodies.

Detection and classification are scored separately. The exchange formats are documented in `recognition/interface.py`. The numbers measure invariance on synthetic data, not real-drawing accuracy. See `VERIFICATION_P2F.md`, `DEVELOPMENT_STATUS.md`, `DEMO_SCRIPT.md` and `docs/ARCHITECTURE.md`.
